/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { useService } from "@web/core/utils/hooks";
import { Component, useExternalListener } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

const BARCODE_START_KEY = "F12";
const BARCODE_END_KEY = "Enter";

class AbSalesBarcodeSelectDialog extends Component {
    static template = "ab_sales.BarcodeSelectDialog";
    static components = { Dialog };
    static props = {
        products: Array,
        onSelect: Function,
        close: Function,
    };

    selectProduct(product) {
        if (this.props.onSelect) {
            this.props.onSelect(product);
        }
        if (this.props.close) {
            this.props.close();
        }
    }
}

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.abSalesAddProductsNotification = useService("notification");
        this.abSalesBarcodeOrm = useService("orm");
        this.abSalesBarcodeDialog = useService("dialog");
        this._abSalesF2Busy = false;
        this._abSalesBarcodeActive = false;
        this._abSalesBarcodeBuffer = "";
        useExternalListener(
            window,
            "keydown",
            (ev) => {
                // don't block the UI thread; ignore returned promise
                this._abSalesOnKeydown(ev);
            },
            { capture: true }
        );
    },

    _abSalesGetStoreContext() {
        const storeValue = this.model?.root?.data?.store_id;
        let storeId = null;
        let storeName = "";
        if (Array.isArray(storeValue)) {
            storeId = storeValue[0];
            storeName = storeValue[1] || "";
        } else if (typeof storeValue === "number") {
            storeId = storeValue;
        }
        const ctx = {};
        if (storeId) {
            ctx.pos_store_id = storeId;
        }
        if (storeName) {
            ctx.pos_store_name = storeName;
        }
        return ctx;
    },

    async _abSalesReloadIfRequested(closeParams) {
        if (!closeParams?.ab_sales_refresh) {
            return;
        }
        // reload current record so new lines appear
        await this.model.load();
    },

    async _abSalesOnKeydown(ev) {
        if (this._abSalesHandleBarcodeKeydown(ev)) {
            return;
        }
        if (ev.key === "F12" && this.env?.config?.viewType === "form") {
            ev.preventDefault();
            ev.stopPropagation();
            return;
        }
        if (ev.key !== "F2") {
            return;
        }
        if (document.body.classList.contains("modal-open")) {
            return;
        }
        if (this.props.resModel !== "ab_sales_header") {
            return;
        }

        ev.preventDefault();
        ev.stopPropagation();
        ev.stopImmediatePropagation();

        if (this._abSalesF2Busy) {
            return;
        }
        this._abSalesF2Busy = true;
        try {
            // Always save first so the active store (and other pending changes)
            // are applied before opening the search window.
            const saved = await this.saveButtonClicked({}); // save & stay on form
            const resId = this.model?.root?.resId;
            if (!saved || !resId) {
                return;
            }

            await this.actionService.doActionButton({
                type: "object",
                name: "action_open_add_products",
                resModel: "ab_sales_header",
                resId,
                resIds: [resId],
                context: { ...(this.props.context || {}), ...this._abSalesGetStoreContext() },
                onClose: (closeParams) => this._abSalesReloadIfRequested(closeParams),
            });
        } finally {
            this._abSalesF2Busy = false;
        }
    },

    async beforeExecuteActionButton(clickParams) {
        // Ensure Add Products opened from the form button reloads the record only
        // when the dialog is closed after applying.
        if (
            clickParams?.type === "object" &&
            clickParams?.name === "action_open_add_products" &&
            clickParams?.resModel === "ab_sales_header"
        ) {
            clickParams.onClose = (closeParams) => this._abSalesReloadIfRequested(closeParams);
            clickParams.context = { ...(clickParams.context || {}), ...this._abSalesGetStoreContext() };
        }
        return super.beforeExecuteActionButton(...arguments);
    },

    _abSalesResetBarcodeBuffer() {
        this._abSalesBarcodeActive = false;
        this._abSalesBarcodeBuffer = "";
    },

    _abSalesHandleBarcodeKeydown(ev) {
        if (this.props.resModel !== "ab_sales_header") {
            return false;
        }
        if (ev.key === BARCODE_START_KEY) {
            ev.preventDefault();
            ev.stopPropagation();
            ev.stopImmediatePropagation();
            this._abSalesBarcodeActive = true;
            this._abSalesBarcodeBuffer = "";
            return true;
        }
        if (!this._abSalesBarcodeActive) {
            return false;
        }
        ev.preventDefault();
        ev.stopPropagation();
        ev.stopImmediatePropagation();
        if (ev.key === BARCODE_END_KEY) {
            const barcode = (this._abSalesBarcodeBuffer || "").trim();
            this._abSalesResetBarcodeBuffer();
            if (barcode) {
                this._abSalesHandleBarcodeScan(barcode);
            }
            return true;
        }
        if (ev.key === "Escape") {
            this._abSalesResetBarcodeBuffer();
            return true;
        }
        if (ev.key && ev.key.length === 1) {
            this._abSalesBarcodeBuffer += ev.key;
            return true;
        }
        return true;
    },

    async _abSalesHandleBarcodeScan(barcode) {
        try {
            if (document.body.classList.contains("modal-open")) {
                return;
            }
            const status = this.model?.root?.data?.status;
            if (status && status !== "prepending") {
                this.abSalesAddProductsNotification.add(
                    "Invoice is not editable.",
                    { type: "warning" }
                );
                return;
            }
            const headerId = await this._abSalesEnsureSavedHeader();
            if (!headerId) {
                this.abSalesAddProductsNotification.add(
                    "Please save the invoice before scanning.",
                    { type: "warning" }
                );
                return;
            }

            const products = await this._abSalesFetchProductsForBarcode(barcode);
            if (!products.length) {
                this.abSalesAddProductsNotification.add(
                    `No product found for barcode ${barcode}.`,
                    { type: "warning" }
                );
                return;
            }
            if (products.length === 1) {
                await this._abSalesApplyBarcodeProduct(products[0].id);
                await this._abSalesEnsureEditMode();
                await this._abSalesFocusQtyForProduct(products[0].id);
                return;
            }

            this.abSalesBarcodeDialog.add(AbSalesBarcodeSelectDialog, {
                products,
                onSelect: async (product) => {
                    await this._abSalesApplyBarcodeProduct(product.id);
                    await this._abSalesEnsureEditMode();
                    await this._abSalesFocusQtyForProduct(product.id);
                },
            });
        } catch (err) {
            this.abSalesAddProductsNotification.add(
                err?.message || "Barcode scan failed.",
                { type: "danger" }
            );
        }
    },

    async _abSalesEnsureSavedHeader() {
        const root = this.model?.root;
        const needsSave = !root?.resId || root?.isDirty;
        if (!needsSave) {
            return root?.resId || null;
        }
        const saved = await this.saveButtonClicked({});
        if (!saved) {
            return null;
        }
        return this.model?.root?.resId || null;
    },

    async _abSalesFetchProductsForBarcode(barcode) {
        const barcodeRows = await this.abSalesBarcodeOrm.searchRead(
            "ab_product_barcode",
            [["name", "=", barcode]],
            ["product_ids"]
        );
        const productIds = new Set();
        for (const row of barcodeRows || []) {
            for (const pid of row.product_ids || []) {
                productIds.add(pid);
            }
        }
        if (!productIds.size) {
            return [];
        }
        const products = await this.abSalesBarcodeOrm.searchRead(
            "ab_product",
            [["id", "in", Array.from(productIds)]],
            ["name", "product_card_name", "code"]
        );
        return (products || []).map((product) => {
            const code = product.code ? `${product.code} ` : "";
            const name = product.name || product.product_card_name || "";
            const label = `${code}${name}`.trim() || `#${product.id}`;
            return { id: product.id, label };
        });
    },

    async _abSalesApplyBarcodeProduct(productId) {
        const headerId = this.model?.root?.resId;
        if (!headerId || !productId) {
            return;
        }
        await this.abSalesBarcodeOrm.call("ab_sales_ui_api", "apply_products", [], {
            header_id: headerId,
            items: [{ product_id: productId, qty: 1 }],
        });
        await this.model.load();
    },

    async _abSalesEnsureEditMode() {
        const root = this.model?.root;
        if (!root) {
            return;
        }
        if (root.mode === "edit" || root.isEditing) {
            return;
        }
        if (typeof root.switchMode === "function") {
            await root.switchMode("edit");
            return;
        }
        if (typeof this.editButtonClicked === "function") {
            await this.editButtonClicked();
        }
    },

    async _abSalesFocusQtyForProduct(productId) {
        const headerId = this.model?.root?.resId;
        if (!headerId || !productId) {
            return;
        }
        const lineRows = await this.abSalesBarcodeOrm.searchRead(
            "ab_sales_line",
            [
                ["header_id", "=", headerId],
                ["product_id", "=", productId],
            ],
            ["id"],
            { limit: 1, order: "id desc" }
        );
        const lineId = lineRows?.[0]?.id;
        if (!lineId) {
            return;
        }
        const tryFocus = (attempts) => {
            const root = this.el;
            if (!root) {
                return;
            }
            const row =
                root.querySelector(`[data-res-id="${lineId}"]`) ||
                root.querySelector(`[data-id="${lineId}"]`);
            if (!row) {
                if (attempts > 0) {
                    setTimeout(() => tryFocus(attempts - 1), 150);
                }
                return;
            }
            row.scrollIntoView?.({ block: "nearest" });
            const cell =
                row.querySelector('td[data-name="qty_str"]') ||
                row.querySelector('[data-name="qty_str"]');
            if (!cell) {
                return;
            }
            let input = cell.querySelector("input,textarea");
            if (!input) {
                cell.dispatchEvent(new MouseEvent("click", { bubbles: true }));
                input = cell.querySelector("input,textarea");
            }
            input?.focus?.();
            input?.select?.();
        };
        setTimeout(() => tryFocus(15), 0);
    },
});
