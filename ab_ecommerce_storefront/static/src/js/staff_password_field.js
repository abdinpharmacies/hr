/** @odoo-module **/

import { useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { CharField, charField } from "@web/views/fields/char/char_field";

export class StaffPasswordField extends CharField {
    static template = "ab_ecommerce_storefront.StaffPasswordField";

    setup() {
        super.setup();
        this.state = useState({ visible: false });
    }

    get toggleLabel() {
        return this.state.visible ? _t("Hide password") : _t("Show password");
    }

    toggleVisibility() {
        this.state.visible = !this.state.visible;
    }
}

registry.category("fields").add("ab_storefront_staff_password", {
    ...charField,
    component: StaffPasswordField,
    extractProps: (params) => ({ ...charField.extractProps(params), isPassword: true }),
});
