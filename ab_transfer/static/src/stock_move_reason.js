/** @odoo-module **/

import {Component, xml} from "@odoo/owl";
import {_t} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";
import {standardFieldProps} from "@web/views/fields/standard_field_props";

export function stockMoveReasons() {
    return [
        {value: "inter_branch_transfer", label: _t("Inter-branch transfer")},
        {value: "major_slow_moving_cycle", label: _t("Major slow-moving stock cycle")},
        {value: "minor_slow_moving_cycle", label: _t("Minor slow-moving stock cycle")},
        {value: "near_expiry_cycle", label: _t("Near-expiry stock cycle")},
        {value: "expired_items", label: _t("Expired items")},
        {value: "other", label: _t("Other")},
    ];
}

export function stockMoveReasonLabel(value) {
    return stockMoveReasons().find((reason) => reason.value === value)?.label ?? (value || "");
}

class StockMoveReasonField extends Component {
    static props = {...standardFieldProps};
    static template = xml`<span t-esc="label"/>`;

    get label() {
        return stockMoveReasonLabel(this.props.record.data[this.props.name]);
    }
}

registry.category("fields").add("ab_transfer_stock_move_reason", {
    component: StockMoveReasonField,
    supportedTypes: ["char"],
});
