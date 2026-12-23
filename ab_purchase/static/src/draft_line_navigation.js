/** @odoo-module **/

import { status } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";
import { ListRenderer } from "@web/views/list/list_renderer";

const purchaseNumberFields = new Set([
    "qty", "bonus", "price", "price_discount", "purchase_price", "line_purchase_price", "line_cost",
]);

class DraftPurchaseLineRenderer extends ListRenderer {
    onCellKeydown(ev, group, record) {
        const direction = ev.key === "ArrowUp" ? -1 : ev.key === "ArrowDown" ? 1 : 0;
        if (!direction || ev.defaultPrevented || ev.isComposing
            || ev.altKey || ev.ctrlKey || ev.metaKey || ev.shiftKey
            || !record || record !== this.editedRecord || !this.props.editable || this.props.readonly
            || this.props.list.model.useSampleModel || !(ev.target instanceof HTMLInputElement)
            || ev.target.readOnly || ev.target.disabled) {
            return super.onCellKeydown(ev, group, record);
        }

        const cell = ev.target.closest("td[name]");
        const column = this.getColumns(record).find((col) => col.name === cell?.getAttribute("name"));
        if (!column || !purchaseNumberFields.has(column.name)) {
            return super.onCellKeydown(ev, group, record);
        }

        // At the first and last row, also suppress the input's default step action.
        ev.preventDefault();
        ev.stopPropagation();
        cell.closest("tbody")?.classList.add("o_keyboard_navigation");
        this.lastCreatingAction = false;

        const list = this.props.list;
        const index = list.records.indexOf(record);
        const nextRecord = index >= 0 && list.records[index + direction];
        if (!nextRecord || this.movingPurchaseLine || this.isCellReadonly(column, nextRecord)
            || this.evalInvisible(column.invisible, nextRecord) || !(column.name in nextRecord.data)) {
            return;
        }

        return this.editAdjacentPurchaseLine(list, nextRecord, column);
    }

    async editAdjacentPurchaseLine(list, record, column) {
        this.movingPurchaseLine = true;
        try {
            if (await list.leaveEditMode({ validate: true })
                && status(this) === "mounted" && this.props.list === list
                && !list.editedRecord && list.records.includes(record)
                && await list.enterEditMode(record)) {
                this.cellToFocus = { column, record };
            }
        } finally {
            this.movingPurchaseLine = false;
        }
    }
}

class DraftPurchaseLinesField extends X2ManyField {
    static components = { ...X2ManyField.components, ListRenderer: DraftPurchaseLineRenderer };
}

registry.category("fields").add("ab_purchase_draft_lines", {
    ...x2ManyField,
    component: DraftPurchaseLinesField,
    supportedTypes: ["one2many"],
});
