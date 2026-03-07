/** @odoo-module **/

import {Component, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {AbSalesBillWizardPrintDialog} from "../bill_wizard/print_dialog";
import {buildBillWizardTextPreviewHtml, openBillWizardPrintWindow} from "../bill_wizard/print_preview";

const DEFAULT_PRINT_FORMAT = "a4";

const toFiniteNumber = (value, fallback = 0) => {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
};

const firstText = (...values) => {
    for (const value of values) {
        const text = String(value || "").trim();
        if (text) {
            return text;
        }
    }
    return "";
};

const getRpcErrorMessage = (err, fallback = "Failed to print receipt.") => {
    const data = err?.data || err?.response?.data || {};
    const args = data?.arguments;
    return data?.message || (Array.isArray(args) && args[0]) || err?.message || fallback;
};

const buildBillWizardPayload = (bill, parseQtyExpression) => {
    const header = bill?.header || {};
    const customerMode = header.customer_mode === "new" ? "new" : "current";
    const customerName = customerMode === "new"
        ? firstText(header.new_customer_name)
        : firstText(header.bill_customer_name, header.customer_name);
    const customerPhone = customerMode === "new"
        ? firstText(header.new_customer_phone)
        : firstText(header.bill_customer_phone, header.customer_mobile, header.customer_phone);
    const customerAddress = customerMode === "new"
        ? firstText(header.new_customer_address)
        : firstText(header.bill_customer_address, header.invoice_address, header.customer_address);

    const lines = (Array.isArray(bill?.lines) ? bill.lines : [])
        .map((line) => {
            const qtyRaw = Number(line?.qty);
            const qty = Number.isFinite(qtyRaw)
                ? qtyRaw
                : toFiniteNumber(parseQtyExpression ? parseQtyExpression(line?.qty_str) : line?.qty_str, 0);
            const price = toFiniteNumber(line?.sell_price, 0);
            const netRaw = Number(line?.net_amount);
            const netAmount = Number.isFinite(netRaw) ? netRaw : qty * price;
            return {
                product_name: line?.product_name || "",
                product_code: line?.product_code || "",
                qty: qty,
                qty_str: String(line?.qty_str || qty || "0"),
                sell_price: price,
                net_amount: netAmount,
                sold_without_balance: !!line?.products_not_exist,
            };
        })
        .filter((line) => line.product_name || line.product_code || line.qty || line.sell_price || line.net_amount);

    return {
        document_type: "sale",
        header: {
            id: bill?.id || "",
            invoice_number: bill?.local_number || "",
            eplus_serial: bill?.local_number || "",
            create_date: bill?.updated_at || bill?.created_at || new Date().toISOString(),
            store_name: header.store_name || "",
            bill_customer_name: firstText(header.bill_customer_name, customerName),
            bill_customer_phone: firstText(header.bill_customer_phone, customerPhone),
            bill_customer_address: firstText(header.bill_customer_address, customerAddress),
            customer_name: firstText(header.customer_name, customerName),
            customer_phone: firstText(header.customer_phone, header.customer_mobile, customerPhone),
            customer_mobile: firstText(header.customer_mobile, header.customer_phone, customerPhone),
            customer_address: firstText(header.customer_address, customerAddress),
            invoice_address: firstText(header.invoice_address, customerAddress),
            new_customer_name: header.new_customer_name || "",
            new_customer_phone: header.new_customer_phone || "",
            new_customer_address: header.new_customer_address || "",
            employee_name: firstText(header.employee_name),
        },
        lines: lines,
    };
};

class AbSalesPosPrinterDialog extends Component {
    static template = "ab_sales.PosPrinterDialog";
    static components = {Dialog};
    static props = {
        printerName: {type: String, optional: true},
        receiptHeader: {type: String, optional: true},
        receiptFooter: {type: String, optional: true},
        onSave: Function,
        close: Function,
    };

    setup() {
        this.state = useState({
            printerName: this.props.printerName || "",
            receiptHeader: this.props.receiptHeader || "",
            receiptFooter: this.props.receiptFooter || "",
        });
        this.onInput = this.onInput.bind(this);
        this.onHeaderInput = this.onHeaderInput.bind(this);
        this.onFooterInput = this.onFooterInput.bind(this);
    }

    onInput(ev) {
        this.state.printerName = ev.target.value || "";
    }

    onHeaderInput(ev) {
        this.state.receiptHeader = ev.target.value || "";
    }

    onFooterInput(ev) {
        this.state.receiptFooter = ev.target.value || "";
    }

    async save() {
        if (this.props.onSave) {
            await this.props.onSave({
                printerName: this.state.printerName,
                receiptHeader: this.state.receiptHeader,
                receiptFooter: this.state.receiptFooter,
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

export const printerStateDefaults = () => ({
    printerName: "",
    receiptHeader: "",
    receiptFooter: "",
    availablePrinters: [],
    defaultPrintFormat: "a4",
});

export const bindPrinterActions = (ctx, {parseQtyExpression}) => {
    const normalizePrinters = (names) => (Array.isArray(names) ? names : [])
        .map((name) => String(name || "").trim())
        .filter((name) => !!name);

    ctx._loadPrintOptions = async ({silent = false} = {}) => {
        try {
            const result = await ctx.orm.call("ab_sales_ui_api", "bill_wizard_get_print_options", [], {});
            ctx.state.printerName = (result?.printer_name || "").trim();
            ctx.state.defaultPrintFormat = result?.print_format === "pos_80mm" ? "pos_80mm" : "a4";
            ctx.state.receiptHeader = result?.receipt_header || "Sales Receipt";
            ctx.state.receiptFooter = result?.receipt_footer || "Thank you.";
            const printers = normalizePrinters(result?.available_printers);
            const printerLower = (ctx.state.printerName || "").toLowerCase();
            if (ctx.state.printerName && !printers.some((name) => name.toLowerCase() === printerLower)) {
                printers.unshift(ctx.state.printerName);
            }
            const canonical = printerLower
                ? printers.find((name) => name.toLowerCase() === printerLower)
                : "";
            if (canonical) {
                ctx.state.printerName = canonical;
            }
            ctx.state.availablePrinters = printers;
            return printers;
        } catch (err) {
            if (!silent) {
                ctx.notification.add(getRpcErrorMessage(err, "Failed to load printer options."), {type: "warning"});
            }
            return ctx.state.availablePrinters || [];
        }
    };

    ctx._discoverServerSharedPrinters = async (startIp, endIp) => {
        const startText = String(startIp || "").trim();
        const endText = String(endIp || "").trim();
        if (!startText || !endText) {
            ctx.notification.add("Start IP and End IP are required.", {type: "warning"});
            return ctx.state.availablePrinters || [];
        }
        try {
            const result = await ctx.orm.call("ab_sales_ui_api", "bill_wizard_discover_shared_printers", [], {
                start_ip: startText,
                end_ip: endText,
            });
            const printers = normalizePrinters(result?.available_printers);
            const current = (ctx.state.printerName || "").trim();
            const currentLower = current.toLowerCase();
            if (current && !printers.some((name) => name.toLowerCase() === currentLower)) {
                printers.unshift(current);
            }
            const canonical = currentLower
                ? printers.find((name) => name.toLowerCase() === currentLower)
                : "";
            if (canonical) {
                ctx.state.printerName = canonical;
            }
            ctx.state.availablePrinters = printers;
            const installedCount = parseInt(result?.installed_count || 0, 10) || 0;
            const discoveredCount = parseInt(result?.discovered_count || 0, 10) || 0;
            ctx.notification.add(
                `Discovery completed. Discovered ${discoveredCount}, installed ${installedCount}.`,
                {type: "success"}
            );
            return printers;
        } catch (err) {
            ctx.notification.add(getRpcErrorMessage(err, "Printer discovery failed."), {type: "danger"});
            return ctx.state.availablePrinters || [];
        }
    };

    ctx._saveBillWizardPrintPreferences = async (payload = {}) => {
        const selectedPrinter = String(
            payload?.printerName !== undefined ? payload.printerName : (ctx.state.printerName || "")
        ).trim();
        const selectedFormat = payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4";
        const result = await ctx.orm.call("ab_sales_ui_api", "bill_wizard_set_print_preferences", [], {
            printer_name: selectedPrinter,
            print_format: selectedFormat,
        });
        ctx.state.printerName = (result?.printer_name || selectedPrinter || "").trim();
        ctx.state.defaultPrintFormat = result?.print_format === "pos_80mm" ? "pos_80mm" : "a4";
        const lower = (ctx.state.printerName || "").toLowerCase();
        if (ctx.state.printerName && !ctx.state.availablePrinters.some((name) => String(name || "").toLowerCase() === lower)) {
            ctx.state.availablePrinters = [ctx.state.printerName, ...(ctx.state.availablePrinters || [])];
        }
        if (ctx.state.printerName) {
            const canonical = (ctx.state.availablePrinters || []).find((name) => String(name || "").toLowerCase() === lower);
            if (canonical) {
                ctx.state.printerName = canonical;
            }
        }
        return {
            printerName: ctx.state.printerName,
            printFormat: ctx.state.defaultPrintFormat,
        };
    };

    ctx._buildCurrentBillPrintPayload = () => buildBillWizardPayload(ctx.currentBill, parseQtyExpression);

    ctx._previewCurrentBillReceipt = async (payload = {}) => {
        const bill = ctx.currentBill;
        if (!bill || !bill.lines?.length) {
            ctx.notification.add("No lines to preview.", {type: "warning"});
            return;
        }
        await ctx._loadPrintOptions({silent: true});
        const hasPayloadFormat = Object.prototype.hasOwnProperty.call(payload || {}, "printFormat");
        const format = hasPayloadFormat
            ? (payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4")
            : (ctx.state.defaultPrintFormat === "pos_80mm" ? "pos_80mm" : DEFAULT_PRINT_FORMAT);
        try {
            await ctx._saveBillWizardPrintPreferences({
                printerName: payload?.printerName,
                printFormat: format,
            });
            const result = await ctx.orm.call("ab_sales_ui_api", "bill_wizard_render_print_text_from_payload", [], {
                payload: ctx._buildCurrentBillPrintPayload(),
                print_format: format,
            });
            const content = String(result?.content || "").trim();
            if (!content) {
                ctx.notification.add("Nothing to preview.", {type: "warning"});
                return;
            }
            const html = buildBillWizardTextPreviewHtml(content, format, ctx.state.receiptHeader || "Sales Receipt");
            const win = openBillWizardPrintWindow(html, format, {focus: true});
            if (!win) {
                ctx.notification.add("Popup blocked. Allow popups to print.", {type: "warning"});
            }
        } catch (err) {
            ctx.notification.add(getRpcErrorMessage(err, "Preview failed."), {type: "danger"});
        }
    };

    ctx._confirmCurrentBillPrint = async (payload = {}) => {
        const bill = ctx.currentBill;
        if (!bill || !bill.lines?.length) {
            return;
        }
        const selectedPrinter = String(
            payload?.printerName !== undefined ? payload.printerName : (ctx.state.printerName || "")
        ).trim();
        const printFormat = payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4";
        try {
            await ctx._saveBillWizardPrintPreferences({
                printerName: selectedPrinter,
                printFormat: printFormat,
            });
        } catch (err) {
            ctx.notification.add(getRpcErrorMessage(err, "Failed to save print preferences."), {type: "danger"});
            return;
        }
        try {
            const result = await ctx.orm.call("ab_sales_ui_api", "bill_wizard_direct_print_from_payload", [], {
                payload: ctx._buildCurrentBillPrintPayload(),
                print_format: printFormat,
                printer_name: selectedPrinter || ctx.state.printerName || "",
            });
            const finalPrinter = (result?.printer_name || selectedPrinter || ctx.state.printerName || "").trim();
            ctx.notification.add(
                finalPrinter
                    ? `Print command sent to '${finalPrinter}'.`
                    : "Print command sent to default system printer.",
                {type: "success"}
            );
        } catch (err) {
            ctx.notification.add(getRpcErrorMessage(err, "Direct print failed."), {type: "danger"});
        }
    };

    ctx.openPrintDialog = async () => {
        const bill = ctx.currentBill;
        if (!bill) {
            ctx.notification.add("Select a bill to print.", {type: "warning"});
            return;
        }
        if (!bill.lines || !bill.lines.length) {
            ctx.notification.add("Add products before printing.", {type: "warning"});
            return;
        }
        await ctx._loadPrintOptions({silent: true});
        ctx.dialog.add(AbSalesBillWizardPrintDialog, {
            printerName: ctx.state.printerName || "",
            printFormat: ctx.state.defaultPrintFormat || DEFAULT_PRINT_FORMAT,
            availablePrinters: ctx.state.availablePrinters || [],
            onRefreshPrinters: async () => ctx._loadPrintOptions(),
            onDiscoverPrinters: async (payload = {}) => ctx._discoverServerSharedPrinters(
                payload?.startIp,
                payload?.endIp
            ),
            onPreview: async (payload) => {
                await ctx._previewCurrentBillReceipt(payload || {});
            },
            onConfirm: async (payload) => {
                await ctx._confirmCurrentBillPrint(payload || {});
            },
        });
    };

    ctx.printReceipt = async () => {
        await ctx.openPrintDialog();
    };

    ctx.loadPrinterSettings = async () => {
        await ctx._loadPrintOptions({silent: true});
    };

    ctx.openPrinterDialog = () => {
        ctx.dialog.add(AbSalesPosPrinterDialog, {
            printerName: ctx.state.printerName || "",
            receiptHeader: ctx.state.receiptHeader || "",
            receiptFooter: ctx.state.receiptFooter || "",
            onSave: async (payload) => {
                await ctx.savePrinterSettings(payload);
            },
        });
    };

    ctx.savePrinterSettings = async (payload) => {
        const printerName = payload?.printerName || "";
        const receiptHeader = payload?.receiptHeader || "";
        const receiptFooter = payload?.receiptFooter || "";
        try {
            const result = await ctx.orm.call("ab_sales_ui_api", "set_printer_settings", [], {
                printer_name: printerName,
                receipt_header: receiptHeader,
                receipt_footer: receiptFooter,
            });
            ctx.state.printerName = result?.printer_name || "";
            ctx.state.receiptHeader = result?.receipt_header || "";
            ctx.state.receiptFooter = result?.receipt_footer || "";
            ctx.notification.add("Default printer saved.", {type: "success"});
        } catch (err) {
            ctx.notification.add(err?.message || "Failed to save printer.", {type: "danger"});
        }
    };
};
