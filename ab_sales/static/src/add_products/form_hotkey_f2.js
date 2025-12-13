/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { useService } from "@web/core/utils/hooks";
import { useExternalListener } from "@odoo/owl";

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.abSalesAddProductsNotification = useService("notification");
        this._abSalesF2Busy = false;
        useExternalListener(window, "keydown", (ev) => {
            // don't block the UI thread; ignore returned promise
            this._abSalesOnKeydown(ev);
        });
    },

    async _abSalesOnKeydown(ev) {
        if (ev.key !== "F2") {
            return;
        }
        if (document.body.classList.contains("modal-open")) {
            return;
        }
        if (this.props.resModel !== "ab_sales_header") {
            return;
        }

        ev.preventDefault();
        ev.stopPropagation();
        ev.stopImmediatePropagation();

        if (this._abSalesF2Busy) {
            return;
        }
        this._abSalesF2Busy = true;
        try {
            let resId = this.model?.root?.resId;
            if (!resId) {
                const saved = await this.saveButtonClicked({}); // save & stay on form
                resId = this.model?.root?.resId;
                if (!saved || !resId) {
                    return;
                }
            }

            await this.actionService.doActionButton({
                type: "object",
                name: "action_open_add_products",
                resModel: "ab_sales_header",
                resId,
                resIds: [resId],
                context: this.props.context,
            });
        } finally {
            this._abSalesF2Busy = false;
        }
    },
});
