/** @odoo-module **/

import {_t} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";
import {patch} from "@web/core/utils/patch";

const PosAction = registry.category("actions").get("ab_sales.pos");

if (PosAction) {
    patch(PosAction.prototype, {
        setup() {
            super.setup(...arguments);
            this.isUnavailableLine = this.isUnavailableLine.bind(this);
            this.updateLineUnavailableReason = this.updateLineUnavailableReason.bind(this);
            this.updateLineUnavailableReasonOther = this.updateLineUnavailableReasonOther.bind(this);
        },

        _normalizeBill(bill) {
            const normalized = super._normalizeBill(...arguments);
            const lines = normalized?.lines || [];
            for (const line of lines) {
                line.unavailable_reason = line.unavailable_reason || "";
                line.unavailable_reason_other = line.unavailable_reason_other || "";
            }
            return normalized;
        },

        addProduct(product, qty = 1) {
            const line = super.addProduct(...arguments);
            if (line) {
                if (typeof line.unavailable_reason !== "string") {
                    line.unavailable_reason = "";
                }
                if (typeof line.unavailable_reason_other !== "string") {
                    line.unavailable_reason_other = "";
                }
                this.persistCache();
            }
            return line;
        },

        _lineStockShortfall(line, bill) {
            if (line.is_service) return 0;
            if (line.stock_mode === "shortage") return Math.max(0,line.qty || 0);
            const badge = !line.stock_unknown && line.available_prices?.find(row => this._priceGroupActive(line, row));
            const available = badge ? this._availableSaleQty(line, badge, bill) : 0;
            // Inventory is posted to eight decimal places in the reference unit.
            return Math.max(0, Math.round((line.qty - available) * (line.uom_factor || 1) * 1e8) / 1e8);
        },

        isUnavailableLine(line, bill = this.currentBill) {
            return this._lineStockShortfall(line, bill) > 0;
        },

        async _submitBillInternal(bill) {
            if (!this.billEditable(bill)) return;
            const before = bill.lines.map(line => ({
                price: line.sell_price, shortfall: this._lineStockShortfall(line, bill),
            }));
            await this._refreshPosBalancesForLines(bill, ++this._linePosBalanceRequestId, false);
            if (this.currentBill !== bill || !this.billEditable(bill)) return;
            const changed = bill.lines.some((line, index) => line.sell_price !== before[index]?.price ||
                this._lineStockShortfall(line, bill) > before[index].shortfall);
            if (changed) {
                this.notification.add(_t("Stock or pricing changed. Review the bill and submit again."), {type: "warning"});
            }
            const missing = bill.lines.find(line => this.isUnavailableLine(line, bill) &&
                (!line.unavailable_reason || (line.unavailable_reason === "other" && !line.unavailable_reason_other?.trim())));
            if (missing) {
                requestAnimationFrame(() => {
                    const row = document.querySelector(`tr[data-line-id="${CSS.escape(String(missing.id))}"]`);
                    const field = row?.querySelector(missing.unavailable_reason === "other"
                        ? ".ab_pos_line_unavailable_reason_other_input" : ".ab_pos_line_unavailable_reason_select");
                    field?.focus();
                    field?.reportValidity();
                });
                return;
            }
            if (!changed) return super._submitBillInternal(...arguments);
        },

        updateLineUnavailableReason(line, value) {
            if (!this.billEditable(this.currentBill) || !this.currentBill.lines.includes(line)) return;
            if (!line) {
                return;
            }
            line.unavailable_reason = value || "";
            if (line.unavailable_reason !== "other") {
                line.unavailable_reason_other = "";
            }
            this.persistCache();
        },

        updateLineUnavailableReasonOther(line, value) {
            if (!this.billEditable(this.currentBill) || !this.currentBill.lines.includes(line)) return;
            if (!line) {
                return;
            }
            line.unavailable_reason_other = value || "";
            this.persistCache();
        },

        _buildSubmitLine(line) {
            const values = super._buildSubmitLine(...arguments);
            if (!this.isUnavailableLine(line)) {
                values.unavailable_reason = false;
                values.unavailable_reason_other = false;
            }
            return values;
        },
    });
}
