/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onWillStart, useExternalListener, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { ABMany2many } from "@ab_widgets/ab_many2many";

const MIN_WINDOW_WIDTH = 980;
const MIN_WINDOW_HEIGHT = 620;

const clamp = (value, min, max) => Math.min(Math.max(value, min), max);

const toNumber = (value, fallback = 0) => {
    const parsed = parseFloat(value);
    return Number.isFinite(parsed) ? parsed : fallback;
};

const todayString = () => new Date().toISOString().slice(0, 10);

export class AbPurchaseOrderPlannerAction extends Component {
    static template = "ab_purchase_order.PlannerAction";
    static components = { ABMany2many };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({
            loading: true,
            analyzing: false,
            saving: false,
            confirming: false,
            stores: [],
            recentOrders: [],
            order: this._emptyOrder(),
            summarySearch: "",
            lineSearch: "",
            selectedSummaryId: false,
            windowX: 48,
            windowY: 32,
            windowWidth: Math.max(MIN_WINDOW_WIDTH, Math.min(window.innerWidth - 96, 1480)),
            windowHeight: Math.max(MIN_WINDOW_HEIGHT, Math.min(window.innerHeight - 64, 920)),
            windowMaximized: false,
            windowMinimized: false,
            sidebarCollapsed: false,
            windowClosed: false,
        });
        this.dragState = null;

        this.onWindowDragStart = this.onWindowDragStart.bind(this);
        this.onPointerMove = this.onPointerMove.bind(this);
        this.onPointerUp = this.onPointerUp.bind(this);
        this.toggleWindowMaximize = this.toggleWindowMaximize.bind(this);
        this.toggleWindowMinimize = this.toggleWindowMinimize.bind(this);
        this.toggleSidebarCollapsed = this.toggleSidebarCollapsed.bind(this);
        this.closeWindow = this.closeWindow.bind(this);
        this.newOrder = this.newOrder.bind(this);
        this.analyze = this.analyze.bind(this);
        this.save = this.save.bind(this);
        this.confirmOrder = this.confirmOrder.bind(this);
        this.onStoresUpdate = this.onStoresUpdate.bind(this);
        this.onLineBaseCodeInput = this.onLineBaseCodeInput.bind(this);

        useExternalListener(window, "pointermove", this.onPointerMove);
        useExternalListener(window, "pointerup", this.onPointerUp);

