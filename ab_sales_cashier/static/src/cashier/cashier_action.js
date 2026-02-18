/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onMounted, onWillStart, onWillUnmount, useExternalListener, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { Many2One } from "@web/views/fields/many2one/many2one";

const DEFAULT_POLL_MIN_SECONDS = 5;
const DEFAULT_POLL_MAX_SECONDS = 20;
const MAX_LIST_SIZE = 500;
const SORT_STORAGE_KEY = "ab_sales_cashier_sort_mode_v1";
const DEFAULT_SORT_MODE = "oldest";
const ALLOWED_SORT_MODES = new Set(["all", "oldest", "highest"]);

const toNumber = (value, fallback = 0) => {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
};

const deepClone = (value) => JSON.parse(JSON.stringify(value || {}));

const randomInRange = (min, max) => {
    const safeMin = Math.max(1, Math.floor(toNumber(min, DEFAULT_POLL_MIN_SECONDS)));
    const safeMax = Math.max(safeMin, Math.floor(toNumber(max, DEFAULT_POLL_MAX_SECONDS)));
    return safeMin + Math.floor(Math.random() * (safeMax - safeMin + 1));
};

const escapeHtml = (value) => {
    const raw = String(value ?? "");
    return raw
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
};

const formatReceiptText = (value) => escapeHtml(value || "").replace(/\r?\n/g, "<br/>");

const isTypingTarget = (target) => {
    if (!target) {
        return false;
    }
    if (target.isContentEditable) {
        return true;
    }
    const tag = (target.tagName || "").toLowerCase();
    return tag === "input" || tag === "textarea" || tag === "select";
};

const requestId = (prefix = "req") => `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;

class AbSalesCashierStoreDialog extends Component {
    static template = "ab_sales.CashierStoreDialog";
    static components = { Dialog, Many2One };
    static props = {
        domain: { type: Array, optional: true },
        defaultStoreId: { optional: true },
        onSelect: Function,
        close: Function,
    };

    setup() {
        const defaultId = toNumber(this.props.defaultStoreId, 0);
        this.state = useState({
            store: defaultId ? { id: defaultId, display_name: "" } : false,
        });
        this.storeDomain = this.storeDomain.bind(this);
        this.onStoreUpdate = this.onStoreUpdate.bind(this);
        this.confirm = this.confirm.bind(this);
        this.cancel = this.cancel.bind(this);
    }

    storeDomain() {
        return this.props.domain || [["allow_sale", "=", true]];
    }

    onStoreUpdate(value) {
        if (value && value.id) {
            this.state.store = value;
        } else {
            this.state.store = false;
        }
    }

    confirm() {
        const storeId = toNumber(this.state.store?.id, 0);
        if (storeId && this.props.onSelect) {
            this.props.onSelect(storeId);
        }
        if (this.props.close) {
            this.props.close();
        }
    }

    cancel() {
        if (this.props.close) {
            this.props.close();
        }
    }
}

class AbSalesCashierWalletDialog extends Component {
    static template = "ab_sales.CashierWalletDialog";
    static components = { Dialog };
    static props = {
        wallets: Array,
        defaultWalletId: { optional: true },
        onSelect: Function,
        close: Function,
    };

    setup() {
        const firstId = toNumber((this.props.wallets || [])[0]?.id, 0);
        this._done = false;
        this.state = useState({
            walletId: toNumber(this.props.defaultWalletId, firstId) || firstId || 0,
        });
        this.onWalletChange = this.onWalletChange.bind(this);
        this.walletLabel = this.walletLabel.bind(this);
        this.confirm = this.confirm.bind(this);
        this.cancel = this.cancel.bind(this);
        onWillUnmount(() => {
            if (!this._done && this.props.onSelect) {
                this.props.onSelect(false);
            }
        });
    }

    onWalletChange(ev) {
        this.state.walletId = toNumber(ev.target.value, 0);
    }

    walletLabel(wallet) {
        const name = String(wallet?.name || `#${wallet?.id || ""}`).trim();
        return name;
    }

    confirm() {
        const walletId = toNumber(this.state.walletId, 0);
        if (!walletId) {
            return;
        }
        this._done = true;
        if (this.props.onSelect) {
            this.props.onSelect(walletId);
        }
        if (this.props.close) {
            this.props.close();
        }
    }

    cancel() {
        this._done = true;
        if (this.props.onSelect) {
            this.props.onSelect(false);
        }
        if (this.props.close) {
            this.props.close();
        }
    }
}

