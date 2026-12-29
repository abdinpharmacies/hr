/** @odoo-module **/

import { Component, useEffect, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { AutoComplete } from "@web/core/autocomplete/autocomplete";
import { _t } from "@web/core/l10n/translation";
import { x2ManyCommands } from "@web/core/orm_service";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { SelectionField, selectionField } from "@web/views/fields/selection/selection_field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

// Limit new choices without dropping the translated label of existing product corrections.
class CorrectionType extends SelectionField {
    get choices() {
        return super.choices.filter(({ value }) => value === "price" || value === "batch_unit");
    }
}

registry.category("fields").add("inventory_correction_type", {
    ...selectionField,
    component: CorrectionType,
});

class BatchSearchInput extends AutoComplete {
    static template = "ab_inventory_management.BatchSearchInput";

    onInput() {
        // A previous suggestion must not be selectable during the debounce delay.
        this.close();
        return super.onInput();
    }
}

class BatchReview extends Component {
    static template = "ab_inventory_management.BatchReview";
    static components = { Dialog, Many2XAutocomplete };
    static props = { close: Function, product: Object, review: Object, remove: Function, done: Function };

    setup() {
        this.orm = useService("orm");
        this.title = _t("Review batch corrections");
        this.categoryLabel = _t("Corrected Unit Category");
        this.salesLabel = _t("Default Sales Unit");
        this.unitLabel = _t("Correct Stock Unit");
        this.state = useState({
            kind: "price", price: "", reason: "", category: null, sales: null, unit: null,
            busy: false, error: "", rows: this.props.review.batches.map((batch) => ({
                ...batch,
                stores: batch.stores.map((store) => ({
                    ...store, savedCount: store.has_saved ? "" : "0",
                    pendingCount: store.has_pending ? "" : "0", verified: false,
                })),
            })),
        });
    }

    remove(batch) {
        this.props.remove(batch);
        this.state.rows = this.state.rows.filter((row) => row.id !== batch.id);
        this.state.error = "";
    }

    get isPrice() {
        return this.state.kind === "price";
    }

    get validPrice() {
        return Number(this.state.price) > 0 && Number(this.state.price) < 1e12 && /^\d+(\.\d{1,3})?$/.test(this.state.price);
    }

    get ready() {
        if (this.state.busy || !this.state.reason.trim()) {
            return false;
        }
        if (this.isPrice) {
            return this.validPrice;
        }
        const valid = (n) => /^\d+$/.test(n) && Number(n) < 2147483648;
        return Boolean(this.state.category && this.state.unit && this.state.sales) && this.state.rows.every(
            (batch) => batch.stores.every((s) => s.verified && valid(s.savedCount) && valid(s.pendingCount))
        );
    }

    async setUnit(field, records) {
        const value = records?.[0];
        this.state[field] = null;
        if (field === "category") {
            this.state.sales = null;
            this.state.unit = null;
        }
        for (const row of this.state.rows) {
            for (const store of row.stores) {
                store.verified = false;
            }
        }
        if (value) {
            const model = field === "category" ? "ab_product_uom_category" : "ab_product_uom";
            const fields = field === "category" ? ["display_name"] : ["display_name", "factor"];
            const category = this.state.category?.id;
            const [item] = await this.orm.read(model, [value.id], fields);
            if (category === this.state.category?.id) this.state[field] = item;
        }
    }

    async submit() {
        if (!this.ready) {
            return;
        }
        const state = this.state;
        state.busy = true;
        state.error = "";
        const rows = state.rows.map((batch) => ({
            id: batch.id, price: batch.price, snapshot: batch.snapshot,
            counts: this.isPrice ? [] : batch.stores.map((store) => ({
                store_id: store.id, saved_count: Number(store.savedCount),
                pending_count: Number(store.pendingCount), counts_confirmed: store.verified,
            })),
        }));
        let ids;
        try {
            ids = await this.orm.call("ab_inventory_correction", "submit_selected_batches", [
                this.props.product.id, rows, state.kind, state.reason, this.isPrice ? Number(state.price) : false,
                state.category?.id || false, state.unit?.id || false, state.sales?.id || false,
            ]);
        } catch (error) {
            state.busy = false;
            state.error = error.data?.message || _t("Check Batch Corrections before retrying. The result is unknown.");
            return;
        }
        this.props.close();
        this.props.done(ids);
    }
}

class CorrectionBatch extends Component {
    static template = "ab_inventory_management.CorrectionBatch";
    static components = { BatchSearchInput };
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.action = useService("action");
        this.state = useState({
            multiple: false, picked: {},
            product: null, page: null, filter: "", history: false, expanded: {},
            selected: null, busy: false, error: "",
        });
        this.sequence = 0;
        this.placeholder = _t("Search by product name, code or barcode");
        this.sources = [{ placeholder: _t("Searching products…"), options: (term) => this.search(term) }];
        this.scheduleFilter = useDebounced(() => this.load(), 250);
        useEffect(() => {
            if (!this.props.readonly && this.number && this.number !== this.state.selected?.id) {
                this.restore();
            }
        }, () => [this.props.record, this.props.record.resId, this.number, this.props.readonly]);
    }

    get number() {
        return this.props.record.data[this.props.name];
    }

    get productName() {
        return this.state.product?.name || "";
    }

    async search(term) {
        if (!term) {
            return [];
        }
        const products = await this.orm.call("ab_inventory_correction", "search_correction_products",
            [term, this.props.record.resId || false]);
        if (!products.length) {
            return [{ label: _t("No products with stock history found"), cssClass: "text-muted" }];
        }
        return products.map((product) => ({
            label: [product.code, product.name].filter(Boolean).join(" · "),
            onSelect: () => this.selectProduct(product),
        }));
    }

    reset() {
        ++this.sequence;
        this.scheduleFilter.cancel();
        Object.assign(this.state, { multiple: false, picked: {}, product: null, selected: null, page: null, filter: "",
            history: false, expanded: {}, busy: false, error: "" });
    }

    clearedValues() {
        return {
            selling_price: 0, reason: false, product_category: false, stock_unit: false,
            sales_unit: false, purchase_unit: false, reference_unit: false,
        };
    }

    onEdit() {
        if (this.state.product || this.number) {
            this.reset();
            if (this.number) {
                return this.props.record.update({
                    ...this.clearedValues(), batch_number: 0,
                    line_ids: [x2ManyCommands.set([])], stock_snapshot: false,
                });
            }
        }
    }

    selectProduct(product) {
        this.reset();
        this.state.product = product;
        return this.load();
    }

    restore() {
        this.reset();
        return this.load(0, this.number);
    }

    onFilterKey(event) {
        if (event.key === "Enter") {
            event.preventDefault();
            event.stopPropagation();
            this.scheduleFilter.cancel();
            this.load();
        }
    }

    filter(event) {
        this.state.filter = event.target.value;
        ++this.sequence;
        this.state.busy = true;
        this.scheduleFilter();
    }

    toggleHistory(event) {
        this.state.history = event.target.checked;
        return this.load();
    }

    toggle(id) {
        this.state.expanded[id] = !this.state.expanded[id];
    }

    async load(page = 0, selected = false) {
        const state = this.state;
        const record = this.props.record;
        const product = state.product?.id || false;
        if (!product && !record.resId) {
            return;
        }
        const sequence = ++this.sequence;
        Object.assign(state, { busy: true, error: "" });
        try {
            const result = await this.orm.call("ab_inventory_correction", "correction_product_batches",
                [product, page, state.filter, state.history, record.resId || false, selected]);
            if (sequence !== this.sequence || record !== this.props.record) {
                return;
            }
            state.product = result.product;
            state.page = result;
            state.expanded = this.number ? { [this.number]: true } : {};
            const row = result.batches.find((batch) => batch.id === this.number);
            if (row) {
                state.selected = row;
            }
        } catch (error) {
            if (sequence === this.sequence) {
                state.error = error.data?.message || _t("Could not load the correction preview.");
                if (state.filter) {
                    state.page = { ...state.page, batches: [], total: 0 };
                }
            }
        } finally {
            if (sequence === this.sequence) {
                state.busy = false;
            }
        }
    }

    get selectionIds() {
        return Object.keys(this.state.picked).map(Number);
    }

    get available() {
        return this.state.page.batches.filter((batch) => batch.active);
    }

    get pageSelected() {
        return this.available.length > 0 && this.available.every((batch) => this.state.picked[batch.id]);
    }

    setMode(multiple) {
        if (!multiple) {
            this.state.picked = {};
        }
        this.state.multiple = multiple;
        this.state.error = "";
    }

    togglePage() {
        const checked = !this.pageSelected;
        for (const batch of this.available) {
            this.mark(batch, checked);
        }
    }

    async selectAllMatching() {
        const sequence = ++this.sequence;
        const { product, filter, history } = this.state;
        Object.assign(this.state, { busy: true, error: "" });
        try {
            const ids = await this.orm.call("ab_inventory_correction", "correction_product_batches",
                [product.id, 0, filter, history], { all_matching: true });
            if (sequence === this.sequence) {
                for (const id of ids) {
                    this.state.picked[id] = true;
                }
            }
        } catch (error) {
            if (sequence === this.sequence) {
                this.state.error = error.data?.message || _t("Could not select the matching batches.");
            }
        } finally {
            if (sequence === this.sequence) {
                this.state.busy = false;
            }
        }
    }

    mark(batch, checked) {
        if (checked) {
            this.state.picked[batch.id] = true;
        } else {
            delete this.state.picked[batch.id];
        }
    }

    chooseBatch(batch) {
        if (this.state.multiple) {
            this.mark(batch, !this.state.picked[batch.id]);
        } else {
            return this.select(batch);
        }
    }

    async reviewSelection() {
        const state = this.state;
        if (state.busy || !this.selectionIds.length) {
            return;
        }
        const sequence = ++this.sequence;
        Object.assign(state, { busy: true, error: "" });
        try {
            const review = await this.orm.call("ab_inventory_correction", "review_selected_batches",
                [state.product.id, this.selectionIds]);
            if (sequence !== this.sequence) {
                return;
            }
            this.dialog.add(BatchReview, {
                review, product: state.product,
                remove: (batch) => this.mark(batch, false),
                done: (ids) => {
                    this.reset();
                    this.action.doAction({
                        type: "ir.actions.act_window", name: _t("Batch Corrections"),
                        res_model: "ab_inventory_correction", views: [[false, "list"], [false, "form"]],
                        domain: [["id", "in", ids]],
                    }, { stackPosition: "replaceCurrentAction" });
                },
            });
        } catch (error) {
            if (sequence === this.sequence) {
                state.error = error.data?.message || _t("Could not load the correction preview.");
            }
        } finally {
            if (sequence === this.sequence) {
                state.busy = false;
            }
        }
    }

    async select(batch, refresh = false) {
        const record = this.props.record;
        const state = this.state;
        if (state.busy || !batch.active || !state.product) {
            return;
        }
        const sequence = ++this.sequence;
        Object.assign(state, { busy: true, error: "" });
        try {
            const result = await this.orm.call("ab_inventory_correction", "preview_correction",
                [batch.id, false, record.resId || false, state.product.id]);
            if (sequence !== this.sequence || record !== this.props.record) {
                return;
            }
            const keep = this.number === batch.id;
            const previous = new Map(record.data.line_ids.records.map(({ data }) => [data.store_id.id, data]));
            const unchanged = JSON.stringify(record.data.stock_snapshot) === JSON.stringify(result.snapshot);
            const commands = [x2ManyCommands.set([])];
            for (const store of result.stores) {
                const old = keep && previous.get(store.id);
                commands.push(x2ManyCommands.create(false, {
                    store_id: { id: store.id, display_name: store.name },
                    stock_stage: store.status,
                    saved_count: old?.saved_count || 0,
                    pending_count: old?.pending_count || 0,
                    counts_confirmed: unchanged && Boolean(old?.counts_confirmed),
                }));
            }
            Object.assign(batch, result.batch);
            state.selected = batch;
            state.expanded[batch.id] = true;
            await record.update({
                ...(keep ? {} : { ...this.clearedValues(), batch_number: batch.id }),
                line_ids: commands, stock_snapshot: result.snapshot,
            });
            if (refresh && sequence === this.sequence) {
                state.filter = "";
                await this.load(0, batch.id);
            }
        } catch (error) {
            if (sequence === this.sequence) {
                state.error = error.data?.message || _t("Could not load the correction preview.");
            }
        } finally {
            if (sequence === this.sequence) {
                state.busy = false;
            }
        }
    }
}

