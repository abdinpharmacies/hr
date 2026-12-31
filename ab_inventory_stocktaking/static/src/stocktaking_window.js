/** @odoo-module **/
import { Component, onMounted, onWillDestroy, useEffect, useExternalListener, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { session } from "@web/session";
import { user } from "@web/core/user";
import { Dialog } from "@web/core/dialog/dialog";
import { Domain } from "@web/core/domain";
import { StocktakingDraftStorage } from "./draft_storage";
import { StocktakingDraftWorkspace } from "./draft_workspace";
import { useDebounced } from "@web/core/utils/timing";
import { ConnectionLostError, ConnectionAbortedError } from "@web/core/network/rpc";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

const EMPTY_FILTERS = { item_type: "all", in_stock: false, any_stock: false, price_from: "", price_to: "", custom_domain: [] };
const SIDEBAR_SLOTS = 10;
const COUNT_PAGE_SIZE = 100;

class StocktakingSlotDialog extends Component {
    static template = "ab_inventory_stocktaking.SlotDialog";
    static components = { Dialog };
    static props = { storeName: String, create: Function, browse: Function, close: Function };

    setup() { this.s = useState({ busy: false, error: "", tab: "new" }); }
    get title() { return _t("Draft Slot"); }

    async create() {
        if (this.s.busy) return;
        this.s.busy = true;
        try {
            await this.props.create();
            this.props.close();
        } catch (error) {
            this.s.error = error.message;
        } finally {
            this.s.busy = false;
        }
    }

    browse() {
        if (this.s.busy) return;
        this.props.close();
        this.props.browse();
    }
}

class StocktakingAdvancedSearch extends Component {
    static template = "ab_inventory_stocktaking.AdvancedSearch";
    static components = { Dialog };
    static props = { filters: Object, expression: String, fields: Object, apply: Function, close: Function };

    setup() {
        this.s = useState({ filters: { ...this.props.filters }, expression: this.props.expression, rules: this.props.filters.custom_domain.map(row => ({ field: row[0], operator: row[1], value: Array.isArray(row[2]) ? row[2][0] : row[2] })), busy: false, error: "" });
    }

    get title() { return _t("Advanced Search"); }

    clearFilters() {
        Object.assign(this.s, { filters: { ...EMPTY_FILTERS }, expression: "[]", rules: [], error: "" });
    }

    addRule() {
        const field = Object.keys(this.props.fields)[0];
        if (field) this.s.rules.push({ field, operator: "=", value: "" });
    }

    changeRuleField(rule, value) {
        rule.field = value;
        rule.operator = ["many2many"].includes(this.props.fields[value].type) ? "in" : "=";
        rule.value = "";
    }

    ruleValue(rule) {
        const type = this.props.fields[rule.field]?.type;
        if (["many2one", "many2many", "integer", "float"].includes(type)) return Number(rule.value);
        if (type === "boolean") return rule.value === true || rule.value === "true";
        return rule.value;
    }

    async apply() {
        if (this.s.busy) return;
        const { price_from: min, price_to: max } = this.s.filters;
        if ([min, max].some(value => value !== "" && (!Number.isFinite(Number(value)) || Number(value) < 0))
                || (min !== "" && max !== "" && Number(min) > Number(max))) {
            this.s.error = _t("Enter a valid price range.");
            return;
        }
        Object.assign(this.s, { busy: true, error: "" });
        try {
            const custom_domain = this.s.rules.map(rule => [rule.field, rule.operator,
                rule.operator === "in" || rule.operator === "not in" ? [this.ruleValue(rule)] : this.ruleValue(rule)]);
            if (await this.props.apply({ ...this.s.filters, custom_domain }, JSON.stringify(custom_domain))) this.props.close();
            else this.s.error = _t("Invalid product search.");
        } catch (error) {
            this.s.error = error.data?.message || _t("Invalid product search.");
        } finally {
            this.s.busy = false;
        }
    }
}

class StocktakingDocuments extends Component {
    static template = "ab_inventory_stocktaking.Documents";
    static props = { rows: Array, store: String, snapshotAt: String, busy: Boolean,
        refreshed: Boolean, error: String, refresh: Function, open: Function, back: Function,
        more: Boolean, loading: Boolean, detailLoading: Boolean, select: Function, loadMore: Function, search: Function };

    setup() {
        this.s = useState({ query: "", state: "all", source: "all", page: 1, selectedId: null, detailLimit: 100 });
        this.searchLater = useDebounced(() => this.props.search({ query: this.s.query, state: this.s.state, source: this.s.source }), 220);
        useEffect(() => {
            this.s.detailLimit = 100;
            if (this.selected) this.props.select(this.selected);
        }, () => [this.selected?.id, this.props.refreshed]);
    }

    get title() { return _t("Documents"); }

    get rows() {
        const query = this.s.query.trim().toLocaleLowerCase();
        return this.props.rows.filter(row => (this.s.state === "all" || row.rawState === this.s.state)
            && (this.s.source === "all" || row.source === this.s.source)
            && (!query || row.matchedQuery?.toLocaleLowerCase() === query
                || [row.name, row.session, row.state, ...row.lines.flatMap(line => [line.product, line.code])]
                .some(value => String(value || "").toLocaleLowerCase().includes(query))));
    }

    get pageCount() { return Math.max(1, Math.ceil(this.rows.length / 20)); }
    get page() { return Math.min(this.s.page, this.pageCount); }
    get pageRows() { return this.rows.slice((this.page - 1) * 20, this.page * 20); }
    get selected() { return this.pageRows.find(row => row.id === this.s.selectedId) || null; }
    get detailLines() { return this.selected?.lines.slice(0, this.s.detailLimit) || []; }

    filterChanged() { this.s.page = 1; this.s.selectedId = null; this.searchLater(); }
    reset() { Object.assign(this.s, { query: "", state: "all", source: "all", page: 1, selectedId: null }); this.searchLater(); }
    async movePage(offset) {
        if (this.props.loading) return;
        if (offset > 0 && this.page === this.pageCount && this.props.more) await this.props.loadMore();
        this.s.page = Math.max(1, Math.min(this.pageCount, this.page + offset));
        this.s.selectedId = null;
    }
    openSelected() {
        if (!this.props.busy && this.selected) return this.props.open(this.selected);
    }
}

class StocktakingStockReport extends Component {
    static template = "ab_inventory_stocktaking.StockReport";
    static components = { Dialog };
    static props = { product: String, code: String, rows: Array, close: Function };
    get title() { return _t("Stock Report"); }
}

const SESSION = "ab_stocktaking_session";
const REMOTE = "ab_stocktaking_remote_operation";
const SETTINGS = "ab_inventory_stocktaking.window.v1";

export class StocktakingWindow extends Component {
    static template = "ab_inventory_stocktaking.StocktakingWindow";
    static components = { StocktakingDocuments };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.workspaces = new Map();
        this.cacheQueue = Promise.resolve();
        this.catalogRequest = 0;
        this.autoSearch = useDebounced(() => this.searchProducts(this.s.barcode), 250);
        onWillDestroy(() => {
            this.catalogRequest++;
            clearTimeout(this.totalsTimer);
            clearTimeout(this.countValidationTimer);
            clearTimeout(this.countHighlightTimer);
            this.closedWorkspace = true;
            this.cacheQueue.finally(() => {
                for (const entry of this.workspaces.values()) entry.storage.close();
            }).catch(() => {});
        });
        this.root = useRef("window");
        this.search = useRef("productSearch");
        this.storePicker = useRef("storePicker");
        this.s = useState({
            stores: [], storeId: 0, storeQuery: "", storePickerOpen: false, recentStoreIds: [], sessions: [], sessionId: 0, documents: [], document: null,
            focusLineId: null, selectedLineId: null, groups: [], more: false, searching: false, filters: { ...EMPTY_FILTERS }, filterExpression: "[]", query: "", productIndex: -1, barcode: false,
            reviewGroups: [], localLoaded: false, storageFailed: false, preparing: 0, snapshotAt: "", cacheBusy: false,
            catalogOffline: false, barcodeIncomplete: false,
            busy: false, error: "", canPost: false, remotePending: false,
            countValidationVisible: false, countValidationDocumentId: null, countValidationAttempt: 0, countHighlightVisible: false,
            documentsOpen: false, documentsRefreshed: false, documentsRefreshError: "",
            documentHeaders: [], documentListingReady: false, documentListingMore: false, documentListingLoading: false,
            documentDetailLoading: false,
            minimized: false, maximized: true, closed: false,
            collapsed: false, sidebarPage: 1, countPage: 1, x: 0, y: 0, w: 1150, h: 720,
        });
        useEffect(() => {
            if (this.s.busy || !this.editable || !this.s.focusLineId) return;
            const input = this.root.el?.querySelector(`[data-count-line="${this.s.focusLineId}"] input`);
            if (!input || input.disabled) return;
            input.focus();
            input.select();
            input.scrollIntoView({ block: "nearest", inline: "nearest" });
            this.s.focusLineId = null;
        }, () => [this.s.busy, this.editable, this.s.document?.id, this.s.focusLineId]);
        this.centerWindow();
        this.loadLayout();
        useExternalListener(window, "resize", () => this.fitWindow());
        useExternalListener(window, "keydown", this.handleKey, { capture: true });
        useExternalListener(window, "pointerdown", (event) => {
            if (!this.storePicker.el?.contains(event.target)) this.closeStorePicker();
        });
        onMounted(() => {
            this.initialization = this.run(() => this.initializeWorkspace());
        });
    }

    async run(task) {
        if (this.s.busy) return;
        this.s.busy = true;
        this.s.error = "";
        try {
            await task();
        } catch (error) {
            this.s.error = error.data?.message || error.message || _t("The stocktaking operation failed.");
        } finally {
            this.s.busy = false;
        }
    }

    get local() { return this.workspaces.get(this.s.storeId)?.model; }

    async initializeWorkspace() {
        const access = await this.orm.call(SESSION, "workspace", []);
        if (this.closedWorkspace) return;
        this.databaseScope = `${session.db}:${access.database_uuid}`;
        this.lazyAvailable = access.browser_lazy === true;
        this.s.stores = access.stores;
        this.s.canPost = access.can_post;
        this.loadRecentStores();
        const first = this.s.recentStoreIds[0] || access.stores[0]?.id;
        if (!first) return;
        this.s.storeId = first;
        try { await this.prepareStore(access.stores.find(store => store.id === first)); }
        catch (error) { this.s.error = error.data?.message || error.message; }
        this.showLocal();
        this.rememberStore();
        this.preparation = Promise.resolve();
    }

    async readSnapshot(store) {
        if (!store.remote) return this.orm.call(SESSION, this.lazyAvailable ? "browser_open" : "browser_snapshot", [store.id]);
        const result = await this.orm.call(REMOTE, "read_remote", [], {
            store_id: store.id, action: "browser_snapshot", payload: {},
        });
        if (!result?.value) throw new Error(_t("The remote stocktaking acknowledgment is invalid."));
        return result.value;
    }

    async prepareStore(store) {
        const storage = new StocktakingDraftStorage(this.databaseScope, user.userId, store.id);
        const row = await storage.get("workspace");
        const model = new StocktakingDraftWorkspace(row.data);
        const entry = { storage, model, version: row.version, preparing: true };
        this.workspaces.set(store.id, entry);
        let persisting = false;
        try {
            const snapshot = await this.readSnapshot(store);
            model.merge(snapshot);
            if (!store.remote && snapshot.pending_browser) {
                if (model.data.pending && model.data.pending.identity !== snapshot.pending_browser.identity) {
                    model.data.legacyBrowser = snapshot.pending_browser;
                } else model.data.pending = snapshot.pending_browser;
            }
            if (store.remote) {
                const pending = await this.orm.call(REMOTE, "pending", [], { store_id: store.id });
                if (pending && pending.identity !== model.data.pending?.identity) model.data.legacy = pending;
            }
            persisting = true;
            const saved = await storage.put("workspace", model.data, entry.version);
            entry.version = saved.version;
        } catch (error) {
            entry.loadError = error;
            if (persisting) { entry.storageFailed = true; entry.storageError = error; }
            if (!model.data.snapshot) throw error;
        } finally {
            entry.preparing = false;
            if (this.closedWorkspace) storage.close();
        }
        if (this.s.storeId === store.id && !this.closedWorkspace) this.showLocal();
    }

    showLocal() {
        const model = this.local;
        this.s.storageFailed = Boolean(this.workspaces.get(this.s.storeId)?.storageFailed);
        this.s.localLoaded = Boolean(model?.data.snapshot);
        if (!this.s.localLoaded) return;
        const value = model.document;
        if (this.s.document?.id !== value?.id) this.s.countPage = 1;
        this.s.sessions = model.data.sessions.map(row => ({ id: row.id, name: row.name }));
        this.s.sessionId = model.data.sessionId;
        this.s.documents = (model.session?.documents || []).map(row => ({ ...row }));
        this.s.document = value ? { ...value, lines: value.lines.map(line => ({ ...line })) } : null;
        this.s.sidebarPage = value ? Math.floor(((value.slot_number || 1) - 1) / SIDEBAR_SLOTS) + 1 : 1;
        this.s.remotePending = Boolean(model.data.pending || model.data.legacy || model.data.legacyBrowser);
        this.s.snapshotAt = model.data.snapshot.loaded_at;
        this.s.reviewGroups = model.data.snapshot.issues || [];
        this.s.groups = [];
        this.s.more = false;
        this.lastQuery = null;
        this.findCachedStock().catch(error => { this.s.error = error.message; });
    }

    cacheLocal() {
        const entry = this.workspaces.get(this.s.storeId);
        if (!entry || entry.storageFailed) return Promise.reject(new Error(_t("Reopen the workspace before editing local drafts.")));
        const snapshot = JSON.parse(JSON.stringify(entry.model.data));
        this.cacheWrites = (this.cacheWrites || 0) + 1;
        this.s.cacheBusy = true;
        this.cacheQueue = this.cacheQueue.catch(() => {}).then(async () => {
            if (entry.storageFailed) throw new Error(_t("Reopen the workspace before editing local drafts."));
            const row = await entry.storage.put("workspace", snapshot, entry.version);
            entry.version = row.version;
        }).catch(error => {
            entry.storageFailed = true;
            entry.storageError = error;
            if (this.workspaces.get(this.s.storeId) === entry) {
                this.s.storageFailed = true;
                this.s.error = error.message;
            }
            throw error;
        }).finally(() => {
            this.cacheWrites--;
            if (!this.closedWorkspace) this.s.cacheBusy = this.cacheWrites > 0;
        });
        return this.cacheQueue;
    }

    get canRetryLocal() {
        return this.s.storageFailed && this.workspaces.get(this.s.storeId)?.storageError?.code !== "conflict";
    }

    retryLocal() {
        return this.run(async () => {
            const entry = this.workspaces.get(this.s.storeId);
            if (!this.canRetryLocal || !entry) throw new Error(_t("Reopen the workspace before editing local drafts."));
            entry.storageFailed = false;
            this.s.storageFailed = false;
            await this.cacheLocal();
            this.showLocal();
        });
    }

    async localChange(change) {
        if (this.s.storageFailed || !this.local?.data.snapshot) throw new Error(_t("Reopen the workspace before editing local drafts."));
        this.local.assertEditable();
        const before = JSON.parse(JSON.stringify(this.local.data));
        try {
            const value = change(this.local);
            await this.cacheLocal();
            this.showLocal();
            return value;
        } catch (error) {
            if (!this.s.storageFailed) this.local.data = before;
            throw error;
        }
    }

    get editable() { return this.s.localLoaded && !this.s.storageFailed && this.s.document?.state === "draft" && !this.s.remotePending; }
    get sessionName() { return this.s.sessions.find(row => row.id === this.s.sessionId)?.name || ""; }

    get countProgress() {
        const lines = this.s.document?.lines || [];
        const counted = lines.filter(line => line.counted !== null && line.counted !== undefined).length;
        const percent = lines.length ? Math.floor(counted * 100 / lines.length) : 0;
        return { total: lines.length, counted, remaining: lines.length - counted, percent };
    }

    get countPageCount() { return Math.max(1, Math.ceil((this.s.document?.lines.length || 0) / COUNT_PAGE_SIZE)); }
    get countPage() { return Math.max(1, Math.min(this.s.countPage, this.countPageCount)); }
    get visibleCountLines() {
        return (this.s.document?.lines || []).slice((this.countPage - 1) * COUNT_PAGE_SIZE, this.countPage * COUNT_PAGE_SIZE);
    }

    moveCountPage(offset) {
        if (!this.s.busy) this.s.countPage = Math.max(1, Math.min(this.countPageCount, this.countPage + offset));
    }

    get draftComplete() {
        return this.countProgress.total > 0 && this.countProgress.remaining === 0
            && this.s.document?.state === "ready" && this.s.document?.prepared
            && !this.s.storageFailed && !this.s.remotePending;
    }

    get progressStyle() {
        const percent = this.countProgress.percent;
        return `--ab-count-ratio:${percent / 100};--ab-count-color:hsl(${35 + percent * 1.07} 65% 38%)`;
    }

    unitQuantity(row, value) {
        if (value === null || value === undefined) return "";
        return Number((value / (row.uom_factor || 1)).toFixed(12));
    }

    unitPrice(row) { return row.price === null ? "—" : this.formatPrice(row.price * (row.uom_factor || 1)); }

    formatPrice(value) { return Number(value).toLocaleString("en-US", { useGrouping: false, minimumFractionDigits: 2, maximumFractionDigits: 12 }); }
    formatQuantity(value) { return Number(value).toFixed(8).replace(/(?:\.0+|(\.\d*?)0+)$/, "$1"); }

    get storeHistoryKey() { return `${SETTINGS}.stores.${session.db}.${user.userId}`; }
    get selectedStoreName() { return this.s.stores.find(store => store.id === this.s.storeId)?.name || ""; }

    closeStorePicker() {
        this.s.storePickerOpen = false;
        this.s.storeQuery = "";
    }

    storeSearchInput(event) {
        this.s.storeQuery = event.target.value;
        this.s.storePickerOpen = true;
    }

    storePickerKey(event) {
        if (event.key === "Escape") {
            event.preventDefault();
            event.stopPropagation();
            this.closeStorePicker();
        } else if (["ArrowDown", "Enter"].includes(event.key)) {
            event.preventDefault();
            this.s.storePickerOpen = true;
        }
    }

    storePickerFocusOut(event) {
        if (!this.storePicker.el?.contains(event.relatedTarget)) this.closeStorePicker();
    }
    get recentStores() { return this.s.recentStoreIds.map(id => this.s.stores.find(store => store.id === id)).filter(Boolean); }
    get filteredStores() {
        const normalize = value => value.normalize("NFKD").replace(/[\u0300-\u036f\u0640\u064b-\u065f\u0670]/g, "").toLocaleLowerCase();
        const words = normalize(this.s.storeQuery).trim().split(/\s+/).filter(Boolean);
        return this.s.stores.filter(store => words.every(word => normalize(store.name).includes(word)));
    }

    loadRecentStores() {
        try {
            const ids = JSON.parse(browser.localStorage.getItem(this.storeHistoryKey));
            this.s.recentStoreIds = Array.isArray(ids)
                ? [...new Set(ids.filter(id => this.s.stores.some(store => store.id === id)))].slice(0, 5) : [];
        } catch {
            this.s.recentStoreIds = [];
        }
    }

    rememberStore() {
        this.s.recentStoreIds = [this.s.storeId, ...this.s.recentStoreIds.filter(id => id !== this.s.storeId)].slice(0, 5);
        try {
            browser.localStorage.setItem(this.storeHistoryKey, JSON.stringify(this.s.recentStoreIds));
        } catch {}
    }

    get remoteStore() { return this.s.stores.find(row => row.id === this.s.storeId)?.remote === true; }
    get remoteKey() { return `${SETTINGS}.remote.${session.db}.${user.userId}.${this.s.storeId}`; }

    statusLabel(value) {
        return ({ draft: _t("Draft"), ready: _t("Ready"), posted: _t("Posted"),
            queued: _t("Queued"), synced: _t("Synced"), attention: _t("Needs Attention") })[value] || "";
    }

    async flush() {
        await this.cacheQueue;
        if (this.local) await this.cacheLocal();
    }

    closeWindow() {
        return this.run(async () => {
            await this.flush();
            await this.action.doAction({ type: "ir.actions.act_window_close" });
            this.s.closed = true;
        });
    }

    async changeStore(value) {
        const id = Number(value);
        if (!this.s.stores.some(store => store.id === id)) return;
        if (!this.workspaces.get(this.s.storeId)?.storageFailed) await this.flush();
        const entry = this.workspaces.get(id);
        if (!entry?.model.data.snapshot || entry.preparing) await this.prepareStore(this.s.stores.find(row => row.id === id));
        this.s.storeId = id;
        this.catalogScope = null;
        this.s.query = "";
        this.s.filters = { ...EMPTY_FILTERS };
        this.s.filterExpression = "[]";
        this.showLocal();
        this.closeStorePicker();
        this.rememberStore();
    }

    changeSession(id) {
        return this.run(() => this.localChange(model => model.selectSession(id)));
    }

    newSession() { return this.run(() => this.localChange(model => model.newSession())); }
    newDocument() { return this.run(() => this.localChange(model => model.newDocument())); }
    correct() { return this.run(() => this.localChange(model => model.newDocument(this.s.document.server_id))); }
    selectDocument(document) {
        return this.run(async () => {
            await this.localChange(model => model.selectDocument(document.id));
            if (window.innerWidth <= 540) this.s.collapsed = true;
        });
    }

    get sidebarPageCount() {
        const last = Math.max(0, ...this.s.documents.map(row => row.slot_number || 0));
        return Math.max(1, Math.ceil((last + 1) / SIDEBAR_SLOTS));
    }

    get sidebarSlots() {
        const page = Math.max(1, Math.min(this.s.sidebarPage, this.sidebarPageCount));
        const documents = new Map(this.s.documents.map(row => [row.slot_number, row]));
        return Array.from({ length: SIDEBAR_SLOTS }, (_, index) => {
            const number = (page - 1) * SIDEBAR_SLOTS + index + 1;
            return { number, document: documents.get(number) || null };
        });
    }

    get sidebarSummary() {
        const documents = this.sidebarSlots.map(row => row.document).filter(Boolean);
        const ready = documents.filter(row => row.state === "ready").length;
        return { empty: SIDEBAR_SLOTS - documents.length, ready, used: documents.length - ready,
            total: SIDEBAR_SLOTS, locked: this.s.remotePending ? documents.length : 0 };
    }

    get removableDraftIds() { return this.local?.removableDocumentIds() || []; }
    canRemoveDraft(document) { return !this.s.storageFailed && Boolean(this.local?.canRemoveDocument(document.id)); }

    slotLabel(slot) {
        return slot.document ? _t("Slot %s: %s", slot.number, this.statusLabel(slot.document.state))
            : _t("Slot %s: Empty. Create or restore a counting document.", slot.number);
    }

    removeDraftTitle(document) {
        if (this.canRemoveDraft(document)) return _t("Remove");
        if (this.s.storageFailed) return _t("Reopen the workspace before editing local drafts.");
        if (this.s.remotePending) return _t("Retry the original submission before editing this store.");
        if (document.server_id || document.state === "posted") return _t("Uploaded or posted documents cannot be removed here.");
        if (document.conflict) return _t("The server document changed. Keep the local draft and review the conflict.");
        return _t("Later documents depend on this prepared count.");
    }

    moveSidebarPage(offset) {
        this.s.sidebarPage = Math.max(1, Math.min(this.sidebarPageCount, this.s.sidebarPage + offset));
    }

    openDocumentSlot(number) {
        if (this.s.busy || !this.s.localLoaded || this.s.storageFailed || this.s.remotePending) return;
        const storeId = this.s.storeId;
        const sessionId = this.local.data.sessionId;
        this.dialog.add(StocktakingSlotDialog, {
            storeName: this.s.stores.find(store => store.id === storeId).name,
            create: async () => {
                let created = false;
                await this.run(async () => {
                    await this.localChange(model => {
                        this.assertSidebarScope(model, storeId, sessionId);
                        model.newDocument(false, number);
                    });
                    if (window.innerWidth <= 540) this.s.collapsed = true;
                    created = true;
                });
                if (!created) throw new Error(this.s.error || _t("The stocktaking operation failed."));
            },
            browse: () => this.openDocuments(),
        });
    }

    removeDraft(document) {
        if (this.s.busy || !this.canRemoveDraft(document)) return;
        const storeId = this.s.storeId;
        const sessionId = this.local.data.sessionId;
        this.dialog.add(ConfirmationDialog, {
            title: _t("Remove Draft"), body: _t("Remove this draft and its local counts?"),
            confirmLabel: _t("Remove"), confirmClass: "btn-danger",
            confirm: () => this.run(() => this.localChange(model => {
                this.assertSidebarScope(model, storeId, sessionId);
                model.removeDocuments([document.id]);
            })),
        });
    }

    removeAllDrafts() {
        if (this.s.busy || this.s.storageFailed || !this.removableDraftIds.length) return;
        const storeId = this.s.storeId;
        const sessionId = this.local.data.sessionId;
        const ids = [...this.removableDraftIds];
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete All Drafts"),
            body: _t("Remove all eligible local drafts in this session? Uploaded documents and drafts needed by later counts will be kept."),
            confirmLabel: _t("Remove"), confirmClass: "btn-danger",
            confirm: () => this.run(() => this.localChange(model => {
                this.assertSidebarScope(model, storeId, sessionId);
                model.removeDocuments(ids);
            })),
        });
    }

    assertSidebarScope(model, storeId, sessionId) {
        if (this.s.storeId !== storeId || model.data.sessionId !== sessionId) {
            throw new Error(_t("Invalid local counting session."));
        }
    }
    get documentRows() {
        const localRows = (this.local?.data.sessions || []).flatMap(session => session.documents.map(document => ({
            id: document.id, serverId: document.server_id, sessionId: session.id, session: session.name, storeId: this.s.storeId,
            name: document.name || document.id, state: this.statusLabel(document.state),
            rawState: document.state, source: document.modified || !document.server_id ? "browser" : "server",
            sync: this.statusLabel(document.sync_state), error: document.sync_error || "", linesLoaded: true,
            groups: document.lines.length,
            counted: document.lines.filter(line => line.counted !== null && line.counted !== undefined).length,
            lines: document.lines.map(line => ({ ...line, price: this.unitPrice(line),
                expected: this.unitQuantity(line, line.expected), counted: this.unitQuantity(line, line.counted),
                difference: line.counted === null || line.counted === undefined ? null : this.unitQuantity(line, line.difference) })),
        }))).reverse();
        const byServer = new Map(localRows.filter(row => row.serverId).map(row => [row.serverId, row]));
        const headers = this.s.documentListingReady ? this.s.documentHeaders : this.local?.data.snapshot.document_headers || [];
        const rows = localRows.filter(row => row.source === "browser" || !this.s.documentListingReady);
        const ids = new Set(rows.map(row => row.id));
        for (const header of headers) {
            const known = byServer.get(header.id);
            if (known && ids.has(known.id)) continue;
            const row = known || { id: `document-${header.id}`, serverId: header.id,
                sessionId: `session-${header.session_id}`, session: header.session, storeId: this.s.storeId,
                name: header.name, state: this.statusLabel(header.state), rawState: header.state,
                source: "server", sync: this.statusLabel(header.sync_state), error: "",
                groups: header.groups, counted: header.counted, lines: [], linesLoaded: false };
            rows.push({ ...row, matchedQuery: this.s.documentListingReady ? this.documentFilters?.query?.trim() : null });
            ids.add(row.id);
        }
        return rows;
    }

    openDocuments() {
        if (this.s.busy || !this.s.localLoaded) return;
        this.loadedDocuments = new Set();
        this.documentFilters = { query: "", state: "all", source: "all" };
        Object.assign(this.s, { documentsOpen: true, documentsRefreshed: false, documentsRefreshError: "", error: "",
            documentHeaders: [], documentListingReady: false, documentListingMore: false,
            documentDetailLoading: false, documentListingLoading: false });
        this.loadDocumentList();
    }

    backToCounting() {
        if (!this.s.busy) {
            this.s.documentsOpen = false;
            this.documentRequest = (this.documentRequest || 0) + 1;
            this.documentListRequest = (this.documentListRequest || 0) + 1;
        }
    }

    searchDocuments(filters) {
        this.documentFilters = filters;
        return this.loadDocumentList();
    }

    async loadDocumentList(more = false) {
        if (!this.s.documentsOpen || this.remoteStore || !this.lazyAvailable) return;
        const request = this.documentListRequest = (this.documentListRequest || 0) + 1;
        const storeId = this.s.storeId;
        const filters = this.documentFilters || { query: "", state: "all", source: "all" };
        if (filters.source === "browser") {
            Object.assign(this.s, { documentHeaders: [], documentListingReady: true, documentListingMore: false,
                documentListingLoading: false });
            return;
        }
        this.s.documentListingLoading = true;
        try {
            const packet = await this.orm.call(SESSION, "browser_documents", [storeId], {
                query: filters.query, state: filters.state, offset: more ? this.documentOffset || 0 : 0,
            });
            if (request !== this.documentListRequest || storeId !== this.s.storeId || !this.s.documentsOpen || this.closedWorkspace) return;
            const headers = new Map((more ? this.s.documentHeaders : []).map(row => [row.id, row]));
            for (const row of packet.items) headers.set(row.id, row);
            this.s.documentHeaders = [...headers.values()];
            this.s.documentListingReady = true;
            this.s.documentListingMore = packet.more;
            this.documentOffset = packet.next_offset;
            const cached = new Map((this.local.data.snapshot.document_headers || []).map(row => [row.id, row]));
            for (const row of packet.items) cached.set(row.id, row);
            this.local.data.snapshot.document_headers = [...cached.values()].slice(-200);
            this.s.documentsRefreshed = true;
            this.s.documentsRefreshError = "";
            this.cacheLocal().catch(() => {});
        } catch (error) {
            if (request !== this.documentListRequest || storeId !== this.s.storeId || !this.s.documentsOpen || this.closedWorkspace) return;
            this.s.documentListingReady = false;
            this.s.documentListingMore = false;
            this.s.documentsRefreshed = false;
            this.s.documentsRefreshError = error.data?.message || error.message;
        } finally {
            if (request === this.documentListRequest) this.s.documentListingLoading = false;
        }
    }

    async loadDocumentDetails(row) {
        if (row.storeId !== this.s.storeId || !this.s.documentsOpen) return;
        const request = this.documentRequest = (this.documentRequest || 0) + 1;
        this.s.documentDetailLoading = false;
        if (this.remoteStore || !this.lazyAvailable || row.source === "browser" || !row.serverId || this.loadedDocuments?.has(row.serverId)) return;
        const storeId = this.s.storeId;
        this.s.documentDetailLoading = true;
        try {
            const packet = await this.orm.call(SESSION, "browser_document", [storeId, row.serverId]);
            if (request !== this.documentRequest || storeId !== this.s.storeId || !this.s.documentsOpen || this.closedWorkspace) return;
            this.local.merge(packet);
            this.loadedDocuments.add(row.serverId);
            await this.cacheLocal();
            this.showLocal();
        } catch (error) {
            if (request === this.documentRequest && storeId === this.s.storeId && !this.closedWorkspace) {
                this.s.documentsRefreshError = error.data?.message || error.message;
            }
        } finally {
            if (request === this.documentRequest) this.s.documentDetailLoading = false;
        }
    }

    async openCountingDocument(row) {
        if (this.s.busy || !this.s.documentsOpen || this.closedWorkspace) return;
        if (row.storeId !== this.s.storeId || !this.documentRows.some(item => item.id === row.id && item.sessionId === row.sessionId)) return;
        if (!row.linesLoaded) await this.loadDocumentDetails(row);
        if (!this.local.data.sessions.some(session => session.id === row.sessionId && session.documents.some(doc => doc.id === row.id))) return;
        return this.run(async () => {
            await this.localChange(model => {
                model.selectSession(row.sessionId);
                model.selectDocument(row.id);
            });
            this.s.documentsOpen = false;
        });
    }

    refreshDocuments() {
        if (this.s.busy || !this.s.documentsOpen) return;
        return this.run(async () => {
            Object.assign(this.s, { documentsRefreshed: false, documentsRefreshError: "" });
            try {
                await this.flush();
                const store = this.s.stores.find(row => row.id === this.s.storeId);
                const previous = this.workspaces.get(store.id);
                try {
                    await this.prepareStore(store);
                } finally {
                    if (this.workspaces.get(store.id) !== previous) previous?.storage.close();
                }
                const entry = this.workspaces.get(store.id);
                if (entry.loadError) throw entry.loadError;
                this.loadedDocuments = new Set();
                await this.loadDocumentList();
            } catch (error) {
                this.s.documentsRefreshError = error.data?.message || error.message || _t("The stocktaking operation failed.");
            }
        });
    }
    persist() { return this.cacheLocal(); }
    get countValidationMessage() { return _t("Count every selected group, including explicit zero counts."); }

    missingCount(line) {
        return this.s.countValidationDocumentId === this.s.document?.id && line.counted == null;
    }

    saveDraft() {
        return this.run(async () => {
            if (this.s.document?.lines.some(line => line.counted == null)) {
                clearTimeout(this.countValidationTimer);
                clearTimeout(this.countHighlightTimer);
                this.s.countValidationDocumentId = this.s.document.id;
                this.s.countValidationAttempt++;
                this.s.countValidationVisible = true;
                this.s.countHighlightVisible = true;
                this.countHighlightTimer = setTimeout(() => {
                    this.s.countHighlightVisible = false;
                }, 2000);
                this.countValidationTimer = setTimeout(() => {
                    this.s.countValidationVisible = false;
                }, 6180);
                this.focusLine(this.s.document.lines.find(line => line.counted == null).id);
                return;
            }
            clearTimeout(this.countValidationTimer);
            clearTimeout(this.countHighlightTimer);
            this.s.countHighlightVisible = false;
            this.s.countValidationVisible = false;
            this.s.countValidationDocumentId = null;
            await this.localChange(model => {
                if (!model.document?.lines.some(line => line.catalog_only)) model.ready();
            });
            if (this.s.document?.lines.some(line => line.catalog_only)) {
                this.s.error = _t("Some stock groups require review before preparation.");
            }
        });
    }
    reopen() { return this.run(() => this.localChange(model => model.reopen())); }

    preload() {
        return this.run(async () => {
            if (!this.remoteStore) {
                try {
                    const packet = await this.orm.call(SESSION, "browser_snapshot", [this.s.storeId]);
                    this.local.merge(packet);
                    await this.cacheLocal();
                } catch (error) {
                    if (!this.connectionUnavailable(error) || !this.local.data.snapshot.catalog_complete) throw error;
                }
            }
            await this.localChange(model => {
                for (const group of model.data.snapshot.groups) model.addGroup(group);
            });
        });
    }

    uploadDraft(document) { return this.run(() => this.submitLocal(false, [document.id])); }
    post() { return this.run(() => this.submitLocal(true, [this.s.document.id])); }
    postAll() { return this.run(() => this.submitLocal(true, this.local.session.documents.filter(row => row.state === "ready").map(row => row.id))); }
    retrySubmission() {
        const pending = this.local.data.legacyBrowser || this.local.data.pending;
        return this.run(() => this.submitLocal(Boolean(pending?.post), []));
    }

    async nativeSubmission(pending) {
        const result = await this.orm.call(REMOTE, "commit_browser", [], {
            store_id: this.s.storeId, payload: pending.payload, request_identity: pending.identity,
        });
        if (result.state === "blocked") {
            this.local.data.legacyBrowser = result.pending;
            await this.cacheLocal();
            this.showLocal();
            throw new Error(_t("Recover the earlier completed submission before starting another one."));
        }
        if (result.state === "rejected") {
            this.local.data.pending = null;
            this.local.data.legacyBrowser = null;
            await this.cacheLocal();
            this.showLocal();
            throw new Error(result.error || _t("The server rejected this submission. Your local drafts have been kept."));
        }
        if (result.state !== "done" || !result.value?.snapshot) throw new Error(_t("Delivery is uncertain. Retry the same upload or save request."));
        return result.value;
    }

    async remoteSubmission(pending) {
        const operation = await this.orm.call(REMOTE, "prepare", [], {
            store_id: this.s.storeId, action: pending.action || "commit_browser", payload: pending.payload, request_identity: pending.identity,
        });
        const result = await this.orm.call(REMOTE, "dispatch", [[operation]]);
        if (result.state === "rejected") {
            await this.orm.call(REMOTE, "acknowledge", [[operation]]);
            this.local.data.pending = null;
            this.local.data.legacy = null;
            await this.cacheLocal();
            this.showLocal();
            throw new Error(_t("The server rejected this submission. Your local drafts have been kept."));
        }
        if (result.state !== "done" || !result.result?.value) throw new Error(_t("Delivery is uncertain. Retry the same upload or save request."));
        return { value: result.result.value, operation };
    }

    async submitLocal(post, documents) {
        await this.flush();
        if (this.local.data.legacyBrowser) {
            const original = this.local.data.legacyBrowser;
            const value = await this.nativeSubmission(original);
            this.local.merge(value.snapshot, value.mapping, original);
            await this.cacheLocal();
            await this.orm.call(REMOTE, "acknowledge_browser", [], { store_id: this.s.storeId, request_identity: original.identity });
            this.local.data.legacyBrowser = null;
            await this.cacheLocal();
            this.showLocal();
            return;
        }
        if (this.local.data.legacy) {
            const result = await this.remoteSubmission(this.local.data.legacy);
            if (result.value.snapshot) this.local.merge(result.value.snapshot, result.value.mapping, { post: Boolean(this.local.data.legacy.payload.post), payload: this.local.data.legacy.payload });
            else this.local.merge(await this.readSnapshot(this.s.stores.find(row => row.id === this.s.storeId)));
            this.local.data.legacy = null;
            await this.cacheLocal();
            await this.orm.call(REMOTE, "acknowledge", [[result.operation]]);
            this.showLocal();
            return;
        }
        let pending = this.local.data.pending;
        if (pending && pending.post !== post) throw new Error(_t("Retry the original upload or save before starting another submission."));
        if (!pending) {
            pending = { identity: crypto.randomUUID(), post, payload: this.local.packet(post, documents) };
            this.local.data.pending = pending;
            await this.cacheLocal();
        }
        this.s.remotePending = true;
        let value, operation;
        if (this.remoteStore) ({ value, operation } = await this.remoteSubmission(pending));
        else value = await this.nativeSubmission(pending);
        this.local.merge(value.snapshot, value.mapping, pending);
        await this.cacheLocal();
        if (operation) await this.orm.call(REMOTE, "acknowledge", [[operation]]);
        else await this.orm.call(REMOTE, "acknowledge_browser", [], { store_id: this.s.storeId, request_identity: pending.identity });
        this.local.data.pending = null;
        await this.cacheLocal();
        this.showLocal();
        this.notification.add(post ? _t("Stocktaking saved to store.") : _t("The draft was uploaded without changing stock."), { type: "success" });
    }

    searchInput(event) {
        this.s.query = event.target.value;
        this.catalogRequest++;
        this.s.groups = [];
        this.s.productIndex = -1;
        this.s.more = false;
        this.lastQuery = null;
        this.autoSearch();
    }

    openAdvancedSearch() {
        if (this.s.busy || this.s.barcode || !this.editable) return;
        this.dialog.add(StocktakingAdvancedSearch, {
            filters: this.s.filters, expression: this.s.filterExpression, fields: this.local.data.snapshot.product_fields || {},
            apply: async (filters, expression) => {
                const previous = { filters: this.s.filters, filterExpression: this.s.filterExpression };
                Object.assign(this.s, { filters, filterExpression: expression });
                const applied = await this.searchProducts(false);
                if (!applied) Object.assign(this.s, previous);
                return applied;
            },
        });
    }

    async quickFilter(field, value) {
        if (this.s.busy || this.s.barcode || !this.editable) return;
        const filters = { ...this.s.filters, [field]: value };
        this.s.filters = filters;
        const { price_from: min, price_to: max } = filters;
        if ([min, max].some(price => price !== "" && (!Number.isFinite(Number(price)) || Number(price) < 0))
                || (min !== "" && max !== "" && Number(min) > Number(max))) {
            this.s.error = _t("Enter a valid price range.");
            this.s.groups = [];
            this.s.more = false;
            this.lastQuery = null;
            return;
        }
        this.s.error = "";
        await this.searchProducts(false);
    }

    productDomain(filters) {
        const domain = [...filters.custom_domain];
        if (filters.item_type !== "all") domain.push(["is_medicine", "=", filters.item_type === "medicine"]);
        for (const [key, operator] of [["price_from", ">="], ["price_to", "<="]]) {
            if (filters[key] !== "") domain.push(["default_price", operator, Number(filters[key])]);
        }
        return domain;
    }

    async findCachedStock(more = false, submit = false) {
        if (!this.local || this.s.closed) return;
        const term = this.s.query.trim().toLocaleLowerCase();
        if (!term) {
            this.s.barcodeIncomplete = false;
            this.s.groups = [];
            this.s.more = false;
            this.s.productIndex = -1;
            this.lastQuery = null;
            return true;
        }
        const domain = new Domain(this.s.barcode ? [] : this.productDomain(this.s.filters));
        const snapshot = this.local.data.snapshot;
        const barcodeComplete = snapshot.catalog_complete || snapshot.barcode_lookups?.[term]?.complete;
        this.s.barcodeIncomplete = this.s.barcode && !barcodeComplete;
        const products = this.local.data.snapshot.products || [];
        const allowed = new Set(products.filter(product => domain.contains(product)).map(product => product.id));
        let groups = this.local.groups(this.s.query, this.s.barcode ? {} : this.s.filters, this.s.barcode ? null : allowed)
            .filter(group => !this.s.barcode || !term || (group.barcodes || []).some(code => String(code).toLocaleLowerCase() === term))
            .filter(group => this.s.barcode || !this.s.filters.in_stock || group.expected > 0)
            .filter(group => this.s.barcode || !this.s.filters.any_stock || this.cardTotalBalance(group) > 0);
        const scope = this.catalogScope;
        if (scope?.storeId === this.s.storeId && scope.query === this.s.query && scope.barcode === this.s.barcode) {
            groups = groups.filter(row => scope.products.has(row.product_id));
            this.s.groups = groups;
            this.s.more = scope.more;
            this.s.productIndex = -1;
            this.lastQuery = this.s.query;
            return true;
        }
        const limit = more ? this.s.groups.length + 60 : 60;
        this.s.groups = groups.slice(0, limit);
        this.s.more = groups.length > limit;
        this.s.productIndex = -1;
        this.lastQuery = this.s.query;
        if (this.s.barcode && submit && barcodeComplete && groups.length === 1) await this.addGroup(groups[0]);
        return true;
    }

    connectionUnavailable(error) {
        return error instanceof ConnectionLostError || error instanceof ConnectionAbortedError
            || (typeof navigator !== "undefined" && navigator.onLine === false);
    }

    async findStock(more = false, submit = false) {
        if (!this.local || this.s.closed) return;
        const query = this.s.query;
        if (this.remoteStore || !this.lazyAvailable || !query.trim()) {
            if (!query.trim()) this.catalogScope = null;
            return this.findCachedStock(more, submit);
        }
        const request = ++this.catalogRequest;
        const storeId = this.s.storeId;
        const barcode = this.s.barcode;
        const current = () => request === this.catalogRequest && storeId === this.s.storeId
            && query === this.s.query && barcode === this.s.barcode && !this.closedWorkspace;
        this.s.searching = true;
        this.s.catalogOffline = false;
        try {
            const offset = more && this.catalogScope?.query === query ? this.catalogScope.next : 0;
            const packet = await this.orm.call(SESSION, "browser_catalog", [storeId], {
                query, offset, limit: 24, barcode, domain: barcode ? [] : this.productDomain(this.s.filters),
                in_stock: Boolean(this.s.filters.in_stock),
            });
            if (!current()) return false;
            this.local.mergeCatalog(packet);
            if (barcode) {
                const lookups = { ...this.local.data.snapshot.barcode_lookups,
                    [query.trim().toLocaleLowerCase()]: { complete: !packet.more } };
                this.local.data.snapshot.barcode_lookups = Object.fromEntries(Object.entries(lookups).slice(-200));
            }
            const products = new Set(more ? this.catalogScope?.products : []);
            for (const id of packet.product_ids) products.add(id);
            this.catalogScope = { storeId, query, barcode, products, more: packet.more, next: packet.next_offset };
            this.s.catalogOffline = false;
            await this.findCachedStock();
            this.cacheLocal().catch(() => {});
            clearTimeout(this.totalsTimer);
            this.totalsTimer = setTimeout(() => this.loadSearchTotals(packet.products, storeId, current), 400);
            if (barcode && submit && !packet.more && this.s.groups.length === 1) await this.addGroup(this.s.groups[0]);
            return true;
        } catch (error) {
            if (!current()) return false;
            if (!this.connectionUnavailable(error)) throw error;
            this.catalogScope = null;
            this.s.catalogOffline = true;
            return this.findCachedStock(more, submit);
        } finally {
            if (current()) this.s.searching = false;
        }
    }

    async loadSearchTotals(products, storeId, current) {
        if (!products.length || !current()) return;
        try {
            const totals = await this.orm.call("ab_sales_pos_api", "pos_local_store_totals", [], {
                product_ids: products.map(row => row.id), store_id: storeId,
            });
            if (!current()) return;
            const byId = new Map(this.local.data.snapshot.products.map(row => [row.id, row]));
            for (const product of products) {
                const target = byId.get(product.id);
                const value = totals[product.id];
                if (target) target.cached_reference_balance = Number.isFinite(value) && product.cached_uom_factor > 0
                    ? value * product.cached_uom_factor : null;
            }
            const selectedKey = this.s.groups[this.s.productIndex]?.key;
            await this.findCachedStock();
            const selectedIndex = this.s.groups.findIndex(row => row.key === selectedKey);
            if (selectedIndex >= 0) this.s.productIndex = selectedIndex;
            this.cacheLocal().catch(() => {});
        } catch {}
    }

    async searchProducts(submit = true) {
        if (submit && this.s.barcode) return this.run(() => this.findStock(false, true));
        try { return await this.findStock(); }
        catch (error) { this.s.error = error.message; return false; }
    }
    moreProducts() { return this.run(() => this.findStock(true)); }

    cardPrice(group) {
        return group.price === null ? "—" : this.formatQuantity(group.price * (group.uom_factor || 1));
    }

    cardCurrentBalance(group) {
        return this.unitQuantity(group, group.expected);
    }

    cardTotalBalance(group) {
        const product = this.catalogLookup.products.get(group.product_id);
        const balance = product?.cached_reference_balance ?? group.cached_reference_balance;
        return balance == null ? null : this.unitQuantity(group, balance);
    }

    cardHasVariants(group) {
        return (this.catalogLookup.variants.get(group.product_id) || 0) > 1;
    }

    get catalogLookup() {
        const snapshot = this.local?.data.snapshot;
        const products = snapshot?.products || [];
        const groups = snapshot?.groups || [];
        if (this.catalogSnapshot !== snapshot || this.catalogProducts !== products || this.catalogGroups !== groups
                || this.catalogProductCount !== products.length
                || this.catalogGroupCount !== groups.length) {
            const variants = new Map();
            for (const group of groups) variants.set(group.product_id, (variants.get(group.product_id) || 0) + 1);
            this.catalogSnapshot = snapshot;
            this.catalogProducts = products;
            this.catalogGroups = groups;
            this.catalogProductCount = products.length;
            this.catalogGroupCount = groups.length;
            this.catalogIndex = { products: new Map(products.map(product => [product.id, product])), variants };
        }
        return this.catalogIndex;
    }

    refreshCard() {
        return this.searchProducts(false);
    }

    openStockReport(group) {
        const rows = [];
        for (const store of this.s.stores) {
            const snapshot = this.workspaces.get(store.id)?.model.data.snapshot;
            if (!snapshot) continue;
            for (const stock of snapshot.groups.filter(row => row.product_id === group.product_id)) {
                rows.push({ key: `${store.id}/${stock.key}`, store: store.name, price: this.unitPrice(stock),
                    expiry: stock.expiry || "", unit: stock.uom || _t("Reference Units"),
                    expected: this.unitQuantity(stock, stock.expected), at: stock.loaded_at || snapshot.loaded_at });
            }
        }
        this.dialog.add(StocktakingStockReport, { product: group.product, code: String(group.code || ""), rows });
    }

    async addGroup(group) {
        if (!this.editable) return;
        const line = await this.localChange(model => model.addGroup(group));
        this.focusLine(line.id);
    }

    chooseGroup(group) { return this.run(() => this.addGroup(group)); }

    selectSearchResult(index) {
        if (!this.s.groups.length || this.s.busy || !this.editable) return;
        this.s.productIndex = Math.max(-1, Math.min(index, this.s.groups.length - 1));
        if (this.s.productIndex < 0) {
            this.search.el?.focus();
            this.search.el?.select();
            return;
        }
        const card = this.root.el?.querySelector(`[data-stocktaking-result="${this.s.productIndex}"]`);
        card?.scrollIntoView({ block: "nearest" });
        card?.querySelector(".ab_stocktaking_card_select")?.focus();
    }

    focusLine(id) {
        const index = this.s.document?.lines.findIndex(line => line.id === id) ?? -1;
        if (index >= 0) this.s.countPage = Math.floor(index / COUNT_PAGE_SIZE) + 1;
        this.s.selectedLineId = id || null;
        this.s.focusLineId = id || null;
    }

    selectLine(line, event) {
        if (!this.editable || this.s.busy || event.target.closest("input, button, select, a")) return;
        this.focusLine(line.id);
    }

    changeCount(line, event) {
        if (!this.editable) return;
        const raw = event.target.value.trim();
        try {
            this.local.changeCount(line.key, raw === "" ? null : Number((Number(raw) * (line.uom_factor || 1)).toFixed(12)));
            this.showLocal();
            this.cacheLocal().catch(() => {});
        } catch (error) {
            this.s.error = error.message;
        }
    }

    removeLine(line) {
        if (!this.editable) return;
        return this.run(async () => {
            const index = this.s.document.lines.findIndex(row => row.id === line.id);
            await this.localChange(model => model.removeLine(line.key));
            const next = this.s.document.lines[index] || this.s.document.lines[index - 1];
            this.focusLine(next?.id);
            if (!next) this.search.el?.focus();
        });
    }

    recount(line) {
        if (!this.editable) return;
        return this.run(async () => {
            if (!this.remoteStore && this.lazyAvailable && !line.catalog_only) {
                try {
                    const packet = await this.orm.call(SESSION, "browser_catalog", [this.s.storeId], { product_ids: [line.product_id] });
                    this.local.mergeCatalog(packet);
                    await this.cacheLocal();
                } catch (error) {
                    if (!this.connectionUnavailable(error)) throw error;
                    this.s.catalogOffline = true;
                }
            }
            await this.localChange(model => model.recount(line.key));
            this.focusLine(line.id);
        });
    }

    toggleBarcode(value = !this.s.barcode) {
        this.s.barcode = value;
        this.s.productIndex = -1;
        this.catalogRequest++;
        this.s.searching = false;
        if (!value) this.autoSearch();
        this.search.el?.focus();
        this.search.el?.select();
    }

    handleKey(event) {
        if (event.isComposing || this.s.closed || this.s.minimized || this.s.documentsOpen || document.body.classList.contains("modal-open")) return;
        const search = this.search.el;
        const result = event.target.matches?.(".ab_stocktaking_card_select")
            ? event.target.closest("[data-stocktaking-result]") : null;
        const key = event.key;
        let action;
        if (["F2", "F8", "F9", "F10", "F12"].includes(key)) {
            if (!event.repeat) {
                if (key === "F2") action = () => this.toggleBarcode(false);
                if (key === "F9" || key === "F12") action = () => this.toggleBarcode(true);
                if (key === "F8") action = () => this.focusLine(this.s.document?.lines[0]?.id);
            }
        } else if (event.target === search && key === "Escape") {
            action = () => this.toggleBarcode(false);
        } else if ((event.target === search || result) && ["ArrowUp", "ArrowDown"].includes(key)) {
            if (!this.s.groups.length || this.s.searching) return;
            const index = result ? Number(result.dataset.stocktakingResult) : -1;
            action = () => this.selectSearchResult(index + (key === "ArrowUp" ? -1 : 1));
        } else if (result && key === "Enter") {
            const group = this.s.groups[Number(result.dataset.stocktakingResult)];
            if (group) action = () => this.chooseGroup(group);
        } else if (key === "Enter" && event.target.matches?.(".ab_stocktaking_quantity")) {
            action = () => {
                search?.focus();
                search?.select();
            };
        } else if (event.target === search && key === "Enter") {
            action = !this.s.barcode && this.lastQuery === this.s.query && this.s.groups[this.s.productIndex]
                ? () => this.chooseGroup(this.s.groups[this.s.productIndex]) : () => this.searchProducts(true);
        } else {
            return;
        }
        event.preventDefault();
        event.stopImmediatePropagation();
        if (!this.s.busy) action?.();
    }

    centerWindow() {
        this.s.x = Math.round((window.innerWidth - this.s.w) / 2);
        this.s.y = Math.round((window.innerHeight - this.s.h) / 2);
    }

    fitWindow() {
        this.s.w = Math.min(window.innerWidth, Math.max(440, this.s.w));
        this.s.h = Math.min(window.innerHeight, Math.max(320, this.s.h));
        this.s.x = Math.max(0, Math.min(this.s.x, window.innerWidth - this.s.w));
        this.s.y = Math.max(0, Math.min(this.s.y, window.innerHeight - this.s.h));
    }

    loadLayout() {
        try {
            const layout = JSON.parse(browser.localStorage.getItem(SETTINGS));
            for (const field of ["x", "y", "w", "h"]) {
                if (Number.isFinite(layout?.[field])) this.s[field] = layout[field];
            }
            if (layout) {
                this.s.collapsed = layout.collapsed === true;
                this.s.maximized = layout.maximized === true;
            }
        } catch {}
        this.fitWindow();
    }

    saveLayout() {
        try {
            const { x, y, w, h, collapsed, maximized } = this.s;
            browser.localStorage.setItem(SETTINGS, JSON.stringify({ x, y, w, h, collapsed, maximized }));
            this.notification.add(_t("Stocktaking window layout saved."), { type: "success" });
        } catch {
            this.notification.add(_t("Could not save the stocktaking window layout."), { type: "warning" });
        }
    }

    get windowStyle() {
        const { x, y, w, h, maximized, minimized } = this.s;
        if (maximized && !minimized) return "";
        return `left:${x}px;top:${y}px;width:${w}px;${minimized ? "" : `height:${h}px;`}`;
    }

    beginPointer(event, resize = false) {
        if (this.s.maximized || event.button !== 0 || event.target.closest("button")) return;
        event.preventDefault();
        event.currentTarget.setPointerCapture(event.pointerId);
        this.pointer = { resize, id: event.pointerId, clientX: event.clientX, clientY: event.clientY,
            x: this.s.x, y: this.s.y, w: this.s.w, h: this.s.h };
    }

    movePointer(event) {
        const start = this.pointer;
        if (!start || start.id !== event.pointerId) return;
        const dx = event.clientX - start.clientX;
        const dy = event.clientY - start.clientY;
        if (start.resize) {
            this.s.w = Math.min(window.innerWidth - start.x, start.w + dx);
            this.s.h = Math.min(window.innerHeight - start.y, start.h + dy);
        } else {
            Object.assign(this.s, { x: start.x + dx, y: start.y + dy });
        }
        this.fitWindow();
    }

    endPointer() { this.pointer = null; }

    async fullscreen() {
        try {
            if (document.fullscreenElement) await document.exitFullscreen();
            else if (document.documentElement.requestFullscreen) await document.documentElement.requestFullscreen();
        } finally {
            Object.assign(this.s, { maximized: true, minimized: false });
        }
    }

    toggleMaximize() { Object.assign(this.s, { maximized: !this.s.maximized, minimized: false }); }
}

registry.category("actions").add("ab_inventory_stocktaking.workspace", StocktakingWindow);
