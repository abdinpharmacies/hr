/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ABMany2one } from "@ab_widgets/ab_many2one";

class JournalOpening extends Component {
    static template = "ab_sales_cashier.JournalOpening";
    static components = { ABMany2one };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.storeLabel = _t("Store");
        this.state = useState({store: false, accounts: [], notes: "", busy: false, error: ""});
        this.selectStore = this.selectStore.bind(this);
    }

    async selectStore(store) {
        this.state.store = store;
        this.state.accounts = [];
        this.state.error = "";
        if (!store?.id) return;
        this.state.busy = true;
        try {
            const accounts = await this.orm.call("ab_sales_cashier_api", "cashier_opening_accounts", [], {store_id:store.id});
            this.state.accounts = accounts.map(account => ({...account, amount:""}));
        } catch (err) {
            this.state.error = err?.data?.message || _t("Error happened.");
        } finally {
            this.state.busy = false;
        }
    }

    get counts() {
        return Object.fromEntries(this.state.accounts.flatMap(row => {
            const amount = row.amount.trim().replace("٫", ".");
            return amount ? [[row.id, amount]] : [];
        }));
    }

    async post() {
        if (this.state.busy || !this.state.store?.id || !Object.keys(this.counts).length) return;
        this.state.busy = true;
        this.state.error = "";
        try {
            const id = await this.orm.call("ab_sales_cashier_api", "cashier_post_opening", [], {
                store_id:this.state.store.id, counts:this.counts, notes:this.state.notes,
            });
            await this.action.doAction({
                type:"ir.actions.act_window", res_model:"ab_sales_cashier_header", res_id:id,
                views:[[false, "form"]],
            });
        } catch (err) {
            this.state.error = err?.data?.message || _t("Error happened.");
        } finally {
            this.state.busy = false;
        }
    }
}

registry.category("actions").add("ab_sales_cashier.opening", JournalOpening);
