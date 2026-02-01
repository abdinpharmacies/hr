/** @odoo-module **/

import {Component, onMounted, useRef, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {ABMany2one} from "@ab_widgets/ab_many2one";

export class AbSalesPosBarcodeLinkDialog extends Component {
    static template = "ab_sales.PosBarcodeLinkDialog";
    static components = {Dialog, ABMany2one};
    static props = {
        barcode: String,
        allowEdit: {type: Boolean, optional: true},
        onLink: {type: Function, optional: true},
        close: Function,
    };

    setup() {
        this.state = useState({
            barcode: (this.props.barcode || "").trim(),
            product: false,
            selected: [],
        });
        this.barcodeRef = useRef("barcodeInput");
        this.onProductUpdate = this.onProductUpdate.bind(this);
        this.onBarcodeInput = this.onBarcodeInput.bind(this);
        this.addProduct = this.addProduct.bind(this);
        this.removeProduct = this.removeProduct.bind(this);
        this.confirm = this.confirm.bind(this);

        onMounted(() => {
            if (this.props.allowEdit && this.barcodeRef.el) {
                this.barcodeRef.el.focus();
                if (typeof this.barcodeRef.el.select === "function") {
                    this.barcodeRef.el.select();
                }
            }
        });
    }

    onBarcodeInput(ev) {
        this.state.barcode = ev.target.value || "";
    }

    onProductUpdate(value) {
        if (value && value.id) {
            this.state.product = value;
        } else {
            this.state.product = false;
        }
    }

    addProduct() {
        const value = this.state.product;
        if (!value || !value.id) {
            return;
        }
        const exists = this.state.selected.some((row) => row.id === value.id);
        if (!exists) {
            this.state.selected.push({
                id: value.id,
                name: value.display_name || "",
            });
        }
        this.state.product = false;
    }

    removeProduct(id) {
        this.state.selected = this.state.selected.filter((row) => row.id !== id);
    }

    async confirm() {
        const barcode = (this.state.barcode || "").trim();
        if (!barcode || !this.state.selected.length) {
            return;
        }
        if (this.props.onLink) {
            await this.props.onLink({
                barcode,
                productIds: this.state.selected.map((row) => row.id),
            });
        }
        if (this.props.close) {
            this.props.close();
        }
    }

    cancel() {
        if (this.props.close) {
            this.props.close();
        }
    }
}
