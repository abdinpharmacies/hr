/** @odoo-module **/
import {browserStorage} from "@ab_widgets/browser_storage";


import { AllocationDialog, HandoverDialog } from "./drawer_dialog";
import { HandoverDraftCache } from "./handover_draft_cache";
import {registry} from "@web/core/registry";
import {Component, onMounted, onWillStart, onWillUnmount, useExternalListener, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {download} from "@web/core/network/download";
import {useService} from "@web/core/utils/hooks";
import {ABMany2one} from "@ab_widgets/ab_many2one";
import {session} from "@web/session";
import {AbSalesBillWizardPrintDialog} from "@ab_sales/bill_wizard/print_dialog";
import {openBillWizardPrintWindow} from "@ab_sales/bill_wizard/print_preview";
import {_t} from "@web/core/l10n/translation";

const DEFAULT_POLL_MIN_SECONDS = 5;
const DEFAULT_POLL_MAX_SECONDS = 20;
const MAX_LIST_SIZE = 500;
const CLOSE_CHECK_LIMIT = 2000;
const SORT_STORAGE_KEY = "ab_sales_cashier_sort_mode_v1";
const DEFAULT_SORT_MODE = "oldest";
const ALLOWED_SORT_MODES = new Set(["all", "oldest", "highest"]);
const CASHIER_SESSION_STORAGE_KEY = `ab_sales_cashier_session_${session.user_id || 0}`;
const MIN_WINDOW_WIDTH = 960;
const MIN_WINDOW_HEIGHT = 560;

const getViewportRect = () => {
    if (typeof window === "undefined") {
        return {width: 1280, height: 720};
    }
    if (window.visualViewport) {
        return {
            width: window.visualViewport.width || window.innerWidth || 1280,
            height: window.visualViewport.height || window.innerHeight || 720,
        };
    }
    return {width: window.innerWidth || 1280, height: window.innerHeight || 720};
};

const toNumber = (value, fallback = 0) => {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
};

const normalizePrinterRecords = (records) => {
    const out = [];
    for (const raw of Array.isArray(records) ? records : []) {
        if (!raw || typeof raw !== "object") {
            continue;
        }
        const id = Number.parseInt(raw.id || 0, 10) || 0;
        const label = String(raw.label || raw.name || "").trim();
        if (!id || !label) {
            continue;
        }
        out.push({
            id: id,
            name: String(raw.name || "").trim(),
            label: label,
            protocol: String(raw.protocol || "").trim(),
            paper_size: String(raw.paper_size || "").trim() === "pos_80mm" ? "pos_80mm" : "a4",
            ip: String(raw.ip || "").trim(),
            port: Number.parseInt(raw.port || 9100, 10) || 9100,
            printer_name: String(raw.printer_name || "").trim(),
            username: String(raw.username || "").trim(),
            is_default: !!raw.is_default,
        });
    }
    return out;
};

const findPrinterById = (records, printerId) => {
    const parsed = Number.parseInt(printerId || 0, 10) || 0;
    if (!parsed) {
        return null;
    }
    return (Array.isArray(records) ? records : []).find((rec) => rec.id === parsed) || null;
};

const deepClone = (value) => JSON.parse(JSON.stringify(value || {}));

const randomInRange = (min, max) => {
    const safeMin = Math.max(1, Math.floor(toNumber(min, DEFAULT_POLL_MIN_SECONDS)));
    const safeMax = Math.max(safeMin, Math.floor(toNumber(max, DEFAULT_POLL_MAX_SECONDS)));
    return safeMin + Math.floor(Math.random() * (safeMax - safeMin + 1));
};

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

class CashierPrintDialog extends AbSalesBillWizardPrintDialog {
    static template = "ab_sales_cashier.CashierPrintDialog";

    setup() {
        super.setup();
        this.title = _t("Print Receipt");
        this.state.copies = 1;
    }

    get validCopies() {
        const copies = Number(this.state.copies);
        return Number.isInteger(copies) && copies >= 1 && copies <= 10;
    }

    async confirm() {
        if (this.state.saving || !this.validCopies) {
            return;
        }
        this.state.saving = true;
        try {
            await this.props.onConfirm({
                printerId: this.state.printerId,
                printerName: this.state.printerName,
                printFormat: this.state.printFormat,
                printer: findPrinterById(this.state.availablePrinters, this.state.printerId),
                copies: Number(this.state.copies),
            });
            this.props.close();
        } finally {
            this.state.saving = false;
        }
    }
}

class AbSalesCashierStoreDialog extends Component {
    static template = "ab_sales.CashierStoreDialog";
    static components = {Dialog, ABMany2one};
    static props = {
        domain: {type: Array, optional: true},
        defaultStoreId: {optional: true},
        onSelect: Function,
        onCancel: {type: Function, optional: true},
        required: {type: Boolean, optional: true},
        close: Function,
    };

    setup() {
        this._done = false;
        const defaultId = toNumber(this.props.defaultStoreId, 0);
        this.state = useState({
            store: defaultId ? {id: defaultId, display_name: ""} : false,
        });
        this.storeDomain = this.storeDomain.bind(this);
        this.onStoreUpdate = this.onStoreUpdate.bind(this);
        this.confirm = this.confirm.bind(this);
        this.cancel = this.cancel.bind(this);
        onWillUnmount(() => {
            if (!this._done && this.props.onCancel) {
                this.props.onCancel();
            }
        });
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
        this._done = true;
        const storeId = toNumber(this.state.store?.id, 0);
        if (storeId && this.props.onSelect) {
            this.props.onSelect(storeId);
        }
        if (this.props.close) {
            this.props.close();
        }
    }

    cancel() {
        this._done = true;
        if (this.props.onCancel) {
            this.props.onCancel();
        }
        if (this.props.close) {
            this.props.close();
        }
    }
}

class DeliveryEmployeeDialog extends Component {
    static template = "ab_sales_cashier.DeliveryEmployeeDialog";
    static components = {Dialog, ABMany2one};
    static props = {title: String, employee: [Object, Boolean], finish: Function, close: Function};

    setup() {
        this.state = useState({employee: this.props.employee});
    }

    get canSave() {
        return Boolean(this.state.employee?.id) && this.state.employee.id !== this.props.employee?.id;
    }

    save() {
        if (!this.canSave) {
            return;
        }
        this.props.finish(this.state.employee.id);
        this.props.close();
    }
}

class PendingInvoicesDialog extends Component {
    static template = "ab_sales_cashier.PendingInvoicesDialog";
    static components = {Dialog};
    static props = {invoices: Array, close: Function};

    setup() {
        this.title = _t("Pending Invoices");
        this.atLimit = this.props.invoices.length >= CLOSE_CHECK_LIMIT;
        this.state = useState({confirmed: false});
    }

    proceed() {
        if (this.state.confirmed) {
            this.props.close({proceed: true});
        }
    }
}

class AbSalesCashierAction extends Component {
    static template = "ab_sales.CashierAction";
    static components = {ABMany2one};

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.action = useService("action");

        this.pendingInvoices = new Map();
        this.savedInvoices = new Map();
        this.newInvoiceIds = new Set();
        this._pollTimer = null;
        this._clockTimer = null;
        this._pollSeq = 0;
        this._pollAppliedSeq = 0;
        this._snapshotSeq = 0;
        const viewport = getViewportRect();
        const defaultRect = {
            left: Math.round(viewport.width * 0.05),
            top: Math.round(viewport.height * 0.05),
            width: Math.round(viewport.width * 0.9),
            height: Math.round(viewport.height * 0.9),
        };
        const cachedSessionToken = this._restoreCachedSessionToken();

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
            requirePinLogin: true,
            sessionToken: cachedSessionToken,
            sessionId: 0,
            employeeId: 0,
            employeeCode: "",
            employeeName: "",
            isAuthenticated: false,
            pendingCount: 0,
            openingHandover: false,
            newArrivalsCount: 0,
            selectedInvoiceKey: null,
            selectedInvoiceSnapshot: null,
            selectedStale: false,
            loadingSnapshot: false,
            editingDelivery: false,
            isSaving: false,
            saveError: "",
            highlightedInvoiceKey: null,
            lastSavedSnapshot: null,
            listVersion: 0,
            printerId: 0,
            printerName: "",
            receiptHeader: "",
            receiptFooter: "",
            availablePrinters: [],
            defaultPrintFormat: "a4",
            lastSyncLabel: "",
            windowRect: defaultRect,
            windowMinimized: false,
            windowMaximized: true,
            windowClosed: false,
        });

        this._lastWindowRect = {...defaultRect};
        this._dragState = null;
        this._resizeState = null;

        this.onSearchInput = this.onSearchInput.bind(this);
        this.onSortChange = this.onSortChange.bind(this);
        this.onInvoiceCardClick = this.onInvoiceCardClick.bind(this);
        this.onKeyDown = this.onKeyDown.bind(this);
        this.storeDomain = this.storeDomain.bind(this);
        this.storeValue = this.storeValue.bind(this);
        this.onStoreM2OUpdate = this.onStoreM2OUpdate.bind(this);
        this.loginWithPin = this.loginWithPin.bind(this);
        this.logoutCashier = this.logoutCashier.bind(this);
        this.lockCashier = this.lockCashier.bind(this);
        this.openStoreDialog = this.openStoreDialog.bind(this);
        this.applyStoreSelection = this.applyStoreSelection.bind(this);
        this.openCloseCashierDialog = this.openCloseCashierDialog.bind(this);
        this.onWindowDragStart = this.onWindowDragStart.bind(this);
        this.onWindowResizeStart = this.onWindowResizeStart.bind(this);
        this.toggleWindowMinimize = this.toggleWindowMinimize.bind(this);
        this.toggleWindowMaximize = this.toggleWindowMaximize.bind(this);
        this.toggleFullScreen = this.toggleFullScreen.bind(this);
        this.closeWindow = this.closeWindow.bind(this);
        this.windowStyle = this.windowStyle.bind(this);
        this._syncWindowToViewport = this._syncWindowToViewport.bind(this);

        useExternalListener(window, "keydown", this.onKeyDown, {capture: true});
        useExternalListener(window, "resize", this._syncWindowToViewport);
        if (window.visualViewport) {
            useExternalListener(window.visualViewport, "resize", this._syncWindowToViewport);
        }

        onWillStart(async () => {
            try {
                this._cashierDeviceUid = await browserStorage.getOrCreate("ab_sales_cashier_device_uid_v1",
                    () => `cashier_${Math.random().toString(36).slice(2, 12)}`);
            } catch (error) {
                this.notification.add(this._rpcError(error, _t("Error happened.")), {type: "warning"});
                this.state.loadingInitial = false;
                return;
            }
            const ok = await this.loadBootstrap();
            if (!ok) {
                this.state.loadingInitial = false;
                return;
            }
            await this.loadStores();
            await this._applyInitialStore();
            if (!this.state.selectedStoreId) {
                this.state.loadingInitial = false;
                return;
            }
            await this.refreshPending({manual: false});
        });

        onMounted(() => {
            this._clockTimer = setInterval(() => {
                this.state.now = new Date();
            }, 1000);
            this._syncWindowToViewport();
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
            const saved = browserStorage.getItem(SORT_STORAGE_KEY) || "";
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
            browserStorage.setItem(SORT_STORAGE_KEY, mode || DEFAULT_SORT_MODE);
        } catch {
            // Ignore storage errors.
        }
    }

    onInvoiceCardClick(ev) {
        const invoiceKey = String(ev.currentTarget?.dataset?.invoiceKey || "").trim();
        if (!invoiceKey) {
            return;
        }
        this.selectInvoice(invoiceKey);
    }

    _deviceUid() {
        if (!this._cashierDeviceUid) throw new DOMException("", "InvalidStateError");
        return this._cashierDeviceUid;
    }

    _restoreCachedSessionToken() {
        try {
            const raw = String(browserStorage.getItem(CASHIER_SESSION_STORAGE_KEY) || "").trim();
            return raw;
        } catch {
            return "";
        }
    }

    _persistCachedSessionToken(token) {
        const value = String(token || "").trim();
        try {
            if (value) {
                browserStorage.setItem(CASHIER_SESSION_STORAGE_KEY, value);
            } else {
                browserStorage.removeItem(CASHIER_SESSION_STORAGE_KEY);
            }
        } catch {
            // Ignore local storage failures.
        }
    }

    _applyBootstrapPayload(payload) {
        this.state.branchName = payload?.branch_name || "";
        this.state.deviceName = payload?.device_name || "";
        this.state.pollMinSeconds = toNumber(payload?.poll_min_seconds, DEFAULT_POLL_MIN_SECONDS);
        this.state.pollMaxSeconds = toNumber(payload?.poll_max_seconds, DEFAULT_POLL_MAX_SECONDS);
        this.state.printerName = payload?.printer_name || "";
        this.state.receiptHeader = payload?.receipt_header || "";
        this.state.receiptFooter = payload?.receipt_footer || "";
        this.state.allowedStoreIds = Array.isArray(payload?.allowed_store_ids) ? payload.allowed_store_ids : [];
        this.state.defaultStoreId = toNumber(payload?.default_store_id, 0) || null;
        this.state.requirePinLogin = payload?.require_pin_login !== false;
        this.state.allowCashierHandover = payload?.allow_cashier_handover !== false;
        this.state.sessionToken = String(payload?.session_token || "").trim();
        this.state.sessionId = toNumber(payload?.session_id, 0);
        this.state.employeeId = toNumber(payload?.employee_id, 0);
        this.state.employeeName = String(payload?.employee_name || "").trim();
        this.state.employeeCode = String(payload?.employee_code || "").trim();
        this.state.isAuthenticated = !!this.state.sessionToken;
        this._persistCachedSessionToken(this.state.sessionToken);
    }

    async loadBootstrap() {
        try {
            const payload = await this.orm.call("ab_sales_cashier_api", "get_cashier_bootstrap", [], {
                session_token: this.state.sessionToken || false,
            });
            this._applyBootstrapPayload(payload || {});
            return true;
        } catch (err) {
            this.notification.add(this._rpcError(err, _t("Error happened.")), {
                type: "warning",
            });
            return false;
        }
    }

    async loginWithPin() {
        this.notification.add(_t("Cashier PIN login is not available in the base cashier module."), {
            type: "warning",
        });
        return false;
    }

    async logoutCashier() {
        const token = this.state.sessionToken || "";
        try {
            if (token) {
                await this.orm.call("ab_sales_cashier_api", "cashier_logout", [], {
                    session_token: token,
                });
            }
        } catch {
            // Ignore logout errors and reset local state anyway.
        }
        this.state.sessionToken = "";
        this.state.sessionId = 0;
        this.state.employeeId = 0;
        this.state.employeeName = "";
        this.state.employeeCode = "";
        this.state.isAuthenticated = false;
        this._persistCachedSessionToken("");
        this.state.selectedStoreId = null;
        this.state.selectedStoreName = "";
        this.state.loadingInitial = false;
        this._clearInvoicesState();
    }

    async lockCashier() {
        return;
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
            this.notification.add(this._rpcError(err, _t("Failed to load stores.")), {type: "warning"});
        }
    }

    storeDomain() {
        const domain = [["allow_sale", "=", true]];
        if (Array.isArray(this.state.allowedStoreIds) && this.state.allowedStoreIds.length) {
            domain.push(["id", "in", this.state.allowedStoreIds]);
        }
        return domain;
    }

    storeValue() {
        const storeId = toNumber(this.state.selectedStoreId, 0);
        if (!storeId) {
            return false;
        }
        const store = this.state.storeById?.[storeId];
        return {
            id: storeId,
            display_name: store?.name || store?.display_name || store?.code || "",
        };
    }

    async onStoreM2OUpdate(value) {
        const storeId = toNumber(value?.id, 0);
        if (!storeId) {
            this.state.selectedStoreId = null;
            this.state.selectedStoreName = "";
            this._clearInvoicesState();
            this.state.loadingInitial = false;
            return;
        }
        await this.applyStoreSelection(storeId, {refresh: true});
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
            this.notification.add(_t("No sales stores are available for this cashier."), {type: "warning"});
            this.state.selectedStoreId = null;
            this.state.selectedStoreName = "";
            return;
        }
        const selectedStoreId = toNumber(this.state.selectedStoreId, 0);
        if (selectedStoreId && stores.some((store) => store.id === selectedStoreId)) {
            const selected = this.state.storeById?.[selectedStoreId];
            this.state.selectedStoreName = selected?.name || selected?.code || `#${selectedStoreId}`;
            return;
        }
        const defaultStoreId = toNumber(this.state.defaultStoreId, 0);
        if (defaultStoreId && stores.some((store) => store.id === defaultStoreId)) {
            await this.applyStoreSelection(defaultStoreId, {refresh: false});
            return;
        }
        this.state.selectedStoreId = null;
        this.state.selectedStoreName = "";
    }

    async openStoreDialog({required = false} = {}) {
        if (!this.state.stores.length) {
            this.notification.add(_t("No stores available."), {type: "warning"});
            return false;
        }
        return await new Promise((resolve) => {
            let settled = false;
            const finish = (value) => {
                if (settled) {
                    return;
                }
                settled = true;
                resolve(!!value);
            };
            this.dialog.add(AbSalesCashierStoreDialog, {
                domain: this.storeDomain(),
                defaultStoreId: this.state.selectedStoreId || this.state.defaultStoreId || false,
                required: !!required,
                onSelect: async (storeId) => {
                    try {
                        await this.applyStoreSelection(storeId);
                        finish(true);
                    } catch {
                        finish(false);
                    }
                },
                onCancel: () => finish(false),
            });
        });
    }

    async applyStoreSelection(storeId, {refresh = true} = {}) {
        const parsedStoreId = toNumber(storeId, 0);
        if (!parsedStoreId) {
            return;
        }
        const store = this.state.storeById?.[parsedStoreId];
        if (!store) {
            this.notification.add(_t("Invalid store selection."), {type: "warning"});
            return;
        }
        if (this.state.requirePinLogin && !this.state.sessionToken) {
            this.notification.add(_t("Cashier PIN login is required."), {type: "warning"});
            return;
        }
        if (this.state.sessionToken) {
            const payload = await this.orm.call("ab_sales_cashier_api", "cashier_change_store", [], {
                session_token: this.state.sessionToken,
                store_id: parsedStoreId,
            });
            this._applyBootstrapPayload(payload || {});
        }
        this.state.selectedStoreId = parsedStoreId;
        this.state.selectedStoreName = store.name || store.code || `#${parsedStoreId}`;
        this._clearInvoicesState();
        if (refresh) {
            await this.refreshPending({manual: true});
        }
    }

    async confirmPendingInvoices(context, sameSession) {
        const payload = await this.orm.call("ab_sales_cashier_api", "get_pending_invoices", [], {
            ...context, limit: CLOSE_CHECK_LIMIT,
        });
        if (!sameSession()) {
            return false;
        }
        if (payload?.store_id !== context.store_id || !Array.isArray(payload.invoices)) {
            throw new Error(_t("Failed to refresh pending invoices."));
        }
        if (!payload.invoices.length) {
            return true;
        }
        const invoices = payload.invoices.map(raw => {
            const invoice = this.normalizeInvoice(raw);
            return {...invoice, amountLabel: this.formatMoney(invoice.totalAmount)};
        });
        const result = await new Promise(resolve => {
            this.dialog.add(PendingInvoicesDialog, {invoices}, {onClose: resolve});
        });
        if (!sameSession()) {
            return false;
        }
        if (!result?.proceed) {
            this.state.query = "";
            await this.refreshPending({manual: true});
            return false;
        }
        return true;
    }

    async openCloseCashierDialog() {
        if (this.state.openingHandover || this.state.isSaving) {
            return;
        }
        if (this.state.requirePinLogin && !this.state.sessionToken) {
            this.notification.add(_t("Cashier PIN login is required."), {type: "warning"});
            return;
        }
        const selectedStoreId = toNumber(this.state.selectedStoreId || this.state.defaultStoreId, 0);
        if (!selectedStoreId) {
            this.notification.add(_t("Select a store first."), {type: "warning"});
            return;
        }
        const context = {store_id:selectedStoreId, session_token:this.state.sessionToken || false};
        const scope = {database:session.db, user:session.user_id, employee:this.state.employeeId, store:selectedStoreId};
        const receipt = reference => this.orm.call("ab_sales_cashier_api", "cashier_confirm_handover", [], {
            ...context, reference,
        });
        const sameSession = () => !this.state.windowClosed
            && (this.state.sessionToken || false) === context.session_token
            && Number(this.state.selectedStoreId || this.state.defaultStoreId) === selectedStoreId;
        this.state.openingHandover = true;
        try {
            if (!await this.confirmPendingInvoices(context, sameSession) || !sameSession()) {
                return;
            }
            let cache;
            try {
                cache = new HandoverDraftCache(browserStorage, scope);
            } catch {
                // A restricted browser can still submit directly to the journal.
            }
            const cached = cache?.read();
            let prepared = await this.orm.call("ab_sales_cashier_api", "cashier_prepare_handover", [], context);
            if (cached?.submitting && cached.reference !== prepared.reference) {
                // The drawer has moved on; read the original outcome, never submit it again.
                try {
                    prepared = await receipt(cached.reference);
                } catch (err) {
                    if (cached.reference === prepared.previous || err?.data?.name !== "odoo.exceptions.ValidationError") {
                        throw err;
                    }
                }
                await cache.remove(cached);
            } else if (prepared.state === "closed" && cached?.reference === prepared.reference) {
                await cache.remove(cached);
            } else if (cache) {
                prepared = cache.restore(prepared, cached);
            }
            if (!sameSession()) {
                return;
            }
            this.dialog.add(HandoverDialog, {prepared,
                previous: () => receipt(prepared.previous),
                printReceipt: reference => download({
                    url: "/ab_sales_cashier/handover/pdf",
                    data: {...context, reference},
                }),
                confirm: async (declarations, notes, draft) => {
                    let pending;
                    try {
                        pending = await cache?.save(prepared, declarations, notes, !draft);
                    } catch (err) {
                        if (draft) throw err;
                    }
                    if (draft) {
                        if (!pending) throw new Error();
                        return true;
                    }
                    const result = await this.orm.call("ab_sales_cashier_api", "cashier_stage_handover", [],
                        {...context, reference:prepared.reference, cutoff:prepared.cutoff, declarations, notes});
                    await cache?.remove(pending);
                    return result;
                },
                deliver: () => this.orm.call("ab_sales_cashier_api", "cashier_retry_handovers", [], context),
            });
        } catch (err) {
            this.notification.add(this._rpcError(err, _t("Failed to open handover.")), {type:"danger"});
        } finally {
            this.state.openingHandover = false;
        }
    }

    async refreshPending({manual = false} = {}) {
        const currentSeq = ++this._pollSeq;
        if (this.state.requirePinLogin && !this.state.sessionToken) {
            this.state.loadingInitial = false;
            this.state.connected = false;
            this._clearInvoicesState();
            return;
        }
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
                session_token: this.state.sessionToken || false,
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
                this.notification.add(this._rpcError(err, _t("Failed to refresh pending invoices.")), {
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
            this.refreshPending({manual: false});
        }, delaySeconds * 1000);
    }

    applyIncomingInvoices(rawInvoices) {
        const selectedKey = this.state.selectedInvoiceKey;
        const nextMap = new Map();
        for (const raw of rawInvoices || []) {
            const normalized = this.normalizeInvoice(raw);
            if (normalized.key) {
                nextMap.set(normalized.key, normalized);
            }
        }

        const nextNewSet = new Set();
        for (const invoiceKey of this.newInvoiceIds) {
            if (nextMap.has(invoiceKey) && invoiceKey !== selectedKey) {
                nextNewSet.add(invoiceKey);
            }
        }
        for (const [invoiceKey] of nextMap) {
            if (!this.pendingInvoices.has(invoiceKey) && invoiceKey !== selectedKey) {
                nextNewSet.add(invoiceKey);
            }
        }

        this.pendingInvoices = nextMap;
        this.newInvoiceIds = nextNewSet;
        this.state.pendingCount = this.pendingInvoices.size;
        this.state.newArrivalsCount = this.newInvoiceIds.size;
        if (selectedKey) {
            this.state.selectedStale = !this.pendingInvoices.has(selectedKey);
        }
        this.ensureHighlightedInvoice();
        this.state.listVersion += 1;
    }

    normalizeInvoice(raw) {
        const id = toNumber(raw?.id, 0);
        const documentType = String(raw?.document_type || "sale").toLowerCase() === "return" ? "return" : "sale";
        const key = id ? `${documentType}:${id}` : "";
        const invoiceNumber = raw?.invoice_number || id;
        const customerName = (raw?.customer_name || "").trim() || _t("No Customer");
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
            key,
            documentType,
            invoiceNumber,
            originHeaderId: toNumber(raw?.origin_header_id, 0),
            customerName,
            customerPhone,
            salespersonName: (raw?.salesperson_name || "").trim(),
            salespersonCode: (raw?.salesperson_code || "").trim(),
            invoiceType: raw?.invoice_type || "",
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
            this.state.highlightedInvoiceKey = null;
            return;
        }
        const selectedKey = this.state.selectedInvoiceKey;
        if (selectedKey && rows.some((row) => row.key === selectedKey)) {
            this.state.highlightedInvoiceKey = selectedKey;
            return;
        }
        const currentHighlight = this.state.highlightedInvoiceKey;
        if (currentHighlight && rows.some((row) => row.key === currentHighlight)) {
            return;
        }
        this.state.highlightedInvoiceKey = rows[0].key;
    }

    async selectInvoice(invoiceKey, {forceReload = false} = {}) {
        const key = String(invoiceKey || "").trim();
        if (!key) {
            return;
        }
        const selectedStoreId = toNumber(this.state.selectedStoreId, 0);
        if (!selectedStoreId) {
            this.notification.add(_t("Select a store first."), {type: "warning"});
            return;
        }
        let selectedRow = this.pendingInvoices.get(key);
        if (!selectedRow && this.state.selectedInvoiceSnapshot?.key === key) {
            selectedRow = this.state.selectedInvoiceSnapshot;
        }
        if (!selectedRow) {
            return;
        }
        if (
            !forceReload
            && this.state.selectedInvoiceKey === key
            && this.state.selectedInvoiceSnapshot
            && !this.state.selectedStale
        ) {
            return;
        }
        const currentSeq = ++this._snapshotSeq;
        this.state.loadingSnapshot = true;
        this.state.saveError = "";
        try {
            const snapshot = await this.orm.call("ab_sales_cashier_api", "get_invoice_snapshot", [selectedRow.id], {
                store_id: selectedStoreId,
                document_type: selectedRow.documentType || "sale",
                session_token: this.state.sessionToken || false,
            });
            if (currentSeq !== this._snapshotSeq) {
                return;
            }
            const normalized = this.normalizeSnapshot(snapshot);
            this.state.selectedInvoiceKey = normalized.key;
            this.state.selectedInvoiceSnapshot = normalized;
            this.state.selectedStale = false;
            this.state.highlightedInvoiceKey = normalized.key;
            if (this.newInvoiceIds.has(normalized.key)) {
                this.newInvoiceIds.delete(normalized.key);
                this.state.newArrivalsCount = this.newInvoiceIds.size;
            }
        } catch (err) {
            if (currentSeq !== this._snapshotSeq) {
                return;
            }
            this.notification.add(this._rpcError(err, _t("Failed to load invoice details.")), {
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
            isDelivery: snapshot?.is_delivery === true,
            deliveryEmployee: snapshot?.delivery_employee || false,
            lineCount: toNumber(snapshot?.line_count, lines.length),
            totalPrice: toNumber(snapshot?.total_price, summary.totalAmount),
            totalNetAmount: toNumber(snapshot?.total_net_amount, summary.totalAmount),
            promoDiscountAmount: toNumber(snapshot?.promo_discount_amount, 0),
            appliedProgramName: String(snapshot?.applied_program_name || "").trim(),
            selectedProgramName: String(snapshot?.selected_program_name || "").trim(),
            lines,
            capturedAt: new Date().toISOString(),
        };
    }

    get canEditDelivery() {
        const bill = this.selectedInvoice;
        return bill?.documentType === "sale" && bill.status === "pending" && !this.state.selectedStale;
    }

    async changeDelivery() {
        const bill = this.selectedInvoice;
        const {selectedStoreId, sessionToken, editingDelivery, isSaving, loadingSnapshot} = this.state;
        if (!this.canEditDelivery || editingDelivery || isSaving || loadingSnapshot) {
            return;
        }
        this.state.editingDelivery = true;
        try {
            const employeeId = await new Promise(resolve => this.dialog.add(DeliveryEmployeeDialog, {
                title: bill.isDelivery ? _t("Change Delivery") : _t("Mark as Delivery"),
                employee: bill.deliveryEmployee,
                finish: resolve,
            }, {onClose: () => resolve(false)}));
            if (!employeeId || this.selectedInvoice !== bill || this.state.sessionToken !== sessionToken
                || this.state.selectedStoreId !== selectedStoreId || this.state.selectedStale) {
                return;
            }
            const snapshot = await this.orm.call("ab_sales_cashier_api", "cashier_set_delivery_employee", [bill.id], {
                employee_id: employeeId,
                expected_is_delivery: bill.isDelivery,
                expected_employee_id: bill.deliveryEmployee?.id || false,
                store_id: selectedStoreId,
                session_token: sessionToken,
            });
            if (this.selectedInvoice === bill && this.state.sessionToken === sessionToken
                && this.state.selectedStoreId === selectedStoreId && !this.state.selectedStale) {
                this.state.selectedInvoiceSnapshot = this.normalizeSnapshot(snapshot);
                if (this.pendingInvoices.has(bill.key)) {
                    this.pendingInvoices.set(bill.key, this.normalizeInvoice(snapshot));
                    this.state.listVersion += 1;
                }
            }
        } catch (err) {
            this.notification.add(this._rpcError(err, _t("Could not update the delivery employee.")), {type: "danger"});
        } finally {
            this.state.editingDelivery = false;
        }
    }

    async refreshSelectedSnapshot() {
        if (!this.state.selectedInvoiceKey) {
            return;
        }
        await this.selectInvoice(this.state.selectedInvoiceKey, {forceReload: true});
    }

    clearSelection() {
        this.state.selectedInvoiceKey = null;
        this.state.selectedInvoiceSnapshot = null;
        this.state.selectedStale = false;
        this.state.loadingSnapshot = false;
        this.state.saveError = "";
        this.ensureHighlightedInvoice();
    }

    async saveSelectedInvoice() {
        if (this.state.isSaving || this.state.editingDelivery) {
            return;
        }
        const selectedStoreId = toNumber(this.state.selectedStoreId, 0);
        if (!selectedStoreId) {
            this.notification.add(_t("Select a store first."), {type: "warning"});
            return;
        }
        const snapshot = this.state.selectedInvoiceSnapshot;
        if (!snapshot?.id) {
            return;
        }
        let options;
        try {
            options = await this.orm.call("ab_sales_cashier_api", "cashier_wallet_options", [], {store_id:selectedStoreId,
                document_type:snapshot.documentType, document_id:snapshot.id, session_token:this.state.sessionToken || false});
        } catch (err) { this.notification.add(this._rpcError(err, _t("Failed to load wallets.")), {type:"danger"}); return; }
        if (!options.wallets?.length) {
            this.notification.add(_t("No active cashier cash/wallet available"), {type: "danger"});
            return;
        }
        const allocations = await new Promise(resolve => this.dialog.add(AllocationDialog, {wallets:options.wallets,
            due:Math.abs(options.due), refund:snapshot.documentType === "return",
            number:String(snapshot.invoiceNumber || snapshot.id), finish:resolve}, {onClose:() => resolve(null)}));
        if (!allocations) return;
        this.state.isSaving = true;
        this.state.saveError = "";
        const callRequestId = requestId(`cashier_save_${snapshot.documentType || "sale"}_${snapshot.id}`);
        try {
            const result = await this.orm.call("ab_sales_cashier_api", "cashier_save_split", [snapshot.id], {
                allocations,
                request_id: callRequestId,
                store_id: selectedStoreId,
                document_type: snapshot.documentType || "sale",
                session_token: this.state.sessionToken || false,
            });
            const status = result?.status || "";
            if (status === "saved" || status === "already_saved") {
                const savedSnapshot = {
                    ...deepClone(snapshot),
                    status: "saved",
                    savedAt: result?.saved_at || new Date().toISOString(),
                };
                this.savedInvoices.set(savedSnapshot.key, savedSnapshot);
                this.state.lastSavedSnapshot = savedSnapshot;
                this.pendingInvoices.delete(savedSnapshot.key);
                this.newInvoiceIds.delete(savedSnapshot.key);
                this.state.pendingCount = this.pendingInvoices.size;
                this.state.newArrivalsCount = this.newInvoiceIds.size;
                this.clearSelection();
                this.state.listVersion += 1;
                if (result.stock_outstanding) {
                    this.notification.add(_t("Payment recorded. This bill still needs stock reconciliation."),
                        {type: "warning"});
                } else if (result.stock_sync_state === "attention") {
                    this.notification.add(_t("Payment or refund recorded on Branch. Central confirmation needs attention."),
                        {type: "warning", sticky: true});
                } else if (result.stock_sync_state === "queued") {
                    this.notification.add(_t("Saved successfully at the branch. It will sync with Central."),
                        {type: "success"});
                } else {
                    this.notification.add(_t("Invoice saved successfully."), {type: "success"});
                }
                return;
            }

            this.state.saveError = _t("Failed to save invoice due to an unexpected status.");
            this.notification.add(this.state.saveError, {type: "danger"});
        } catch (err) {
            this.state.saveError = this._rpcError(err, _t("Failed to save invoice."));
            this.notification.add(this.state.saveError, {type: "danger"});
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
        await this.refreshPending({manual: true});
    }

    invoiceCardClass(invoice) {
        const classes = ["ab_cashier_invoice_card"];
        if (invoice.key === this.state.selectedInvoiceKey) {
            classes.push("is-selected");
        }
        if (invoice.key === this.state.highlightedInvoiceKey) {
            classes.push("is-highlighted");
        }
        return classes.join(" ");
    }

    isInvoiceNew(invoiceKey) {
        return this.newInvoiceIds.has(invoiceKey);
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
        const currentKey = this.state.highlightedInvoiceKey || this.state.selectedInvoiceKey;
        let index = rows.findIndex((row) => row.key === currentKey);
        if (index < 0) {
            index = 0;
        } else {
            index = (index + step + rows.length) % rows.length;
        }
        this.state.highlightedInvoiceKey = rows[index].key;
    }

    async openHighlightedInvoice() {
        const rows = this.visibleInvoices;
        if (!rows.length) {
            return;
        }
        const currentKey = this.state.highlightedInvoiceKey || rows[0].key;
        await this.selectInvoice(currentKey);
    }

    onKeyDown(ev) {
        if (this.state.openingHandover || this.state.editingDelivery || document.querySelector(
            ".ab_cashier_tender, .ab_cashier_handover, #ab_cashier_receipt_copies"
        )) return;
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
            if (!ev.repeat) this.openHighlightedInvoice();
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

    windowStyle() {
        if (this.state.windowMaximized) {
            return "";
        }
        const rect = this.state.windowRect;
        if (!rect) {
            return "";
        }
        if (this.state.windowMinimized) {
            return `left:${rect.left}px; top:${rect.top}px;`;
        }
        return `left:${rect.left}px; top:${rect.top}px; width:${rect.width}px; height:${rect.height}px;`;
    }

    toggleWindowMinimize() {
        if (this.state.windowMinimized) {
            this.state.windowMinimized = false;
            return;
        }
        if (this.state.windowMaximized) {
            this.state.windowMaximized = false;
            this.state.windowRect = {...this._lastWindowRect};
        }
        this.state.windowMinimized = true;
    }

    toggleWindowMaximize() {
        if (this.state.windowMaximized) {
            this.state.windowMaximized = false;
            this.state.windowMinimized = false;
            this.state.windowRect = {...this._lastWindowRect};
            return;
        }
        const rect = this.state.windowRect;
        if (rect) {
            this._lastWindowRect = {...rect};
        }
        this.state.windowMaximized = true;
        this.state.windowMinimized = false;
    }

    async toggleFullScreen() {
        if (typeof document === "undefined") {
            return;
        }
        try {
            if (!document.fullscreenElement) {
                await document.documentElement.requestFullscreen();
            } else {
                await document.exitFullscreen();
            }
        } catch {
            this.notification.add(_t("Fullscreen not available."), {type: "warning"});
        }
    }

    closeWindow() {
        try {
            this.action.doAction({type: "ir.actions.act_window_close"});
        } finally {
            this.state.windowClosed = true;
        }
    }

    _syncWindowToViewport() {
        const viewport = getViewportRect();
        if (this.state.windowMaximized) {
            this.state.windowRect = {
                left: 0,
                top: 0,
                width: viewport.width,
                height: viewport.height,
            };
            return;
        }
        const rect = this.state.windowRect || {...this._lastWindowRect};
        const width = Math.min(Math.max(MIN_WINDOW_WIDTH, rect.width), viewport.width);
        const height = Math.min(Math.max(MIN_WINDOW_HEIGHT, rect.height), viewport.height);
        const left = Math.min(Math.max(0, rect.left), Math.max(0, viewport.width - width));
        const top = Math.min(Math.max(0, rect.top), Math.max(0, viewport.height - height));
        this.state.windowRect = {left, top, width, height};
        this._lastWindowRect = {...this.state.windowRect};
    }

    onWindowDragStart(ev) {
        if (this.state.windowMaximized) {
            return;
        }
        if (ev.target?.closest?.(".o_ab_sales_pos_window_controls, .ab_cashier_window_controls")) {
            return;
        }
        if (ev.button !== 0) {
            return;
        }
        const rect = this.state.windowRect;
        if (!rect) {
            return;
        }
        ev.preventDefault();
        this._dragState = {
            startX: ev.clientX,
            startY: ev.clientY,
            startLeft: rect.left,
            startTop: rect.top,
        };
        const onMove = (moveEv) => {
            if (!this._dragState) {
                return;
            }
            const viewport = getViewportRect();
            const nextLeft = this._dragState.startLeft + (moveEv.clientX - this._dragState.startX);
            const nextTop = this._dragState.startTop + (moveEv.clientY - this._dragState.startY);
            const maxLeft = Math.max(0, viewport.width - rect.width);
            const maxTop = Math.max(0, viewport.height - rect.height);
            this.state.windowRect = {
                ...rect,
                left: Math.min(Math.max(0, nextLeft), maxLeft),
                top: Math.min(Math.max(0, nextTop), maxTop),
            };
            document.body.style.cursor = "move";
        };
        const onUp = () => {
            this._dragState = null;
            if (!this.state.windowMaximized) {
                this._lastWindowRect = {...this.state.windowRect};
            }
            document.body.style.cursor = "";
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onUp);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
    }

    onWindowResizeStart(ev) {
        if (this.state.windowMaximized || this.state.windowMinimized) {
            return;
        }
        if (ev.button !== 0) {
            return;
        }
        const rect = this.state.windowRect;
        if (!rect) {
            return;
        }
        ev.preventDefault();
        this._resizeState = {
            startX: ev.clientX,
            startY: ev.clientY,
            startWidth: rect.width,
            startHeight: rect.height,
        };
        const onMove = (moveEv) => {
            if (!this._resizeState) {
                return;
            }
            const viewport = getViewportRect();
            const nextWidth = Math.min(
                Math.max(MIN_WINDOW_WIDTH, this._resizeState.startWidth + (moveEv.clientX - this._resizeState.startX)),
                viewport.width - rect.left
            );
            const nextHeight = Math.min(
                Math.max(MIN_WINDOW_HEIGHT, this._resizeState.startHeight + (moveEv.clientY - this._resizeState.startY)),
                viewport.height - rect.top
            );
            this.state.windowRect = {
                ...rect,
                width: nextWidth,
                height: nextHeight,
            };
            document.body.style.cursor = "nwse-resize";
        };
        const onUp = () => {
            this._resizeState = null;
            if (!this.state.windowMaximized) {
                this._lastWindowRect = {...this.state.windowRect};
            }
            document.body.style.cursor = "";
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onUp);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
    }

    async _loadPrintOptions({silent = false} = {}) {
        try {
            const result = await this.orm.call("ab_sales_ui_api", "bill_wizard_get_print_options", [], {});
            this.state.printerId = Number.parseInt(result?.printer_id || 0, 10) || 0;
            this.state.receiptHeader = result?.receipt_header || _t("Sales Receipt");
            this.state.receiptFooter = result?.receipt_footer || _t("Thank you.");
            const printers = normalizePrinterRecords(result?.available_printer_records || []);
            const selected = findPrinterById(printers, this.state.printerId);
            this.state.printerName = selected?.label || (result?.printer_name || "").trim();
            this.state.defaultPrintFormat = selected?.paper_size || (result?.print_format === "pos_80mm" ? "pos_80mm" : "a4");
            this.state.availablePrinters = printers;
            return printers;
        } catch (err) {
            if (!silent) {
                this.notification.add(this._rpcError(err, _t("Failed to load printer options.")), {type: "warning"});
            }
            return this.state.availablePrinters || [];
        }
    }

    async _discoverServerSharedPrinters(startIp, endIp) {
        const startText = String(startIp || "").trim();
        const endText = String(endIp || "").trim();
        if (!startText || !endText) {
            this.notification.add(_t("Start IP and End IP are required."), {type: "warning"});
            return this.state.availablePrinters || [];
        }
        try {
            await this.orm.call("ab_sales_ui_api", "bill_wizard_discover_shared_printers", [], {
                start_ip: startText,
                end_ip: endText,
            });
            const printers = await this._loadPrintOptions({silent: true});
            const installedCount = printers.length;
            this.notification.add(
                _t("Discovery completed. Available printers: %s.", installedCount),
                {type: "success"}
            );
            return printers;
        } catch (err) {
            this.notification.add(this._rpcError(err, _t("Printer discovery failed.")), {type: "danger"});
            return this.state.availablePrinters || [];
        }
    }

    async _saveBillWizardPrintPreferences(payload = {}) {
        const selectedId = Number.parseInt(
            payload?.printerId !== undefined ? payload.printerId : (this.state.printerId || 0),
            10
        ) || 0;
        const selectedRecord = findPrinterById(this.state.availablePrinters, selectedId) || payload?.printer || null;
        const selectedPrinter = selectedRecord?.label || String(
            payload?.printerName !== undefined ? payload.printerName : (this.state.printerName || "")
        ).trim();
        const selectedFormat = selectedRecord?.paper_size || (payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4");
        const result = await this.orm.call("ab_sales_ui_api", "bill_wizard_set_print_preferences", [], {
            printer_id: selectedId,
            printer_name: selectedPrinter,
            print_format: selectedFormat,
        });
        this.state.printerId = Number.parseInt(result?.printer_id || selectedId || 0, 10) || 0;
        const canonical = findPrinterById(this.state.availablePrinters, this.state.printerId);
        this.state.printerName = canonical?.label || (result?.printer_name || selectedPrinter || "").trim();
        this.state.defaultPrintFormat = canonical?.paper_size || (result?.print_format === "pos_80mm" ? "pos_80mm" : "a4");
        return {
            printerId: this.state.printerId,
            printerName: this.state.printerName,
            printFormat: this.state.defaultPrintFormat,
            printer: canonical || selectedRecord || null,
        };
    }

    _cashierReceipt(snapshot, options) {
        return this.orm.call("ab_sales_cashier_api", "cashier_receipt", [], {
            invoice_id: snapshot.id,
            document_type: snapshot.documentType,
            store_id: this.state.selectedStoreId,
            session_token: this.state.sessionToken || false,
            ...options,
        });
    }

    async _previewSnapshotReceipt(snapshot, payload = {}) {
        await this._loadPrintOptions({silent: true});
        const hasPayloadFormat = Object.prototype.hasOwnProperty.call(payload || {}, "printFormat");
        const selectedId = Number.parseInt(
            payload?.printerId !== undefined ? payload.printerId : (this.state.printerId || 0),
            10
        ) || 0;
        const selectedRecord = findPrinterById(this.state.availablePrinters, selectedId) || payload?.printer || null;
        const format = selectedRecord?.paper_size || (
            hasPayloadFormat
                ? (payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4")
                : (this.state.defaultPrintFormat === "pos_80mm" ? "pos_80mm" : "a4")
        );
        try {
            await this._saveBillWizardPrintPreferences({
                printerId: selectedId,
                printerName: payload?.printerName,
                printFormat: format,
                printer: selectedRecord,
            });
            const result = await this._cashierReceipt(snapshot, {preview: true, print_format: format});
            const content = String(result?.content || "").trim();
            if (!content) {
                this.notification.add(_t("Nothing to preview."), {type: "warning"});
                return;
            }
            const win = openBillWizardPrintWindow(content, format, {focus: true});
            if (!win) {
                this.notification.add(_t("Pop-up blocked. Allow popups to print."), {type: "warning"});
            }
        } catch (err) {
            this.notification.add(this._rpcError(err, _t("Preview failed.")), {type: "danger"});
        }
    }

    async _confirmSnapshotPrint(snapshot, payload = {}) {
        const selectedId = Number.parseInt(
            payload?.printerId !== undefined ? payload.printerId : (this.state.printerId || 0),
            10
        ) || 0;
        const selectedRecord = findPrinterById(this.state.availablePrinters, selectedId) || payload?.printer || null;
        const selectedPrinter = selectedRecord?.label || String(
            payload?.printerName !== undefined ? payload.printerName : (this.state.printerName || "")
        ).trim();
        const printFormat = selectedRecord?.paper_size || (payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4");
        try {
            await this._saveBillWizardPrintPreferences({
                printerId: selectedId,
                printerName: selectedPrinter,
                printFormat: printFormat,
                printer: selectedRecord,
            });
        } catch (err) {
            this.notification.add(this._rpcError(err, _t("Failed to save print preferences.")), {type: "danger"});
            return;
        }
        try {
            const result = await this._cashierReceipt(snapshot, {
                print_format: printFormat,
                printer_id: selectedId,
                printer_name: selectedPrinter || this.state.printerName || "",
                copies: payload.copies,
            });
            const finalPrinter = (result?.printer_name || selectedPrinter || this.state.printerName || "").trim();
            this.state.printerId = Number.parseInt(result?.printer_id || this.state.printerId || 0, 10) || 0;
            this.notification.add(
                finalPrinter
                    ? _t("Print command sent to '%s'.", finalPrinter)
                    : _t("Print command sent to default system printer."),
                {type: "success"}
            );
        } catch (err) {
            this.notification.add(this._rpcError(err, _t("Direct print failed.")), {type: "danger"});
        }
    }

    async _openSnapshotPrintDialog(snapshot) {
        await this._loadPrintOptions({silent: true});
        this.dialog.add(CashierPrintDialog, {
            printerId: this.state.printerId || 0,
            printerName: this.state.printerName || "",
            printFormat: this.state.defaultPrintFormat || "a4",
            availablePrinters: this.state.availablePrinters || [],
            onRefreshPrinters: async () => this._loadPrintOptions(),
            onPreview: async (payload) => {
                await this._previewSnapshotReceipt(snapshot, payload || {});
            },
            onConfirm: async (payload) => {
                await this._confirmSnapshotPrint(snapshot, payload || {});
            },
        });
    }

    async printReceipt() {
        const snapshot = this.state.selectedInvoiceSnapshot || this.state.lastSavedSnapshot;
        if (!snapshot) {
            this.notification.add(_t("Select invoice first for printing."), {type: "warning"});
            return;
        }
        if (!snapshot.lines?.length) {
            this.notification.add(_t("No items to print."), {type: "warning"});
            return;
        }
        await this._openSnapshotPrintDialog(snapshot);
    }

}

registry.category("actions").add("ab_sales.cashier", AbSalesCashierAction);