class AbSalesCashierAction extends Component {
    static template = "ab_sales.CashierAction";

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");

        this.pendingInvoices = new Map();
        this.savedInvoices = new Map();
        this.newInvoiceIds = new Set();
        this._pollTimer = null;
        this._clockTimer = null;
        this._pollSeq = 0;
        this._pollAppliedSeq = 0;
        this._snapshotSeq = 0;

        this.state = useState({
            branchName: "",
            deviceName: "",
            now: new Date(),
            connected: true,
            loadingInitial: true,
            refreshing: false,
            pollMinSeconds: DEFAULT_POLL_MIN_SECONDS,
            pollMaxSeconds: DEFAULT_POLL_MAX_SECONDS,
            query: "",
            sortMode: this._restoreSortMode(),
            stores: [],
            storeById: {},
            allowedStoreIds: [],
            defaultStoreId: null,
            selectedStoreId: null,
            selectedStoreName: "",
            pendingCount: 0,
            newArrivalsCount: 0,
            selectedInvoiceId: null,
            selectedInvoiceSnapshot: null,
            selectedStale: false,
            loadingSnapshot: false,
            isSaving: false,
            saveError: "",
            highlightedInvoiceId: null,
            lastSavedSnapshot: null,
            listVersion: 0,
            printerName: "",
            receiptHeader: "",
            receiptFooter: "",
            lastSyncLabel: "",
        });

        this.onSearchInput = this.onSearchInput.bind(this);
        this.onSortChange = this.onSortChange.bind(this);
        this.onInvoiceCardClick = this.onInvoiceCardClick.bind(this);
        this.onKeyDown = this.onKeyDown.bind(this);
        this.storeDomain = this.storeDomain.bind(this);
        this.openStoreDialog = this.openStoreDialog.bind(this);
        this.applyStoreSelection = this.applyStoreSelection.bind(this);
        this.chooseWalletForSave = this.chooseWalletForSave.bind(this);
        this.openCloseCashierDialog = this.openCloseCashierDialog.bind(this);

        useExternalListener(window, "keydown", this.onKeyDown, { capture: true });

        onWillStart(async () => {
            await this.loadBootstrap();
            await this.loadStores();
            await this._applyInitialStore();
            if (this.state.selectedStoreId) {
                await this.refreshPending({ manual: false });
            } else {
                this.state.loadingInitial = false;
            }
        });

        onMounted(() => {
            this._clockTimer = setInterval(() => {
                this.state.now = new Date();
            }, 1000);
        });

