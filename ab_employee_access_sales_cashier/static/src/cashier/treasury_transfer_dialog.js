/** @odoo-module **/

import {browserStorage} from "@ab_widgets/browser_storage";

import {Component, onWillStart, useState} from "@odoo/owl";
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
        onWillStart(async () => {
            try {
                const pending = JSON.parse(browserStorage.getItem(this.props.cacheKey));
                if (pending) {
                    Object.assign(this.state, {pending, treasury: pending.treasury, central: pending.central, value: pending.value});
                }
            } catch {
                this.state.error = _t("The transfer reference cannot be read on this device.");
            }
        });
    }

    get selectedBalance() {
        const account = this.treasuries.find(item => item.reference === this.state.treasury);
        if (!Number.isFinite(account?.balance)) {
            return "";
        }
        const value = account.balance.toLocaleString("en-US", {
            minimumFractionDigits: 2, maximumFractionDigits: 2,
        });
        return `${value} ${account.currency}`;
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
            const candidate = this.state.pending || {reference: crypto.randomUUID(), treasury, central, value};
            const raw = await browserStorage.update(this.props.cacheKey,
                current => current || JSON.stringify(candidate));
            const pending = JSON.parse(raw);
            Object.assign(this.state, {pending, treasury: pending.treasury, central: pending.central, value: pending.value});
            if (pending.reference !== candidate.reference) return;
            const result = await this.props.send(pending);
            if (result.state === "received" && result.reference === pending.reference) {
                await browserStorage.update(this.props.cacheKey, current =>
                    JSON.parse(current || "null")?.reference === pending.reference ? null : current);
                this.props.notify();
                this.props.close();
            } else if (["insufficient", "invalid_accounts"].includes(result.state)) {
                await browserStorage.update(this.props.cacheKey, current =>
                    JSON.parse(current || "null")?.reference === pending.reference ? null : current);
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
