/** @odoo-module **/
import {Component, onMounted, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {useService} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";

export class StoreTotalsDialog extends Component {
    static template = "ab_sales.StoreTotalsDialog";
    static components = {Dialog};
    static props = {productId: Number, storeId: {type: Number, optional: true}, close: Function};
    setup() {
        this.orm = useService("orm");
        this.state = useState({report: null, error: "", showZero: false, tab: "balance"});
        onMounted(async () => {
            try {
                this.state.report = await this.orm.call("ab_sales_pos_api", "pos_store_totals", [], {
                    product_id: this.props.productId, store_id: this.props.storeId || false,
                });
            } catch (error) {
                this.state.error = error.data?.message || _t("Could not load store balances.");
            }
        });
    }
    get title() { return _t("Store Balances"); }
    get rows() {
        return this.state.report.rows.filter(r => this.state.tab === "zero" ? r.qty === 0 : r.qty !== 0 || r.source === "local");
    }
    toggleZero(ev) {
        this.state.showZero = ev.target.checked;
        if (!this.state.showZero) this.state.tab = "balance";
    }
}
