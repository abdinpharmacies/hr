/** @odoo-module **/

import {Component, onMounted, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {useService} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";
import {formatFloat} from "@web/core/utils/numbers";

export class StoreBalancesDialog extends Component {
    static template = "ab_branch_sync.StoreBalancesDialog";
    static components = {Dialog};
    static props = {storeId: Number, productId: Number, sessionToken: String, close: Function};

    setup() {
        this.orm = useService("orm");
        this.title = _t("Store Balances");
        this.state = useState({report: null, query: "", stock: "all", scope: "all", busy: false, error: ""});
        onMounted(() => this.refresh());
    }

    async refresh() {
        if (this.state.busy) return;
        this.state.busy = true;
        this.state.error = "";
        try {
            const report = await this.orm.call("ab_sales_pos_api", "pos_product_store_balances", [], {
                store_id: this.props.storeId, product_id: this.props.productId, session_token: this.props.sessionToken,
            });
            report.rows.sort((a, b) => Number(b.current) - Number(a.current) ||
                a.code.localeCompare(b.code, undefined, {numeric: true}));
            this.state.report = report;
        } catch (error) {
            this.state.report = null;
            this.state.error = error.data?.message || _t("Could not load store balances.");
        } finally {
            this.state.busy = false;
        }
    }

    get visibleRows() {
        const {report, stock, scope, query} = this.state;
        const term = query.trim().toLocaleLowerCase();
        return (report?.rows || []).filter(row => {
            const status = row.qty === null ? "unknown" : row.qty > 0 ? "positive" : "zero";
            return (stock === "all" || status === stock) &&
                (scope === "all" || row.assigned === (scope === "assigned")) &&
                (!term || row.code.toLocaleLowerCase().includes(term) || row.name.toLocaleLowerCase().includes(term));
        });
    }

    formatQty(qty) {
        return formatFloat(qty, {digits: [16, 8], trailingZeros: false});
    }
}
