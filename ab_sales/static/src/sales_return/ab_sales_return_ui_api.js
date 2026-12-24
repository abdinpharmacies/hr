/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { Component, onMounted, onWillDestroy, onWillStart, useState } from "@odoo/owl";

class AbSalesReturnUiApiAction extends Component {
    static template = "ab_sales.AbSalesReturnUiApiAction";
    static target = "new";

    setup() {
        const dialogData = useState(this.env.dialogData);
        onMounted(() => {
            dialogData.size = "fs";
        });
        // Keep the guard local to this popup, including employee-access cleanup
        // extensions that call abandon_return directly during destruction.
        this.orm = Object.create(useService("orm"));
        const call = this.orm.call.bind(this.orm);
        this.orm.call = (model, method, ...args) => {
            if (model === "ab_sales_return_ui_api" && method === "abandon_return" &&
                (this._returnSubmissionStarted || this.props.action?.params?.resume_existing_return)) {
                return Promise.resolve({deleted: false});
            }
            return call(model, method, ...args);
        };
        this.action = useService("action");
        this.notification = useService("notification");

        this.saleHeaderId = this.props?.action?.params?.sale_header_id || null;
        this.returnHeaderId =
            this.props?.action?.params?.return_header_id ||
            (!this.saleHeaderId && this.props?.action?.context?.active_id) ||
            null;

        this.state = useState({
            loading: true,
            busy: false,
            savingNotes: false,
            record: null,
            notesDraft: "",
        });
        this._destroyed = false;
        this._returnSubmissionStarted = false;
        this._returnClosing = false;
        this._abandonRequested = false;
        this._destroyCleanupStarted = false;

        this.load = this.load.bind(this);
        this.close = this.close.bind(this);
        this.saveNotes = this.saveNotes.bind(this);
        this.reloadLines = this.reloadLines.bind(this);
        this.clearLines = this.clearLines.bind(this);
        this.totalReturnInvoice = this.totalReturnInvoice.bind(this);
        this.setPending = this.setPending.bind(this);
        this.pushToEplus = this.pushToEplus.bind(this);
        this.onQtyInput = this.onQtyInput.bind(this);
        this.onQtyBlur = this.onQtyBlur.bind(this);
        this.onQtyKeydown = this.onQtyKeydown.bind(this);
        this.onUomChange = this.onUomChange.bind(this);

        onWillStart(async () => {
            await this.load();
        });

        onWillDestroy(() => {
            this._destroyed = true;
            this._abandonOnDestroy();
        });
    }

    get lines() {
        return this.state.record?.lines || [];
    }

    formatNumber(value, digits = 2) {
        const num = Number(value || 0);
        return Number.isFinite(num) ? num.toFixed(digits) : "0.00";
    }

    _messageFromError(error, fallback) {
        return (
            error?.data?.message ||
            error?.data?.arguments?.[0] ||
            error?.message ||
            fallback
        );
    }

    _applyRecord(record) {
        this.state.record = record || null;
        this.state.notesDraft = record?.notes || "";
        this.returnHeaderId = record?.id || this.returnHeaderId;
    }

    async load() {
        this.state.loading = true;
        try {
            const record = await this.orm.call("ab_sales_return_ui_api", "get_state", [], {
                return_header_id: this.returnHeaderId,
            });
            this._applyRecord(record);
        } catch (error) {
            this.notification.add(this._messageFromError(error, _t("Failed to load sales return.")), {
                type: "danger",
            });
        } finally {
            this.state.loading = false;
        }
    }

    async close() {
        if (this.state.busy || this._returnClosing) return;
        this._returnClosing = true;
        await this._abandonReturn();
        try {
            await this.action.doAction({ type: "ir.actions.act_window_close" });
        } catch (error) {
            if (!this._destroyed) this._returnClosing = false;
            throw error;
        }
    }

    _shouldAbandonReturn() {
        return Boolean(
            !this._returnSubmissionStarted &&
            this.returnHeaderId &&
            (!this.state.record || this.state.record.status === "prepending")
        );
    }

    async _abandonReturn() {
        if (!this._shouldAbandonReturn() || this._abandonRequested) {
            return;
        }
        this._abandonRequested = true;
        try {
            await this.orm.call("ab_sales_return_ui_api", "abandon_return", [], {
                return_header_id: this.returnHeaderId,
            });
        } catch {
            this._abandonRequested = false;
        }
    }

    _abandonOnDestroy() {
        if (!this._shouldAbandonReturn() || this._destroyCleanupStarted || this._abandonRequested) {
            return;
        }
        this._destroyCleanupStarted = true;
        this._abandonRequested = true;
        Promise.resolve(
            this.orm.call("ab_sales_return_ui_api", "abandon_return", [], {
                return_header_id: this.returnHeaderId,
            })
        ).catch(() => {});
    }

