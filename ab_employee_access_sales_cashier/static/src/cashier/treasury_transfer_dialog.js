/** @odoo-module **/

import {Component, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {_t} from "@web/core/l10n/translation";

export class TreasuryTransferDialog extends Component {
    static components = {Dialog};
    static template = "ab_employee_access_sales_cashier.TreasuryTransferDialog";
    static props = {accounts: Array, cacheKey: String, send: Function, notify: Function, close: Function};

    setup() {
        this.treasuries = this.props.accounts.filter(account => account.kind === "treasury");
        this.destinations = this.props.accounts.filter(account => account.kind === "central");
        this.title = _t("Transfer to Central");
        this.state = useState({
            treasury: this.treasuries.length === 1 ? this.treasuries[0].reference : "",
            central: this.destinations.length === 1 ? this.destinations[0].reference : "",
            value: "",
            pending: false,
            busy: false,
            error: "",
        });
        try {
            const pending = JSON.parse(localStorage.getItem(this.props.cacheKey));
            if (pending) {
                Object.assign(this.state, {pending, treasury: pending.treasury, central: pending.central, value: pending.value});
            }
        } catch {
            this.state.error = _t("The transfer reference cannot be read on this device.");
        }
    }

    async submit() {
        if (this.state.busy) {
            return;
        }
        const {treasury, central, value} = this.state;
        if (!this.state.pending && (!treasury || !central || !/^\d+(\.\d{1,2})?$/.test(value) || Number(value) <= 0 || Number(value) >= 1e13)) {
            this.state.error = _t("Choose the accounts and enter a positive amount with up to two decimal places.");
            return;
        }
        this.state.busy = true;
        this.state.error = "";
        try {
            // The existing reference always wins, including after a lost reply.
            const stored = JSON.parse(localStorage.getItem(this.props.cacheKey));
            if (stored && stored.reference !== this.state.pending?.reference) {
                Object.assign(this.state, {pending: stored, treasury: stored.treasury, central: stored.central, value: stored.value});
                return;
            }
            const pending = this.state.pending || {reference: crypto.randomUUID(), treasury, central, value};
            localStorage.setItem(this.props.cacheKey, JSON.stringify(pending));
            Object.assign(this.state, {pending, treasury: pending.treasury, central: pending.central, value: pending.value});
            const result = await this.props.send(pending);
            if (result.state === "received" && result.reference === pending.reference) {
                localStorage.removeItem(this.props.cacheKey);
                this.props.notify();
                this.props.close();
            } else if (["insufficient", "invalid_accounts"].includes(result.state)) {
                localStorage.removeItem(this.props.cacheKey);
                this.state.pending = false;
                this.state.error = result.state === "insufficient"
                    ? _t("Central has insufficient posted treasury balance. Check the synced handovers before retrying.")
                    : _t("The selected accounts are not available for this transfer.");
            } else {
                this.state.error = _t("Central could not confirm the transfer. Retry the same transfer.");
            }
        } catch {
            this.state.error = _t("Central could not confirm the transfer. Retry the same transfer.");
        } finally {
            this.state.busy = false;
        }
    }
}
