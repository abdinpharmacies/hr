/** @odoo-module **/

import { Component, onWillStart, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { formatFloat } from "@web/views/fields/formatters";
import { Pager } from "@web/core/pager/pager";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

class InventoryPivot extends Component {
    static template = "ab_inventory_report.InventoryPivot";
    static components = { Pager };
    static props = standardActionServiceProps;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.report = this.props.action.params.report_id;
        this.table = useRef("table");
        this.state = useState({ page: null, busy: false, flipped: false });
        onWillStart(() => this.load());
    }

    async load(offset = 0) {
        this.state.busy = true;
        try {
            this.state.page = await this.orm.call(
                "ab_inventory_report_template", "pivot_page", [[this.report], offset]
            );
            this.table.el?.scrollTo(0, 0);
        } finally {
            this.state.busy = false;
        }
    }

    async changePage({ offset }) {
        await this.load(offset);
    }

    get products() {
        const groups = new Map();
        for (const row of this.state.page.rows) {
            if (!groups.has(row.product)) {
                groups.set(row.product, []);
            }
            groups.get(row.product).push(row);
        }
        return Array.from(groups, ([product, rows]) => ({ product, rows }));
    }

    get timestamp() {
        return formatDateTime(deserializeDateTime(this.state.page.generated_at));
    }

    quantity(value) {
        return formatFloat(value, { digits: [16, 2] });
    }

    async exportExcel() {
        const action = await this.orm.call("ab_inventory_report_template", "action_export", [[this.report]]);
        return this.action.doAction(action);
    }
}
registry.category("actions").add("ab_inventory_report.pivot", InventoryPivot);
