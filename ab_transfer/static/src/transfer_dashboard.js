/** @odoo-module **/

import {Component, onMounted, useState} from "@odoo/owl";
import {_t} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";

class TransferDashboard extends Component {
    static template = "ab_transfer.TransferDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.s = useState({stores: [], storeId: 0, data: null, busy: true, error: ""});
        onMounted(() => this.refresh());
    }

    async refresh(storeId = this.s.storeId) {
        Object.assign(this.s, {busy: true, error: "", data: null, storeId});
        try {
            if (!this.s.stores.length) {
                this.s.stores = await this.orm.call("ab_transfer_header", "pending_stock_stores", []);
            }
            this.s.storeId ||= this.s.stores[0]?.id || 0;
            if (this.s.storeId) {
                this.s.data = await this.orm.call("ab_transfer_pending_receipt", "desk_dashboard", [this.s.storeId]);
            }
        } catch {
            this.s.error = _t("Could not load the transfer dashboard.");
        } finally {
            this.s.busy = false;
        }
    }

    changeStore(event) {
        return this.refresh(Number(event.target.value));
    }

    get metrics() {
        const data = this.s.data;
        const {count, complete} = data.incoming;
        const metrics = [
            {key: "outgoing", label: _t("Outgoing Pending"), value: data.outgoing_count,
                icon: "fa-hourglass-half", tone: "warning"},
            {key: "incoming", label: _t("Incoming to Receive"), value: count === null
                ? _t("Unavailable") : (complete ? count : `${count}+`), icon: "fa-download", tone: "primary"},
            {key: "dispatched", label: _t("Dispatched Today"), value: data.dispatched_today,
                icon: "fa-check", tone: "success"},
        ];
        if (data.drafts !== null) {
            metrics.unshift({key: "drafts", label: _t("My Saved Drafts"), value: data.drafts,
                icon: "fa-file-text-o", tone: "secondary"});
        }
        return metrics;
    }

    get queues() {
        return [
            {key: "incoming", heading: _t("Incoming"), rows: this.s.data.incoming.rows,
                unavailable: this.s.data.incoming.count === null},
            {key: "outgoing", heading: _t("Outgoing"), rows: this.s.data.outgoing},
        ];
    }

    statusLabel(status) {
        return {pending: _t("In Transit"), queued: _t("Queued for Central")}[status];
    }

    openTransfer(openOutgoing = false, transferKey = undefined) {
        const {storeId} = this.s;
        return this.action.doAction("ab_transfer.action_transfer_pos", {
            props: openOutgoing ? {storeId, openOutgoing, transferKey} : {initialStoreId: storeId},
        });
    }

    openReceipts(receiptKey = undefined) {
        return this.action.doAction("ab_transfer.action_pending_stock", {
            props: {storeId: this.s.storeId, receiptKey},
        });
    }

    openRow(queue, row) {
        return queue.key === "incoming" ? this.openReceipts(row.key) : this.openTransfer(true, row.key);
    }

    async openHistory() {
        const store = this.s.storeId;
        const history = await this.action.loadAction("ab_transfer.action_transfer_history");
        return this.action.doAction({
            ...history,
            domain: [...history.domain, "|", ["from_store_id", "=", store], ["to_store_id", "=", store]],
        });
    }
}

registry.category("actions").add("ab_transfer.dashboard", TransferDashboard);
