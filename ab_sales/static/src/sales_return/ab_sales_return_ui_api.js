/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { evaluateExpr } from "@web/core/py_js/py";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useExternalListener, useState } from "@odoo/owl";

const DRAFT_PREFIX = "ab_sales_return_draft_v1:";

function parseQty(text) {
    const value = String(text || "0").trim() || "0";
    if (value.length > 48 || !/^[0-9.()+*/\s-]+$/.test(value) || /\*\*|\/\//.test(value)) {
        return NaN;
    }
    try {
        const qty = evaluateExpr(value);
        return typeof qty === "number" && Number.isFinite(qty) && Math.abs(qty) <= 1e12
            ? Math.sign(qty) * Math.round(Math.abs(qty) * 1e4) / 1e4 : NaN;
    } catch {
        return NaN;
    }
}

class AbSalesReturnUiApiAction extends Component {
    static template = "ab_sales.AbSalesReturnUiApiAction";
    static target = "new";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        const params = this.props.action?.params || {};
        this.saleHeaderId = params.sale_header_id || null;
        this.returnHeaderId = this.saleHeaderId ? null : params.return_header_id || this.props.action?.context?.active_id;
        this.state = useState({ loading: true, busy: false, record: null, draft: null });
        useExternalListener(window, "focus", () => {
            if (!this.state.busy && !this.state.loading && this.state.record) this.load();
        });
        onWillStart(() => this.load());
    }

    _callReturn(method, params) {
        return this.orm.call("ab_sales_return_ui_api", method, [], params);
    }

    _messageFromError(error, fallback) {
        const args = error?.data?.arguments;
        return [error?.data?.message, Array.isArray(args) ? args[0] : null, error?.message].find(
            (value) => typeof value === "string" && value.trim()
        ) || fallback;
    }

    async load({ reportError = true } = {}) {
        if (this._loadPromise) return this._loadPromise;
        this.state.loading = true;
        this._loadPromise = this._loadRecord(reportError).finally(() => {
            this.state.loading = false;
            this._loadPromise = null;
        });
        return this._loadPromise;
    }

    async _loadRecord(reportError) {
        try {
            if (this.returnHeaderId) {
                this.state.record = await this._callReturn("get_state", { return_header_id: this.returnHeaderId });
            } else {
                const record = await this._callReturn("draft_preview", { sale_header_id: this.saleHeaderId });
                this.draftKey = DRAFT_PREFIX + record.draft_scope;
                this.draftRaw = localStorage.getItem(this.draftKey);
                this.state.draft = this.draftRaw ? JSON.parse(this.draftRaw) : this._emptyDraft();
                this.state.record = record;
            }
            this.loadError = "";
            return true;
        } catch (error) {
            this.loadError = this._messageFromError(error, _t("Failed to load sales return."));
            if (reportError) this.notification.add(this.loadError, { type: "danger" });
            return false;
        }
    }

    _emptyDraft() {
        return { token: globalThis.crypto.randomUUID(), lines: {}, notes: "", checking: false };
    }

    _storeDraft(draft) {
        if (localStorage.getItem(this.draftKey) !== this.draftRaw) {
            throw new Error(_t("This draft changed in another tab. Reopen the return."));
        }
        const raw = draft ? JSON.stringify(draft) : null;
        if (draft) localStorage.setItem(this.draftKey, raw);
        else localStorage.removeItem(this.draftKey);
        this.draftRaw = raw;
        this.state.draft = draft;
    }

    _editDraft(changes) {
        if (!this.editable) return;
        try {
            this._storeDraft({ ...this.state.draft, ...changes });
        } catch (error) {
            this.notification.add(this._messageFromError(error, _t("The return draft could not be saved in this browser.")),
                { type: "warning" });
        }
    }

    get isDraft() {
        return this.state.record?.status === "draft";
    }

    get editable() {
        return this.isDraft && this.state.record.can_set_pending && !this.state.draft?.checking
            && !this.state.busy && !this.state.loading;
    }

    get lines() {
        const lines = this.state.record?.lines || [];
        if (!this.isDraft) return lines;
        const edits = this.state.draft?.lines || {};
        return lines.map((source) => {
            const edit = edits[source.id] || {};
            const option = source.uom_options.find((unit) => unit.id === (edit.uom_id || source.uom_id));
            const unit = option || source.uom_options.find((unit) => unit.id === source.uom_id);
            const ratio = source.source_factor / unit.factor;
            const qtyStr = option ? (edit.qty_str ?? "0") : "0";
            const qty = parseQty(qtyStr);
            const batches = source.return_batches;
            const batch = batches.find((item) => item.id === edit.return_batch_id);
            const batchId = batch?.id || (!source.unfulfilled && batches.length === 1 ? batches[0].id : false);
            const price = source.source_price / ratio;
            return { ...source, uom_id: unit.id, uom_factor: unit.factor, qty_str: qtyStr, qty,
                invalid_qty: !Number.isFinite(qty) || qty < 0,
                qty_sold: source.source_qty_sold * ratio, max_returnable_qty: source.source_max_qty * ratio,
                return_batch_id: batchId, sell_price: price, line_value: Number.isFinite(qty) ? qty * price : 0 };
        });
    }

    get totalQty() {
        return this.isDraft ? this.lines.reduce((sum, line) => sum + (Number.isFinite(line.qty) ? line.qty : 0), 0)
            : this.state.record?.total_return_qty;
    }

    get returnValue() {
        const record = this.state.record;
        if (!this.isDraft) return record?.total_return_value;
        const gross = this.lines.reduce((sum, line) => sum + line.line_value, 0);
        return record.total_sales_gross > 0
            ? Math.max(0, Math.min(record.remaining_refund, gross * record.total_sales_net / record.total_sales_gross)) : 0;
    }

    get canSubmit() {
        return this.editable && this.state.record.can_set_pending && this.totalQty > 0
            && this.lines.every((line) => !line.invalid_qty);
    }

    formatNumber(value, digits = 2) {
        return Number(value || 0).toFixed(digits);
    }

    close() {
        return this.action.doAction({ type: "ir.actions.act_window_close" });
    }

    reloadLines() {
        if (this.editable) return this.load();
    }

    clearLines() {
        this._editDraft({ lines: {} });
    }

    totalReturnInvoice() {
        const lines = Object.fromEntries(this.lines.map((line) => [line.id, {
            uom_id: line.uom_id, return_batch_id: line.return_batch_id,
            qty_str: (Math.floor((line.max_returnable_qty + 1e-10) * 1e4) / 1e4).toString(),
        }]));
        this._editDraft({ lines });
    }

    _editLine(lineId, fields) {
        const lines = this.state.draft?.lines || {};
        this._editDraft({ lines: { ...lines, [lineId]: { ...lines[lineId], ...fields } } });
    }

    onQtyInput(lineId, ev) {
        this._editLine(lineId, { qty_str: ev.target.value, uom_id: this.lines.find((line) => line.id === lineId).uom_id });
    }

    onUomChange(lineId, ev) {
        const line = this.lines.find((row) => row.id === lineId);
        const unit = line.uom_options.find((option) => option.id === Number(ev.target.value));
        if (unit) {
            const qty = Math.round((line.qty || 0) * line.uom_factor / unit.factor * 1e4) / 1e4;
            this._editLine(lineId, { uom_id: unit.id, qty_str: String(qty) });
        }
    }

    onReturnBatchChange(lineId, ev) {
        this._editLine(lineId, { return_batch_id: Number(ev.target.value) || false });
    }

    onNotesInput(ev) {
        this._editDraft({ notes: ev.target.value });
    }

    _lockDraftStorage(callback) {
        return globalThis.navigator?.locks ? navigator.locks.request(this.draftKey, callback) : callback();
    }

    async discardDraft() {
        if (!this.editable || !this.draftRaw) return;
        try {
            await this._lockDraftStorage(() => {
                this._storeDraft(null);
                this.state.draft = this._emptyDraft();
            });
        } catch (error) {
            this.notification.add(this._messageFromError(error, _t("The return draft could not be saved in this browser.")),
                { type: "warning" });
        }
    }

    async setPending() {
        if (!this.canSubmit) return;
        const lines = this.lines.filter((line) => line.qty > 0).map((line) => ({
            line_id: line.id, uom_id: line.uom_id, qty: line.qty, batch_id: line.return_batch_id,
        }));
        const draft = this.state.draft;
        this.state.busy = true;
        try {
            // Persist the exact token and lock the local draft before sending.
            await this._lockDraftStorage(() => this._storeDraft({ ...draft, checking: true }));
            const result = await this._callReturn("submit_return", {
                sale_header_id: this.saleHeaderId, token: draft.token, lines, notes: draft.notes || "",
            });
            if (result.state === "found") {
                this._acceptReturn(result.return);
                this.notification.add(_t("Return moved to pending."), { type: "success" });
            }
        } catch (error) {
            this.notification.add(this._messageFromError(error, _t("Submit failed")), { type: "danger" });
        } finally {
            this.state.busy = false;
        }
    }

    _acceptReturn(record) {
        try {
            this._storeDraft(null);
        } catch {
            // If cleanup failed, the stored token can still recover this return.
        }
        this.returnHeaderId = record.id;
        this.state.record = record;
        this.state.draft = null;
    }

    async checkReturn() {
        const draft = this.state.draft;
        if (!this.isDraft || this.state.busy || this.state.loading || !draft?.checking) return;
        this.state.busy = true;
        try {
            const result = await this._callReturn("check_return", { sale_header_id: this.saleHeaderId, token: draft.token });
            if (result.state === "found") {
                this._acceptReturn(result.return);
            } else if (result.state === "missing") {
                await this._lockDraftStorage(() => this._storeDraft({ ...draft, checking: false }));
                this.notification.add(_t("No return was found. You can edit the draft."), { type: "info" });
            }
        } catch (error) {
            this.notification.add(this._messageFromError(error, _t("Failed to load sales return.")), { type: "warning" });
        } finally {
            this.state.busy = false;
        }
    }
}

registry.category("actions").add("ab_sales.return_ui", AbSalesReturnUiApiAction);
