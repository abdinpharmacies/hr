/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { deserializeDateTime, formatDateTime, today } from "@web/core/l10n/dates";
import { Pager } from "@web/core/pager/pager";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/views/fields/formatters";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const dailyFilters = (day = today().toISODate()) => ({
    search: "", status: "", start: day, end: day, group: "",
});

class PriceHistory extends Component {
    static template = "ab_inventory_management.PriceHistory";
    static props = standardActionServiceProps;
    static components = { Pager };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            filters: dailyFilters(), expanded: false, rows: [], statuses: [], offset: 0, total: 0, busy: false,
        });
        this.applied = dailyFilters();
        onWillStart(() => this.load());
    }

    async load(offset = 0, filters = { ...this.state.filters }) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const data = await this.orm.call("ab_purchase_header", "purchase_price_history", [filters, offset]);
            this.applied = filters;
            Object.assign(this.state, data, { offset });
        } finally {
            this.state.busy = false;
        }
    }

    showDay(day) {
        this.state.expanded = false;
        this.state.filters = dailyFilters(day);
        return this.load();
    }

    changeDay(event) {
        return this.showDay(event.target.value || undefined);
    }

    toggleFilters() {
        if (this.state.expanded) {
            return this.showDay(this.state.filters.start || undefined);
        }
        this.state.expanded = true;
    }

    page({ offset }) {
        return this.load(offset, this.applied);
    }

    get sections() {
        const key = this.applied.group;
        const label = {
            product_id: "product_name", user_id: "user_name", day: "day", invoice_status: "status_label",
        }[key];
        const groups = new Map();
        for (const row of this.state.rows) {
            const id = key ? row[key] : "all";
            if (!groups.has(id)) {
                groups.set(id, { id, title: row[label], rows: [] });
            }
            groups.get(id).rows.push(row);
        }
        return Array.from(groups.values());
    }

    timestamp(value) {
        return formatDateTime(deserializeDateTime(value));
    }

    price(value) {
        return formatFloat(value, { digits: [16, 2] });
    }

    open(model, id) {
        const form = model === "ab_product_source"
            ? "ab_product_source.ab_product_source_view_form"
            : "ab_purchase.ab_purchase_header_view_form";
        return this.action.doAction({
            type: "ir.actions.act_window", res_model: model, res_id: id,
            views: [[false, "form"]], target: "new", context: { form_view_ref: form, form_view_initial_mode: "readonly" },
        });
    }
}

registry.category("actions").add("ab_inventory_management.price_history", PriceHistory);
