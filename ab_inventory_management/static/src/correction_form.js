/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { AutoComplete } from "@web/core/autocomplete/autocomplete";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

class CorrectionBatch extends Component {
    static template = "ab_inventory_management.CorrectionBatch";
    static components = { AutoComplete };
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.selected = useState({ id: false, label: "" });
        this.placeholder = _t("Search by batch ID or product name");
        this.sources = [{ options: (term) => this.search(term) }];
    }

    get value() {
        const number = this.props.record.data[this.props.name];
        if (!number) {
            return "";
        }
        if (number === this.selected.id) {
            return this.selected.label;
        }
        return this.props.record.data.batch_label || String(number);
    }

    async search(term) {
        if (!term.trim()) {
            return [];
        }
        const matches = await this.orm.call("ab_inventory_correction", "search_correction_batches", [term]);
        return matches.map((batch) => ({
            label: batch.label,
            onSelect: () => {
                this.selected.id = batch.id;
                this.selected.label = batch.label;
                return this.props.record.update({ [this.props.name]: batch.id });
            },
        }));
    }

    onChange({ inputValue }) {
        if (!inputValue.trim()) {
            return this.props.record.update({ [this.props.name]: 0 });
        }
    }
}

class CorrectionPreview extends Component {
    static template = "ab_inventory_management.CorrectionPreview";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ busy: false, error: "", preview: null, number: null, kind: null });
    }

    get batchNumber() {
        return this.props.record.data.batch_number;
    }

    get kind() {
        return this.props.record.data.new_type;
    }

    get preview() {
        return this.state.number === this.batchNumber && this.state.kind === this.kind
            ? this.state.preview
            : null;
    }

    find() {
        return this.load(false);
    }

    review() {
        return this.load(true);
    }

    async load(impact) {
        const record = this.props.record;
        const number = this.batchNumber;
        const kind = this.kind;
        if (!number || this.state.busy) {
            return;
        }
        Object.assign(this.state, { busy: true, error: "", preview: null, number, kind });
        try {
            if (!impact && !record.isNew && !(await record.isDirty())) {
                await this.orm.call("ab_inventory_correction", "action_find_affected_branches", [[record.resId]]);
                await record.load();
            } else {
                this.state.preview = await this.orm.call("ab_inventory_correction", "preview_correction", [
                    number, impact, record.resId || false,
                ]);
            }
        } catch (error) {
            this.state.error = error.data?.message || _t("Could not load the correction preview.");
        } finally {
            this.state.busy = false;
        }
    }
}

registry.category("fields").add("inventory_correction_batch", {
    component: CorrectionBatch,
    supportedTypes: ["integer"],
});
registry.category("view_widgets").add("inventory_correction_preview", { component: CorrectionPreview });
