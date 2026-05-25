/** @odoo-module **/

import {registry} from "@web/core/registry";
import {Component, markup, onWillStart, onWillUnmount, useRef, useState} from "@odoo/owl";
import {useService} from "@web/core/utils/hooks";
import {session} from "@web/session";
import {ABMany2one} from "@ab_widgets/ab_many2one";

const CACHE_PREFIX = "ab_transfer_pos_cache_v1";
const LEGACY_CACHE_KEY = "ab_transfer_pos_cache_v1";
const DEFAULT_QTY = "1";
const SAFE_QTY_RE = /^[0-9+\-*/().\s]+$/;
const MIN_WINDOW_WIDTH = 720;
const MIN_WINDOW_HEIGHT = 520;
const TRANSFER_TYPE_OPTIONS = [
    {value: "1", label: "1 - دورة رواكد رئيسية"},
    {value: "2", label: "2 - دورة رواكد مصغرة"},
    {value: "3", label: "3 - دورة القريب من انتهاء الصلاحية"},
    {value: "4", label: "4 - اخرى"},
];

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

const generateId = (prefix) => {
    const rand = Math.random().toString(36).slice(2, 8);
    return `${prefix}_${Date.now()}_${rand}`;
};

const parseQtyExpression = (value) => {
    const raw = String(value || "").trim();
    if (!raw) {
        return 0;
    }
    if (!SAFE_QTY_RE.test(raw)) {
        const parsed = parseFloat(raw);
        return Number.isFinite(parsed) ? parsed : 0;
    }
    try {
        const result = Function(`"use strict"; return (${raw});`)();
        return Number.isFinite(result) ? result : 0;
    } catch {
        const parsed = parseFloat(raw);
        return Number.isFinite(parsed) ? parsed : 0;
    }
};

class AbTransferPosAction extends Component {
    static template = "ab_transfer.PosAction";
    static components = {ABMany2one};

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.cacheKey = `${CACHE_PREFIX}_${session.user_id || 0}`;
        const viewport = getViewportRect();
        const defaultRect = {
            left: Math.round(viewport.width * 0.05),
            top: Math.round(viewport.height * 0.05),
            width: Math.round(viewport.width * 0.9),
            height: Math.round(viewport.height * 0.9),
        };
        this.state = useState({
            loaded: false,
            defaults: {
                from_store: {id: false, name: "", code: ""},
                allowed_from_store_ids: [],
                user: {id: false, name: "", code: ""},
            },
            drafts: [],
            currentDraftId: null,
            productPicker: false,
            productResults: [],
            productQuery: "",
            loadingProducts: false,
            selectedLineId: null,
            submitting: false,
            sidebarCollapsed: true,
            posSettingsSaving: false,
            windowRect: defaultRect,
            windowMinimized: false,
            windowMaximized: true,
            windowClosed: false,
        });
        this._lastWindowRect = {...defaultRect};
        this._dragState = null;
        this._resizeState = null;
        this.searchInputRef = useRef("searchInput");
        this._productSearchTimer = null;
        this._uomFactorCache = new Map();
        this.onProductPick = this.onProductPick.bind(this);
        this.onProductSearch = this.onProductSearch.bind(this);
        this.searchProducts = this.searchProducts.bind(this);
        this.addProductFromSearch = this.addProductFromSearch.bind(this);
        this.onLineUomUpdate = this.onLineUomUpdate.bind(this);
        this.toggleSidebar = this.toggleSidebar.bind(this);
        this.savePosUiSettings = this.savePosUiSettings.bind(this);
        this.windowStyle = this.windowStyle.bind(this);
        this.onWindowDragStart = this.onWindowDragStart.bind(this);
        this.onWindowResizeStart = this.onWindowResizeStart.bind(this);
        this.toggleWindowMinimize = this.toggleWindowMinimize.bind(this);
        this.toggleWindowMaximize = this.toggleWindowMaximize.bind(this);
        this.toggleFullScreen = this.toggleFullScreen.bind(this);
        this.closeWindow = this.closeWindow.bind(this);

        this.fromStoreDomain = () => {
            const domain = [["allow_sale", "=", true]];
            const storeIds = this.state.defaults.allowed_from_store_ids || [];
            if (storeIds.length) {
                domain.push(["id", "in", storeIds]);
            }
            return domain;
        };
        this.toStoreDomain = () => [["allow_transfer", "=", true]];
        this.userDomain = () => [];
        this.deliveryEmployeeDomain = () => [];
        this.productDomain = () => [["active", "=", true]];

