import {Component, onMounted, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {_t} from "@web/core/l10n/translation";
import {localization} from "@web/core/l10n/localization";
import {patch} from "@web/core/utils/patch";
import {SalesWorkspace} from "./workspace";

export class AbdinCustomerDialog extends Component {
    static template = "ab_crm_sales_workspace.AbdinCustomerDialog";
    static components = {Dialog};
    static props = ["close", "call", "saved", "phone?"];

    setup() {
        this.title = _t("Select Abdin customer");
        this.direction = localization.direction;
        this.state = useState({query: (this.props.phone || "").trim(), items: [], offset: 0, more: false,
            preview: null, replace: false, busy: false, error: "", searched: false});
        onMounted(() => {
            if (this.state.query) this.search();
        });
    }

    async run(action) {
        if (this.state.busy) return;
        this.state.busy = true;
        this.state.error = "";
        try { await action(); }
        catch (error) { this.state.error = error.data?.message || error.message; }
        finally { this.state.busy = false; }
    }

    async search(offset = 0) {
        return this.run(async () => {
            this.state.preview = null;
            this.state.replace = false;
            const result = await this.props.call("action_search_abdin_customers", [], {query: this.state.query, offset});
            Object.assign(this.state, {items: result.items, more: result.has_more, offset, searched: !!this.state.query.trim()});
        });
    }

    async select(item) {
        return this.run(async () => {
            this.state.preview = null;
            this.state.replace = false;
            this.state.preview = await this.props.call("action_preview_abdin_customer", [item.id]);
        });
    }

    async save() {
        if (!this.state.preview) return;
        return this.run(async () => {
            const preview = this.state.preview;
            await this.props.call("action_confirm_abdin_customer", [preview.customer.id, preview.fingerprint],
                {replace_confirmed: this.state.replace});
            this.props.close();
            await this.props.saved();
        });
    }
}

patch(SalesWorkspace.prototype, {
    get canSelectAbdinCustomer() {
        return !!(this.state.loggedIn && this.state.detail?.id && !this.state.busy && !this.state.navigating);
    },
    selectAbdinCustomer() {
        if (!this.canSelectAbdinCustomer) return;
        const id = this.state.detail.id;
        const context = this.context();
        this.dialog.add(AbdinCustomerDialog, {
            phone: this.state.detail.display_phone || this.state.detail.phone || "",
            call: (method, args = [], kwargs = {}) => this.orm.call("ab_crm_conversation", method, [[id], ...args], {...kwargs, context}),
            saved: async () => {
                if (!this.destroyed && this.state.detail?.id === id) await this.select(id);
            },
        });
    },
});