        onWillUnmount(() => {
            if (this._pollTimer) {
                clearTimeout(this._pollTimer);
                this._pollTimer = null;
            }
            if (this._clockTimer) {
                clearInterval(this._clockTimer);
                this._clockTimer = null;
            }
        });
    }

    get visibleInvoices() {
        this.state.listVersion;
        const query = (this.state.query || "").trim().toLowerCase();
        let rows = Array.from(this.pendingInvoices.values());
        if (query) {
            rows = rows.filter((invoice) => invoice.searchKey.includes(query));
        }
        if (this.state.sortMode === "oldest") {
            rows.sort((a, b) => a.createDateMs - b.createDateMs || a.id - b.id);
        } else if (this.state.sortMode === "highest") {
            rows.sort((a, b) => b.totalAmount - a.totalAmount || b.id - a.id);
        } else {
            rows.sort((a, b) => b.createDateMs - a.createDateMs || b.id - a.id);
        }
        return rows;
    }

    get selectedInvoice() {
        return this.state.selectedInvoiceSnapshot;
    }

    get connectionClassName() {
        return this.state.connected ? "is-connected" : "is-disconnected";
    }

    get connectionLabel() {
        return this.state.connected ? "Connected" : "Disconnected";
    }

    get nowLabel() {
        return this.formatDateTime(this.state.now);
    }

    get lastSavedInvoice() {
        return this.state.lastSavedSnapshot;
    }

    onSearchInput(ev) {
        this.state.query = ev.target.value || "";
        this.ensureHighlightedInvoice();
    }

    onSortChange(ev) {
        const nextMode = ev.target.value || DEFAULT_SORT_MODE;
        this.state.sortMode = ALLOWED_SORT_MODES.has(nextMode) ? nextMode : DEFAULT_SORT_MODE;
        this._persistSortMode(this.state.sortMode);
        this.ensureHighlightedInvoice();
    }

    _restoreSortMode() {
        try {
            const saved = window.localStorage.getItem(SORT_STORAGE_KEY) || "";
            if (ALLOWED_SORT_MODES.has(saved)) {
                return saved;
            }
        } catch {
            // Ignore storage errors and use default.
        }
        return DEFAULT_SORT_MODE;
    }

    _persistSortMode(mode) {
        try {
            window.localStorage.setItem(SORT_STORAGE_KEY, mode || DEFAULT_SORT_MODE);
        } catch {
            // Ignore storage errors.
        }
    }

    onInvoiceCardClick(ev) {
        const invoiceId = toNumber(ev.currentTarget?.dataset?.invoiceId, 0);
        if (!invoiceId) {
            return;
        }
        this.selectInvoice(invoiceId);
    }

    async loadBootstrap() {
        try {
            const payload = await this.orm.call("ab_sales_cashier_api", "get_cashier_bootstrap", [], {});
            this.state.branchName = payload?.branch_name || "";
            this.state.deviceName = payload?.device_name || "";
            this.state.pollMinSeconds = toNumber(payload?.poll_min_seconds, DEFAULT_POLL_MIN_SECONDS);
            this.state.pollMaxSeconds = toNumber(payload?.poll_max_seconds, DEFAULT_POLL_MAX_SECONDS);
            this.state.printerName = payload?.printer_name || "";
            this.state.receiptHeader = payload?.receipt_header || "";
            this.state.receiptFooter = payload?.receipt_footer || "";
            this.state.allowedStoreIds = Array.isArray(payload?.allowed_store_ids) ? payload.allowed_store_ids : [];
            this.state.defaultStoreId = toNumber(payload?.default_store_id, 0) || null;
        } catch (err) {
            this.notification.add(this._rpcError(err, "تعذر تحميل إعدادات شاشة الكاشيير."), {
                type: "warning",
            });
        }
    }

    async loadStores() {
        try {
            const domain = this.storeDomain();
            const stores = await this.orm.searchRead("ab_store", domain, ["name", "code", "ip1"]);
            const byId = {};
            for (const store of stores || []) {
                byId[store.id] = store;
            }
            this.state.stores = stores || [];
            this.state.storeById = byId;
        } catch (err) {
            this.state.stores = [];
            this.state.storeById = {};
            this.notification.add(this._rpcError(err, "Failed to load stores."), { type: "warning" });
        }
    }

    storeDomain() {
        const domain = [["allow_sale", "=", true]];
        if (Array.isArray(this.state.allowedStoreIds) && this.state.allowedStoreIds.length) {
            domain.push(["id", "in", this.state.allowedStoreIds]);
        }
        return domain;
    }

    _clearInvoicesState() {
        this.pendingInvoices = new Map();
        this.newInvoiceIds = new Set();
        this.clearSelection();
        this.state.pendingCount = 0;
        this.state.newArrivalsCount = 0;
        this.state.listVersion += 1;
    }

    async _applyInitialStore() {
        const stores = this.state.stores || [];
        if (!stores.length) {
            this.notification.add("No sales stores are available for this cashier.", { type: "warning" });
            return;
        }

        const defaultStoreId = toNumber(this.state.defaultStoreId, 0);
        if (defaultStoreId && stores.some((store) => store.id === defaultStoreId)) {
            await this.applyStoreSelection(defaultStoreId, { refresh: false });
            return;
        }
        if (stores.length === 1) {
            await this.applyStoreSelection(stores[0].id, { refresh: false });
            return;
        }
        this.openStoreDialog();
    }

    openStoreDialog() {
        if (!this.state.stores.length) {
            this.notification.add("No stores available.", { type: "warning" });
            return;
        }
        this.dialog.add(AbSalesCashierStoreDialog, {
            domain: this.storeDomain(),
            defaultStoreId: this.state.selectedStoreId || this.state.defaultStoreId || false,
            onSelect: (storeId) => this.applyStoreSelection(storeId),
        });
    }

    async applyStoreSelection(storeId, { refresh = true } = {}) {
        const parsedStoreId = toNumber(storeId, 0);
        if (!parsedStoreId) {
            return;
        }
        const store = this.state.storeById?.[parsedStoreId];
        if (!store) {
            this.notification.add("Invalid store selection.", { type: "warning" });
            return;
        }
        this.state.selectedStoreId = parsedStoreId;
        this.state.selectedStoreName = store.name || store.code || `#${parsedStoreId}`;
        this._clearInvoicesState();
        if (refresh) {
            await this.refreshPending({ manual: true });
        }
    }

    async chooseWalletForSave() {
        const selectedStoreId = toNumber(this.state.selectedStoreId, 0);
        if (!selectedStoreId) {
            this.notification.add("Select a store first.", { type: "warning" });
            return null;
        }
        try {
            const payload = await this.orm.call("ab_sales_cashier_api", "get_store_wallets", [], {
                store_id: selectedStoreId,
            });
            const wallets = Array.isArray(payload?.wallets)
                ? payload.wallets.filter((wallet) => toNumber(wallet?.id, 0))
                : [];
            if (!wallets.length) {
                this.notification.add("No wallets found for this store.", { type: "warning" });
                return null;
            }
            return await new Promise((resolve) => {
                this.dialog.add(AbSalesCashierWalletDialog, {
                    wallets,
                    defaultWalletId: toNumber(payload?.default_wallet_id, toNumber(wallets[0]?.id, 0)),
                    onSelect: (walletId) => resolve(toNumber(walletId, 0) || null),
                });
            });
        } catch (err) {
            this.notification.add(this._rpcError(err, "Failed to load wallets."), {
                type: "danger",
            });
            return null;
        }
    }

    openCloseCashierDialog() {
        const selectedStoreId = toNumber(this.state.selectedStoreId || this.state.defaultStoreId, 0);
        if (!selectedStoreId) {
            this.notification.add("Select a store first.", { type: "warning" });
            return;
        }
        this.dialog.add(FormViewDialog, {
            resModel: "ab_sales_cashier_close_wizard",
            title: "Close Cashier",
            context: {
                default_store_id: selectedStoreId,
            },
            size: "lg",
        });
    }

    async refreshPending({ manual = false } = {}) {
        const currentSeq = ++this._pollSeq;
        const selectedStoreId = toNumber(this.state.selectedStoreId, 0);
        if (!selectedStoreId) {
            this.state.loadingInitial = false;
            this.state.connected = true;
            this._clearInvoicesState();
            return;
        }
        if (manual) {
            this.state.refreshing = true;
        }
        try {
            const payload = await this.orm.call("ab_sales_cashier_api", "get_pending_invoices", [], {
                limit: MAX_LIST_SIZE,
                store_id: selectedStoreId,
            });
            if (currentSeq < this._pollAppliedSeq) {
                return;
            }
            this._pollAppliedSeq = currentSeq;
            this.state.connected = true;
            this.state.loadingInitial = false;
            if (payload?.store_name) {
                this.state.selectedStoreName = payload.store_name;
            }
            this.applyIncomingInvoices(payload?.invoices || []);
            this.state.lastSyncLabel = this.formatDateTime(payload?.server_time || new Date());
        } catch (err) {
            if (currentSeq < this._pollAppliedSeq) {
                return;
            }
            const wasConnected = this.state.connected;
            this.state.connected = false;
            this.state.loadingInitial = false;
            if (manual || wasConnected) {
                this.notification.add(this._rpcError(err, "تعذر مزامنة الفواتير المعلقة."), {
                    type: "danger",
                });
            }
        } finally {
            if (currentSeq === this._pollSeq) {
                this.state.refreshing = false;
                this.scheduleNextPoll();
            }
        }
    }

    scheduleNextPoll() {
        if (this._pollTimer) {
            clearTimeout(this._pollTimer);
        }
        const delaySeconds = randomInRange(this.state.pollMinSeconds, this.state.pollMaxSeconds);
        this._pollTimer = setTimeout(() => {
            this.refreshPending({ manual: false });
        }, delaySeconds * 1000);
    }

    applyIncomingInvoices(rawInvoices) {
        const selectedId = this.state.selectedInvoiceId;
        const nextMap = new Map();
        for (const raw of rawInvoices || []) {
            const normalized = this.normalizeInvoice(raw);
            nextMap.set(normalized.id, normalized);
        }

        const nextNewSet = new Set();
        for (const invoiceId of this.newInvoiceIds) {
            if (nextMap.has(invoiceId) && invoiceId !== selectedId) {
                nextNewSet.add(invoiceId);
            }
        }
        for (const [invoiceId] of nextMap) {
            if (!this.pendingInvoices.has(invoiceId) && invoiceId !== selectedId) {
                nextNewSet.add(invoiceId);
            }
        }

        this.pendingInvoices = nextMap;
        this.newInvoiceIds = nextNewSet;
        this.state.pendingCount = this.pendingInvoices.size;
        this.state.newArrivalsCount = this.newInvoiceIds.size;
        if (selectedId) {
            this.state.selectedStale = !this.pendingInvoices.has(selectedId);
        }
        this.ensureHighlightedInvoice();
        this.state.listVersion += 1;
    }

    normalizeInvoice(raw) {
        const id = toNumber(raw?.id, 0);
        const invoiceNumber = raw?.invoice_number || id;
        const customerName = (raw?.customer_name || "").trim() || "عميل نقدي";
        const customerPhone = (raw?.customer_phone || "").trim();
        const totalAmount = toNumber(raw?.total_amount, 0);
        const itemCount = toNumber(raw?.item_count, 0);
        const createDate = raw?.create_date || raw?.write_date || "";
        const storeName = raw?.store_name || "";
        const paymentMethod = raw?.payment_method || "";
        const note = raw?.note || "";
        const searchKey = `${invoiceNumber} ${customerName} ${customerPhone} ${note}`.toLowerCase();
        const createDateMs = this._toDateMs(createDate);
        return {
            id,
            invoiceNumber,
            customerName,
            customerPhone,
            totalAmount,
            itemCount,
            createDate,
            createDateMs,
            createDateLabel: this.formatDateTime(createDate),
            storeName,
            paymentMethod,
            note,
            status: raw?.status || "pending",
            searchKey,
        };
    }

    ensureHighlightedInvoice() {
        const rows = this.visibleInvoices;
        if (!rows.length) {
            this.state.highlightedInvoiceId = null;
            return;
        }
        const selectedId = this.state.selectedInvoiceId;
        if (selectedId && rows.some((row) => row.id === selectedId)) {
            this.state.highlightedInvoiceId = selectedId;
            return;
        }
        const currentHighlight = this.state.highlightedInvoiceId;
        if (currentHighlight && rows.some((row) => row.id === currentHighlight)) {
            return;
        }
        this.state.highlightedInvoiceId = rows[0].id;
    }

    async selectInvoice(invoiceId, { forceReload = false } = {}) {
        if (!invoiceId) {
            return;
        }
        const selectedStoreId = toNumber(this.state.selectedStoreId, 0);
        if (!selectedStoreId) {
            this.notification.add("Select a store first.", { type: "warning" });
            return;
        }
        if (
            !forceReload
            && this.state.selectedInvoiceId === invoiceId
            && this.state.selectedInvoiceSnapshot
            && !this.state.selectedStale
        ) {
            return;
        }
        const currentSeq = ++this._snapshotSeq;
        this.state.loadingSnapshot = true;
        this.state.saveError = "";
        try {
            const snapshot = await this.orm.call("ab_sales_cashier_api", "get_invoice_snapshot", [invoiceId], {
                store_id: selectedStoreId,
            });
            if (currentSeq !== this._snapshotSeq) {
                return;
            }
            const normalized = this.normalizeSnapshot(snapshot);
            this.state.selectedInvoiceId = normalized.id;
            this.state.selectedInvoiceSnapshot = normalized;
            this.state.selectedStale = false;
            this.state.highlightedInvoiceId = normalized.id;
            if (this.newInvoiceIds.has(normalized.id)) {
                this.newInvoiceIds.delete(normalized.id);
                this.state.newArrivalsCount = this.newInvoiceIds.size;
            }
        } catch (err) {
            if (currentSeq !== this._snapshotSeq) {
                return;
            }
            this.notification.add(this._rpcError(err, "تعذر تحميل تفاصيل الفاتورة."), {
                type: "danger",
            });
        } finally {
            if (currentSeq === this._snapshotSeq) {
                this.state.loadingSnapshot = false;
            }
        }
    }

    normalizeSnapshot(snapshot) {
        const summary = this.normalizeInvoice(snapshot || {});
        const lines = (snapshot?.lines || []).map((line) => ({
            id: toNumber(line?.id, 0),
            productName: line?.product_name || "",
            productCode: line?.product_code || "",
            qty: toNumber(line?.qty, 0),
            qtyLabel: line?.qty_str || this.formatQty(line?.qty),
            uomName: line?.uom_name || "",
            sellPrice: toNumber(line?.sell_price, 0),
            netAmount: toNumber(line?.net_amount, 0),
        }));
        return {
            ...summary,
            lineCount: toNumber(snapshot?.line_count, lines.length),
            lines,
            capturedAt: new Date().toISOString(),
        };
    }

    async refreshSelectedSnapshot() {
        if (!this.state.selectedInvoiceId) {
            return;
        }
        await this.selectInvoice(this.state.selectedInvoiceId, { forceReload: true });
    }

    clearSelection() {
        this.state.selectedInvoiceId = null;
        this.state.selectedInvoiceSnapshot = null;
        this.state.selectedStale = false;
        this.state.loadingSnapshot = false;
        this.state.saveError = "";
        this.ensureHighlightedInvoice();
    }

    async saveSelectedInvoice() {
        if (this.state.isSaving) {
            return;
        }
        const selectedStoreId = toNumber(this.state.selectedStoreId, 0);
        if (!selectedStoreId) {
            this.notification.add("Select a store first.", { type: "warning" });
            return;
        }
        const snapshot = this.state.selectedInvoiceSnapshot;
        if (!snapshot?.id) {
            return;
        }
        const walletId = await this.chooseWalletForSave();
        if (!walletId) {
            return;
        }
        this.state.isSaving = true;
        this.state.saveError = "";
        const callRequestId = requestId(`cashier_save_${snapshot.id}`);
        try {
            const result = await this.orm.call("ab_sales_cashier_api", "save_pending_invoice", [snapshot.id], {
                request_id: callRequestId,
                store_id: selectedStoreId,
                wallet_id: walletId,
            });
            const status = result?.status || "";
            if (status === "saved" || status === "already_saved") {
                const savedSnapshot = {
                    ...deepClone(snapshot),
                    status: "saved",
                    savedAt: result?.saved_at || new Date().toISOString(),
                };
                this.savedInvoices.set(savedSnapshot.id, savedSnapshot);
                this.state.lastSavedSnapshot = savedSnapshot;
                this.pendingInvoices.delete(savedSnapshot.id);
                this.newInvoiceIds.delete(savedSnapshot.id);
                this.state.pendingCount = this.pendingInvoices.size;
                this.state.newArrivalsCount = this.newInvoiceIds.size;
                this.clearSelection();
                this.state.listVersion += 1;
                this.notification.add("تم حفظ الفاتورة بنجاح.", { type: "success" });
                return;
            }

            if (status === "invalid_status") {
                const current = result?.current_status || "";
                this.state.saveError = `تعذر الحفظ: الحالة الحالية ${current || "-"}.`;
                this.notification.add(this.state.saveError, { type: "warning" });
                return;
            }

            this.state.saveError = "تعذر حفظ الفاتورة، حاول مرة أخرى.";
            this.notification.add(this.state.saveError, { type: "danger" });
        } catch (err) {
            this.state.saveError = this._rpcError(err, "فشل حفظ الفاتورة.");
            this.notification.add(this.state.saveError, { type: "danger" });
        } finally {
            this.state.isSaving = false;
        }
    }

    acknowledgeNewInvoices() {
        this.newInvoiceIds.clear();
        this.state.newArrivalsCount = 0;
        this.state.listVersion += 1;
    }

    async refreshListNow() {
        await this.refreshPending({ manual: true });
    }

    invoiceCardClass(invoice) {
        const classes = ["ab_cashier_invoice_card"];
        if (invoice.id === this.state.selectedInvoiceId) {
            classes.push("is-selected");
        }
        if (invoice.id === this.state.highlightedInvoiceId) {
            classes.push("is-highlighted");
        }
        return classes.join(" ");
    }

    isInvoiceNew(invoiceId) {
        return this.newInvoiceIds.has(invoiceId);
    }

    formatMoney(value) {
        return toNumber(value, 0).toLocaleString("en-US", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
    }

    formatQty(value) {
        return toNumber(value, 0).toLocaleString("en-US", {
            minimumFractionDigits: 0,
            maximumFractionDigits: 3,
        });
    }

    formatDateTime(value) {
        if (!value) {
            return "-";
        }
        try {
            const dateObj = value instanceof Date ? value : new Date(String(value).replace(" ", "T"));
            if (!Number.isFinite(dateObj.getTime())) {
                return String(value);
            }
            return `${dateObj.toLocaleDateString()} ${dateObj.toLocaleTimeString()}`;
        } catch {
            return String(value);
        }
    }

    _toDateMs(value) {
        if (!value) {
            return 0;
        }
        const dateObj = new Date(String(value).replace(" ", "T"));
        return Number.isFinite(dateObj.getTime()) ? dateObj.getTime() : 0;
    }

    _rpcError(err, fallback) {
        const data = err?.data || err?.response?.data || {};
        const args = data?.arguments;
        return data?.message || (Array.isArray(args) && args[0]) || err?.message || fallback;
    }

    navigateList(step) {
        const rows = this.visibleInvoices;
        if (!rows.length) {
            return;
        }
        const currentId = this.state.highlightedInvoiceId || this.state.selectedInvoiceId;
        let index = rows.findIndex((row) => row.id === currentId);
        if (index < 0) {
            index = 0;
        } else {
            index = (index + step + rows.length) % rows.length;
        }
        this.state.highlightedInvoiceId = rows[index].id;
    }

    async openHighlightedInvoice() {
        const rows = this.visibleInvoices;
        if (!rows.length) {
            return;
        }
        const currentId = this.state.highlightedInvoiceId || rows[0].id;
        await this.selectInvoice(currentId);
    }

    onKeyDown(ev) {
        const key = ev.key;
        const keyLower = (key || "").toLowerCase();
        const isCtrlPrint = ev.ctrlKey && keyLower === "p";

        if (isTypingTarget(ev.target) && !["F9", "F10", "Escape", "ArrowDown", "ArrowUp", "Enter"].includes(key) && !isCtrlPrint) {
            return;
        }

        if (key === "ArrowDown") {
            ev.preventDefault();
            this.navigateList(1);
            return;
        }
        if (key === "ArrowUp") {
            ev.preventDefault();
            this.navigateList(-1);
            return;
        }
        if (key === "Enter") {
            ev.preventDefault();
            this.openHighlightedInvoice();
            return;
        }
        if (key === "F10") {
            ev.preventDefault();
            this.saveSelectedInvoice();
            return;
        }
        if (key === "F9" || isCtrlPrint) {
            ev.preventDefault();
            this.printReceipt();
            return;
        }
        if (key === "Escape") {
            ev.preventDefault();
            this.clearSelection();
        }
    }

    printReceipt() {
        const snapshot = this.state.selectedInvoiceSnapshot || this.state.lastSavedSnapshot;
        if (!snapshot) {
            this.notification.add("اختر فاتورة أولاً للطباعة.", { type: "warning" });
            return;
        }
        if (!snapshot.lines?.length) {
            this.notification.add("لا توجد أصناف للطباعة.", { type: "warning" });
            return;
        }
        const html = this.buildReceiptHtml(snapshot);
        const printWindow = window.open("", "_blank", "width=420,height=860");
        if (!printWindow) {
            this.notification.add("Pop-up blocked. Allow popups to print.", { type: "warning" });
            return;
        }
        printWindow.document.open();
        printWindow.document.write(html);
        printWindow.document.close();
    }

    buildReceiptHtml(snapshot) {
        const linesHtml = (snapshot.lines || [])
            .map(
                (line) => `
                <tr>
                    <td class="i-name">
                        <div>${escapeHtml(line.productName || "")}</div>
                        <small>${escapeHtml(line.productCode || "")}</small>
                    </td>
                    <td class="i-qty">${escapeHtml(this.formatQty(line.qty))}</td>
                    <td class="i-price">${escapeHtml(this.formatMoney(line.sellPrice))}</td>
                    <td class="i-total">${escapeHtml(this.formatMoney(line.netAmount))}</td>
                </tr>
            `
            )
            .join("");
        const headerText = formatReceiptText(this.state.receiptHeader || "Sales Receipt");
        const footerText = formatReceiptText(this.state.receiptFooter || "Thank you.");
        const printDate = this.formatDateTime(new Date());
        const customerName = snapshot.customerName || "";
        const customerPhone = snapshot.customerPhone || "";
        return `
<!doctype html>
<html>
<head>
    <meta charset="utf-8"/>
    <title>Receipt</title>
    <style>
        @page { size: 80mm auto; margin: 4mm; }
        html, body { margin: 0; padding: 0; width: 80mm; }
        body { font-family: "Courier New", monospace; color: #111; font-size: 11px; }
        .receipt { width: 100%; }
        .title { font-weight: 700; text-align: center; margin-bottom: 4px; font-size: 14px; }
        .meta { display: flex; flex-direction: column; gap: 2px; font-size: 10px; margin-bottom: 6px; }
        .row { display: flex; justify-content: space-between; gap: 6px; }
        table { width: 100%; border-collapse: collapse; }
        th, td { padding: 2px 0; font-size: 10px; }
        th { border-bottom: 1px solid #333; text-align: left; }
        .i-name { width: 47%; }
        .i-qty { width: 12%; text-align: right; }
        .i-price { width: 18%; text-align: right; }
        .i-total { width: 23%; text-align: right; }
        .line { border-top: 1px dashed #666; margin: 6px 0; }
        .totals { margin-top: 6px; }
        .t-row { display: flex; justify-content: space-between; }
        .t-row.total { font-size: 12px; font-weight: 700; }
        .footer { margin-top: 8px; text-align: center; font-size: 10px; }
    </style>
</head>
<body>
    <div class="receipt">
        <div class="title">${headerText}</div>
        <div class="meta">
            <div class="row"><span>Invoice</span><span>${escapeHtml(snapshot.invoiceNumber)}</span></div>
            <div class="row"><span>Date</span><span>${escapeHtml(printDate)}</span></div>
            <div class="row"><span>Store</span><span>${escapeHtml(snapshot.storeName || "-")}</span></div>
            <div class="row"><span>Cashier Device</span><span>${escapeHtml(this.state.deviceName || "-")}</span></div>
            <div class="row"><span>Printer</span><span>${escapeHtml(this.state.printerName || "-")}</span></div>
            ${customerName ? `<div class="row"><span>Customer</span><span>${escapeHtml(customerName)}</span></div>` : ""}
            ${customerPhone ? `<div class="row"><span>Phone</span><span>${escapeHtml(customerPhone)}</span></div>` : ""}
        </div>
        <div class="line"></div>
        <table>
            <thead>
                <tr>
                    <th>Item</th>
                    <th class="i-qty">Qty</th>
                    <th class="i-price">Price</th>
                    <th class="i-total">Total</th>
                </tr>
            </thead>
            <tbody>${linesHtml}</tbody>
        </table>
        <div class="line"></div>
        <div class="totals">
            <div class="t-row"><span>Items</span><span>${escapeHtml(snapshot.lineCount || snapshot.lines.length)}</span></div>
            <div class="t-row total"><span>Total</span><span>${escapeHtml(this.formatMoney(snapshot.totalAmount))}</span></div>
        </div>
        <div class="footer">${footerText}</div>
    </div>
    <script>
        window.onload = function () {
            window.focus();
            window.print();
        };
        window.onafterprint = function () {
            window.close();
        };
    </script>
</body>
</html>
`;
    }
}

registry.category("actions").add("ab_sales.cashier", AbSalesCashierAction);
