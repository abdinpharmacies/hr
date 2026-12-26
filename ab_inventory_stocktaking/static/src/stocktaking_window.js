/** @odoo-module **/
import { Component, onWillStart, useExternalListener, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";

const SESSION = "ab_stocktaking_session";
const DOCUMENT = "ab_stocktaking_document";
const SETTINGS = "ab_inventory_stocktaking.window.v1";

export class StocktakingWindow extends Component {
    static template = "ab_inventory_stocktaking.StocktakingWindow";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.root = useRef("window");
        this.search = useRef("productSearch");
        this.s = useState({
            stores: [], storeId: 0, sessions: [], sessionId: 0, documents: [], document: null,
            groups: [], more: false, query: "", productIndex: 0, barcode: false,
            busy: false, error: "", canPost: false, minimized: false, maximized: true,
            collapsed: false, x: 0, y: 0, w: 1150, h: 720,
        });
        this.centerWindow();
        this.loadLayout();
        useExternalListener(window, "resize", () => this.fitWindow());
        useExternalListener(window, "keydown", this.handleKey, { capture: true });
        onWillStart(() => this.run(async () => {
            const access = await this.orm.call(SESSION, "workspace", []);
            this.s.stores = access.stores;
            this.s.canPost = access.can_post;
            if (access.stores.length) await this.changeStore(access.stores[0].id);
        }));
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

    get editable() { return this.s.document?.state === "draft"; }
    get dirty() { return JSON.stringify(this.s.document?.lines) !== this.savedLines; }
    get sessionName() { return this.s.sessions.find(row => row.id === this.s.sessionId)?.name || ""; }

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

    async changeStore(value) {
        await this.flush();
        this.s.storeId = Number(value);
        this.s.sessionId = 0;
        await this.refresh();
    }

    async refresh(selectId = null) {
        const result = await this.orm.call(SESSION, "workspace", [], {
            store_id: this.s.storeId, session_id: this.s.sessionId || false,
        });
        Object.assign(this.s, { sessions: result.sessions, sessionId: result.session_id,
            documents: result.documents });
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
            this.s.sessionId = await this.orm.call(SESSION, "start_session", [this.s.storeId]);
            await this.createDocument();
        });
    }

    async createDocument(correction = false) {
        if (!this.s.sessionId) {
            this.s.sessionId = await this.orm.call(SESSION, "start_session", [this.s.storeId]);
        }
        const document = await this.orm.call(SESSION, "new_document", [[this.s.sessionId]], { correction_id: correction });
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
        const document = await this.orm.call(DOCUMENT, "save_draft", [[this.s.document.id],
            this.s.document.lines.map(line => ({ id: line.id, counted: line.counted }))]);
        this.setDocument(document);
        const index = this.s.documents.findIndex(row => row.id === document.id);
        if (index >= 0) this.s.documents[index] = document;
    }

    saveDraft() { return this.run(() => this.persist()); }

    async execute(method) {
        await this.flush();
        const id = this.s.document.id;
        await this.orm.call(DOCUMENT, method, [[id]]);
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
            this.setDocument(await this.orm.call(DOCUMENT, "preload", [[this.s.document.id]]));
        });
    }

    searchInput(event) { this.s.query = event.target.value; }

    async findStock(more = false) {
        if (!this.s.document) return;
        const result = await this.orm.call(DOCUMENT, "catalog", [[this.s.document.id]], {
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
        const document = await this.orm.call(DOCUMENT, "add_group", [[this.s.document.id], group.product_id, group.key]);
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
            this.setDocument(await this.orm.call(DOCUMENT, "recount_group", [[this.s.document.id], line.id]));
            requestAnimationFrame(() => this.focusLine(line.id));
        });
    }

    toggleBarcode(value = !this.s.barcode) {
        this.s.barcode = value;
        this.search.el?.focus();
        this.search.el?.select();
    }

    handleKey(event) {
        if (event.isComposing || this.s.minimized || document.body.classList.contains("modal-open")) return;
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