    async _runAction(method, fallbackMessage, params = {}, successMessage = "") {
        if (this.state.busy || this._destroyed) return null;
        this.state.busy = true;
        try {
            const record = await this.orm.call("ab_sales_return_ui_api", method, [], {
                return_header_id: this.returnHeaderId,
                ...params,
            });
            if (this._destroyed) return null;
            if (!record || record.id !== this.returnHeaderId || !["prepending", "unknown", "rejected", "pending", "saved"].includes(record.status)) {
                throw new Error(_t("The return response could not be verified. Reload it before retrying."));
            }
            this._applyRecord(record);
            if (successMessage) {
                this.notification.add(successMessage, { type: "success" });
            }
            return record;
        } catch (error) {
            if (!this._destroyed) {
                this.notification.add(this._messageFromError(error, fallbackMessage), { type: "danger" });
            }
            return null;
        } finally {
            if (!this._destroyed) this.state.busy = false;
        }
    }

    async saveNotes() {
        if (this.state.savingNotes) {
            return;
        }
        this.state.savingNotes = true;
        try {
            const record = await this.orm.call("ab_sales_return_ui_api", "save_notes", [], {
                return_header_id: this.returnHeaderId,
                notes: this.state.notesDraft || "",
            });
            this._applyRecord(record);
            this.notification.add(_t("Notes saved."), { type: "success" });
        } catch (error) {
            this.notification.add(this._messageFromError(error, _t("Failed to save notes.")), {
                type: "danger",
            });
        } finally {
            this.state.savingNotes = false;
        }
    }

    async reloadLines() {
        await this._runAction("reload_lines", _t("Failed to load lines."), {}, _t("Lines loaded."));
    }

    async clearLines() {
        await this._runAction("clear_lines", _t("Failed to clear lines."), {}, _t("Lines cleared."));
    }

    async totalReturnInvoice() {
        await this._runAction(
            "total_return_invoice",
            _t("Failed to mark invoice as total return."),
            {},
            _t("Invoice marked as total return.")
        );
    }

    async setPending() {
        await this._runAction("set_pending", _t("Failed to set return pending."), {}, _t("Return moved to pending."));
    }

    async pushToEplus() {
        if (this._destroyed || this.state.busy || this._returnClosing || this.state.record?.status === "saved") return;
        // A lost response can still mean the branch posted the return. Never
        // abandon this draft automatically after a submission has been attempted.
        this._returnSubmissionStarted = true;
        const record = await this._runAction("push_to_eplus", _t("Failed to commit return."));
        if (!record || this._destroyed) return;
        if (record.status === "pending" && record.branch_return_id > 0) {
            this._returnClosing = true;
            this.notification.add(_t("Return sent to the branch cashier for refund."), { type: "success" });
            try {
                await this.action.doAction({ type: "ir.actions.act_window_close" });
            } catch {
                if (!this._destroyed) {
                    this._returnClosing = false;
                    this.notification.add(_t("The return is pending on the branch, but the popup could not be closed. You can close it safely."), { type: "warning" });
                }
            }
            return;
        }
        if (record.status !== "saved" || !Number.isInteger(record.branch_return_id) || record.branch_return_id <= 0 ||
            !Number.isInteger(record.branch_cashier_entry_id) || record.branch_cashier_entry_id <= 0) {
            this.notification.add(_t("The return has not been confirmed as saved. Check its status before retrying."), { type: "warning" });
            return;
        }
        // _runAction applies the saved record before closing/destroy cleanup.
        this._returnClosing = true;
        this.notification.add(_t("Return committed."), { type: "success" });
        try {
            await this.action.doAction({ type: "ir.actions.act_window_close" });
        } catch {
            if (!this._destroyed) {
                this._returnClosing = false;
                this.notification.add(_t("The return was saved, but the popup could not be closed. You can close it safely."), { type: "warning" });
            }
        }
    }

    _findLine(lineId) {
        return this.lines.find((line) => line.id === lineId) || null;
    }

    onQtyInput(lineId, ev) {
        const line = this._findLine(lineId);
        if (line) {
            line.qty_str = ev.target.value;
        }
    }

    async _saveLine(lineId, extra = {}) {
        const line = this._findLine(lineId);
        if (!line) {
            return;
        }
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const record = await this.orm.call("ab_sales_return_ui_api", "update_line", [], {
                return_header_id: this.returnHeaderId,
                line_id: lineId,
                qty_str: line.qty_str || "0",
                uom_id: extra.uom_id !== undefined ? extra.uom_id : false,
                branch_batch_source_id: extra.branch_batch_source_id ?? false,
            });
            this._applyRecord(record);
        } catch (error) {
            this.notification.add(this._messageFromError(error, _t("Failed to update line.")), {
                type: "danger",
            });
            await this.load();
        } finally {
            this.state.busy = false;
        }
    }

    async onBatchChange(lineId, ev) {
        await this._saveLine(lineId, {branch_batch_source_id: ev.target.value === "" ? false : Number(ev.target.value)});
    }

    async onQtyBlur(lineId) {
        await this._saveLine(lineId);
    }

    async onQtyKeydown(lineId, ev) {
        if (ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        await this._saveLine(lineId);
    }

    async onUomChange(lineId, ev) {
        const uomId = Number.parseInt(ev.target.value, 10) || false;
        const line = this._findLine(lineId);
        if (!line) {
            return;
        }
        line.uom_id = uomId;
        await this._saveLine(lineId, { uom_id: uomId });
    }
}

registry.category("actions").add("ab_sales.return_ui", AbSalesReturnUiApiAction);
