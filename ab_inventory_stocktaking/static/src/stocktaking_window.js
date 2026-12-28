/** @odoo-module **/
import { Component, onWillStart, useExternalListener, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { session } from "@web/session";
import { user } from "@web/core/user";

const SESSION = "ab_stocktaking_session";
const DOCUMENT = "ab_stocktaking_document";
const REMOTE = "ab_stocktaking_remote_operation";
const SETTINGS = "ab_inventory_stocktaking.window.v1";

export class StocktakingWindow extends Component {
    static template = "ab_inventory_stocktaking.StocktakingWindow";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.action = useService("action");
        this.root = useRef("window");
        this.search = useRef("productSearch");
        this.storePicker = useRef("storePicker");
        this.s = useState({
            stores: [], storeId: 0, storeQuery: "", storePickerOpen: false, recentStoreIds: [], sessions: [], sessionId: 0, documents: [], document: null,
            groups: [], more: false, query: "", productIndex: 0, barcode: false,
            busy: false, error: "", canPost: false, remotePending: false, sessionRevision: false,
            minimized: false, maximized: true, closed: false,
            collapsed: true, x: 0, y: 0, w: 1150, h: 720,
        });
        this.centerWindow();
        this.loadLayout();
        useExternalListener(window, "resize", () => this.fitWindow());
        useExternalListener(window, "keydown", this.handleKey, { capture: true });
        useExternalListener(window, "pointerdown", (event) => {
            if (!this.storePicker.el?.contains(event.target)) this.closeStorePicker();
        });
        onWillStart(() => this.run(async () => {
            const access = await this.orm.call(SESSION, "workspace", []);
            this.s.stores = access.stores;
            this.s.canPost = access.can_post;
            this.loadRecentStores();
            if (access.stores.length) await this.changeStore(this.s.recentStoreIds[0] || access.stores[0].id);
        }));
    }

    async run(task, recover = true) {
        if (this.s.busy) return;
        this.s.busy = true;
        this.s.error = "";
        try {
            if (recover && await this.recoverRemote()) {
                await this.refresh();
                return;
            }
            await task();
        } catch (error) {
            this.s.error = error.data?.message || error.message || _t("The stocktaking operation failed.");
        } finally {
            this.s.busy = false;
        }
    }

    get editable() { return this.s.document?.state === "draft" && !this.s.remotePending; }
    get dirty() { return JSON.stringify(this.s.document?.lines) !== this.savedLines; }
    get sessionName() { return this.s.sessions.find(row => row.id === this.s.sessionId)?.name || ""; }

    get countProgress() {
        const lines = this.s.document?.lines || [];
        const counted = lines.filter(line => line.counted !== null && line.counted !== undefined).length;
        return { total: lines.length, counted, remaining: lines.length - counted };
    }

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

    remotePayload(method, args, kwargs) {
        if (method === "workspace") return { session_id: kwargs.session_id || false };
        if (method === "start_session") return {};
        if (method === "new_document") return { session_id: args[0][0], correction_id: kwargs.correction_id || false };
        const payload = { document_id: args[0][0] };
        if (method === "catalog") return { ...payload, query: kwargs.query || "", offset: kwargs.offset || 0, limit: kwargs.limit || 60 };
        payload.revision = this.s.document.revision;
        if (method === "save_draft") payload.counts = args[1];
        if (method === "add_group") Object.assign(payload, { product_id: args[1], group_key: args[2] });
        if (method === "recount_group") payload.line_id = args[1];
        if (method === "save_all_to_store") payload.session_revision = this.s.sessionRevision;
        return payload;
    }

    unwrapRemote(result) {
        if (!result || !("value" in result)) throw new Error(_t("The remote stocktaking acknowledgment is invalid."));
        this.s.sessionRevision = result.session_revision;
        if (result.session_id) this.s.sessionId = result.session_id;
        return result.value;
    }

    async finishRemote(pending) {
        let operationId;
        try {
            operationId = await this.orm.call(REMOTE, "prepare", [], {
                store_id: this.s.storeId, action: pending.action, payload: pending.payload, request_identity: pending.identity,
            });
        } catch (error) {
            const original = await this.orm.call(REMOTE, "pending", [], { store_id: this.s.storeId });
            if (original) browser.localStorage.setItem(this.remoteKey, JSON.stringify(original));
            else browser.localStorage.removeItem(this.remoteKey);
            this.s.remotePending = Boolean(original);
            throw error;
        }
        const result = await this.orm.call(REMOTE, "dispatch", [[operationId]]);
        if (result.state === "done") {
            const value = this.unwrapRemote(result.result);
            await this.orm.call(REMOTE, "acknowledge", [[operationId]]);
            browser.localStorage.removeItem(this.remoteKey);
            this.s.remotePending = false;
            return value;
        }
        if (result.state === "rejected") {
            browser.localStorage.removeItem(this.remoteKey);
            this.s.remotePending = false;
            throw new Error(_t("The remote stocktaking request was rejected. Refresh before continuing."));
        }
        this.s.remotePending = true;
        throw new Error(_t("The remote request is pending. Use the screen again to check the same request."));
    }

    async recoverRemote() {
        if (!this.remoteStore) return false;
        const original = await this.orm.call(REMOTE, "pending", [], { store_id: this.s.storeId });
        if (original) browser.localStorage.setItem(this.remoteKey, JSON.stringify(original));
        const raw = browser.localStorage.getItem(this.remoteKey);
        if (!raw) return false;
        const pending = JSON.parse(raw);
        const value = await this.finishRemote(pending);
        if (pending.action === "new_document" && value?.id) this.recoveredDocument = value.id;
        return true;
    }

    async call(model, method, args, kwargs = {}) {
        if (!this.remoteStore) return this.orm.call(model, method, args, kwargs);
        const payload = this.remotePayload(method, args, kwargs);
        if (["workspace", "catalog"].includes(method)) {
            const result = await this.orm.call(REMOTE, "read_remote", [], { store_id: this.s.storeId, action: method, payload });
            return this.unwrapRemote(result);
        }
        const previous = browser.localStorage.getItem(this.remoteKey);
        let pending = previous ? JSON.parse(previous) : null;
        if (pending && (pending.action !== method || JSON.stringify(pending.payload) !== JSON.stringify(payload))) {
            throw new Error(_t("Resolve the pending remote request before changing this store."));
        }
        if (!pending) {
            pending = { identity: crypto.randomUUID(), action: method, payload };
            browser.localStorage.setItem(this.remoteKey, JSON.stringify(pending));
        }
        this.s.remotePending = true;
        return this.finishRemote(pending);
    }

    statusLabel(value) {
        return ({ draft: _t("Draft"), ready: _t("Ready"), posted: _t("Posted"),
            queued: _t("Queued"), synced: _t("Synced"), attention: _t("Needs Attention") })[value] || "";
    }

    setDocument(document) {
        this.s.document = document;
        this.savedLines = JSON.stringify(document?.lines);
        this.s.groups = [];
    }

    async flush() {
        if (this.editable && this.dirty) await this.persist();
    }

    closeWindow() {
        return this.run(async () => {
            await this.flush();
            await this.action.doAction({ type: "ir.actions.act_window_close" });
            this.s.closed = true;
        }, false);
    }

    async changeStore(value) {
        if (!this.s.stores.some(store => store.id === Number(value))) return;
        await this.flush();
        this.s.storeId = Number(value);
        this.s.sessionId = 0;
        this.s.remotePending = false;
        await this.refresh();
        this.closeStorePicker();
        this.rememberStore();
    }

    async refresh(selectId = null) {
        await this.recoverRemote();
        const result = await this.call(SESSION, "workspace", [], {
            store_id: this.s.storeId, session_id: this.s.sessionId || false,
        });
        Object.assign(this.s, { sessions: result.sessions, sessionId: result.session_id, canPost: result.can_post,
            documents: result.documents });
        selectId = selectId || this.recoveredDocument;
        this.recoveredDocument = null;
        this.setDocument(result.documents.find(row => row.id === selectId)
            || result.documents[result.documents.length - 1] || null);
    }

    changeSession(value) {
        return this.run(async () => {
            await this.flush();
            this.s.sessionId = Number(value);
            await this.refresh();
        });
    }

    newSession() {
        return this.run(async () => {
            await this.flush();
            this.s.sessionId = await this.call(SESSION, "start_session", [this.s.storeId]);
            await this.createDocument();
        });
    }

    async createDocument(correction = false) {
        if (!this.s.sessionId) {
            this.s.sessionId = await this.call(SESSION, "start_session", [this.s.storeId]);
        }
        const document = await this.call(SESSION, "new_document", [[this.s.sessionId]], { correction_id: correction });
        await this.refresh(document.id);
        this.search.el?.focus();
    }

    newDocument() { return this.run(async () => { await this.flush(); await this.createDocument(); }); }
    correct() { return this.run(() => this.createDocument(this.s.document.id)); }

    selectDocument(document) {
        return this.run(async () => {
            await this.flush();
            await this.refresh(document.id);
        });
    }

    async persist() {
        const document = await this.call(DOCUMENT, "save_draft", [[this.s.document.id],
            this.s.document.lines.map(line => ({ id: line.id, counted: line.counted }))]);
        this.setDocument(document);
        const index = this.s.documents.findIndex(row => row.id === document.id);
        if (index >= 0) this.s.documents[index] = document;
    }

    saveDraft() { return this.run(() => this.persist()); }

    async execute(method) {
        await this.flush();
        const id = this.s.document.id;
        await this.call(DOCUMENT, method, [[id]]);
        await this.refresh(id);
    }

    ready() { return this.run(() => this.execute("mark_ready")); }
    post() { return this.run(() => this.execute("save_to_store")); }
    postAll() { return this.run(() => this.execute("save_all_to_store")); }
    retry() { return this.run(() => this.execute("retry_delivery")); }
    reopen() { return this.run(() => this.execute("reopen_for_recount")); }

    preload() {
        return this.run(async () => {
            await this.flush();
            this.setDocument(await this.call(DOCUMENT, "preload", [[this.s.document.id]]));
        });
    }

    searchInput(event) { this.s.query = event.target.value; }

    async findStock(more = false) {
        if (!this.s.document) return;
        const result = await this.call(DOCUMENT, "catalog", [[this.s.document.id]], {
            query: this.s.query, offset: more ? this.s.groups.length : 0,
        });
        this.s.groups = more ? [...this.s.groups, ...result.groups] : result.groups;
        this.lastQuery = this.s.query;
        this.s.more = result.more;
        this.s.productIndex = 0;
        if (this.s.barcode && !more && result.groups.length === 1) await this.addGroup(result.groups[0]);
    }

    searchProducts() { return this.run(() => this.findStock()); }
    moreProducts() { return this.run(() => this.findStock(true)); }

    async addGroup(group) {
        if (!this.editable) return;
        const existing = this.s.document.lines.find(line => line.key === group.key);
        if (existing) {
            this.focusLine(existing.id);
            return;
        }
        await this.flush();
        const document = await this.call(DOCUMENT, "add_group", [[this.s.document.id], group.product_id, group.key]);
        this.setDocument(document);
        requestAnimationFrame(() => this.focusLine(document.lines.find(line => line.key === group.key).id));
    }

    chooseGroup(group) { return this.run(() => this.addGroup(group)); }

    focusLine(id) {
        const input = this.root.el?.querySelector(`[data-count-line="${id}"] input`);
        input?.focus();
        input?.select();
    }

    changeCount(line, event) {
        const raw = event.target.value.trim();
        const value = raw === "" ? null : Number(raw);
        if (value !== null && (!Number.isFinite(value) || value < 0)) {
            this.s.error = _t("Enter a nonnegative counted quantity.");
            return;
        }
        line.counted = value;
        line.difference = value === null ? 0 : value - line.expected;
    }

    recount(line) {
        return this.run(async () => {
            await this.flush();
            this.setDocument(await this.call(DOCUMENT, "recount_group", [[this.s.document.id], line.id]));
            requestAnimationFrame(() => this.focusLine(line.id));
        });
    }

    toggleBarcode(value = !this.s.barcode) {
        this.s.barcode = value;
        this.search.el?.focus();
        this.search.el?.select();
    }

    handleKey(event) {
        if (event.isComposing || this.s.closed || this.s.minimized || document.body.classList.contains("modal-open")) return;
        const search = this.search.el;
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
        } else if (event.target === search && ["ArrowUp", "ArrowDown"].includes(key)) {
            action = () => {
                this.s.productIndex = Math.max(0, Math.min(this.s.groups.length - 1,
                    this.s.productIndex + (key === "ArrowUp" ? -1 : 1)));
                this.root.el?.querySelector(`[data-stocktaking-result="${this.s.productIndex}"]`)?.scrollIntoView({ block: "nearest" });
            };
        } else if (event.target === search && key === "Enter") {
            action = !this.s.barcode && this.lastQuery === this.s.query && this.s.groups[this.s.productIndex]
                ? () => this.chooseGroup(this.s.groups[this.s.productIndex]) : () => this.searchProducts();
        } else if (key === "Enter" && event.target.closest?.(".ab_stocktaking_result")) {
            action = () => this.chooseGroup(this.s.groups[this.s.productIndex]);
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
