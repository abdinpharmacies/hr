/** @odoo-module **/

import { Component, EventBus, useEffect, useState, useSubEnv } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { AutoComplete } from "@web/core/autocomplete/autocomplete";
import { _t } from "@web/core/l10n/translation";
import { x2ManyCommands } from "@web/core/orm_service";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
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

// The native form fields sit between the product search and its batch table.
// Keep the selection scoped to this form, outside the persisted correction.
class CorrectionController extends FormController {
    setup() {
        super.setup();
        useSubEnv({ correctionPicker: { bus: new EventBus(), state: { product: null, picked: {} } } });
        this.notifications = useService("notification");
    }

    beforeVisibilityChange() {
        if (!this.model.root.isNew) {
            return super.beforeVisibilityChange();
        }
    }

    beforeUnload(event) {
        if (this.model.root.isNew && this.model.root.dirty) {
            event.preventDefault();
            event.returnValue = true;
            return;
        }
        return super.beforeUnload(event);
    }

    async onWillSaveRecord(record, changes) {
        if (record.isNew && record.data.new_type) {
            const ids = Object.keys(this.env.correctionPicker.state.picked);
            if (ids.length !== 1) {
                this.notifications.add(_t("Select one batch to save a draft, or use Review selection to submit all selected batches."), { type: "warning" });
                return false;
            }
            changes.batch_number = Number(ids[0]);
        }
        return super.onWillSaveRecord(record, changes);
    }
}

registry.category("views").add("inventory_correction_form", {
    ...formView,
    Controller: CorrectionController,
});

class BatchResults extends Component {
    static template = "ab_inventory_management.BatchResults";
    static components = { Dialog };
    static props = { close: Function, result: Object, openSubmitted: { type: Function, optional: true } };

    setup() {
        this.title = _t("Batch correction results");
    }

    openSubmitted() {
        this.props.close();
        return this.props.openSubmitted(this.props.result.request_ids);
    }
}

class ReviewDialog extends Dialog {
    static props = { ...Dialog.props, busy: Boolean };

    dismiss() {
        if (!this.props.busy) {
            return super.dismiss();
        }
    }
}

class BatchReview extends Component {
    static template = "ab_inventory_management.BatchReview";
    static components = { ReviewDialog };
    static props = { close: Function, product: Object, review: Object, values: Object, remove: Function, done: Function };

    setup() {
        this.orm = useService("orm");
        this.title = _t("Review batch corrections");
        this.state = useState({
            ...this.props.values,
            busy: false, error: "", rows: this.props.review.batches.map((batch) => ({
                ...batch,
                stores: batch.stores.map((store) => ({
                    ...store,
                    savedCount: String(store.saved),
                    pendingCount: String(store.pending_main + store.pending_store),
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

    get ready() {
        if (this.state.busy || !this.state.reason.trim()) {
            return false;
        }
        if (this.isPrice) {
            return true;
        }
        const valid = (n) => /^\d+$/.test(n) && Number(n) < 2147483648;
        return Boolean(this.state.category && this.state.unit && this.state.sales) && this.state.rows.every(
            (batch) => batch.stores.every((s) => valid(s.savedCount) && valid(s.pendingCount))
        );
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
                pending_count: Number(store.pendingCount),
                // Submit confirms the reviewed quantities for all stores together.
                counts_confirmed: true,
            })),
        }));
        let result;
        try {
            result = await this.orm.call("ab_inventory_correction", "submit_selected_batches", [
                this.props.product.id, rows, state.kind, state.reason, this.isPrice ? Number(state.price) : false,
                state.category?.id || false, state.unit?.id || false, state.sales?.id || false,
            ]);
        } catch (error) {
            state.busy = false;
            state.error = error.data?.message || _t("Check Batch Corrections before retrying. The result is unknown.");
            return;
        }
        this.props.close();
        await this.props.done(result, rows);
    }
}

class CorrectionProduct extends Component {
    static template = "ab_inventory_management.CorrectionProduct";
    static components = { BatchSearchInput };
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.state = useState(this.env.correctionPicker.state);
        this.placeholder = _t("Search by product name, code or barcode");
        this.sources = [{ placeholder: _t("Searching products…"), options: (term) => this.search(term) }];
    }

    onEdit() {
        this.env.correctionPicker.bus.trigger("edit");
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
            onSelect: () => this.env.correctionPicker.bus.trigger("select", product),
        }));
    }
}

