/** @odoo-module **/

import { Component, onWillStart, onWillUnmount, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

const MODEL = "ab_storefront_barcode_run";
const EVENT = "ab_ecommerce_storefront/barcodes_updated";

export class BarcodeDashboard extends Component {
    static template = "ab_ecommerce_storefront.BarcodeDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.bus = useService("bus_service");
        const params = this.props.action.params || {};
        this.runId = params.run_id || false;
        this.selectedIds = params.template_ids || [];
        this.state = useState({ loading: true, busy: false, error: "", data: null,
            scope: params.scope || "website", websiteId: params.website_id || false,
            source: "replica", batchSize: 100, allowClear: false });
        this.alive = true;
        this.sequence = 0;
        this.initialized = false;
        this.channel = `ab_ecommerce_storefront.barcodes.${user.userId}.${user.activeCompany.id}`;
        this.onProgress = () => {
            clearTimeout(this.eventTimer);
            this.eventTimer = setTimeout(() => this.refresh(), 150);
        };
        this.bus.subscribe(EVENT, this.onProgress);
        this.bus.addChannel(this.channel);
        onWillStart(() => this.refresh());
        onWillUnmount(() => {
            this.alive = false;
            clearTimeout(this.pollTimer);
            clearTimeout(this.eventTimer);
            this.bus.unsubscribe(EVENT, this.onProgress);
            this.bus.deleteChannel(this.channel);
        });
    }

    get run() { return this.state.data?.run; }
    get active() { return ["queued", "running", "paused"].includes(this.run?.state); }
    get canStart() { return this.state.data && !this.state.data.active_run_id && this.state.data.population > 0; }
    get canApply() { return this.run?.can_operate && ["review", "done"].includes(this.run?.state) && this.run.ready > 0; }
    get progress() {
        if (!this.run) return 0;
        if (this.run.phase === "snapshot") return Math.min(100, 100 * this.run.snapshot_count / (this.run.total || 1));
        return this.run.percent;
    }

    async refresh() {
        const sequence = ++this.sequence;
        clearTimeout(this.pollTimer);
        try {
            const data = await this.orm.silent.call(MODEL, "dashboard", [], {
                run_id: this.runId, scope: this.state.scope, website_id: this.state.websiteId,
                template_ids: this.selectedIds,
            });
            if (!this.alive || sequence !== this.sequence) return;
            this.state.data = data;
            this.state.websiteId = data.website_id;
            this.runId = data.run?.id || false;
            if (!this.initialized && data.run) {
                this.state.source = data.run.source;
                this.state.batchSize = data.run.batch_size;
            }
            this.initialized = true;
            this.state.error = "";
        } catch (error) {
            if (this.alive && sequence === this.sequence) {
                this.state.error = error.data?.message || _t("Barcode progress could not be refreshed. Please try again.");
            }
        } finally {
            if (this.alive && sequence === this.sequence) {
                this.state.loading = false;
                if (this.state.error || ["queued", "running"].includes(this.run?.state)) {
                    this.pollTimer = setTimeout(() => this.refresh(), 5000);
                }
            }
        }
    }

    async perform(method) {
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            if (method === "start_check") {
                this.runId = await this.orm.call(MODEL, method, [], {
                    scope: this.state.scope, website_id: this.state.websiteId, source: this.state.source,
                    batch_size: Number(this.state.batchSize), template_ids: this.selectedIds,
                });
            } else {
                const result = await this.orm.call(MODEL, method, [[this.runId]],
                    method === "action_apply_ready" ? { allow_clear: this.state.allowClear } : {});
                if (result === false) this.notification.add(_t("The request will take effect after the current batch."), { type: "info" });
            }
            await this.refresh();
        } catch (error) {
            this.notification.add(error.data?.message || _t("The barcode action failed. Please try again."), { type: "danger" });
        } finally {
            if (this.alive) this.state.busy = false;
        }
    }

    async changeScope(event) {
        this.runId = false;
        this.state.scope = event.target.value;
        await this.refresh();
    }

    async changeWebsite(event) {
        this.runId = false;
        this.state.websiteId = Number(event.target.value);
        await this.refresh();
    }

    openHistory() { return this.action.doAction("ab_ecommerce_storefront.barcode_run_history_action"); }

    async openActive() {
        const action = await this.orm.call(MODEL, "action_open_progress", [[this.state.data.active_run_id]]);
        return this.action.doAction(action);
    }

    openResults(status = false) {
        const domain = [["run_id", "=", this.runId]];
        if (status) domain.push(["status", "=", status]);
        return this.action.doAction({ type: "ir.actions.act_window", name: _t("Barcode Check Results"),
            res_model: "ab_storefront_barcode_run_item", views: [[false, "list"], [false, "form"]],
            domain, context: { create: false } });
    }
}

registry.category("actions").add("ab_ecommerce_storefront.barcode_dashboard", BarcodeDashboard);
