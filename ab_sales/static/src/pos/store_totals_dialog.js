/** @odoo-module **/

import {Component, onMounted, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {useAutofocus, useService} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";
import {user} from "@web/core/user";
import {formatFloat} from "@web/views/fields/formatters";
import {balanceAgeLabel} from "./pos_balance_refresh";

const CACHE_PREFIX = "ab_sales_store_totals_v2";
const CACHE_LIFETIME_MS = 24 * 60 * 60 * 1000;

function cacheKey(productId, scope) {
    return `${CACHE_PREFIX}:${productId}:${scope}`;
}

export function normalizeReport(report) {
    if (!report || typeof report !== "object") return null;
    const sourceRows = Array.isArray(report.rows) ? report.rows : [];
    const rows = sourceRows.map(row => ({
        store_id: row.id, store_code: row.code, store_name: row.name,
        current: !!row.current, balance: Number.isFinite(row.qty) ? row.qty : false,
        source: report.state === "cached" ? "cached" : Number.isFinite(row.qty) ? "central" : "unavailable",
        refreshed_at: row.at || false,
    }));
    return {
        state: report.state === "known" ? "live" : report.state,
        scope: report.scope || false, product: report.product || "", total: report.total ?? null,
        rows, unit: sourceRows.find(row => row.unit)?.unit || "",
        refreshed_at: sourceRows.find(row => row.at)?.at || false,
        diagnostic: report.diagnostic || false,
    };
}

export function readCachedReport(productId, scope) {
    try {
        const saved = JSON.parse(localStorage.getItem(cacheKey(productId, scope)) || "null");
        if (!saved || saved.productId !== productId || saved.scope !== scope ||
                !Number.isFinite(saved.savedAt) || saved.savedAt > Date.now() ||
                Date.now() - saved.savedAt > CACHE_LIFETIME_MS ||
                !saved.report || saved.report.state !== "live" || saved.report.scope !== scope ||
                (saved.report.total !== null && !Number.isFinite(saved.report.total)) ||
                !Array.isArray(saved.report.rows) ||
                !saved.report.rows.some(row => Number.isFinite(row.balance)) ||
                !saved.report.rows.every(row =>
                    typeof row.store_code === "string" &&
                    typeof row.store_name === "string" && row.store_name &&
                    (row.balance === false || Number.isFinite(row.balance)))) {
            return null;
        }
        return saved;
    } catch {
        return null;
    }
}

export function clearCachedReport(productId, scope) {
    try { localStorage.removeItem(cacheKey(productId, scope)); } catch { }
}

export function saveCachedReport(productId, scope, report) {
    try {
        localStorage.setItem(cacheKey(productId, scope), JSON.stringify({
            productId, scope, savedAt: Date.now(), report,
        }));
    } catch { }
}

export class StoreTotalsDialog extends Component {
    static template = "ab_sales.StoreTotalsDialog";
    static components = {Dialog};
    static props = {
        productId: Number,
        storeId: {type: Number, optional: true},
        storeName: {type: String, optional: true},
        storeCode: {type: String, optional: true},
        sessionToken: {type: String, optional: true},
        scope: {type: String, optional: true},
        close: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.searchRef = useAutofocus({refName: "branchSearch", mobile: true});
        let locale = user.lang?.replaceAll("_", "-") || undefined;
        try {
            this.collator = new Intl.Collator(locale);
        } catch (error) {
            if (!(error instanceof RangeError)) throw error;
            locale = undefined;
            this.collator = new Intl.Collator();
        }
        this.locale = locale;
        this.state = useState({report: null, search: "", showZero: false, tab: "balance", loading: true,
            cachedAt: false, branchBalance: null});
        onMounted(async () => {
            const branchRequest = this.props.storeId
                ? this.orm.call("ab_sales_pos_api", "pos_refresh_search_balances", [], {
                    store_id: this.props.storeId, product_ids: [this.props.productId],
                    pos_hr_session_token: this.props.sessionToken || false,
                }).catch(() => null)
                : Promise.resolve(null);
            try {
                const reports = await this.orm.call("ab_sales_pos_api", "pos_all_branch_totals", [], {
                    product_ids: [this.props.productId], store_id: this.props.storeId || null,
                    include_rows: true, pos_hr_session_token: this.props.sessionToken || false,
                });
                const report = normalizeReport(reports?.[this.props.productId]);
                if (report?.scope) {
                    if (report.state === "live" && Number.isFinite(report.total) &&
                            report.rows.length && report.rows.every(row => Number.isFinite(row.balance))) {
                        saveCachedReport(this.props.productId, report.scope, report);
                    } else if (report.state !== "denied" &&
                            (report.state === "live" || ["timeout", "gateway_unavailable", "request_failed"].includes(report.diagnostic))) {
                        const saved = readCachedReport(this.props.productId, report.scope);
                        if (saved) {
                            this.state.cachedAt = saved.savedAt;
                            this.state.report = {...saved.report, state: "cached"};
                        }
                    } else {
                        clearCachedReport(this.props.productId, report.scope);
                    }
                }
                if (!this.state.report) {
                    this.state.report = report || {state: "unavailable", product: "", total: null, rows: []};
                }
            } catch {
                const saved = this.props.scope && readCachedReport(this.props.productId, this.props.scope);
                if (saved) {
                    this.state.cachedAt = saved.savedAt;
                    this.state.report = {...saved.report, state: "cached"};
                } else {
                    this.state.report = {state: "unavailable", product: "", total: null, rows: [], diagnostic: "request_failed"};
                }
            } finally {
                const branch = (await branchRequest)?.[this.props.productId];
                if (branch?.refresh_success === true && Number.isFinite(branch.balance)) {
                    this.state.branchBalance = branch.balance;
                }
                this.state.loading = false;
            }
        });
    }

    get title() {
        return _t("Store Balances");
    }

    get rows() {
        const terms = this.state.search.trim().toLocaleLowerCase(this.locale).split(/\s+/).filter(Boolean);
        const reported = this.state.report?.rows || [];
        const rows = this.state.branchBalance !== null && !reported.some(row => row.current)
            ? [...reported, {store_id: this.props.storeId, store_code: this.props.storeCode || "",
                store_name: this.props.storeName || "", current: true, balance: false}]
            : reported;
        return rows.filter(row => {
            const inTab = this.state.tab === "zero" ? row.balance === 0 : row.balance !== 0 || row.current;
            const text = `${row.store_code} ${row.store_name}`.toLocaleLowerCase(this.locale);
            return inTab && terms.every(term => text.includes(term));
        }).sort((left, right) => Number(!!right.current) - Number(!!left.current) ||
            (right.balance ?? -Infinity) - (left.balance ?? -Infinity) ||
            this.collator.compare(left.store_name, right.store_name));
    }

    get unit() {
        return this.state.report?.unit || "";
    }

    get cachedAge() {
        if (!this.state.cachedAt) return "";
        const stamp = new Date(this.state.cachedAt).toISOString().slice(0, 19).replace("T", " ");
        return balanceAgeLabel(stamp);
    }

    formatBalance(value) {
        return Number.isFinite(value) ? formatFloat(value, {digits: [16, 2]}) : "—";
    }

    clearSearch() {
        this.state.search = "";
        this.searchRef.el?.focus();
    }

    toggleZero(event) {
        this.state.showZero = event.target.checked;
        if (!this.state.showZero) this.state.tab = "balance";
    }
}
