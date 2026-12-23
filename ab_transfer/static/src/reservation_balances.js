/** @odoo-module **/

import { Component, onWillStart, onWillUpdateProps, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/core/utils/numbers";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

class ReservationBatchBalances extends Component {
    static template = "ab_transfer.ReservationBatchBalances";
    static props = standardWidgetProps;

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.s = useState({rows: [], busy: false, error: "", selected: null});
        onWillStart(() => this.refresh(this.props.record.resId));
        onWillUpdateProps((next) => {
            if (next.record.resId !== this.headerId) {
                return this.refresh(next.record.resId);
            }
        });
    }

    async refresh(id) {
        this.headerId = id;
        this.s.selected = null;
        this.s.rows = [];
        this.s.error = "";
        if (!id) {
            return;
        }
        try {
            const result = await this.orm.call("ab_inventory_header", "reservation_batch_balances", [[id]]);
            if (this.headerId === id) {
                this.s.rows = result.rows;
            }
        } catch (error) {
            if (this.headerId === id) {
                this.s.error = error.data?.message || error.message;
            }
        }
    }

    get canSendAll() {
        return this.s.rows.some((row) => row.can_send)
            && !this.s.rows.some((row) => row.review || (row.main_qty > 0 && !row.can_send));
    }

    quantity(qty) {
        return formatFloat(qty);
    }

    label(action) {
        return {to_store: _t("To Store"), to_main: _t("To Main"), save: _t("Save")}[action];
    }

    select(action, rows) {
        this.s.error = "";
        this.s.selected = {action, rows: rows.map((row) => ({...row}))};
    }

    async move() {
        if (this.s.busy || !this.s.selected) {
            return;
        }
        const {action, rows} = this.s.selected;
        const id = this.headerId;
        this.s.busy = true;
        this.s.error = "";
        try {
            await this.orm.call("ab_inventory_header", "move_pending_batches", [
                [id], action, rows.map(({store, batch, stamp}) => ({store, batch, stamp})),
            ]);
            this.env.bus.trigger("AB_TRANSFER:PENDING_BATCHES_CHANGED");
            this.notification.add(_t("Pending batch balances updated."), {type: "success"});
            await this.refresh(id);
            await this.props.record.load();
        } catch (error) {
            this.s.error = error.data?.message || error.message;
        } finally {
            this.s.busy = false;
        }
    }
}

registry.category("view_widgets").add("ab_transfer_reservation_balances", {component: ReservationBatchBalances});
