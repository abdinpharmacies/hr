/** @odoo-module **/

import {Component, onMounted, status, useEffect, useRef, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {useBus} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";
import {formatFloat} from "@web/core/utils/numbers";

const pendingReports = new Map();

function loadReport(orm, {storeId, productId, sessionToken}) {
    const key = JSON.stringify([storeId, productId, sessionToken]);
    if (!pendingReports.has(key)) {
        const request = orm.call("ab_sales_pos_api", "pos_product_store_balances", [], {
            store_id: storeId, product_id: productId, session_token: sessionToken,
        }).finally(() => pendingReports.delete(key));
        pendingReports.set(key, request);
    }
    return pendingReports.get(key);
}

export class StoreBalanceBadge extends Component {
    static template = "ab_branch_sync.StoreBalanceBadge";
    static props = {storeId: Number, productId: Number, sessionToken: String, revision: Number, service: Boolean, searchCard: Boolean, open: Function};

    setup() {
        this.state = useState({qty: null, partial: false});
        const button = useRef("button");
        useEffect(() => {
            if (this.props.service || !this.props.storeId || !this.props.productId || !this.props.sessionToken) {
                this.updateTotal(null);
                return;
            }
            let current = true;
            const refresh = () => {
                loadReport(this.env.services.orm, this.props).then(
                    (report) => { if (current) this.updateTotal(report); },
                    () => { if (current) this.updateTotal(null); },
                );
            };
            let observer;
            if (this.props.searchCard) {
                // A search page can contain many products below the scroll area.
                observer = new IntersectionObserver(entries => {
                    if (current && entries.some(entry => entry.isIntersecting)) {
                        observer.disconnect();
                        refresh();
                    }
                });
                observer.observe(button.el);
            } else {
                refresh();
            }
            return () => { current = false; observer?.disconnect(); };
        }, () => [this.props.revision, this.props.service]);
        useBus(this.env.bus, "ab_branch_sync:store-balances", ({detail}) => {
            if (detail.storeId === this.props.storeId && detail.productId === this.props.productId &&
                detail.sessionToken === this.props.sessionToken) this.updateTotal(detail.report);
        });
    }

    updateTotal(report) {
        const rows = report?.rows || [];
        const known = rows.filter(row => Number.isFinite(row.qty));
        this.state.qty = known.length ? known.reduce((sum, row) => sum + row.qty, 0) : null;
        this.state.partial = known.length > 0 && known.length < rows.length;
    }

    get label() {
        if (this.state.qty === null) return "—";
        const qty = formatFloat(this.state.qty, {digits: [16, 8], trailingZeros: false});
        return this.state.partial ? `≥ ${qty}` : qty;
    }

    get title() {
        return this.state.partial ? _t("Stock across reporting stores. Some stores are unavailable.") : _t("Stock across all stores");
    }
}

export class StoreBalancesDialog extends Component {
    static template = "ab_branch_sync.StoreBalancesDialog";
    static components = {Dialog};
    static props = {storeId: Number, productId: Number, sessionToken: String, close: Function};

    setup() {
        this.title = _t("Store Balances");
        this.state = useState({report: null, query: "", stock: "all", scope: "all", busy: false, error: ""});
        onMounted(() => this.refresh());
    }

    async refresh() {
        if (this.state.busy) return;
        this.state.busy = true;
        this.state.error = "";
        try {
            const report = await loadReport(this.env.services.orm, this.props);
            if (status(this) === "destroyed") return;
            this.state.report = {...report, rows: [...report.rows].sort((a, b) => Number(b.current) - Number(a.current) ||
                a.code.localeCompare(b.code, undefined, {numeric: true}))};
        } catch (error) {
            this.state.report = null;
            this.state.error = error.data?.message || _t("Could not load store balances.");
        } finally {
            const {storeId, productId, sessionToken} = this.props;
            if (status(this) !== "destroyed") {
                this.env.bus.trigger("ab_branch_sync:store-balances", {storeId, productId, sessionToken, report: this.state.report});
            }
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