        onWillStart(async () => {
            await this._loadDefaults();
            this._loadCache();
            if (!this.state.drafts.length) {
                this.createNewDraft();
            } else if (!this.currentDraft) {
                this.state.currentDraftId = this.state.drafts[0].id;
            }
            await this.searchProducts((this.state.productQuery || "").trim());
            this.state.loaded = true;
        });

        onWillUnmount(() => {
            if (this._productSearchTimer) {
                clearTimeout(this._productSearchTimer);
                this._productSearchTimer = null;
            }
        });
    }

    get currentDraft() {
        return this.state.drafts.find((draft) => draft.id === this.state.currentDraftId) || null;
    }

    get selectedLine() {
        const draft = this.currentDraft;
        if (!draft) {
            return null;
        }
        return draft.lines.find((line) => line.id === this.state.selectedLineId) || draft.lines[0] || null;
    }

    get transferTypeOptions() {
        return TRANSFER_TYPE_OPTIONS;
    }

    lineUomValue(line) {
        if (!line?.uom_id) {
            return false;
        }
        return {
            id: line.uom_id,
            display_name: line.uom_name || "",
        };
    }

    async _getUomFactor(uomId) {
        const id = parseInt(uomId, 10);
        if (!Number.isFinite(id) || id <= 0) {
            return 0;
        }
        if (this._uomFactorCache.has(id)) {
            return this._uomFactorCache.get(id) || 0;
        }
        try {
            const [uom] = await this.orm.read("ab_product_uom", [id], ["factor"]);
            const factor = parseFloat(uom?.factor || 0) || 0;
            if (factor > 0) {
                this._uomFactorCache.set(id, factor);
            }
            return factor;
        } catch {
            return 0;
        }
    }

    async _loadDefaults() {
        try {
            this.state.defaults = await this.orm.call("ab_transfer_pos_api", "pos_defaults", [], {});
        } catch {
            this.state.defaults = {
                from_store: {id: false, name: "", code: ""},
                allowed_from_store_ids: [],
                user: {id: false, name: "", code: ""},
            };
        }
    }

    _loadCache() {
        try {
            const raw = window.localStorage.getItem(this.cacheKey) || window.localStorage.getItem(LEGACY_CACHE_KEY);
            if (!raw) {
                return;
            }
            const payload = JSON.parse(raw);
            const drafts = Array.isArray(payload) ? payload : Array.isArray(payload?.drafts) ? payload.drafts : [];
            const user = this.state.defaults.user || {};
            const defaultStore = this.state.defaults.from_store || {};
            const allowedStoreIds = this.state.defaults.allowed_from_store_ids || [];
            this.state.drafts = drafts.map((draft) => ({
                ...draft,
                header: {
                    ...(draft.header || {}),
                    ...(
                        allowedStoreIds.length
                        && draft.header?.from_store_id
                        && !allowedStoreIds.includes(parseInt(draft.header.from_store_id, 10))
                            ? {
                                from_store_id: defaultStore.id || false,
                                from_store_name: defaultStore.name || "",
                            }
                            : {}
                    ),
                    user_id: user.id || false,
                    user_name: user.name || "",
                    employee_delivery_id: false,
                    employee_delivery_name: "",
                    transfer_type: draft.header?.transfer_type || draft.header?.notes_type || "",
                    notes: draft.header?.notes || "",
                },
            }));
            this.state.currentDraftId = this.state.drafts[0]?.id || null;
        } catch {
            this.state.drafts = [];
            this.state.currentDraftId = null;
        }
    }

    _saveCache() {
        window.localStorage.setItem(this.cacheKey, JSON.stringify(this.state.drafts || []));
    }

    _defaultHeader() {
        const fromStore = this.state.defaults.from_store || {};
        const user = this.state.defaults.user || {};
        return {
            from_store_id: fromStore.id || false,
            from_store_name: fromStore.name || "",
            to_store_id: false,
            to_store_name: "",
            user_id: user.id || false,
            user_name: user.name || "",
            employee_delivery_id: false,
            employee_delivery_name: "",
            transfer_type: "",
            notes: "",
        };
    }

    _recomputeDraft(draft) {
        if (!draft) {
            return;
        }
        draft.lines.forEach((line) => {
            line.qty = parseQtyExpression(line.qty_str);
        });
        draft.summary = {
            items_count: draft.lines.length,
            total_qty: draft.lines.reduce((sum, line) => sum + (line.qty || 0), 0),
            total_sell_price: draft.lines.reduce(
                (sum, line) => sum + ((line.qty || 0) * (parseFloat(line.sell_price || 0) || 0)),
                0
            ),
            total_cost: draft.lines.reduce(
                (sum, line) => sum + ((line.qty || 0) * (parseFloat(line.cost || 0) || 0)),
                0
            ),
        };
        draft.updated_at = new Date().toISOString();
    }

    _touchCurrentDraft() {
        const draft = this.currentDraft;
        if (!draft) {
            return;
        }
        this._recomputeDraft(draft);
        this.state.drafts = [...this.state.drafts];
        this._saveCache();
    }

    _createNewDraft() {
        const draft = {
            id: generateId("transfer"),
            local_number: `TR-${new Date().toISOString().slice(11, 19).replace(/:/g, "")}`,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            header: this._defaultHeader(),
            lines: [],
            summary: {
                items_count: 0,
                total_qty: 0,
                total_sell_price: 0,
                total_cost: 0,
            },
        };
        this.state.drafts = [draft, ...this.state.drafts];
        this.state.currentDraftId = draft.id;
        this.state.selectedLineId = null;
        this.state.productPicker = false;
        if (this.state.loaded) {
            this.searchProducts((this.state.productQuery || "").trim());
        }
        this._saveCache();
    }

    createNewDraft() {
        this._createNewDraft();
    }

    selectDraft(draftId) {
        this.state.currentDraftId = draftId;
        const draft = this.currentDraft;
        this.state.selectedLineId = draft?.lines[0]?.id || null;
        this.state.productPicker = false;
        this.searchProducts((this.state.productQuery || "").trim());
        this._saveCache();
    }

    removeCurrentDraft() {
        if (!this.currentDraft) {
            return;
        }
        this.state.drafts = this.state.drafts.filter((draft) => draft.id !== this.currentDraft.id);
        this.state.currentDraftId = this.state.drafts[0]?.id || null;
        this.state.selectedLineId = this.currentDraft?.lines[0]?.id || null;
        if (!this.state.drafts.length) {
            this._createNewDraft();
            return;
        }
        this._saveCache();
    }

    replaceCurrentDraftWithNew() {
        if (this.currentDraft) {
            this.state.drafts = this.state.drafts.filter((draft) => draft.id !== this.currentDraft.id);
        }
        this._createNewDraft();
    }

    updateHeaderField(field, value, labelField = null) {
        if (field === "user_id") {
            return;
        }
        const draft = this.currentDraft;
        if (!draft) {
            return;
        }
        const normalized = this._normalizeMany2oneValue(value);
        draft.header[field] = normalized.id || false;
        if (labelField) {
            draft.header[labelField] = normalized.display_name || "";
        }
        if (field === "from_store_id") {
            draft.lines = [];
            this.state.selectedLineId = null;
            this.state.productPicker = false;
            this.searchProducts((this.state.productQuery || "").trim());
        }
        this._touchCurrentDraft();
    }

    _normalizeMany2oneValue(value) {
        if (!value) {
            return {id: false, display_name: ""};
        }
        if (Array.isArray(value)) {
            const first = value[0];
            if (first && typeof first === "object") {
                return this._normalizeMany2oneValue(first);
            }
            return {
                id: first || false,
                display_name: value[1] || "",
            };
        }
        if (typeof value === "object") {
            return {
                id: value.id || value.resId || false,
                display_name: value.display_name || value.displayName || value.name || "",
            };
        }
        return {id: false, display_name: ""};
    }

    onNotesInput(ev) {
        const draft = this.currentDraft;
        if (!draft) {
            return;
        }
        draft.header.notes = ev.target.value || "";
        this._touchCurrentDraft();
    }

    onTransferTypeChange(ev) {
        const draft = this.currentDraft;
        if (!draft) {
            return;
        }
        draft.header.transfer_type = ev.target.value || "";
        this._touchCurrentDraft();
    }

    async onLineUomUpdate(line, value) {
        if (!line) {
            return;
        }
        const normalized = this._normalizeMany2oneValue(value);
        if (!normalized.id) {
            line.uom_id = false;
            line.uom_name = "";
            line.uom_factor = 0;
        } else {
            line.uom_id = normalized.id;
            line.uom_name = normalized.display_name || "";
            line.uom_factor = await this._getUomFactor(line.uom_id);
        }
        this._touchCurrentDraft();
    }

    lineQtyInStockUom(line) {
        const qty = Number.isFinite(line?.qty) ? line.qty : parseFloat(line?.qty || 0) || 0;
        const factor = Number.isFinite(line?.uom_factor)
            ? line.uom_factor
            : parseFloat(line?.uom_factor || 0) || 0;
        return qty * (factor > 0 ? factor : 1);
    }

    async onProductPick(value) {
        this.state.productPicker = value && value.id ? value : false;
        if (!value?.id) {
            return;
        }
        await this.addProduct(value.id);
        this.state.productPicker = false;
    }

    toggleSidebar() {
        this.state.sidebarCollapsed = !this.state.sidebarCollapsed;
    }

    async savePosUiSettings() {
        this.state.posSettingsSaving = true;
        try {
            this._saveCache();
            this.notification.add("Transfer POS settings saved.", {type: "success"});
        } finally {
            this.state.posSettingsSaving = false;
        }
    }

    onProductSearch(ev) {
        this.state.productQuery = ev.target.value || "";
        if (this._productSearchTimer) {
            clearTimeout(this._productSearchTimer);
        }
        const query = this.state.productQuery.trim();
        this._productSearchTimer = setTimeout(async () => {
            await this.searchProducts(query);
        }, 200);
    }

    async searchProducts(query) {
        const draft = this.currentDraft;
        if (!draft) {
            this.state.productResults = [];
            return;
        }
        this.state.loadingProducts = true;
        try {
            const results = await this.orm.call("ab_transfer_pos_api", "pos_product_search", [], {
                search: query || "",
                from_store_id: draft.header.from_store_id || false,
                limit: 24,
            });
            this.state.productResults = Array.isArray(results) ? results : [];
        } catch (err) {
            this.state.productResults = [];
            this.notification.add(err?.message || "Failed to search products.", {type: "danger"});
        } finally {
            this.state.loadingProducts = false;
        }
    }

    async addProductFromSearch(product) {
        if (!product?.id) {
            return;
        }
        await this.addProduct(product.id);
        if (this.searchInputRef.el) {
            this.searchInputRef.el.focus();
        }
    }

    async addProduct(productId) {
        const draft = this.currentDraft;
        if (!draft?.header.from_store_id || !productId) {
            if (!draft?.header.from_store_id) {
                this.notification.add("Select a source store first.", {type: "warning"});
            }
            return;
        }
        try {
            const details = await this.orm.call("ab_transfer_pos_api", "pos_product_details", [], {
                from_store_id: draft.header.from_store_id,
                product_id: productId,
            });
            const inventoryRows = Array.isArray(details?.inventory_rows) ? details.inventory_rows : [];
            const line = {
                id: generateId("line"),
                product_id: details.product_id || productId,
                product_name: details.product_name || "",
                product_code: details.product_code || "",
                qty_str: DEFAULT_QTY,
                qty: 1,
                class_id: details.class_id || parseInt(inventoryRows[0]?.source_id || 0, 10) || 0,
                expiry_date: details.expiry_date || String(inventoryRows[0]?.exp_date || "").split(" ")[0],
                uom_id: details.uom_id || false,
                uom_name: details.uom_name || "",
                uom_category_id: details.uom_category_id || false,
                uom_factor: parseFloat(details.uom_factor || 0) || 0,
                default_uom_id: details.default_uom_id || details.uom_id || false,
                default_uom_factor: parseFloat(details.default_uom_factor || details.uom_factor || 0) || 1,
                sell_price: parseFloat(details.sell_price || 0) || 0,
                cost: parseFloat(details.cost || 0) || 0,
                purchase_price: parseFloat(details.purchase_price || 0) || 0,
                tax_value: parseFloat(details.tax_value || 0) || 0,
                balance: parseFloat(details.balance || 0) || 0,
                inventory_rows: inventoryRows,
                inventory_table_html: details.inventory_table_html || "",
            };
            draft.lines = [line, ...draft.lines];
            this.state.selectedLineId = line.id;
            this._touchCurrentDraft();
        } catch (err) {
            this.notification.add(err?.message || "Failed to load product details.", {type: "danger"});
        }
    }

    selectLine(lineId) {
        this.state.selectedLineId = lineId;
    }

    removeLine(lineId) {
        const draft = this.currentDraft;
        if (!draft) {
            return;
        }
        draft.lines = draft.lines.filter((line) => line.id !== lineId);
        this.state.selectedLineId = draft.lines[0]?.id || null;
        this._touchCurrentDraft();
    }

    onQtyInput(line, ev) {
        line.qty_str = ev.target.value || "";
        line.qty = parseQtyExpression(line.qty_str);
        this._touchCurrentDraft();
    }

    onSourceChange(line, ev) {
        const index = parseInt(ev.target.value || 0, 10) || 0;
        const selected = Array.isArray(line.inventory_rows) ? line.inventory_rows[index] : null;
        if (!selected) {
            return;
        }
        line.class_id = parseInt(selected.source_id || 0, 10) || 0;
        line.expiry_date = String(selected.exp_date || "").split(" ")[0];
        line.sell_price = parseFloat(selected.price || 0) || 0;
        line.cost = parseFloat(selected.cost || 0) || 0;
        line.purchase_price = parseFloat(selected.pharm_price || 0) || 0;
        line.tax_value = parseFloat(selected.sell_tax || 0) || 0;
        this._touchCurrentDraft();
    }

    sourceIndex(line) {
        if (!Array.isArray(line?.inventory_rows)) {
            return 0;
        }
        const index = line.inventory_rows.findIndex((row) => {
            return parseInt(row.source_id || 0, 10) === parseInt(line.class_id || 0, 10);
        });
        return index >= 0 ? index : 0;
    }

    sourceLabel(row, index) {
        const exp = String(row?.exp_date || "").split(" ")[0] || "-";
        const qty = this.formatQty(row?.qty || 0);
        const price = this.formatQty(row?.price || 0);
        return `#${row?.source_id || 0} | Qty ${qty} | Price ${price}`;
    }

    async submitCurrentDraft() {
        const draft = this.currentDraft;
        if (!draft || this.state.submitting) {
            return;
        }
        if (!draft.header.from_store_id) {
            this.notification.add("Source store is required.", {type: "warning"});
            return;
        }
        if (!draft.header.to_store_id) {
            this.notification.add("Destination store is required.", {type: "warning"});
            return;
        }
        if (!draft.header.user_id) {
            this.notification.add("User is required.", {type: "warning"});
            return;
        }
        if (!draft.header.transfer_type) {
            this.notification.add("Transfer type is required.", {type: "warning"});
            return;
        }
        if (!draft.lines.length) {
            this.notification.add("Add at least one product.", {type: "warning"});
            return;
        }

        this.state.submitting = true;
        try {
            const result = await this.orm.call("ab_transfer_pos_api", "pos_submit", [], {
                header: {
                    from_store_id: draft.header.from_store_id,
                    to_store_id: draft.header.to_store_id,
                    user_id: draft.header.user_id,
                    transfer_type: draft.header.transfer_type || "",
                    notes: draft.header.notes || "",
                },
                lines: draft.lines.map((line) => ({
                    product_id: line.product_id,
                    class_id: line.class_id,
                    qty: line.qty || parseQtyExpression(line.qty_str),
                    expiry_date: line.expiry_date,
                    uom_id: line.uom_id || false,
                })),
            });
            this.notification.add("Transfer submitted successfully.", {type: "success"});
            this.replaceCurrentDraftWithNew();
            if (result?.type) {
                this.action.doAction(result);
            }
        } catch (err) {
            const message = err?.data?.message || err?.message || "Transfer submit failed.";
            this.notification.add(message, {type: "danger"});
        } finally {
            this.state.submitting = false;
        }
    }

    openHeaderList() {
        this.action.doAction("ab_transfer.ab_transfer_header_action");
    }

    renderHtml(value) {
        return markup(value || "");
    }

    formatQty(value) {
        const parsed = parseFloat(value || 0);
        if (!Number.isFinite(parsed)) {
            return "0";
        }
        return parsed.toFixed(3).replace(/(?:\.0+|(\.\d*?)0+)$/, "$1");
    }

    formatPrice(value) {
        const parsed = parseFloat(value || 0);
        if (!Number.isFinite(parsed)) {
            return "0.00";
        }
        return parsed.toFixed(2);
    }

    productLabel(product) {
        return product?.name || product?.product_card_name || `${product?.code || ""}`.trim() || `#${product?.id}`;
    }

    formatDateTime(value) {
        if (!value) {
            return "-";
        }
        try {
            return new Date(value).toLocaleString();
        } catch {
            return value;
        }
    }

    lineSourceQty(line) {
        const rows = Array.isArray(line?.inventory_rows) ? line.inventory_rows : [];
        const row = rows[this.sourceIndex(line)] || rows[0] || null;
        if (!row) {
            return "0";
        }
        const factor = Number.isFinite(line?.uom_factor)
            ? line.uom_factor
            : parseFloat(line?.uom_factor || 0) || 0;
        const qty = parseFloat(row.qty_in_small_unit ?? row.qty ?? 0) || 0;
        return this.formatQty(factor > 0 ? qty / factor : qty);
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
            this.notification.add("Fullscreen not available.", {type: "warning"});
        }
    }

    closeWindow() {
        try {
            this.action.doAction({type: "ir.actions.act_window_close"});
        } finally {
            this.state.windowClosed = true;
        }
    }

    onWindowDragStart(ev) {
        if (this.state.windowMaximized) {
            return;
        }
        if (ev.target?.closest?.(".o_ab_sales_pos_window_controls")) {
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
}

registry.category("actions").add("ab_transfer.pos", AbTransferPosAction);
