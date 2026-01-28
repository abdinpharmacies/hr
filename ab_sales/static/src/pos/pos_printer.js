/** @odoo-module **/

import {Component, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";

const escapeHtml = (value) => {
    const raw = String(value ?? "");
    return raw
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
};

const formatReceiptText = (value) => {
    const raw = String(value ?? "").trim();
    if (!raw) {
        return "";
    }
    return escapeHtml(raw).replace(/\r?\n/g, "<br/>");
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

const buildReceiptHtml = (ctx, bill, {printerName = "", receiptHeader = "", receiptFooter = ""} = {}, parseQtyExpression) => {
    const header = bill?.header || {};
    const lines = bill?.lines || [];
    const now = new Date().toISOString();
    const billDate = bill?.updated_at || bill?.created_at || now;
    const dt = new Date(billDate);
    const dateLabel = Number.isFinite(dt.getTime())
        ? `${dt.toLocaleDateString()} ${dt.toLocaleTimeString()}`
        : billDate;

    const customerName = header.customer_mode === "new"
        ? (header.new_customer_name || "")
        : (header.customer_name || "");
    const customerPhone = header.customer_mode === "new"
        ? (header.new_customer_phone || "")
        : (header.customer_mobile || header.customer_phone || "");
    const customerAddress = header.customer_mode === "new"
        ? (header.new_customer_address || "")
        : (header.invoice_address || header.customer_address || "");

    let subtotal = 0;
    for (const line of lines) {
        const qty = Number.isFinite(line.qty) ? line.qty : parseQtyExpression(line.qty_str);
        const price = parseFloat(line.sell_price || 0) || 0;
        const lineTotal = parseFloat(line.net_amount || 0) || (qty * price);
        subtotal += lineTotal;
    }

    const promo = bill?.promo || {};
    const discount = parseFloat(promo.discount_amount || 0) || 0;
    const promoTotal = parseFloat(promo.total_after || 0) || 0;
    const total = promoTotal > 0 ? promoTotal : Math.max(subtotal - discount, 0);

    const lineRows = lines.map((line) => {
        const qty = Number.isFinite(line.qty) ? line.qty : parseQtyExpression(line.qty_str);
        const price = parseFloat(line.sell_price || 0) || 0;
        const lineTotal = parseFloat(line.net_amount || 0) || (qty * price);
        return `
                <tr>
                    <td class="col-item">
                        <div class="item-name">${escapeHtml(line.product_name || "")}</div>
                        <div class="item-code">${escapeHtml(line.product_code || "")}</div>
                    </td>
                    <td class="col-qty">${ctx._formatReceiptQty(qty)}</td>
                    <td class="col-price">${ctx.formatMoney2(price)}</td>
                    <td class="col-total">${ctx.formatMoney2(lineTotal)}</td>
                </tr>
            `;
    }).join("");

    const promoName = promo?.applied_name || promo?.selected_name || "";
    const headerText = formatReceiptText(receiptHeader);
    const footerText = formatReceiptText(receiptFooter);

    const printerLine = printerName
        ? `<div class="meta-row">Printer: ${escapeHtml(printerName)}</div>`
        : "";

    return `
<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>Receipt</title>
<style>
    @page {
        size: 80mm auto;
        margin: 4mm;
    }
    html, body {
        width: 80mm;
        padding: 0;
        margin: 0;
        height: auto;
    }
    body {
        font-family: "Courier New", monospace;
        font-size: 11px;
        color: #111;
    }
    .receipt {
        width: 100%;
    }
    .receipt-header {
        text-align: center;
        font-size: 14px;
        font-weight: 700;
        margin-bottom: 4px;
    }
    .meta {
        font-size: 10px;
        display: flex;
        flex-direction: column;
        gap: 2px;
        margin-bottom: 6px;
    }
    .meta-row {
        display: flex;
        justify-content: space-between;
        gap: 6px;
    }
    .divider {
        border-top: 1px dashed #333;
        margin: 6px 0;
    }
    table {
        width: 100%;
        border-collapse: collapse;
    }
    th, td {
        font-size: 10px;
        padding: 2px 0;
        vertical-align: top;
    }
    th {
        text-align: left;
        font-weight: 700;
        border-bottom: 1px solid #333;
        padding-bottom: 4px;
    }
    .col-item { width: 48%; }
    .col-qty { width: 12%; text-align: right; }
    .col-price { width: 18%; text-align: right; }
    .col-total { width: 22%; text-align: right; }
    .item-name { font-weight: 600; }
    .item-code { font-size: 9px; color: #555; }
    .totals {
        margin-top: 6px;
        font-size: 11px;
    }
    .total-row {
        display: flex;
        justify-content: space-between;
        gap: 6px;
        margin: 2px 0;
    }
    .total-row.bold {
        font-weight: 700;
        font-size: 12px;
    }
    .receipt-footer {
        text-align: center;
        margin-top: 10px;
        font-size: 10px;
    }
</style>
</head>
<body>
    <div class="receipt">
        ${headerText ? `<div class="receipt-header">${headerText}</div>` : ""}
        <div class="meta">
            <div class="meta-row"><span>Date</span><span>${escapeHtml(dateLabel)}</span></div>
            <div class="meta-row"><span>Store</span><span>${escapeHtml(header.store_name || "")}</span></div>
            ${customerName ? `<div class="meta-row"><span>Customer</span><span>${escapeHtml(customerName)}</span></div>` : ""}
            ${customerPhone ? `<div class="meta-row"><span>Phone</span><span>${escapeHtml(customerPhone)}</span></div>` : ""}
            ${customerAddress ? `<div class="meta-row"><span>Address</span><span>${escapeHtml(customerAddress)}</span></div>` : ""}
            ${promoName ? `<div class="meta-row"><span>Promo</span><span>${escapeHtml(promoName)}</span></div>` : ""}
            ${printerLine}
        </div>
        <div class="divider"></div>
        <table>
            <thead>
                <tr>
                    <th>Item</th>
                    <th class="col-qty">Qty</th>
                    <th class="col-price">Price</th>
                    <th class="col-total">Total</th>
                </tr>
            </thead>
            <tbody>
                ${lineRows}
            </tbody>
        </table>
        <div class="divider"></div>
        <div class="totals">
            <div class="total-row"><span>Items</span><span>${lines.length}</span></div>
            <div class="total-row"><span>Subtotal</span><span>${ctx.formatMoney2(subtotal)}</span></div>
            ${discount > 0 ? `<div class="total-row"><span>Discount</span><span>${ctx.formatMoney2(discount)}</span></div>` : ""}
            <div class="total-row bold"><span>Total</span><span>${ctx.formatMoney2(total)}</span></div>
        </div>
        ${footerText ? `<div class="receipt-footer">${footerText}</div>` : ""}
    </div>
    <script>
        window.onload = function () {
            window.focus();
            window.print();
        };
        window.onafterprint = function () {
            window.close();
        };
    </script>
</body>
</html>`;
};

export const printerStateDefaults = () => ({
    printerName: "",
    receiptHeader: "",
    receiptFooter: "",
});

export const bindPrinterActions = (ctx, {parseQtyExpression}) => {
    ctx._formatReceiptQty = (value) => ctx._formatCompactNumber(value, 2);
    ctx._buildReceiptHtml = (bill, opts) => buildReceiptHtml(ctx, bill, opts, parseQtyExpression);

    ctx.printReceipt = () => {
        const bill = ctx.currentBill;
        if (!bill) {
            ctx.notification.add("Select a bill to print.", {type: "warning"});
            return;
        }
        if (!bill.lines || !bill.lines.length) {
            ctx.notification.add("Add products before printing.", {type: "warning"});
            return;
        }
        const receiptHtml = ctx._buildReceiptHtml(bill, {
            printerName: ctx.state.printerName,
            receiptHeader: ctx.state.receiptHeader,
            receiptFooter: ctx.state.receiptFooter,
        });
        const printWindow = window.open("", "_blank", "width=360,height=800");
        if (!printWindow) {
            ctx.notification.add("Popup blocked. Allow popups to print.", {type: "warning"});
            return;
        }
        printWindow.document.open();
        printWindow.document.write(receiptHtml);
        printWindow.document.close();
    };

    ctx.loadPrinterSettings = async () => {
        try {
            const result = await ctx.orm.call("ab_sales_ui_api", "get_printer_settings", [], {});
            ctx.state.printerName = result?.printer_name || "";
            ctx.state.receiptHeader = result?.receipt_header || "";
            ctx.state.receiptFooter = result?.receipt_footer || "";
        } catch {
            ctx.state.printerName = "";
            ctx.state.receiptHeader = "";
            ctx.state.receiptFooter = "";
        }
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