        onWillStart(async () => {
            const orderId = this.props.action?.params?.order_id || false;
            await this._loadPayload("planner_bootstrap", { order_id: orderId });
        });
    }

    _emptyOrder() {
        return {
            id: false,
            name: "New",
            state: "draft",
            analysis_days: 30,
            analysis_date: todayString(),
            store_ids: [],
            summaries: [],
            lines: [],
            changes: [],
            total_sales_qty: 0,
            total_balance: 0,
            total_need_qty: 0,
            total_selected_qty: 0,
        };
    }

    async _loadPayload(method, kwargs = {}) {
        this.state.loading = true;
        try {
            const payload = await this.orm.call("ab_purchase_order_api", method, [], kwargs);
            this._applyPayload(payload);
        } catch (error) {
            this.notification.add(error?.message || "Purchase planner request failed.", { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    _applyPayload(payload) {
        this.state.stores = payload?.stores || [];
        this.state.recentOrders = payload?.recent_orders || [];
        this.state.order = payload?.order || this._emptyOrder();
        if (!this.state.order.analysis_date) {
            this.state.order.analysis_date = todayString();
        }
        const summaryIds = new Set((this.state.order.summaries || []).map((summary) => summary.id));
        if (!summaryIds.has(this.state.selectedSummaryId)) {
            this.state.selectedSummaryId = this.state.order.summaries?.[0]?.id || false;
        }
    }

    windowStyle() {
        if (this.state.windowMaximized) {
            return "";
        }
        return `left:${this.state.windowX}px;top:${this.state.windowY}px;width:${this.state.windowWidth}px;height:${this.state.windowHeight}px;`;
    }

    onWindowDragStart(ev) {
        if (this.state.windowMaximized || this.state.windowMinimized) {
            return;
        }
        if (ev.target.closest("button, input, textarea, label")) {
            return;
        }
        this.dragState = {
            startX: ev.clientX,
            startY: ev.clientY,
            originX: this.state.windowX,
            originY: this.state.windowY,
        };
    }

    onPointerMove(ev) {
        if (!this.dragState) {
            return;
        }
        this.state.windowX = clamp(
            this.dragState.originX + (ev.clientX - this.dragState.startX),
            0,
            Math.max(0, window.innerWidth - 280)
        );
        this.state.windowY = clamp(
            this.dragState.originY + (ev.clientY - this.dragState.startY),
            0,
            Math.max(0, window.innerHeight - 120)
        );
    }

    onPointerUp() {
        this.dragState = null;
    }

    toggleWindowMaximize() {
        this.state.windowMaximized = !this.state.windowMaximized;
        this.state.windowMinimized = false;
    }

    toggleWindowMinimize() {
        this.state.windowMinimized = !this.state.windowMinimized;
    }

    toggleSidebarCollapsed() {
        this.state.sidebarCollapsed = !this.state.sidebarCollapsed;
    }

    async closeWindow() {
        this.state.windowClosed = true;
        await this.action.doAction({
            type: "ir.actions.act_window",
            name: "Purchase Orders",
            res_model: "ab_purchase_order",
            view_mode: "list,form",
        });
    }

    formatQty(value) {
        return toNumber(value, 0).toFixed(3).replace(/\.?0+$/, "");
    }

    formatDate(value) {
        if (!value) {
            return "-";
        }
        return String(value).slice(0, 10);
    }

    storeSelection() {
        const storeById = new Map((this.state.stores || []).map((store) => [store.id, store]));
        return (this.state.order.store_ids || []).map((storeId) => {
            const store = storeById.get(storeId);
            return {
                id: storeId,
                display_name: store?.name || String(storeId),
            };
        });
    }

    onStoresUpdate(value) {
        const ids = [];
        for (const row of Array.isArray(value) ? value : []) {
            const id = parseInt(row?.id, 10);
            if (Number.isInteger(id) && id > 0 && !ids.includes(id)) {
                ids.push(id);
            }
        }
        this.state.order.store_ids = ids;
    }

    onAnalysisDaysInput(ev) {
        this.state.order.analysis_days = Math.max(1, parseInt(ev.target.value || "0", 10) || 1);
    }

    onAnalysisDateInput(ev) {
        this.state.order.analysis_date = ev.target.value || todayString();
    }

    onSummarySearchInput(ev) {
        this.state.summarySearch = ev.target.value || "";
    }

    onLineSearchInput(ev) {
        this.state.lineSearch = ev.target.value || "";
    }

    selectSummary(summaryId) {
        this.state.selectedSummaryId = summaryId;
    }

    activeSummary() {
        return (this.state.order.summaries || []).find((summary) => summary.id === this.state.selectedSummaryId) || false;
    }

    visibleSummaries() {
        const search = (this.state.summarySearch || "").trim().toLowerCase();
        return (this.state.order.summaries || []).filter((summary) => {
            if (!search) {
                return true;
            }
            return [summary.base_code]
                .join(" ")
                .toLowerCase()
                .includes(search);
        });
    }

    visibleLines() {
        const search = (this.state.lineSearch || "").trim().toLowerCase();
        return (this.state.order.lines || []).filter((line) => {
            if (this.state.selectedSummaryId && line.summary_id !== this.state.selectedSummaryId) {
                return false;
            }
            if (!search) {
                return true;
            }
            return [line.base_code, line.product_code, line.name]
                .join(" ")
                .toLowerCase()
                .includes(search);
        });
    }

    _buildSummaryFromLines() {
        const rows = this.state.order.lines || [];
        const existingByCode = new Map((this.state.order.summaries || []).map((summary) => [summary.base_code, summary]));
        let nextTempId = -1;
        const grouped = new Map();
        for (const line of rows) {
            const code = String(line.base_code || "").trim().toUpperCase();
            if (!code) {
                continue;
            }
            line.base_code = code;
            let bucket = grouped.get(code);
            if (!bucket) {
                const existing = existingByCode.get(code);
                bucket = {
                    id: existing?.id || nextTempId--,
                    base_code: code,
                    sales_qty: 0,
                    balance: 0,
                    need_qty: 0,
                    suggested_qty: 0,
                    selected_qty: 0,
                    is_user_changed: false,
                };
                grouped.set(code, bucket);
            }
            bucket.sales_qty += toNumber(line.sales_qty, 0);
            bucket.balance += toNumber(line.balance, 0);
            bucket.need_qty += toNumber(line.need_qty, 0);
            bucket.suggested_qty += toNumber(line.suggested_qty, 0);
            bucket.selected_qty += toNumber(line.selected_qty, 0);
        }
        const summaries = Array.from(grouped.values())
            .map((summary) => ({
                ...summary,
                sales_qty: parseFloat(this.formatQty(summary.sales_qty)) || 0,
                balance: parseFloat(this.formatQty(summary.balance)) || 0,
                need_qty: parseFloat(this.formatQty(summary.need_qty)) || 0,
                suggested_qty: parseFloat(this.formatQty(summary.suggested_qty)) || 0,
                selected_qty: parseFloat(this.formatQty(summary.selected_qty)) || 0,
                is_user_changed:
                    parseFloat(this.formatQty(summary.suggested_qty)) !==
                    parseFloat(this.formatQty(summary.selected_qty)),
            }))
            .sort((a, b) => String(a.base_code || "").localeCompare(String(b.base_code || "")));
        const summaryIdByCode = new Map(summaries.map((summary) => [summary.base_code, summary.id]));
        for (const line of rows) {
            line.summary_id = summaryIdByCode.get(line.base_code) || false;
        }
        this.state.order.summaries = summaries;
        const ids = new Set(summaries.map((summary) => summary.id));
        if (!ids.has(this.state.selectedSummaryId)) {
            this.state.selectedSummaryId = summaries[0]?.id || false;
        }
    }

    recentOrders() {
        return this.state.recentOrders || [];
    }

    async openRecentOrder(orderId) {
        if (!orderId || orderId === this.state.order.id) {
            return;
        }
        await this._loadPayload("load_order", { order_id: orderId });
    }

    _rebalanceSummary(summaryId, totalQty) {
        const summary = (this.state.order.summaries || []).find((item) => item.id === summaryId);
        if (!summary) {
            return;
        }
        const lines = (this.state.order.lines || []).filter((line) => line.summary_id === summaryId);
        if (!lines.length) {
            summary.selected_qty = toNumber(totalQty, 0);
            return;
        }
        const weights = lines.map((line) => {
            const current = toNumber(line.selected_qty, 0);
            const suggested = toNumber(line.suggested_qty, 0);
            const needed = toNumber(line.need_qty, 0);
            return current || suggested || needed || 1;
        });
        const totalWeight = weights.reduce((acc, value) => acc + value, 0);
        let allocations;
        if (totalWeight <= 0) {
            const even = toNumber(totalQty, 0) / lines.length;
            allocations = lines.map(() => even);
        } else {
            allocations = weights.map((weight) => (toNumber(totalQty, 0) * weight) / totalWeight);
        }
        const rounded = allocations.map((value) => parseFloat(this.formatQty(value)) || 0);
        const diff = parseFloat(this.formatQty(toNumber(totalQty, 0) - rounded.reduce((acc, value) => acc + value, 0))) || 0;
        if (rounded.length) {
            rounded[0] = parseFloat(this.formatQty(rounded[0] + diff)) || 0;
        }
        lines.forEach((line, index) => {
            line.selected_qty = rounded[index];
        });
        summary.selected_qty = parseFloat(this.formatQty(rounded.reduce((acc, value) => acc + value, 0))) || 0;
        this._buildSummaryFromLines();
    }

    onSummaryQtyInput(summary, ev) {
        const nextQty = Math.max(0, toNumber(ev.target.value, 0));
        this._rebalanceSummary(summary.id, nextQty);
    }

    onLineQtyInput(line, ev) {
        const nextQty = Math.max(0, toNumber(ev.target.value, 0));
        line.selected_qty = nextQty;
        this._buildSummaryFromLines();
    }

    onLineBaseCodeInput(line, ev) {
        const normalized = String(ev.target.value || "")
            .trim()
            .toUpperCase();
        if (normalized) {
            line.base_code = normalized;
        } else {
            const pid = parseInt(line.product_id, 10) || 0;
            line.base_code = `BP_${String(pid).padStart(5, "0")}`;
        }
        this._buildSummaryFromLines();
    }

    async newOrder() {
        await this._loadPayload("new_order", {});
    }

    async analyze() {
        this.state.analyzing = true;
        try {
            const payload = await this.orm.call("ab_purchase_order_api", "analyze_order", [], {
                order_id: this.state.order.id,
                store_ids: this.state.order.store_ids || [],
                analysis_days: this.state.order.analysis_days,
                analysis_date: this.state.order.analysis_date,
            });
            this._applyPayload(payload);
            this.notification.add("Purchase analysis updated.", { type: "success" });
        } catch (error) {
            this.notification.add(error?.message || "Analyze failed.", { type: "danger" });
        } finally {
            this.state.analyzing = false;
        }
    }

    async save() {
        this.state.saving = true;
        try {
            const payload = await this.orm.call("ab_purchase_order_api", "save_order", [], {
                order_id: this.state.order.id,
                store_ids: this.state.order.store_ids || [],
                analysis_days: this.state.order.analysis_days,
                analysis_date: this.state.order.analysis_date,
                lines: (this.state.order.lines || []).map((line) => ({
                    id: line.id,
                    selected_qty: toNumber(line.selected_qty, 0),
                    base_code: String(line.base_code || "").trim().toUpperCase(),
                })),
            });
            this._applyPayload(payload);
            this.notification.add("Suggestions saved for this user.", { type: "success" });
        } catch (error) {
            this.notification.add(error?.message || "Save failed.", { type: "danger" });
        } finally {
            this.state.saving = false;
        }
    }

    async confirmOrder() {
        this.state.confirming = true;
        try {
            const payload = await this.orm.call("ab_purchase_order_api", "confirm_order", [], {
                order_id: this.state.order.id,
            });
            this._applyPayload(payload);
            this.notification.add("Purchase order confirmed.", { type: "success" });
        } catch (error) {
            this.notification.add(error?.message || "Confirm failed.", { type: "danger" });
        } finally {
            this.state.confirming = false;
        }
    }

    metricCards() {
        return [
            { key: "sales", label: "Sales Qty", value: this.formatQty(this.state.order.total_sales_qty) },
            { key: "balance", label: "Balance", value: this.formatQty(this.state.order.total_balance) },
            { key: "need", label: "Need Qty", value: this.formatQty(this.state.order.total_need_qty) },
            { key: "selected", label: "Selected Qty", value: this.formatQty(this.state.order.total_selected_qty) },
        ];
    }
}

registry.category("actions").add("ab_purchase_order.planner", AbPurchaseOrderPlannerAction);
