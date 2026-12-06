import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";

export const metricLabels = () => ({
    active: _t("Active chats"), incoming: _t("Incoming"), outgoing: _t("Outgoing"),
    orders: _t("Website orders received"), failed: _t("Failed deliveries now"),
    uncertain: _t("Uncertain deliveries now"), messages: _t("Message activity"),
});

export const providerLabel = (provider) => ({
    phone: _t("Phone"), telegram: _t("Telegram"), whatsapp: _t("WhatsApp"), website: _t("Website"),
}[provider] || provider);

export function openConversation(action, row) {
    return action.doAction("ab_crm_sales_workspace.action_workspace", {
        additionalContext: {
            chatter_conversation_id: row.conversation_id,
            chatter_website_target: row.website_target || false,
        },
    });
}

export class DashboardDetails extends Component {
    static template = "ab_crm_dashboard.Details";
    static components = { Dialog };
    static props = ["close", "metric", "filters", "title"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ rows: [], next: 0, loading: false, error: false });
        onMounted(() => this.load());
        onWillUnmount(() => { this.destroyed = true; });
    }

    async load() {
        if (this.state.loading || this.state.next === false) return;
        this.state.loading = true;
        this.state.error = false;
        try {
            const result = await this.orm.call("ab_crm_dashboard_api", "get_details", [], {
                metric: this.props.metric, filters: this.props.filters, cursor: this.state.next, limit: 25,
            });
            if (this.destroyed) return;
            const keys = new Set(this.state.rows.map(row => row.key));
            this.state.rows.push(...result.rows.filter(row => !keys.has(row.key)));
            this.state.next = result.next_cursor;
        } catch {
            if (!this.destroyed) this.state.error = true;
        } finally {
            if (!this.destroyed) this.state.loading = false;
        }
    }

    async open(row) {
        await openConversation(this.action, row);
        this.props.close();
    }

    timestamp(value) { return value ? formatDateTime(deserializeDateTime(value)) : ""; }
    providerLabel(provider) { return providerLabel(provider); }
}

export class Dashboard extends Component {
    static template = "ab_crm_dashboard.Overview";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.labels = metricLabels();
        this.metricIcons = { active: "fa-comments", incoming: "fa-arrow-circle-down", outgoing: "fa-paper-plane",
            orders: "fa-shopping-bag", failed: "fa-exclamation-circle", uncertain: "fa-clock-o" };
        this.state = useState({ filters: { range: "7", branch_id: false, channel_id: false }, data: null,
            loading: false, error: false, healthTesting: false, healthError: false });
        this.generation = 0;
        this.visible = () => { if (!document.hidden) this.refresh(); };
        onMounted(() => {
            this.refresh();
            this.timer = setInterval(this.visible, 60000);
            document.addEventListener("visibilitychange", this.visible);
        });
        onWillUnmount(() => {
            this.destroyed = true;
            clearInterval(this.timer);
            document.removeEventListener("visibilitychange", this.visible);
        });
    }

    async refresh() {
        if (this.destroyed || document.hidden) return;
        if (this.state.loading || this.state.healthTesting) { this.pending = true; return; }
        this.state.loading = true;
        const generation = this.generation;
        const filters = { ...this.state.filters };
        try {
            const data = await this.orm.call("ab_crm_dashboard_api", "get_overview", [], { filters });
            if (this.destroyed || generation !== this.generation) return;
            this.state.data = data;
            this.state.error = false;
            this.state.filters.start = data.filters.start;
            this.state.filters.end = data.filters.end;
        } catch {
            if (!this.destroyed && generation === this.generation) this.state.error = true;
        } finally {
            if (!this.destroyed) {
                this.state.loading = false;
                if (this.pending) { this.pending = false; this.refresh(); }
            }
        }
    }

    changeFilter(name, event) {
        this.state.filters[name] = ["branch_id", "channel_id"].includes(name) ? Number(event.target.value) || false : event.target.value;
        if (name === "branch_id") this.state.filters.channel_id = false;
        this.generation++;
        this.refresh();
    }

    async testConnections() {
        if (this.state.loading || this.state.healthTesting || this.destroyed) return;
        this.state.healthTesting = true;
        this.state.healthError = false;
        const generation = this.generation;
        try {
            const result = await this.orm.call("ab_crm_dashboard_api", "test_channel_connections", [], {
                filters: { ...this.state.filters },
            });
            if (!this.destroyed && generation === this.generation) this.state.data.channel_health = result;
        } catch {
            if (!this.destroyed && generation === this.generation) this.state.healthError = true;
        } finally {
            if (!this.destroyed) {
                this.state.healthTesting = false;
                if (this.pending) { this.pending = false; this.refresh(); }
            }
        }
    }

    healthLabel(status) {
        return ({ online: _t("Online"), offline: _t("Offline"), ready: _t("Ready"),
            disabled: _t("Disabled"), attention: _t("Needs attention"),
            unconfigured: _t("Not configured"), unknown: _t("Not verified") })[status] || _t("Not verified");
    }

    details(metric, extra = {}) {
        const filters = this.state.data.filters;
        this.dialog.add(DashboardDetails, {
            metric, title: this.labels[metric],
            filters: { range: "custom", start: filters.start, end: filters.end,
                branch_id: filters.branch_id, channel_id: filters.channel_id, ...extra },
        });
    }

    open(row) { return openConversation(this.action, row); }
    timestamp(value) { return value ? formatDateTime(deserializeDateTime(value)) : ""; }
    providerLabel(provider) { return providerLabel(provider); }
    daySummary(day) { return _t("%s: %s incoming, %s outgoing", day.day, day.incoming, day.outgoing); }
    get metricKeys() { return ["active", "incoming", "outgoing", "orders", "failed", "uncertain"]; }
    get maxDay() { return Math.max(1, ...this.state.data.days.map(day => day.incoming + day.outgoing)); }
    get maxProvider() { return Math.max(1, ...this.state.data.providers.map(item => item.count)); }
}

registry.category("actions").add("ab_crm_dashboard.overview", Dashboard);
