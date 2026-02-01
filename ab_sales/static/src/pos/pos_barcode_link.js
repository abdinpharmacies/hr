/** @odoo-module **/

import {Component, onMounted, useRef, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {ABMany2many} from "@ab_widgets/ab_many2many";

export class AbSalesPosBarcodeLinkDialog extends Component {
    static template = "ab_sales.PosBarcodeLinkDialog";
    static components = {Dialog, ABMany2many};
    static props = {
        barcode: String,
        allowEdit: {type: Boolean, optional: true},
        onLink: {type: Function, optional: true},
        close: Function,
    };

    setup() {
        this.state = useState({
            barcode: (this.props.barcode || "").trim(),
            selected: [],
        });
        this.barcodeRef = useRef("barcodeInput");
        this.onProductsUpdate = this.onProductsUpdate.bind(this);
        this.onBarcodeInput = this.onBarcodeInput.bind(this);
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

    onProductsUpdate(value) {
        this.state.selected = Array.isArray(value) ? value : [];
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
