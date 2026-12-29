/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export function batchPriceRows(text) {
    const lines = text.trim().split(/\r?\n/).filter((line) => line.trim());
    return lines.flatMap((line, index) => {
        const separator = line.includes("\t") ? "\t" : line.includes(";") ? ";" : ",";
        const cells = line.split(separator).map((cell) => cell.trim().replace(/^"(.*)"$/, "$1"));
        const [id, price] = cells;
        if (!index && cells.length === 2 && /^(?:batch(?:\s*(?:id|number))?|id)$/i.test(id)
                && /^(?:new\s+)?(?:selling\s+)?price$/i.test(price)) {
            return [];
        }
        if (cells.length !== 2 || !/^\d+$/.test(id) || !/^\d+(?:[.,]\d{1,3})?$/.test(price)) {
            throw new Error(_t("Line %s: enter a batch ID and a selling price.", index + 1));
        }
        return [{ id: Number(id), price: Number(price.replace(",", ".")) }];
    });
}

class BatchPriceDialog extends Component {
    static template = "ab_inventory_management.BatchPriceDialog";
    static components = { Dialog };
    static props = { batch: [Number, Boolean], close: Function };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.title = this.props.batch ? _t("Change Selling Price") : _t("Update Prices from Excel / CSV");
        this.state = useState({ text: "", reason: "", busy: false, error: "", preview: null });
    }

    async run(callback) {
        this.state.busy = true;
        this.state.error = "";
        try {
            await callback();
        } catch (error) {
            this.state.error = error.data?.message || error.message || _t("Could not update batch prices.");
        } finally {
            this.state.busy = false;
        }
    }

    preview() {
        return this.run(async () => {
            const text = this.props.batch ? `${this.props.batch}\t${this.state.text}` : this.state.text;
            this.state.preview = await this.orm.call("ab_product_source", "preview_batch_prices", [batchPriceRows(text)]);
        });
    }

    edit() {
        this.state.preview = null;
        this.state.error = "";
    }

    submit() {
        return this.run(async () => {
            const rows = this.state.preview.map((row) => ({
                id: row.id, old_price: row.old_price, price: row.price, stores: row.stores.map((store) => store.id),
            }));
            await this.orm.call("ab_product_source", "submit_batch_prices", [rows, this.state.reason]);
            this.props.close();
            this.action.doAction({ type: "ir.actions.client", tag: "soft_reload" });
        });
    }
}

registry.category("actions").add("ab_inventory_management.batch_price", (env, action) => {
    env.services.dialog.add(BatchPriceDialog, { batch: action.params.batch });
});
