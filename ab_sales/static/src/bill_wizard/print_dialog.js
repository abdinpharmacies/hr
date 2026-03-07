/** @odoo-module **/

import {Component, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";

export class AbSalesBillWizardPrintDialog extends Component {
    static template = "ab_sales.BillWizardPrintDialog";
    static components = {Dialog};
    static props = {
        printerName: {type: String, optional: true},
        printFormat: {type: String, optional: true},
        availablePrinters: {type: Array, optional: true},
        onRefreshPrinters: {type: Function, optional: true},
        onDiscoverPrinters: {type: Function, optional: true},
        onPreview: {type: Function, optional: true},
        onConfirm: Function,
        close: Function,
    };

    setup() {
        const initialPrinterName = this.props.printerName || "";
        const initialPrinters = Array.isArray(this.props.availablePrinters)
            ? this.props.availablePrinters.map((name) => String(name || "").trim()).filter((name) => !!name)
            : [];
        const initialPrinterLower = initialPrinterName.trim().toLowerCase();
        if (initialPrinterName && !initialPrinters.some((name) => name.toLowerCase() === initialPrinterLower)) {
            initialPrinters.unshift(initialPrinterName);
        }
        const canonicalInitialPrinter = initialPrinterName
            ? (initialPrinters.find((name) => name.toLowerCase() === initialPrinterLower) || initialPrinterName)
            : "";
        this.state = useState({
            printerName: canonicalInitialPrinter,
            printFormat: this.props.printFormat || "a4",
            availablePrinters: initialPrinters,
            loadingPrinters: false,
            saving: false,
        });
        this.onPrinterInput = this.onPrinterInput.bind(this);
        this.onFormatInput = this.onFormatInput.bind(this);
        this.refreshPrinters = this.refreshPrinters.bind(this);
        this.discoverPrinters = this.discoverPrinters.bind(this);
        this.preview = this.preview.bind(this);
        this.confirm = this.confirm.bind(this);
        this.cancel = this.cancel.bind(this);
    }

    onPrinterInput(ev) {
        this.state.printerName = ev.target.value || "";
    }

    onFormatInput(ev) {
        const value = String(ev.target.value || "a4").trim();
        this.state.printFormat = value === "pos_80mm" ? "pos_80mm" : "a4";
    }

    async refreshPrinters() {
        if (!this.props.onRefreshPrinters || this.state.loadingPrinters) {
            return;
        }
        this.state.loadingPrinters = true;
        try {
            const printers = await this.props.onRefreshPrinters();
            this.state.availablePrinters = Array.isArray(printers)
                ? printers.map((name) => String(name || "").trim()).filter((name) => !!name)
                : [];
            const current = (this.state.printerName || "").trim();
            const currentLower = current.toLowerCase();
            if (currentLower) {
                const canonical = this.state.availablePrinters.find((name) => name.toLowerCase() === currentLower);
                if (canonical) {
                    this.state.printerName = canonical;
                }
            }
        } finally {
            this.state.loadingPrinters = false;
        }
    }

    async discoverPrinters() {
        if (!this.props.onDiscoverPrinters || this.state.loadingPrinters) {
            return;
        }
        const startIp = String(window.prompt("Start IP", "") || "").trim();
        if (!startIp) {
            return;
        }
        const endIp = String(window.prompt("End IP", startIp) || "").trim();
        if (!endIp) {
            return;
        }
        this.state.loadingPrinters = true;
        try {
            const printers = await this.props.onDiscoverPrinters({
                startIp: startIp,
                endIp: endIp,
            });
            this.state.availablePrinters = Array.isArray(printers)
                ? printers.map((name) => String(name || "").trim()).filter((name) => !!name)
                : this.state.availablePrinters;
            const current = (this.state.printerName || "").trim();
            const currentLower = current.toLowerCase();
            if (currentLower) {
                const canonical = this.state.availablePrinters.find((name) => name.toLowerCase() === currentLower);
                if (canonical) {
                    this.state.printerName = canonical;
                }
            }
        } finally {
            this.state.loadingPrinters = false;
        }
    }

    async confirm() {
        if (this.state.saving) {
            return;
        }
        this.state.saving = true;
        try {
            if (this.props.onConfirm) {
                await this.props.onConfirm({
                    printerName: this.state.printerName || "",
                    printFormat: this.state.printFormat || "a4",
                });
            }
            if (this.props.close) {
                this.props.close();
            }
        } finally {
            this.state.saving = false;
        }
    }

    async preview() {
        if (this.state.saving || !this.props.onPreview) {
            return;
        }
        await this.props.onPreview({
            printerName: this.state.printerName || "",
            printFormat: this.state.printFormat || "a4",
        });
    }

    cancel() {
        if (this.props.close) {
            this.props.close();
        }
    }
}
