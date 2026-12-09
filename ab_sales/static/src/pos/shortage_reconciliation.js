/** @odoo-module **/

import { Component, onMounted, onWillDestroy, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { formatFloat } from "@web/core/utils/numbers";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";

class ShortageReconciliationDialog extends Component {
    static template = "ab_sales.ShortageReconciliationDialog";
    static components = { Dialog };
    static props = { close: Function, call: Function, onReconciled: Function, storeName: String };

    setup() {
        this.state = useState({
            bills: [], cursors: [0], next: false, query: "", filter: "",
            loading: true, reconciling: null, failedBill: null, error: "",
        });
        this.notification = useService("notification");
        onMounted(() => this.load());
    }

    get busy() {
        return this.state.loading || this.state.reconciling !== null;
    }

    billLabel(bill) { return _t("Bill #%s", bill.id); }
    billDate(bill) { return formatDateTime(deserializeDateTime(bill.date)); }
    quantity(value) { return formatFloat(value, { digits: [0, 6], trailingZeros: false }); }

    async load(cursors = this.state.cursors, filter = this.state.filter) {
        this.state.loading = true;
        this.state.error = "";
        this.state.failedBill = null;
        this.state.cursors = cursors;
        this.state.filter = filter;
        try {
            const result = await this.props.call("pos_shortage_bills", {
                before: cursors.at(-1), query: filter,
            });
            this.state.bills = result.bills;
            this.state.next = result.next_before;
        } catch (error) {
            this.state.bills = [];
            this.state.next = false;
            this.state.error = error.data?.message || _t("Could not load bills awaiting stock.");
        } finally {
            this.state.loading = false;
        }
    }

    search() {
        if (!this.busy) return this.load([0], this.state.query.trim());
    }

    async reconcile(bill) {
        if (this.busy) return;
        this.state.reconciling = bill.id;
        this.state.error = "";
        this.state.failedBill = null;
        try {
            await this.props.call("pos_reconcile_shortage", { bill_id: bill.id });
        } catch (error) {
            this.state.failedBill = bill.id;
            this.state.error = error.data?.message || _t("Could not reconcile this bill.");
            return;
        } finally {
            this.state.reconciling = null;
        }
        this.notification.add(_t("Stock reconciled for bill #%s.", bill.id), { type: "success" });
        this.props.onReconciled();
        const { bills, cursors } = this.state;
        await this.load(bills.length === 1 && cursors.length > 1 ? cursors.slice(0, -1) : cursors);
    }
}

export class ShortageReconciliationTag extends Component {
    static template = "ab_sales.ShortageReconciliationTag";
    static props = { storeId: Number, storeName: String, sessionToken: String, onReconciled: Function };

    setup() {
        this.state = useState({ allowed: false });
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        onMounted(() => {
            this.refreshAccess();
            this.timer = setInterval(() => this.refreshAccess(), 60000);
        });
        onWillDestroy(() => {
            this.destroyed = true;
            clearInterval(this.timer);
            this.closeDialog?.();
        });
    }

    call(method, args = {}) {
        return this.orm.call("ab_sales_pos_api", method, [], {
            ...args, store_id: this.props.storeId, session_token: this.props.sessionToken,
        });
    }

    async refreshAccess() {
        let allowed = false;
        try {
            allowed = await this.call("pos_shortage_reconciliation_access");
        } catch {
            // Hide the action if access cannot be verified.
        }
        if (this.destroyed) return;
        this.state.allowed = allowed;
        if (!allowed) this.closeDialog?.();
    }

    open() {
        if (!this.state.allowed || this.closeDialog) return;
        this.closeDialog = this.dialog.add(ShortageReconciliationDialog, {
            storeName: this.props.storeName,
            call: (method, args) => this.call(method, args),
            onReconciled: () => {
                if (!this.destroyed) this.props.onReconciled();
            },
        }, { onClose: () => { this.closeDialog = null; } });
    }
}
