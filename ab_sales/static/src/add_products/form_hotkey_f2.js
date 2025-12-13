/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { useService } from "@web/core/utils/hooks";
import { useExternalListener } from "@odoo/owl";

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.abSalesAddProductsNotification = useService("notification");
        useExternalListener(window, "keydown", (ev) => this._abSalesOnKeydown(ev));
    },

    _abSalesOnKeydown(ev) {
        if (ev.key !== "F2") {
            return;
        }
        if (document.body.classList.contains("modal-open")) {
            return;
        }
        if (this.props.resModel !== "ab_sales_header") {
            return;
        }
        const resId = this.model?.root?.resId;
        if (!resId) {
            this.abSalesAddProductsNotification.add("Save the record first.", { type: "warning" });
            return;
        }

        ev.preventDefault();
        ev.stopPropagation();
        ev.stopImmediatePropagation();

        this.actionService.doActionButton({
            type: "object",
            name: "action_open_add_products",
            resModel: "ab_sales_header",
            resId,
            resIds: [resId],
            context: this.props.context,
        });
    },
});

