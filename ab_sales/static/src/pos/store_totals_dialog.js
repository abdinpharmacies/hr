/** @odoo-module **/
import {Component, onMounted, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {useAutofocus, useService} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";
import {user} from "@web/core/user";

export class StoreTotalsDialog extends Component {
    static template = "ab_sales.StoreTotalsDialog";
    static components = {Dialog};
    static props = {
        productId: Number, storeId: {type: Number, optional: true},
        sessionToken: {type: String, optional: true}, close: Function,
    };
    setup() {
        this.orm = useService("orm");
        this.branchSearch = useAutofocus({refName: "branchSearch", mobile: true});
        let locale = user.lang?.replaceAll("_", "-") || undefined;
        try {
            this.collator = new Intl.Collator(locale);
        } catch (error) {
            if (!(error instanceof RangeError)) throw error;
            locale = undefined;
            this.collator = new Intl.Collator();
        }
        this.locale = locale;
        this.state = useState({report: null, error: "", search: "", showZero: false, tab: "balance"});
        onMounted(async () => {
            try {
                const reports = await this.orm.call("ab_sales_pos_api", "pos_all_branch_totals", [], {
                    product_ids: [this.props.productId], store_id: this.props.storeId, include_rows: true,
                    pos_hr_session_token: this.props.sessionToken,
                });
                this.state.report = reports[this.props.productId];
                if (!this.state.report) {
                    this.state.error = _t("Could not load store balances.");
                }
            } catch (error) {
                this.state.error = error.data?.message || _t("Could not load store balances.");
            }
        });
    }
    get title() { return _t("Store Balances"); }
    clearSearch() {
        this.state.search = "";
        this.branchSearch.el?.focus();
    }

    get rows() {
        const terms = this.state.search.trim().toLocaleLowerCase(this.locale).split(/\s+/);
        return this.state.report.rows.filter(row => {
            const matchesTab = this.state.tab === "zero" ? row.qty === 0 : row.qty !== 0 || row.current;
            const name = `${row.code} ${row.name}`.toLocaleLowerCase(this.locale);
            return matchesTab && terms.every(term => name.includes(term));
        }).sort((left, right) => Number(!!right.current) - Number(!!left.current) ||
            (right.qty ?? -Infinity) - (left.qty ?? -Infinity) || this.collator.compare(left.name, right.name));
    }
    toggleZero(ev) {
        this.state.showZero = ev.target.checked;
        if (!this.state.showZero) this.state.tab = "balance";
    }
}
