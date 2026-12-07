/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class OfferProductIssue extends Component {
    static template = "ab_ecommerce_storefront.OfferProductIssue";
    static props = { ...standardFieldProps };

    setup() {
        this.offer = useState(this.props.record.model.root);
    }

    get reason() {
        return this.offer.data.product_issue_map?.[String(this.props.record.resId)] || "";
    }

    get label() {
        return this.reason || _t("Eligible for this offer");
    }
}

registry.category("fields").add("ab_offer_product_issue", {
    component: OfferProductIssue,
    supportedTypes: ["integer"],
});