class CorrectionPreview extends Component {
    static template = "ab_inventory_management.CorrectionPreview";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ busy: false, error: "", preview: null, number: null });
    }

    get preview() {
        return this.state.number === this.props.record.data.batch_number ? this.state.preview : null;
    }

    async review() {
        const record = this.props.record;
        const number = record.data.batch_number;
        Object.assign(this.state, { busy: true, error: "", preview: null, number });
        try {
            this.state.preview = await this.orm.call("ab_inventory_correction", "preview_correction",
                [number, true, record.resId || false]);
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

class BatchConversion extends Component {
    static template = "ab_inventory_management.BatchConversion";
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ ratio: 0 });
        useEffect(() => {
            const { sales_unit: sale, stock_unit: stock } = this.props.record.data;
            this.state.ratio = 0;
            if (!sale || !stock) return;
            let current = true;
            this.orm.read("ab_product_uom", [...new Set([sale.id, stock.id])], ["factor"]).then((units) => {
                if (current) this.state.ratio = units[0].factor / units.at(-1).factor;
            });
            return () => { current = false; };
        }, () => [this.props.record.data.sales_unit?.id, this.props.record.data.stock_unit?.id]);
    }
}
registry.category("view_widgets").add("inventory_batch_conversion", { component: BatchConversion });
