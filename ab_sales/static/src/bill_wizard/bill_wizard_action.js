/** @odoo-module **/

import {registry} from "@web/core/registry";
import {Component, onMounted, onWillStart, useRef, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {useService} from "@web/core/utils/hooks";

const escapeHtml = (raw) =>
    String(raw || "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");

const formatReceiptText = (raw) => {
    const text = String(raw || "").trim();
    if (!text) {
        return "";
    }
    return escapeHtml(text).replace(/\r?\n/g, "<br/>");
};

class AbSalesBillWizardPrintDialog extends Component {
    static template = "ab_sales.BillWizardPrintDialog";
    static components = {Dialog};
    static props = {
        printerName: {type: String, optional: true},
        printFormat: {type: String, optional: true},
        availablePrinters: {type: Array, optional: true},
        onRefreshPrinters: {type: Function, optional: true},
        onPreview: {type: Function, optional: true},
        onConfirm: Function,
        close: Function,
    };

    setup() {
        const initialPrinterName = this.props.printerName || "";
        const initialPrinters = Array.isArray(this.props.availablePrinters) ? [...this.props.availablePrinters] : [];
        if (initialPrinterName && !initialPrinters.includes(initialPrinterName)) {
            initialPrinters.unshift(initialPrinterName);
        }
        this.state = useState({
            printerName: initialPrinterName,
            printFormat: this.props.printFormat || "a4",
            availablePrinters: initialPrinters,
            loadingPrinters: false,
            saving: false,
        });
        this.onPrinterInput = this.onPrinterInput.bind(this);
        this.onFormatInput = this.onFormatInput.bind(this);
        this.refreshPrinters = this.refreshPrinters.bind(this);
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
            this.state.availablePrinters = Array.isArray(printers) ? printers : [];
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

class AbSalesBillWizardAction extends Component {
    static template = "ab_sales.BillWizardAction";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.dialog = useService("dialog");

        this.productSearchInputRef = useRef("productSearchInput");

        this.state = useState({
            filters: {
                productQuery: "",
                customerQuery: "",
                eplusSerial: "",
                dateStart: "",
                dateEnd: "",
            },
            pagination: {
                page: 1,
                perPage: 20,
                pageCount: 1,
                totalCount: 0,
            },
            items: [],
            selectedId: null,
            details: null,
            notesDraft: "",
            isSearch: false,
            loadingList: false,
            loadingDetails: false,
            savingNotes: false,
            openingReturn: false,
            loadingPrintOptions: false,
            printerName: "",
            receiptHeader: "Sales Receipt",
            receiptFooter: "Thank you.",
            availablePrinters: [],
            defaultPrintFormat: "a4",
        });

        this.onFilterInput = this.onFilterInput.bind(this);
        this.onFilterKeydown = this.onFilterKeydown.bind(this);
        this.applyFilters = this.applyFilters.bind(this);
        this.resetFilters = this.resetFilters.bind(this);
        this.goToPreviousPage = this.goToPreviousPage.bind(this);
        this.goToNextPage = this.goToNextPage.bind(this);
        this.loadBills = this.loadBills.bind(this);
        this.selectBill = this.selectBill.bind(this);
        this.loadDetails = this.loadDetails.bind(this);
        this.saveNotes = this.saveNotes.bind(this);
        this.openReturn = this.openReturn.bind(this);
        this.printReceipt = this.printReceipt.bind(this);
        this.previewReceipt = this.previewReceipt.bind(this);
        this.loadPrintOptions = this.loadPrintOptions.bind(this);
        this.openPrintDialog = this.openPrintDialog.bind(this);
        this.formatMoney = this.formatMoney.bind(this);
        this.formatDateTime = this.formatDateTime.bind(this);

        onWillStart(async () => {
            await this.loadPrintOptions({silent: true});
            await this.loadBills();
        });
        onMounted(() => {
            this.productSearchInputRef.el?.focus?.();
        });
    }

    _searchPayload(page = null) {
        const targetPage = Math.max(1, parseInt(page || this.state.pagination.page || 1, 10) || 1);
        return {
            product_query: (this.state.filters.productQuery || "").trim(),
            customer_query: (this.state.filters.customerQuery || "").trim(),
            eplus_serial: (this.state.filters.eplusSerial || "").trim(),
            date_start: this.state.filters.dateStart || false,
            date_end: this.state.filters.dateEnd || false,
            page: targetPage,
            per_page: 20,
        };
    }

    _getErrorMessage(err, fallbackMessage) {
        const fallback = fallbackMessage || "Unexpected error.";
        const blocked = new Set(["odoo server error", "rpc_error"]);
        const normalize = (msg) => String(msg || "").trim();
        const safe = (msg) => {
            const text = normalize(msg);
            if (!text) {
                return "";
            }
            if (blocked.has(text.toLowerCase())) {
                return "";
            }
            return text;
        };

        const directCandidates = [
            err?.data?.message,
            Array.isArray(err?.data?.arguments) ? err.data.arguments[0] : "",
            err?.cause?.data?.message,
            Array.isArray(err?.cause?.data?.arguments) ? err.cause.data.arguments[0] : "",
            err?.message,
        ];
        for (const candidate of directCandidates) {
            const msg = safe(candidate);
            if (msg) {
                return msg;
            }
        }

        const debug = normalize(err?.data?.debug || err?.cause?.data?.debug || "");
        if (debug) {
            const quotedMatch = debug.match(/(?:UserError|ValidationError)\((['"])([\s\S]*?)\1\)/);
            if (quotedMatch && quotedMatch[2]) {
                const parsed = safe(quotedMatch[2]);
                if (parsed) {
                    return parsed;
                }
            }
            const plainMatch = debug.match(/(?:UserError|ValidationError):\s*([^\n\r]+)/);
            if (plainMatch && plainMatch[1]) {
                const parsed = safe(plainMatch[1]);
                if (parsed) {
                    return parsed;
                }
            }
        }
        return fallback;
    }

    async loadPrintOptions({silent = false} = {}) {
        if (this.state.loadingPrintOptions) {
            return this.state.availablePrinters;
        }
        this.state.loadingPrintOptions = true;
        try {
            const result = await this.orm.call("ab_sales_ui_api", "bill_wizard_get_print_options", [], {});
            this.state.printerName = (result?.printer_name || "").trim();
            this.state.receiptHeader = result?.receipt_header || "Sales Receipt";
            this.state.receiptFooter = result?.receipt_footer || "Thank you.";
            const printers = (Array.isArray(result?.available_printers) ? result.available_printers : [])
                .map((name) => String(name || "").trim())
                .filter((name) => !!name);
            if (this.state.printerName && !printers.includes(this.state.printerName)) {
                printers.unshift(this.state.printerName);
            }
            this.state.availablePrinters = printers;
            return this.state.availablePrinters;
        } catch (err) {
            if (!silent) {
                this.notification.add(this._getErrorMessage(err, "Failed to load printer options."), {type: "warning"});
            }
            return this.state.availablePrinters;
        } finally {
            this.state.loadingPrintOptions = false;
        }
    }

    async loadBills({page = null} = {}) {
        if (this.state.loadingList) {
            return;
        }
        this.state.loadingList = true;
        try {
            const result = await this.orm.call(
                "ab_sales_ui_api",
                "bill_wizard_search",
                [],
                this._searchPayload(page)
            );
            const items = Array.isArray(result?.items) ? result.items : [];
            this.state.items = items;
            this.state.isSearch = !!result?.is_search;
            const pagination = result?.pagination || {};
            this.state.pagination.page = Math.max(1, parseInt(pagination.page || 1, 10) || 1);
            this.state.pagination.perPage = Math.max(1, parseInt(pagination.per_page || 20, 10) || 20);
            this.state.pagination.pageCount = Math.max(1, parseInt(pagination.page_count || 1, 10) || 1);
            this.state.pagination.totalCount = Math.max(0, parseInt(pagination.total_count || 0, 10) || 0);

            const selectedStillExists = items.some((row) => row.id === this.state.selectedId);
            if (!selectedStillExists) {
                this.state.selectedId = items.length ? items[0].id : null;
            }
            if (!this.state.selectedId) {
                this.state.details = null;
                this.state.notesDraft = "";
                return;
            }
            await this.loadDetails(this.state.selectedId);
        } catch (err) {
            this.notification.add(this._getErrorMessage(err, "Failed to load bills."), {type: "danger"});
        } finally {
            this.state.loadingList = false;
        }
    }

    onFilterInput(filterKey, ev) {
        if (!Object.prototype.hasOwnProperty.call(this.state.filters, filterKey)) {
            return;
        }
        this.state.filters[filterKey] = ev.target.value || "";
    }

    onFilterKeydown(ev) {
        if (ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        this.applyFilters();
    }

    async applyFilters() {
        await this.loadBills({page: 1});
    }

    async resetFilters() {
        this.state.filters.productQuery = "";
        this.state.filters.customerQuery = "";
        this.state.filters.eplusSerial = "";
        this.state.filters.dateStart = "";
        this.state.filters.dateEnd = "";
        await this.loadBills({page: 1});
    }

    async goToPreviousPage() {
        if (this.state.loadingList) {
            return;
        }
        const current = this.state.pagination.page || 1;
        if (current <= 1) {
            return;
        }
        await this.loadBills({page: current - 1});
    }

    async goToNextPage() {
        if (this.state.loadingList) {
            return;
        }
        const current = this.state.pagination.page || 1;
        const maxPage = this.state.pagination.pageCount || 1;
        if (current >= maxPage) {
            return;
        }
        await this.loadBills({page: current + 1});
    }

    async selectBill(billId) {
        const parsed = parseInt(billId || 0, 10);
        if (!parsed || this.state.selectedId === parsed) {
            return;
        }
        this.state.selectedId = parsed;
        await this.loadDetails(parsed);
    }

    async loadDetails(billId = null) {
        const targetId = parseInt(billId || this.state.selectedId || 0, 10);
        if (!targetId) {
            this.state.details = null;
            this.state.notesDraft = "";
            return;
        }
        this.state.loadingDetails = true;
        try {
            const payload = await this.orm.call("ab_sales_ui_api", "bill_wizard_details", [], {
                header_id: targetId,
            });
            this.state.details = payload || null;
            this.state.notesDraft = payload?.notes || "";
        } catch (err) {
            this.notification.add(this._getErrorMessage(err, "Failed to load bill details."), {type: "danger"});
        } finally {
            this.state.loadingDetails = false;
        }
    }

    async saveNotes() {
        if (!this.state.selectedId || this.state.savingNotes) {
            return;
        }
        this.state.savingNotes = true;
        try {
            const updated = await this.orm.call("ab_sales_ui_api", "bill_wizard_update_notes", [], {
                header_id: this.state.selectedId,
                notes: this.state.notesDraft || "",
            });
            if (this.state.details) {
                this.state.details.notes = updated?.notes || this.state.notesDraft || "";
            }
            for (const row of this.state.items) {
                if (row.id === this.state.selectedId) {
                    row.notes = updated?.notes || this.state.notesDraft || "";
                    break;
                }
            }
            this.notification.add("Notes saved.", {type: "success"});
        } catch (err) {
            this.notification.add(this._getErrorMessage(err, "Failed to save notes."), {type: "danger"});
        } finally {
            this.state.savingNotes = false;
        }
    }

    async openReturn() {
        if (!this.state.selectedId || this.state.openingReturn) {
            return;
        }
        this.state.openingReturn = true;
        try {
            const actionDef = await this.orm.call("ab_sales_ui_api", "bill_wizard_open_return_action", [], {
                header_id: this.state.selectedId,
            });
            if (actionDef) {
                await this.action.doAction(actionDef);
            }
        } catch (err) {
            this.notification.add(this._getErrorMessage(err, "Return action is not available."), {type: "warning"});
        } finally {
            this.state.openingReturn = false;
        }
    }

    _lineAmount(line) {
        const qty = parseFloat(line?.qty || 0) || 0;
        const price = parseFloat(line?.sell_price || 0) || 0;
        const net = parseFloat(line?.net_amount || NaN);
        if (Number.isFinite(net)) {
            return net;
        }
        return qty * price;
    }

    _buildA4ReceiptHtml(bill, options = {}) {
        const lines = Array.isArray(bill?.lines) ? bill.lines : [];
        const headerText = formatReceiptText(options.receiptHeader || this.state.receiptHeader || "Sales Receipt");
        const footerText = formatReceiptText(options.receiptFooter || this.state.receiptFooter || "Thank you.");
        const autoPrint = options.autoPrint !== false;

        let total = 0;
        const linesHtml = lines
            .map((line) => {
                const amount = this._lineAmount(line);
                total += amount;
                return `
                    <tr>
                        <td>${escapeHtml(line.product_code || "")}</td>
                        <td>${escapeHtml(line.product_name || "")}</td>
                        <td style="text-align:right">${this.formatMoney(line.qty || 0)}</td>
                        <td style="text-align:right">${this.formatMoney(line.sell_price || 0)}</td>
                        <td style="text-align:right">${this.formatMoney(amount)}</td>
                    </tr>
                `;
            })
            .join("");

        return `
<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>Bill ${escapeHtml(bill.eplus_serial || bill.id)}</title>
<style>
    @page { size: A4; margin: 12mm; }
    body { font-family: Segoe UI, Arial, sans-serif; color: #111; font-size: 12px; }
    .header { margin-bottom: 10px; }
    .title { font-size: 20px; font-weight: 700; margin-bottom: 6px; }
    .meta div { margin-bottom: 2px; }
    table { border-collapse: collapse; width: 100%; margin-top: 10px; }
    th, td { border: 1px solid #ddd; padding: 6px; }
    th { background: #f8f8f8; text-align: left; }
    .totals { margin-top: 12px; text-align: right; font-weight: 700; }
    .footer { margin-top: 18px; text-align: center; color: #444; font-size: 11px; }
</style>
</head>
<body>
    <div class="header">
        ${headerText ? `<div class="title">${headerText}</div>` : ""}
        <div class="meta">
            <div><strong>Bill:</strong> ${escapeHtml(bill.eplus_serial || bill.id)}</div>
            <div><strong>Status:</strong> ${escapeHtml(bill.status || "")}</div>
            <div><strong>Date:</strong> ${escapeHtml(this.formatDateTime(bill.create_date))}</div>
            <div><strong>Store:</strong> ${escapeHtml(bill.store_name || "")}</div>
            <div><strong>Customer:</strong> ${escapeHtml(bill.customer_name || "")}</div>
        </div>
    </div>
    <table>
        <thead>
            <tr>
                <th>Code</th>
                <th>Product</th>
                <th>Qty</th>
                <th>Price</th>
                <th>Total</th>
            </tr>
        </thead>
        <tbody>
            ${linesHtml}
        </tbody>
    </table>
    <div class="totals">Net Total: ${escapeHtml(this.formatMoney(total))}</div>
    ${footerText ? `<div class="footer">${footerText}</div>` : ""}
    ${autoPrint ? `
    <script>
        window.onload = function () { window.focus(); window.print(); };
        window.onafterprint = function () { window.close(); };
    </script>` : ""}
</body>
</html>`;
    }

    _buildPosReceiptHtml(bill, options = {}) {
        const lines = Array.isArray(bill?.lines) ? bill.lines : [];
        const headerText = formatReceiptText(options.receiptHeader || this.state.receiptHeader || "Sales Receipt");
        const footerText = formatReceiptText(options.receiptFooter || this.state.receiptFooter || "Thank you.");
        const autoPrint = options.autoPrint !== false;

        let subtotal = 0;
        const linesHtml = lines
            .map((line) => {
                const amount = this._lineAmount(line);
                subtotal += amount;
                return `
                    <tr>
                        <td class="col-item">
                            <div class="item-name">${escapeHtml(line.product_name || "")}</div>
                            <div class="item-code">${escapeHtml(line.product_code || "")}</div>
                        </td>
                        <td class="col-qty">${this.formatMoney(line.qty || 0)}</td>
                        <td class="col-price">${this.formatMoney(line.sell_price || 0)}</td>
                        <td class="col-total">${this.formatMoney(amount)}</td>
                    </tr>
                `;
            })
            .join("");

        return `
<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>Receipt</title>
<style>
    @page { size: 80mm auto; margin: 4mm; }
    html, body { width: 80mm; margin: 0; padding: 0; }
    body { font-family: "Courier New", monospace; font-size: 11px; color: #111; }
    .receipt-header { text-align: center; font-size: 14px; font-weight: 700; margin-bottom: 4px; }
    .meta { font-size: 10px; display: flex; flex-direction: column; gap: 2px; margin-bottom: 6px; }
    .meta-row { display: flex; justify-content: space-between; gap: 6px; }
    .divider { border-top: 1px dashed #333; margin: 6px 0; }
    table { width: 100%; border-collapse: collapse; }
    th, td { font-size: 10px; padding: 2px 0; vertical-align: top; }
    th { text-align: left; font-weight: 700; border-bottom: 1px solid #333; padding-bottom: 4px; }
    .col-item { width: 48%; }
    .col-qty { width: 12%; text-align: right; }
    .col-price { width: 18%; text-align: right; }
    .col-total { width: 22%; text-align: right; }
    .item-name { font-weight: 600; }
    .item-code { font-size: 9px; color: #555; }
    .totals { margin-top: 6px; font-size: 11px; }
    .total-row { display: flex; justify-content: space-between; gap: 6px; margin: 2px 0; }
    .total-row.bold { font-weight: 700; font-size: 12px; }
    .receipt-footer { text-align: center; margin-top: 10px; font-size: 10px; }
</style>
</head>
<body>
    <div class="receipt">
        ${headerText ? `<div class="receipt-header">${headerText}</div>` : ""}
        <div class="meta">
            <div class="meta-row"><span>Date</span><span>${escapeHtml(this.formatDateTime(bill.create_date))}</span></div>
            <div class="meta-row"><span>Bill</span><span>${escapeHtml(bill.eplus_serial || bill.id)}</span></div>
            <div class="meta-row"><span>Store</span><span>${escapeHtml(bill.store_name || "")}</span></div>
            ${bill.customer_name ? `<div class="meta-row"><span>Customer</span><span>${escapeHtml(bill.customer_name)}</span></div>` : ""}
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
            <tbody>${linesHtml}</tbody>
        </table>
        <div class="divider"></div>
        <div class="totals">
            <div class="total-row"><span>Items</span><span>${lines.length}</span></div>
            <div class="total-row bold"><span>Total</span><span>${this.formatMoney(subtotal)}</span></div>
        </div>
        ${footerText ? `<div class="receipt-footer">${footerText}</div>` : ""}
    </div>
    ${autoPrint ? `
    <script>
        window.onload = function () { window.focus(); window.print(); };
        window.onafterprint = function () { window.close(); };
    </script>` : ""}
</body>
</html>`;
    }

    _openPrintWindow(html, format = "a4", {focus = true} = {}) {
        const specs = format === "pos_80mm" ? "width=360,height=900" : "width=900,height=720";
        const win = window.open("", "_blank", specs);
        if (!win) {
            this.notification.add("Popup blocked. Allow popups to print.", {type: "warning"});
            return;
        }
        win.document.open();
        win.document.write(html);
        win.document.close();
        if (focus) {
            win.focus();
        }
    }

    _buildTextPreviewHtml(receiptText, format = "a4", title = "Sales Receipt") {
        const isPos = format === "pos_80mm";
        const widthStyle = isPos ? "width:80mm;" : "width:210mm;";
        const fontSize = isPos ? "10px" : "12px";
        const widthChars = isPos ? 48 : 80;
        const qtyCol = isPos ? 5 : 9;
        const priceCol = isPos ? 6 : 9;
        const totalCol = isPos ? 6 : 9;
        const itemCol = Math.max(12, widthChars - qtyCol - priceCol - totalCol - 3);
        const divider = ".".repeat(widthChars);
        const lines = String(receiptText || "").replaceAll("\r", "").split("\n");
        const itemHeaderRegex = /^\s*Item\s+Qty\s+Price\s+Total\s*$/;
        const codeRegex = /^[A-Za-z0-9._-]{2,30}$/;

        const renderPlainLine = (line) => `<div class="line">${escapeHtml(line || "")}</div>`;
        const renderFirstItemLine = (line) => {
            if (!line || line.length < itemCol + 2) {
                return `<div class="line line-item-name">${escapeHtml(line || "")}</div>`;
            }
            const item = (line || "").slice(0, itemCol);
            const qty = (line || "").slice(itemCol + 1, itemCol + 1 + qtyCol).trim();
            const price = (line || "").slice(itemCol + 2 + qtyCol, itemCol + 2 + qtyCol + priceCol).trim();
            const total = (line || "").slice(itemCol + 3 + qtyCol + priceCol, itemCol + 3 + qtyCol + priceCol + totalCol).trim();
            return `<div class="line"><span class="line-item-name">${escapeHtml(item)}</span> <span class="line-col qty">${escapeHtml(qty)}</span> <span class="line-col price">${escapeHtml(price)}</span> <span class="line-col total">${escapeHtml(total)}</span></div>`;
        };
        const renderItemEntry = (entryLines) => {
            if (!entryLines.length) {
                return "";
            }
            const out = [renderFirstItemLine(entryLines[0])];
            for (const extra of entryLines.slice(1)) {
                const trimmed = String(extra || "").trim();
                if (!trimmed) {
                    out.push(renderPlainLine(""));
                    continue;
                }
                if (/^Sold without balance$/i.test(trimmed) || codeRegex.test(trimmed)) {
                    out.push(renderPlainLine(extra));
                } else {
                    out.push(`<div class="line line-item-name">${escapeHtml(extra || "")}</div>`);
                }
            }
            return out.join("");
        };

        const rendered = [];
        let inItems = false;
        let itemHeaderSeen = false;
        let currentEntry = [];
        const flushEntry = () => {
            if (!currentEntry.length) {
                return;
            }
            rendered.push(renderItemEntry(currentEntry));
            currentEntry = [];
        };

        for (const rawLine of lines) {
            const line = String(rawLine || "");
            if (!itemHeaderSeen && itemHeaderRegex.test(line)) {
                itemHeaderSeen = true;
                rendered.push(renderPlainLine(line));
                continue;
            }
            if (itemHeaderSeen && !inItems && line === divider) {
                inItems = true;
                rendered.push(renderPlainLine(line));
                continue;
            }
            if (inItems) {
                if (line === divider) {
                    flushEntry();
                    inItems = false;
                    rendered.push(renderPlainLine(line));
                    continue;
                }
                if (!line.trim()) {
                    flushEntry();
                    rendered.push(renderPlainLine(line));
                    continue;
                }
                currentEntry.push(line);
                continue;
            }
            rendered.push(renderPlainLine(line));
        }
        flushEntry();
        const renderedLinesHtml = rendered.join("");

        return `<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>${escapeHtml(title)}</title>
<style>
    body { margin: 0; padding: 8px; background: #f5f5f5; }
    .receipt-wrap {
        margin: 0 auto;
        ${widthStyle}
        background: #fff;
        border: 1px solid #ddd;
        box-sizing: border-box;
        padding: 0 2mm 3mm 2mm;
    }
    pre {
        margin: 0;
        display: none;
    }
    .text-lines {
        overflow-x: auto;
        font-family: "Courier New", monospace;
        font-size: ${fontSize};
        line-height: 1.35;
        font-weight: 400;
        color: #111;
    }
    .line {
        white-space: pre;
    }
    .line-item-name {
        font-weight: 700;
    }
    .line-col {
        display: inline-block;
        text-align: right;
    }
    .line-col.qty { width: ${qtyCol}ch; }
    .line-col.price { width: ${priceCol}ch; }
    .line-col.total { width: ${totalCol}ch; }
    .line > .line-item-name:first-child {
        display: inline-block;
        width: ${itemCol}ch;
    }
</style>
</head>
<body>
    <div class="receipt-wrap">
        <div class="text-lines">${renderedLinesHtml}</div>
    </div>
</body>
</html>`;
    }

    async _confirmPrintAndPrint(payload) {
        const bill = this.state.details;
        if (!bill) {
            return;
        }
        const selectedPrinter = String(payload?.printerName || "").trim();
        const printFormat = payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4";

        if (selectedPrinter !== (this.state.printerName || "").trim()) {
            try {
                const result = await this.orm.call("ab_sales_ui_api", "set_printer_settings", [], {
                    printer_name: selectedPrinter,
                });
                this.state.printerName = (result?.printer_name || selectedPrinter || "").trim();
                this.state.receiptHeader = result?.receipt_header || this.state.receiptHeader;
                this.state.receiptFooter = result?.receipt_footer || this.state.receiptFooter;
                this.notification.add("Default printer updated.", {type: "success"});
            } catch (err) {
                this.notification.add(this._getErrorMessage(err, "Failed to save default printer."), {type: "danger"});
            }
        }

        this.state.defaultPrintFormat = printFormat;
        try {
            const result = await this.orm.call("ab_sales_ui_api", "bill_wizard_direct_print", [], {
                header_id: this.state.selectedId,
                print_format: printFormat,
                printer_name: selectedPrinter || this.state.printerName || "",
            });
            const finalPrinter = (result?.printer_name || selectedPrinter || this.state.printerName || "").trim();
            this.notification.add(
                finalPrinter
                    ? `Print command sent to '${finalPrinter}'.`
                    : "Print command sent to default system printer.",
                {type: "success"}
            );
        } catch (err) {
            this.notification.add(this._getErrorMessage(err, "Direct print failed."), {type: "danger"});
        }
    }

    async openPrintDialog() {
        await this.loadPrintOptions({silent: true});
        this.dialog.add(AbSalesBillWizardPrintDialog, {
            printerName: this.state.printerName || "",
            printFormat: this.state.defaultPrintFormat || "a4",
            availablePrinters: this.state.availablePrinters || [],
            onRefreshPrinters: async () => this.loadPrintOptions(),
            onPreview: async (payload) => {
                await this.previewReceipt(payload || {});
            },
            onConfirm: async (payload) => {
                await this._confirmPrintAndPrint(payload || {});
            },
        });
    }

    async printReceipt() {
        const bill = this.state.details;
        if (!bill) {
            this.notification.add("Select a bill first.", {type: "warning"});
            return;
        }
        const lines = Array.isArray(bill.lines) ? bill.lines : [];
        if (!lines.length) {
            this.notification.add("No lines to print.", {type: "warning"});
            return;
        }
        await this.openPrintDialog();
    }

    async previewReceipt(payload = {}) {
        const bill = this.state.details;
        if (!bill) {
            this.notification.add("Select a bill first.", {type: "warning"});
            return;
        }
        const lines = Array.isArray(bill.lines) ? bill.lines : [];
        if (!lines.length) {
            this.notification.add("No lines to preview.", {type: "warning"});
            return;
        }
        await this.loadPrintOptions({silent: true});
        const format = payload?.printFormat === "pos_80mm"
            ? "pos_80mm"
            : (this.state.defaultPrintFormat === "pos_80mm" ? "pos_80mm" : "a4");
        try {
            const result = await this.orm.call("ab_sales_ui_api", "bill_wizard_render_print_text", [], {
                header_id: this.state.selectedId,
                print_format: format,
            });
            const content = String(result?.content || "").trim();
            if (!content) {
                this.notification.add("Nothing to preview.", {type: "warning"});
                return;
            }
            const html = this._buildTextPreviewHtml(content, format, this.state.receiptHeader || "Sales Receipt");
            this._openPrintWindow(html, format, {focus: true});
        } catch (err) {
            this.notification.add(this._getErrorMessage(err, "Preview failed."), {type: "danger"});
        }
    }

    formatMoney(value) {
        const parsed = parseFloat(value || 0);
        if (!Number.isFinite(parsed)) {
            return "0";
        }
        return parsed.toFixed(2).replace(/(?:\.0+|(\.\d*?)0+)$/, "$1");
    }

    formatDateTime(value) {
        if (!value) {
            return "";
        }
        const dt = new Date(value);
        if (Number.isNaN(dt.getTime())) {
            return String(value);
        }
        return dt.toLocaleString();
    }
}

registry.category("actions").add("ab_sales.bill_wizard", AbSalesBillWizardAction);
