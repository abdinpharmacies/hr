/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { deserializeDate, formatDate } from "@web/core/l10n/dates";
import { formatFloat } from "@web/views/fields/formatters";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

class BranchBalance extends Component {
    static template = "ab_inventory_report.BranchBalance";
    static props = { ...standardFieldProps };

    setup() {
        this.state = useState({ expanded: false });
    }

    onToggle(event) {
        this.state.expanded = event.currentTarget.open;
    }

    get data() {
        return this.props.record.data;
    }

    quantity(value, precision) {
        return formatFloat(value, { digits: [24, precision], trailingZeros: false });
    }

    expiry(value) {
        return value ? formatDate(deserializeDate(value)) : "—";
    }
}

const fields = registry.category("fields");
fields.add("ab_inventory_report_batches", { component: BranchBalance, supportedTypes: ["json"] });
fields.add("ab_inventory_report_sales", { component: BranchBalance, supportedTypes: ["float"] });