registry.category("view_widgets").add("inventory_correction_product", { component: CorrectionProduct });

class CorrectionBatch extends Component {
    static template = "ab_inventory_management.CorrectionBatch";
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.action = useService("action");
        this.notifications = useService("notification");
        const { state, bus } = this.env.correctionPicker;
        this.state = useState(state);
        this.sequence = 0;
        useBus(bus, "select", ({ detail }) => this.selectProduct(detail));
        useBus(bus, "edit", () => this.onEdit());
        this.scheduleFilter = useDebounced(() => this.load(), 250);
        useEffect(() => this.reset(), () => [this.props.record]);
        useEffect(() => {
            if (!this.props.readonly && this.number && this.number !== this.state.selected?.id) {
                this.restore();
            }
        }, () => [this.props.record, this.props.record.resId, this.number, this.props.readonly]);
    }

    get number() {
        return this.props.record.data[this.props.name];
    }

    reset() {
        ++this.sequence;
        this.scheduleFilter.cancel();
        Object.assign(this.state, { picked: {}, product: null, selected: null, page: null, filter: "",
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
            if (!this.number) {
                return this.props.record.update(this.clearedValues());
            }
            return this.props.record.update({
                ...this.clearedValues(), batch_number: 0,
                line_ids: [x2ManyCommands.set([])], stock_snapshot: false,
            });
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
        if (!this.props.record.resId) {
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
            const record = this.props.record;
            if (!await record.checkValidity({ displayNotification: true }) || sequence !== this.sequence) {
                return;
            }
            const data = record.data;
            const values = {
                kind: data.new_type, price: data.selling_price, reason: data.reason || "",
                category: data.product_category, unit: data.stock_unit, sales: data.sales_unit,
            };
            if (!values.reason.trim()) {
                this.notifications.add(_t("Enter a reason on a draft correction."), { type: "warning" });
                return;
            }
            if (values.kind === "price" && !(values.price > 0 && values.price < 1e12)) {
                this.notifications.add(_t("Enter a valid corrected selling price."), { type: "warning" });
                return;
            }
            const review = await this.orm.call("ab_inventory_correction", "review_selected_batches",
                [state.product.id, this.selectionIds]);
            if (sequence !== this.sequence) {
                return;
            }
            if (!review.batches.length) {
                this.dialog.add(BatchResults, { result: { request_ids: [], failed: review.failed } });
                return this.load(state.page.page);
            }
            const openSubmitted = async (ids) => {
                await record.discard();
                this.reset();
                return this.action.doAction({
                    type: "ir.actions.act_window", name: _t("Batch Corrections"),
                    res_model: "ab_inventory_correction", views: [[false, "list"], [false, "form"]],
                    domain: [["id", "in", ids]],
                }, { stackPosition: "replaceCurrentAction" });
            };
            this.dialog.add(BatchReview, {
                review, values, product: state.product,
                remove: (batch) => this.mark(batch, false),
                done: (result, rows) => {
                    result.failed = [...review.failed, ...result.failed];
                    if (!result.failed.length) {
                        return openSubmitted(result.request_ids);
                    }
                    const failed = new Set(result.failed.map((batch) => batch.id));
                    for (const batch of rows) {
                        if (!failed.has(batch.id)) {
                            this.mark(batch, false);
                        }
                    }
                    this.dialog.add(BatchResults, { result, openSubmitted });
                    return this.load(state.page.page);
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
                ...(keep ? {} : { batch_number: batch.id }),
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
