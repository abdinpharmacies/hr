import { DomainSelectorDialog } from "@web/core/domain_selector_dialog/domain_selector_dialog";
import { serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { SearchModel } from "@web/search/search_model";
import { listView } from "@web/views/list/list_view";

export class CashierPeriodSearchModel extends SearchModel {
    toggleSearchItem(searchItemId) {
        if (this.searchItems[searchItemId]?.name !== "cashier_custom_period") {
            return super.toggleSearchItem(searchItemId);
        }
        const day = luxon.DateTime.now().setZone(user.context.tz || "UTC");
        const domain = JSON.stringify([
            "&",
            ["payment_date", ">=", serializeDateTime(day.startOf("day"))],
            ["payment_date", "<=", serializeDateTime(day.endOf("day"))],
        ]);
        this.dialog.add(DomainSelectorDialog, {
            resModel: this.resModel,
            domain,
            context: this.globalContext,
            defaultConnector: "&",
            title: _t("Custom Period"),
            confirmButtonText: _t("Apply"),
            discardButtonText: _t("Cancel"),
            isDebugMode: this.isDebugMode,
            onConfirm: (selectedDomain) => this.splitAndAddDomain(selectedDomain),
        });
    }
}

registry.category("views").add("ab_accounting_cashier_live_report", {
    ...listView,
    SearchModel: CashierPeriodSearchModel,
});
