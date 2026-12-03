/** @odoo-module **/

import {_t} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";
import {patch} from "@web/core/utils/patch";
import "@ab_sales/pos/pos_action";
import "@ab_sales/sales_return/ab_sales_return_ui_api";

const approved = (status) => ["pending", "saved"].includes(status);
const PosAction = registry.category("actions").get("ab_sales.pos");

patch(PosAction.prototype, {
    async _submitBillRequest(bill, payload, wasUnknown) {
        const result = await super._submitBillRequest(...arguments);
        if (!result?.awaiting_central) return result;
        // The branch commits the invoice before contacting central. Read its outcome
        // using the original token; another submit would create an unnecessary replay.
        const token = bill.header.pos_client_token;
        try {
            const states = await this.orm.call("ab_sales_pos_api", "pos_submission_status", [], {tokens: [token]});
            return states[token] || result;
        } catch {
            return result;
        }
    },

    _applySubmissionState(bill, result) {
        const wasApproved = approved(bill.submission_status);
        super._applySubmissionState(...arguments);
        const awaitingCentral = bill.awaiting_central;
        bill.awaiting_central = !!result.awaiting_central;
        if (bill.awaiting_central && this.state.submitting) {
            bill.submission_checking = true;
        }
        if (awaitingCentral && !this.state.submitting) {
            if (result.inventory_sync_state === "posted" && approved(bill.submission_status)) {
                this.notification.add(_t("Posted centrally"), {type: "success"});
            } else if (result.inventory_sync_state === "rejected" && result.message) {
                this._notifySubmissionError(result.message);
            }
        }
        if (!wasApproved && approved(bill.submission_status) && result.inventory_sync_state === "posted") {
            this.abBranchSyncRefreshStockSearch?.(bill.header.store_id);
        }
        const stock = result.branch_stock;
        if (wasApproved || !approved(bill.submission_status) || !stock
                || stock.store_id !== bill.header?.store_id || this._balanceRefreshUnmounted) return;

        const update = (row, productId) => {
            const details = stock.balances?.[productId];
            if (!Number.isFinite(details?.balance)) return;
            // Replace absolute balances. Replaying an invoice must never subtract twice.
            row.balance = details.balance;
            row.balance_total = details.balance;
            row.pos_balance = details.balance;
            row.has_balance = details.balance > 0;
            row.has_pos_balance = details.balance > 0;
            row.pos_balance_last_sync_at = details.last_sync_at || false;
            row.pos_balance_unavailable = false;
            row.pos_balance_refreshing = false;
            row.pos_balance_age_label = "";
        };
        for (const draft of this.state.bills) {
            if (draft.header?.store_id === stock.store_id) {
                for (const line of draft.lines || []) update(line, line.product_id);
            }
        }
        if (this.currentBill?.header?.store_id !== stock.store_id) return;
        // In-flight reads from before approval cannot restore the old quantity.
        ++this._posBalanceRequestId;
        ++this._linePosBalanceRequestId;
        for (const name of ["_posBalanceTimer", "_linePosBalanceTimer"]) {
            clearTimeout(this[name]);
            this[name] = null;
        }
        for (const product of this.state.productResults || []) update(product, product.id);
        // Refresh search/filter results from the branch, including sold-out products.
        // searchProducts immediately invalidates older search responses.
        this.searchProducts((this.state.productQuery || "").trim());
        this._refreshPosBalancesForLines(this.currentBill, this._linePosBalanceRequestId);
    },
});

const ReturnAction = registry.category("actions").get("ab_sales.return_ui");
patch(ReturnAction.prototype, {
    async setPending() {
        await super.setPending(...arguments);
        if (this.state.record?.awaiting_central) await this.load();
    },
});
