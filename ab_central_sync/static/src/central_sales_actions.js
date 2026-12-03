/** @odoo-module **/

import {registry} from "@web/core/registry";

// Saved links and client actions can open a screen without going through a menu.
registry.category("services").add("ab_central_sync.sales_navigation", {
    start() {
        const actions = registry.category("actions");
        for (const tag of ["ab_sales.pos", "ab_sales.bill_wizard", "ab_sales.return_ui", "ab_sales.cashier"]) {
            if (actions.contains(tag)) {
                actions.add(tag, () => "ab_sales.ab_sales_dashboard_action", {force: true});
            }
        }
    },
});
