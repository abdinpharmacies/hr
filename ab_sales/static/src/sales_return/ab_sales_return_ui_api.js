/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { evaluateExpr } from "@web/core/py_js/py";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillDestroy, onWillStart, useExternalListener, useState } from "@odoo/owl";

import { ReturnDraftStorage } from "./return_draft_storage";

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
        this.state = useState({
            loading: true, busy: false, record: null, draft: null, saveStatus: "", storageError: "", quotedRefund: null,
        });
        this.refundRevision = 0;
        useExternalListener(window, "focus", () => {
            if (!this.state.busy && !this.state.loading && this.state.record && !this.dirty && !this.savePromise) this.load();
        });
        useExternalListener(window, "beforeunload", (event) => {
            if (this.dirty || this.savePromise) { event.preventDefault(); event.returnValue = ""; }
        });
        useExternalListener(window, "online", () => {
            if (!this.state.busy && !this.state.loading) {
                if (this.dirty) this.retrySave();
                else this._scheduleRefundPreview();
            }
        });
        this.saveQueue = Promise.resolve();
        onWillDestroy(() => {
            clearTimeout(this.refundTimer);
            this.refundRevision++;
            clearTimeout(this.saveTimer);
            this.flushDraft().catch(() => {}).finally(() => this.storage?.close());
        });
        onWillStart(() => this.load());
    }

    _callReturn(method, params) {
        return this.orm.call("ab_sales_return_ui_api", method, [], params);
    }

    _messageFromError(error, fallback) {
        if (error instanceof DOMException) return fallback;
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
                this.state.record = record;
                if (!this.storage) this.storage = new ReturnDraftStorage(record.draft_scope);
                try {
                    this.state.draft = await this.storage.load() || this._emptyDraft();
                    this.state.saveStatus = "saved";
                    this.state.storageError = "";
                } catch (error) {
                    this.state.draft ||= this._emptyDraft();
                    this.storageFailure(error);
                }
                this._scheduleRefundPreview();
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

    storageFailure(error) {
        this.state.saveStatus = "failed";
        this.state.storageError = (error?.name === "ReturnDraftError" ? error.message + " " : "") + _t("Changes are not saved. Keep this window open and try editing again. Submission requires a saved recovery token.");
    }

    _storeDraft(draft) {
        const snapshot = draft ? JSON.parse(JSON.stringify(draft)) : null;
        const task = this.saveQueue.then(() => this.storage.save(snapshot)).catch(error => {
            this.storageFailure(error);
            throw error;
        });
        this.saveQueue = task.catch(() => {});
        return task;
    }

    _editDraft(changes) {
        if (!this.editable) return;
        this.state.draft = {...this.state.draft, ...changes};
        if (changes.lines) this._scheduleRefundPreview();
        this.dirty = true;
        this.state.saveStatus = "saving";
        clearTimeout(this.saveTimer);
        this.saveTimer = setTimeout(() => this.flushDraft().catch(() => {}), 500);
    }

    async flushDraft() {
        clearTimeout(this.saveTimer);
        if (this.savePromise) await this.savePromise;
        if (!this.dirty) return;
        const draft = this.state.draft;
        this.savePromise = this._storeDraft(draft);
        try {
            await this.savePromise;
            if (draft === this.state.draft) this.dirty = false;
            this.state.saveStatus = this.dirty ? "saving" : "saved";
            this.state.storageError = "";
        } catch (error) {
            this.storageFailure(error);
            throw error;
        } finally { this.savePromise = null; }
        if (this.dirty) await this.flushDraft();
    }

    async retrySave() {
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            if (!this.storage.ready) {
                const saved = await this.storage.load();
                if (saved) {
                    if (this.dirty && saved.token !== this.state.draft.token) {
                        throw new Error(_t("This draft changed in another tab. Reopen the return."));
                    }
                    if (!this.dirty) this.state.draft = saved;
                }
            }
            this._scheduleRefundPreview();
            this.dirty = true;
            await this.flushDraft();
        } catch (error) { this.storageFailure(error); }
        finally { this.state.busy = false; }
    }

    get saveLabel() {
        return this.state.saveStatus === "saved" ? _t("Saved on this device")
            : this.state.saveStatus === "saving" ? _t("Saving...") : _t("Not saved");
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
            const batchId = source.fixed_batch_id ?? false;
            const price = source.source_price / ratio;
            return { ...source, uom_id: unit.id, uom_factor: unit.factor, qty_str: qtyStr, qty,
                invalid_qty: !Number.isFinite(qty) || qty < 0 || qty > source.source_max_qty * ratio + 1e-7,
                qty_sold: source.source_qty_sold * ratio, max_returnable_qty: source.source_max_qty * ratio,
                return_batch_id: batchId, sell_price: price, line_value: Number.isFinite(qty) ? qty * price : 0 };
        });
    }

    get totalQty() {
        return this.isDraft ? this.lines.reduce((sum, line) => sum + (Number.isFinite(line.qty) ? line.qty : 0), 0)
            : this.state.record?.total_return_qty;
    }

    get needsRefundQuote() {
        const record = this.state.record;
        return Boolean(record?.reprice_promotion || record?.reprice_contract);
    }

    get returnValue() {
        const record = this.state.record;
        if (!this.isDraft) return record?.total_return_value;
        if (this.needsRefundQuote) return this.totalQty === 0 ? 0 : this.state.quotedRefund;
        const gross = this.lines.reduce((sum, line) => sum + line.line_value, 0);
        return record.total_sales_gross > 0
            ? Math.max(0, Math.min(record.remaining_refund, gross * record.total_sales_net / record.total_sales_gross)) : 0;
    }

    _selectedReturnLines() {
        return this.lines.filter((line) => line.qty > 0).map((line) => ({
            line_id: line.original_line_id || line.id, uom_id: line.uom_id, qty: line.qty, batch_id: line.return_batch_id,
        }));
    }

    _scheduleRefundPreview() {
        clearTimeout(this.refundTimer);
        const revision = ++this.refundRevision;
        this.state.quotedRefund = null;
        const record = this.state.record;
        if (!this.isDraft || !this.needsRefundQuote || !record.can_set_pending || this.state.draft?.checking
            || this.lines.some((line) => line.invalid_qty)) return;
        const lines = this._selectedReturnLines();
        if (!lines.length) return;
        this.refundTimer = setTimeout(async () => {
            try {
                const refund = await this._callReturn("draft_refund_preview", { sale_header_id: this.saleHeaderId, lines });
                if (revision === this.refundRevision && this.state.record === record) this.state.quotedRefund = refund;
            } catch (error) {
                if (revision === this.refundRevision && this.state.record === record) {
                    this.notification.add(this._messageFromError(error, _t("Failed to load sales return.")), { type: "warning" });
                }
            }
        }, 200);
    }

    get canSubmit() {
        return this.editable && this.totalQty > 0 && this.lines.every((line) => !line.invalid_qty)
            && (!this.needsRefundQuote || this.state.quotedRefund !== null);
    }

    formatNumber(value, digits = 2) {
        return Number(value || 0).toFixed(digits);
    }

    async close() {
        try { await this.flushDraft(); }
        catch {
            if (!window.confirm(_t("Your changes are not saved. Close without saving?"))) return;
        }
        return this.action.doAction({ type: "ir.actions.act_window_close" });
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

    onNotesInput(ev) {
        this._editDraft({ notes: ev.target.value });
    }

    async discardDraft() {
        if (!this.editable) return;
        this.state.busy = true;
        clearTimeout(this.saveTimer);
        try {
            if (this.savePromise) await this.savePromise.catch(() => {});
            await this._storeDraft(null);
            this.state.draft = this._emptyDraft();
            this._scheduleRefundPreview();
            this.dirty = false;
            this.state.saveStatus = "saved";
            this.state.storageError = "";
        } catch (error) { this.storageFailure(error); }
        finally { this.state.busy = false; }
    }

    async setPending() {
        if (!this.canSubmit) return;
        const lines = this._selectedReturnLines();
        const draft = this.state.draft;
        this.state.busy = true;
        try {
            // Persist the exact token and lock the local draft before sending.
            await this.flushDraft();
            const checking = {...draft, checking: true};
            await this._storeDraft(checking);
            this.state.draft = checking;
            const result = await this._callReturn("submit_return", {
                sale_header_id: this.saleHeaderId, token: draft.token, lines, notes: draft.notes || "",
            });
            if (result.state === "found") {
                await this._acceptReturn(result.return);
                this.notification.add(_t("Return moved to pending."), { type: "success" });
            }
        } catch (error) {
            this.notification.add(this._messageFromError(error, _t("Submit failed")), { type: "danger" });
        } finally {
            this.state.busy = false;
        }
    }

    async _acceptReturn(record) {
        try {
            await this._storeDraft(null);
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
                await this._acceptReturn(result.return);
            } else if (result.state === "missing") {
                const editable = {...draft, checking: false};
                await this._storeDraft(editable);
                this.state.draft = editable;
                this._scheduleRefundPreview();
                this.dirty = false;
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
