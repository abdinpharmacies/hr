/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { formatFloat } from "@web/views/fields/formatters";

export class PurchasePriceDialog extends Component {
    static template = "ab_purchase.PriceConfirmation";
    static components = { Dialog };
    static props = { close: Function, preview: Object, resolve: Function };

    setup() {
        this.state = useState({ selected: [] });
        this.env.dialogData.dismiss = () => this.choose(false);
    }

    get title() {
        return _t("Update item-card prices?");
    }

    price(value) {
        return formatFloat(value, { digits: [16, 2] });
    }

    toggle(productId, checked) {
        this.state.selected = checked
            ? [...this.state.selected, productId]
            : this.state.selected.filter((selectedId) => selectedId !== productId);
    }

    choose(update) {
        this.props.resolve(update ? [...this.state.selected] : []);
        this.props.close();
    }
}

export class PurchasePriceController extends FormController {
    async onRecordSaved(record, changes) {
        await super.onRecordSaved(record, changes);
        await this.confirmCardPrices(record);
    }

    async beforeExecuteActionButton(params) {
        const saved = await super.beforeExecuteActionButton(params);
        if (saved !== false && params.name === "btn_submit_inventory") {
            await this.confirmCardPrices(this.model.root);
        }
        return saved;
    }

    async confirmCardPrices(record) {
        if (!record.resId) {
            return;
        }
        const args = [[record.resId]];
        const options = { context: record.context };
        while (true) {
            const preview = await this.orm.call("ab_purchase_header", "preview_card_prices", args, options);
            if (!preview.rows.length || this.priceDecision === preview.snapshot) {
                return;
            }
            const selected = await new Promise((resolve) => {
                this.dialogService.add(PurchasePriceDialog, { preview, resolve }, {
                    onClose: () => resolve([]),
                });
            });
            if (!selected.length) {
                this.priceDecision = preview.snapshot;
                return;
            }
            const result = await this.orm.call(
                "ab_purchase_header", "apply_card_prices", [...args, preview.snapshot, selected], options
            );
            if (!result.stale) {
                const current = await this.orm.call("ab_purchase_header", "preview_card_prices", args, options);
                this.priceDecision = current.snapshot;
                return;
            }
        }
    }
}

registry.category("views").add("ab_purchase_price_form", {
    ...formView,
    Controller: PurchasePriceController,
});
