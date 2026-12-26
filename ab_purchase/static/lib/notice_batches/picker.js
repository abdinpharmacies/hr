/** @odoo-module **/
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Dialog } from "@web/core/dialog/dialog";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { _t } from "@web/core/l10n/translation";

export class NoticeBatchDialog extends Component {
    static template = "ab_purchase.NoticeBatchDialog";
    static components = { Dialog };
    static props = { close: Function, storeId: Number, invoiceId: [Number, Boolean], excluded: Array, choose: Function };
    setup() {
        this.orm = useService("orm");
        this.state = useState({ query: "", rows: [], offset: 0, more: false, busy: false, error: "" });
        this.request = 0;
        onWillStart(() => this.search());
    }
    get title() { return _t("Choose a return batch"); }
    async search(offset = 0) {
        const request = ++this.request;
        this.state.busy = true;
        this.state.error = "";
        try {
            const result = await this.orm.call("ab_purchase_notice_header", "get_return_batch_candidates", [], {
                store_id: this.props.storeId, query: this.state.query,
                invoice_id: this.props.invoiceId, exclude_ids: this.props.excluded, offset,
            });
            if (request !== this.request) return;
            Object.assign(this.state, { rows: result.rows, offset, more: result.has_more });
        } catch (error) {
            if (request === this.request) this.state.error = error.data?.message || error.message || _t("Batch search failed.");
        } finally {
            if (request === this.request) this.state.busy = false;
        }
    }
    async select(row) {
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            await this.props.choose(row);
            this.props.close();
        } finally { this.state.busy = false; }
    }
}

export class NoticeBatchField extends Component {
    static template = "ab_purchase.NoticeBatchField";
    static props = { ...standardFieldProps, domain: { type: [Array, Function], optional: true } };
    setup() {
        this.dialog = useService("dialog");
        this.notification = useService("notification");
    }
    get label() {
        return this.props.record.data[this.props.name]?.display_name?.replace(/\s*\[\d+\]$/, "") || _t("Choose batch");
    }
    open() {
        const header = this.props.record.model.root.data;
        const storeId = header.store_id?.id || header.store_id?.[0];
        if (!storeId) {
            this.notification.add(_t("Select a store before choosing batches."), { type: "warning" });
            return;
        }
        const invoiceId = header.purchase_header_id?.id || header.purchase_header_id?.[0] || false;
        const excluded = (header.line_ids?.records || []).map(row => row.data.source_id?.id).filter(Boolean);
        this.dialog.add(NoticeBatchDialog, { storeId, invoiceId, excluded, choose: row =>
            this.props.record.update({ [this.props.name]: { id: row.source_id, display_name: row.label } }),
        });
    }
}
registry.category("fields").add("ab_notice_batch_picker", { component: NoticeBatchField, supportedTypes: ["many2one"] });
