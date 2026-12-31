/** @odoo-module **/
import {Component, useRef, useState} from "@odoo/owl";
import {useHotkey} from "@web/core/hotkeys/hotkey_hook";
import {Dialog} from "@web/core/dialog/dialog";
import {_t} from "@web/core/l10n/translation";

const EPSILON = 1e-7;
export const groupKey = group => group
    ? `${Number(group.stock_price).toFixed(8)}:${group.expiry || ""}:${group.batch_id || ""}:${group.revision || ""}`
    : "";
const unitRatio = line => (line.uom_factor || line.default_uom_factor || 1) / (line.default_uom_factor || 1);
const samePrice = (left, right) => Math.abs(left - right) <= 1e-8;

export function setPackageUnit(line, pack) {
    if (pack?.batch_id && !line.catalogUnit) {
        line.catalogUnit = {id: line.default_uom_id, name: line.default_uom_name,
            factor: line.default_uom_factor, category: line.uom_category_id};
    }
    const unit = pack?.batch_id ? pack : line.catalogUnit;
    if (!unit) return;
    Object.assign(line, {
        uom_category_id: unit.category,
        default_uom_id: unit.id,
        default_uom_name: unit.name,
        default_uom_factor: unit.factor,
        uom_id: unit.id,
        uom_name: unit.name,
        uom_factor: unit.factor,
    });
    if (!pack?.batch_id) delete line.catalogUnit;
}

export function distributionPlan(lines, details) {
    const originalSources = new Map();
    for (const source of details.inventory_json?.data || []) {
        if (!(source.qty > 0) || !Number.isFinite(source.source_id)) continue;
        const key = groupKey({stock_price: source.branch_price, expiry: source.exp_date || false,
            batch_id: source.package?.batch_id, revision: source.package?.revision});
        originalSources.set(key, Math.min(originalSources.get(key) ?? Infinity, source.source_id));
    }
    const grouped = new Map();
    for (const option of details.available_prices || []) {
        if (!option.group) continue;
        const key = groupKey(option.group);
        if (grouped.has(key)) {
            grouped.get(key).allowedPrices.push(option.price);
        } else {
            grouped.set(key, {...option, key, qty: Math.max(0, option.stock_qty ?? option.qty),
                allocated: 0, allowedPrices: [option.price]});
        }
    }
    const rows = [...grouped.values()].sort((left, right) =>
        (originalSources.get(left.key) ?? Infinity) - (originalSources.get(right.key) ?? Infinity));
    let total = 0;
    let excess = 0;
    let valid = true;
    for (const line of lines) {
        const amount = Math.max(0, Number(line.qty) || 0) * unitRatio(line);
        total += amount;
        if (line.stock_mode === "shortage") {
            excess += amount;
            continue;
        }
        const row = grouped.get(groupKey(line.selected_group));
        const take = row ? Math.min(amount, Math.max(0, row.qty - row.allocated)) : 0;
        if (row) row.allocated += take;
        excess += amount - take;
        if (amount - take > EPSILON || (row?.package?.batch_id && row.package.id !== line.uom_id)
            || (row && !row.allowedPrices.some(price => samePrice(price, line.sell_price / unitRatio(line))))) {
            valid = false;
        }
    }
    const deficit = Math.max(0, total - rows.reduce((sum, row) => sum + row.qty, 0));
    const requestedShortage = lines.filter(line => line.stock_mode === "shortage")
        .reduce((sum, line) => sum + line.qty * unitRatio(line), 0);
    if (Math.abs(requestedShortage - deficit) > EPSILON) valid = false;
    const hasPackages = rows.some(row => row.package?.batch_id) || lines.some(line => line.selected_group?.batch_id);
    if (!valid && !hasPackages) {
        for (const row of rows) {
            const take = Math.min(excess, Math.max(0, row.qty - row.allocated));
            row.allocated += take;
            excess -= take;
        }
    }
    const anchor = lines.find(line => line.stock_mode === "shortage")
        || lines.find(line => line.selected_group) || lines[0];
    rows.push({key: "shortage",
        price: hasPackages && anchor.stock_mode !== "shortage"
            ? (anchor.default_sell_price || 0) : anchor.sell_price / unitRatio(anchor),
        qty: deficit, allocated: valid ? requestedShortage : hasPackages ? 0 : excess, shortage: true});
    return {rows, total, valid, lines: JSON.parse(JSON.stringify(lines)),
        unit: hasPackages ? "" : lines[0].default_uom_name || lines[0].uom_name};
}

export function distributionLines(lines, rows, generateId) {
    if (!lines.length) return [];
    const available = rows.map(row => ({...row, remaining: Number(row.allocated)}));
    const result = [];
    const append = (original, row, amount, keepId) => {
        const line = JSON.parse(JSON.stringify(original));
        setPackageUnit(line, row.package);
        const ratio = unitRatio(line);
        const originalPrice = line.sell_price / ratio;
        const price = !row.shortage && row.allowedPrices?.some(value => samePrice(value, originalPrice))
            ? originalPrice : row.price;
        Object.assign(line, {id: keepId ? original.id : generateId("line"), qty: amount / ratio,
            qty_str: keepId && Math.abs(amount / ratio - original.qty) < EPSILON
                ? original.qty_str : String(amount / ratio),
            selected_group: row.shortage ? null : row.group, stock_mode: row.shortage ? "shortage" : "stock",
            allocation_version: 1, sell_price: price * ratio,
            sell_price_str: String(price * ratio), base_sell_price: price,
            net_amount: amount * price});
        if (!row.shortage) {
            line.unavailable_reason = "";
            line.unavailable_reason_other = "";
        }
        result.push(line);
    };
    for (const original of lines) {
        const row = available.find(candidate => candidate.shortage
            ? original.stock_mode === "shortage"
            : original.stock_mode !== "shortage" && candidate.key === groupKey(original.selected_group));
        if (!row) continue;
        const take = Math.min(row.remaining, original.qty * unitRatio(original));
        if (take > EPSILON) {
            append(original, row, take, true);
            row.remaining -= take;
        }
    }
    for (const row of available) {
        if (row.remaining > EPSILON) append(lines[0], row, row.remaining, false);
    }
    return result;
}

export class StockDistributionDialog extends Component {
    static template = "ab_sales.StockDistributionDialog";
    static components = {Dialog};
    static props = ["plan", "name", "apply", "cancel", "close"];
    setup() {
        this.state = useState({rows: JSON.parse(JSON.stringify(this.props.plan.rows)), error: ""});
        this.distributeButton = useRef("distributeButton");
        useHotkey("enter", () => this.distributeButton.el?.click(), {bypassEditableProtection: true});
    }
    get total() {
        return this.state.rows.reduce((sum, row) => sum + Number(row.allocated || 0), 0);
    }
    get previewLines() {
        return distributionLines(this.props.plan.lines || [], this.state.rows, () => "preview");
    }
    get amount() {
        return this.previewLines.length ? this.previewLines.reduce((sum, line) => sum + line.net_amount, 0)
            : this.state.rows.reduce((sum, row) => sum + Number(row.allocated || 0) * row.price, 0);
    }
    confirm() {
        if (this.state.rows.some(row => !Number.isFinite(Number(row.allocated)) || Number(row.allocated) < 0
            || Number(row.allocated) > row.qty + EPSILON)
            || Math.abs(this.total - this.props.plan.total) > EPSILON) {
            this.state.error = _t("Distribute the requested quantity within the available group balances.");
            return;
        }
        this.props.apply(this.state.rows);
        this.props.close();
    }
    cancel() {
        this.props.cancel();
        this.props.close();
    }
}
