/** @odoo-module **/

import { Component, onMounted, onWillDestroy, onWillStart, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";

class ShortageReconciliationDialog extends Component {
    static template = "ab_sales.ShortageReconciliationDialog";
    static components = { Dialog };
    static props = { close: Function, call: Function, onReconciled: Function };

    setup() {
        this.state = useState({ bills: [], next: false, busy: false, error: "" });
        this.notification = useService("notification");
        onWillStart(() => this.load());
    }

    async load(before = 0) {
        this.state.busy = true;
        this.state.error = "";
        try {
            const result = await this.props.call("pos_shortage_bills", { before });
            this.state.bills = result.bills;
            this.state.next = result.next_before;
        } catch (error) {
            this.state.bills = [];
            this.state.next = false;
            this.state.error = error.data?.message || _t("Could not load bills awaiting stock.");
        } finally {
            this.state.busy = false;
        }
    }

    async reconcile(bill) {
        if (this.state.busy) return;
        this.state.busy = true;
        this.state.error = "";
        try {
            await this.props.call("pos_reconcile_shortage", { bill_id: bill.id });
            this.notification.add(_t("Stock reserved on Branch. Synchronization is queued."), { type: "success" });
            this.props.onReconciled();
            await this.load();
        } catch (error) {
            this.state.error = error.data?.message || _t("Could not reconcile this bill.");
        } finally {
            this.state.busy = false;
        }
    }
}

export class ShortageReconciliationTag extends Component {
    static template = "ab_sales.ShortageReconciliationTag";
    static props = { storeId: Number, sessionToken: String, onReconciled: Function };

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
            call: (method, args) => this.call(method, args),
            onReconciled: () => {
                if (!this.destroyed) this.props.onReconciled();
            },
        }, { onClose: () => { this.closeDialog = null; } });
    }
}
