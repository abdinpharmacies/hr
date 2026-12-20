/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

export class StaffHomepagePreview extends Component {
    static template = "ab_ecommerce_storefront.StaffHomepagePreview";
    static props = { ...standardActionServiceProps };
}

registry.category("actions").add("ab_storefront_homepage_preview", StaffHomepagePreview);
