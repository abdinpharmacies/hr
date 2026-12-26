/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";

class BatchHoldsDialog extends Component {
    static template = "ab_inventory_management.BatchHoldsDialog";
    static components = { Dialog };
    static props = { storeId: Number, sessionToken: { type: String, optional: true }, close: Function };

    setup() {
        this.orm = useService("orm");
        this.state = useState({
            rows: [], recounts: [], disposals: [], selected: null, disposal: null, disposalRef: "",
            quantity: "", reason: "", busy: false, error: "", synced: true,
        });
        this.title = _t("Inventory Management");
        onWillStart(() => this.run(() => this.load()));
    }

    call(method, args) {
        return this.orm.call("ab_transfer_header", method, [this.props.storeId, ...args], {
            session_token: this.props.sessionToken || false,
        });
    }

    async run(operation) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        this.state.error = "";
        try {
            await operation();
        } catch (error) {
            this.state.error = error.data?.message || _t("The batch hold could not be updated.");
        } finally {
            this.state.busy = false;
        }
    }

    async load() {
        const result = await this.call("inventory_management_list", []);
        Object.assign(this.state, result);
        this.state.selected = null;
        this.state.disposal = null;
    }

    select(row) {
        this.state.disposal = null;
        this.state.selected = row;
        this.state.quantity = row.state === "awaiting" ? "" : String(row.quantity);
        this.state.reason = row.state === "awaiting" ? "" : row.discrepancy;
    }

    selectRecount(row) {
        this.select({ ...row, recount: true });
    }

    submit() {
        return this.run(async () => {
            const quantity = Number(this.state.quantity);
            if (this.state.quantity === "" || !Number.isSafeInteger(quantity) || quantity < 0) {
                this.state.error = _t("Enter a non-negative whole physical count.");
                return;
            }
            if (this.state.selected.recount) {
                await this.call("inventory_management_count_recount", [this.state.selected.key, quantity]);
            } else {
                await this.call("inventory_management_submit", [
                    this.state.selected.key, quantity, this.state.reason,
                ]);
            }
            await this.load();
        });
    }

    receiveRecount(row) {
        return this.run(async () => {
            await this.call("inventory_management_receive_recount", [row.key]);
            await this.load();
        });
    }

    cancelReservation(row) {
        return this.run(async () => {
            await this.call("inventory_management_cancel", [row.key]);
            await this.load();
        });
    }

    selectDisposal(row) {
        this.state.selected = null;
        this.state.disposal = row;
        this.state.disposalRef = "";
    }

    confirmDisposal() {
        return this.run(async () => {
            const row = this.state.disposal;
            const reference = this.state.disposalRef.trim();
            if (!reference) {
                this.state.error = _t("Enter the reference of the completed authorized disposal.");
                return;
            }
            await this.call("inventory_management_confirm_disposal", [
                row.movement, row.batch, row.quantity, reference,
            ]);
            await this.load();
        });
    }

    label(state) {
        return {
            awaiting: _t("Awaiting Store Review"),
            disputed: _t("Discrepancy"),
            zero: _t("Zero Stock"),
            approved: _t("Reservation Pending"),
            reserved: _t("Reserved"),
            refused: _t("Reservation Refused"),
            cancellation_requested: _t("Cancellation Requested"),
            cancelled: _t("Reservation Cancelled"),
        }[state];
    }
}

registry.category("services").add("ab_inventory_management_hold_dialog", {
    dependencies: ["dialog"],
    start(env, { dialog }) {
        return {
            open(storeId, sessionToken) {
                dialog.add(BatchHoldsDialog, { storeId, ...(sessionToken ? { sessionToken } : {}) });
            },
        };
    },
});
