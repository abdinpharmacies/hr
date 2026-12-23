/** @odoo-module **/

import { useEffect, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useBus } from "@web/core/utils/hooks";
import { ListRenderer } from "@web/views/list/list_renderer";
import { listView } from "@web/views/list/list_view";

const badges = {
    empty: { label: _t("No stock pending"), color: "text-bg-secondary" },
    pending: { label: _t("Stock pending"), color: "text-bg-info" },
    review: { label: _t("Review needed"), color: "text-bg-warning" },
    unavailable: { label: _t("Pending status unavailable"), color: "text-bg-light" },
};

class PendingInventoryRenderer extends ListRenderer {
    static recordRowTemplate = "ab_transfer.PendingInventoryRecordRow";

    setup() {
        super.setup();
        this.pendingBadges = useState({ statuses: {}, failed: false });
        this.badgeRequest = 0;
        useEffect(
            () => {
                void this.loadPendingBadges();
            },
            () => [this.props.list.id, this.props.list.records.map((record) => record.id).join(",")]
        );
        useBus(this.env.bus, "AB_TRANSFER:PENDING_BATCHES_CHANGED", () => this.loadPendingBadges());
    }

    async loadPendingBadges() {
        const request = ++this.badgeRequest;
        const list = this.props.list;
        const ids = [...new Set(list.records.map((record) => record.resId).filter(Boolean))];
        this.pendingBadges.statuses = {};
        this.pendingBadges.failed = false;
        if (!ids.length || list.model.useSampleModel) {
            return;
        }
        try {
            const statuses = await this.orm.silent.call(
                "ab_inventory_header", "pending_batch_statuses", [ids], { context: list.context }
            );
            if (request === this.badgeRequest) {
                this.pendingBadges.statuses = statuses;
            }
        } catch {
            if (request === this.badgeRequest) {
                this.pendingBadges.failed = true;
            }
        }
    }

    pendingBatchBadge(resId) {
        if (resId) {
            return badges[this.pendingBadges.failed ? "unavailable" : this.pendingBadges.statuses[resId]];
        }
    }
}

registry.category("views").add("ab_transfer_pending_inventory", {
    ...listView,
    Renderer: PendingInventoryRenderer,
});
