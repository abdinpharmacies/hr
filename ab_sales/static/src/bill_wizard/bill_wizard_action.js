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

class AbSalesBillWizardPrintDialog extends Component {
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

class AbSalesBillWizardAction extends Component {
    static template = "ab_sales.BillWizardAction";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this._loadPrintOptionsPromise = null;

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
        this.discoverServerSharedPrinters = this.discoverServerSharedPrinters.bind(this);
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
        if (this._loadPrintOptionsPromise) {
            return this._loadPrintOptionsPromise;
        }

        this._loadPrintOptionsPromise = (async () => {
            this.state.loadingPrintOptions = true;
            try {
                const result = await this.orm.call("ab_sales_ui_api", "bill_wizard_get_print_options", [], {});
                this.state.printerName = (result?.printer_name || "").trim();
                this.state.defaultPrintFormat = result?.print_format === "pos_80mm" ? "pos_80mm" : "a4";
                this.state.receiptHeader = result?.receipt_header || "Sales Receipt";
                this.state.receiptFooter = result?.receipt_footer || "Thank you.";
                const printers = (Array.isArray(result?.available_printers) ? result.available_printers : [])
                    .map((name) => String(name || "").trim())
                    .filter((name) => !!name);
                const printerLower = (this.state.printerName || "").toLowerCase();
                if (this.state.printerName && !printers.some((name) => name.toLowerCase() === printerLower)) {
                    printers.unshift(this.state.printerName);
                }
                const canonical = printerLower
                    ? printers.find((name) => name.toLowerCase() === printerLower)
                    : "";
                if (canonical) {
                    this.state.printerName = canonical;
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
                this._loadPrintOptionsPromise = null;
            }
        })();

        return this._loadPrintOptionsPromise;
    }

    async discoverServerSharedPrinters(startIp, endIp) {
        const startText = String(startIp || "").trim();
        const endText = String(endIp || "").trim();
        if (!startText || !endText) {
            this.notification.add("Start IP and End IP are required.", {type: "warning"});
            return this.state.availablePrinters || [];
        }
        try {
            const result = await this.orm.call("ab_sales_ui_api", "bill_wizard_discover_shared_printers", [], {
                start_ip: startText,
                end_ip: endText,
            });
            const printers = (Array.isArray(result?.available_printers) ? result.available_printers : [])
                .map((name) => String(name || "").trim())
                .filter((name) => !!name);
            const current = (this.state.printerName || "").trim();
            const currentLower = current.toLowerCase();
            if (current && !printers.some((name) => name.toLowerCase() === currentLower)) {
                printers.unshift(current);
            }
            const canonical = currentLower
                ? printers.find((name) => name.toLowerCase() === currentLower)
                : "";
            if (canonical) {
                this.state.printerName = canonical;
            }
            this.state.availablePrinters = printers;

            const installedCount = parseInt(result?.installed_count || 0, 10) || 0;
            const discoveredCount = parseInt(result?.discovered_count || 0, 10) || 0;
            this.notification.add(
                `Discovery completed. Discovered ${discoveredCount}, installed ${installedCount}.`,
                {type: "success"}
            );
            return this.state.availablePrinters;
        } catch (err) {
            this.notification.add(this._getErrorMessage(err, "Printer discovery failed."), {type: "danger"});
            return this.state.availablePrinters || [];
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
        const widthStyle = isPos ? "width:74mm;" : "width:210mm;";
        const pageSize = isPos ? "80mm auto" : "A4 portrait";
        const printBodyWidth = isPos ? "80mm" : "210mm";
        const printReceiptWidth = isPos ? "74mm" : "210mm";
        const printReceiptPadding = isPos ? "0 1mm 2mm 1mm" : "0";
        const fontSize = isPos ? "15px" : "18px";
        const widthChars = isPos ? 44 : 80;
        const qtyCol = isPos ? 6 : 9;
        const priceCol = isPos ? 7 : 9;
        const totalCol = isPos ? 8 : 9;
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
    @page {
        size: ${pageSize};
        margin: 0;
    }
    html, body {
        margin: 0;
        padding: 0;
    }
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
        overflow-x: visible;
        font-family: "Courier New", monospace;
        font-size: ${fontSize};
        line-height: 1.35;
        font-weight: 700;
        color: #111;
    }
    .line {
        white-space: pre;
    }
    .line-item-name {
        font-weight: 800;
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
    @media print {
        html, body {
            width: ${printBodyWidth};
            background: #fff;
        }
        body {
            padding: 0;
        }
        .receipt-wrap {
            border: 0;
            box-sizing: border-box;
            width: ${printReceiptWidth};
            margin: 0 auto;
            padding: ${printReceiptPadding};
        }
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

    async _saveBillWizardPrintPreferences(payload = {}) {
        const selectedPrinter = String(
            payload?.printerName !== undefined ? payload.printerName : (this.state.printerName || "")
        ).trim();
        const selectedFormat = payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4";
        const result = await this.orm.call("ab_sales_ui_api", "bill_wizard_set_print_preferences", [], {
            printer_name: selectedPrinter,
            print_format: selectedFormat,
        });
        this.state.printerName = (result?.printer_name || selectedPrinter || "").trim();
        this.state.defaultPrintFormat = result?.print_format === "pos_80mm" ? "pos_80mm" : "a4";
        const lower = (this.state.printerName || "").toLowerCase();
        if (this.state.printerName && !this.state.availablePrinters.some((name) => String(name || "").toLowerCase() === lower)) {
            this.state.availablePrinters = [this.state.printerName, ...(this.state.availablePrinters || [])];
        }
        if (this.state.printerName) {
            const canonical = (this.state.availablePrinters || []).find(
                (name) => String(name || "").toLowerCase() === lower
            );
            if (canonical) {
                this.state.printerName = canonical;
            }
        }
        return {
            printerName: this.state.printerName,
            printFormat: this.state.defaultPrintFormat,
        };
    }

    async _confirmPrintAndPrint(payload) {
        const bill = this.state.details;
        if (!bill) {
            return;
        }
        const selectedPrinter = String(
            payload?.printerName !== undefined ? payload.printerName : (this.state.printerName || "")
        ).trim();
        const printFormat = payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4";

        try {
            await this._saveBillWizardPrintPreferences({
                printerName: selectedPrinter,
                printFormat: printFormat,
            });
        } catch (err) {
            this.notification.add(this._getErrorMessage(err, "Failed to save print preferences."), {type: "danger"});
            return;
        }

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
            onDiscoverPrinters: async (payload = {}) => this.discoverServerSharedPrinters(
                payload?.startIp,
                payload?.endIp,
            ),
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
        const hasPayloadFormat = Object.prototype.hasOwnProperty.call(payload || {}, "printFormat");
        const format = hasPayloadFormat
            ? (payload?.printFormat === "pos_80mm" ? "pos_80mm" : "a4")
            : (this.state.defaultPrintFormat === "pos_80mm" ? "pos_80mm" : "a4");
        try {
            await this._saveBillWizardPrintPreferences({
                printerName: payload?.printerName,
                printFormat: format,
            });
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
