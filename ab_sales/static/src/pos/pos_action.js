/** @odoo-module **/

import {registry} from "@web/core/registry";
import {Component, onMounted, onWillStart, onWillUnmount, useExternalListener, useRef, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {useService} from "@web/core/utils/hooks";
import {FormViewDialog} from "@web/views/view_dialogs/form_view_dialog";
import {Many2One} from "@web/views/fields/many2one/many2one";
import {session} from "@web/session";
import {ABMany2one} from "@ab_widgets/ab_many2one";

const CACHE_PREFIX = "ab_sales_pos_cache_v1";
const DEFAULT_QTY = "1";
const SAFE_QTY_RE = /^[0-9+\-*/().\s]+$/;
const MIN_WINDOW_WIDTH = 720;
const MIN_WINDOW_HEIGHT = 520;
const POS_SCALE_BREAKPOINT = 1000;
const POS_SCALE_VALUE = 0.8;
const BARCODE_START_KEY = "F12";
const BARCODE_END_KEY = "Enter";

const getViewportRect = () => {
    if (typeof window === "undefined") {
        return {width: 1280, height: 720};
    }
    if (window.visualViewport) {
        return {
            width: window.visualViewport.width || window.innerWidth || 1280,
            height: window.visualViewport.height || window.innerHeight || 720,
        };
    }
    return {width: window.innerWidth || 1280, height: window.innerHeight || 720};
};

const generateId = (prefix) => {
    const rand = Math.random().toString(36).slice(2, 8);
    return `${prefix}_${Date.now()}_${rand}`;
};

const parseQtyExpression = (value) => {
    const raw = String(value || "").trim();
    if (!raw) {
        return 0;
    }
    if (!SAFE_QTY_RE.test(raw)) {
        const parsed = parseFloat(raw);
        return Number.isFinite(parsed) ? parsed : 0;
    }
    try {
        const result = Function(`"use strict"; return (${raw});`)();
        return Number.isFinite(result) ? result : 0;
    } catch {
        const parsed = parseFloat(raw);
        return Number.isFinite(parsed) ? parsed : 0;
    }
};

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

class AbSalesPosStoreDialog extends Component {
    static template = "ab_sales.PosStoreDialog";
    static components = {Dialog, Many2One};
    static props = {
        stores: Array,
        onSelect: Function,
        close: Function,
    };

    setup() {
        this.state = useState({store: false});
        this.onStoreUpdate = this.onStoreUpdate.bind(this);
    }

    onStoreUpdate(value) {
        if (value && value.id) {
            this.state.store = value;
        } else {
            this.state.store = false;
        }
    }

    confirm() {
        const storeId = this.state.store?.id;
        if (Number.isFinite(storeId) && this.props.onSelect) {
            this.props.onSelect(parseInt(storeId, 10));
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

class AbSalesPosAction extends Component {
    static template = "ab_sales.PosAction";
    static components = {Dialog, ABMany2one};

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.action = useService("action");

        this.cacheKey = `${CACHE_PREFIX}_${session.user_id || 0}`;
        const viewport = getViewportRect();
        const defaultRect = {
            left: Math.round(viewport.width * 0.05),
            top: Math.round(viewport.height * 0.05),
            width: Math.round(viewport.width * 0.9),
            height: Math.round(viewport.height * 0.9),
        };

        this.state = useState({
            bills: [],
            selectedId: null,
            stores: [],
            storeById: {},
            storeQuery: "",
            storeResults: [],
            productResults: [],
            productQuery: "",
            productHasBalanceOnly: true,
            productHasPosBalanceOnly: true,
            selectionIndex: -1,
            qtyBuffer: "",
            qtyBufferProductId: null,
            customerResults: [],
            customerQuery: "",
            showStoreDetails: false,
            showCustomerDetails: false,
            showBillDetails: false,
            sidebarCollapsed: true,
            loadingProducts: false,
            loadingCustomers: false,
            submitting: false,
            windowRect: defaultRect,
            windowMinimized: false,
            windowMaximized: true,
            windowClosed: false,
            printerName: "",
            receiptHeader: "",
            receiptFooter: "",
        });

        this._lastWindowRect = {...defaultRect};
        this._dragState = null;
        this._resizeState = null;

        this.searchInputRef = useRef("searchInput");
        this.cardsContainerRef = useRef("cardsContainer");
        this.productGridRef = useRef("productGrid");

        this._productSearchTimer = null;
        this._customerSearchTimer = null;
        this._promoTimer = null;
        this._promoRequestId = 0;
        this._promoDisabled = false;
        this._viewportCheckTimer = null;
        this._lastViewport = {width: 0, height: 0, ratio: 1};
        this._barcodeActive = false;
        this._barcodeBuffer = "";
        this._lineFocusObserver = null;
        this._lineFocusTimer = null;
        this._uomFactorCache = new Map();

        this.addProduct = this.addProduct.bind(this);
        this.addProductAndFocus = this.addProductAndFocus.bind(this);
        this.storeValue = this.storeValue.bind(this);
        this.customerValue = this.customerValue.bind(this);
        this.onStoreM2OUpdate = this.onStoreM2OUpdate.bind(this);
        this.onCustomerM2OUpdate = this.onCustomerM2OUpdate.bind(this);
        this.selectBill = this.selectBill.bind(this);
        this.removeBill = this.removeBill.bind(this);
        this.removeCurrentBill = this.removeCurrentBill.bind(this);
        this.openNewBillDialog = this.openNewBillDialog.bind(this);
        this.updateHeaderField = this.updateHeaderField.bind(this);
        this.toggleStoreDetails = this.toggleStoreDetails.bind(this);
        this.toggleCustomerDetails = this.toggleCustomerDetails.bind(this);
        this.toggleBillDetails = this.toggleBillDetails.bind(this);
        this.toggleSidebar = this.toggleSidebar.bind(this);
        this.setCustomerMode = this.setCustomerMode.bind(this);
        this.onProductSearch = this.onProductSearch.bind(this);
        this.onProductSearchKeydown = this.onProductSearchKeydown.bind(this);
        this.onProductHasBalanceChange = this.onProductHasBalanceChange.bind(this);
        this.onProductHasPosBalanceChange = this.onProductHasPosBalanceChange.bind(this);
        this.updateLineQty = this.updateLineQty.bind(this);
        this.updateLineSellPrice = this.updateLineSellPrice.bind(this);
        this.updateLineTargetPrice = this.updateLineTargetPrice.bind(this);
        this.loadLineDetails = this.loadLineDetails.bind(this);
        this.removeLine = this.removeLine.bind(this);
        this.submitCurrentBill = this.submitCurrentBill.bind(this);
        this.openStoresBalance = this.openStoresBalance.bind(this);
        this.onAvailablePriceSelect = this.onAvailablePriceSelect.bind(this);
        this.formatPrice = this.formatPrice.bind(this);
        this.formatQty = this.formatQty.bind(this);
        this.formatMoney2 = this.formatMoney2.bind(this);
        this.lineUomValue = this.lineUomValue.bind(this);
        this.onLineUomUpdate = this.onLineUomUpdate.bind(this);
        this._extractUomInfo = this._extractUomInfo.bind(this);
        this._getUomFactor = this._getUomFactor.bind(this);
        this.productLabel = this.productLabel.bind(this);
        this.onResizeStart = this.onResizeStart.bind(this);
        this.onSidebarResizeStart = this.onSidebarResizeStart.bind(this);
        this.onKeydown = this.onKeydown.bind(this);
        this.onWindowDragStart = this.onWindowDragStart.bind(this);
        this.onWindowResizeStart = this.onWindowResizeStart.bind(this);
        this.toggleWindowMinimize = this.toggleWindowMinimize.bind(this);
        this.toggleWindowMaximize = this.toggleWindowMaximize.bind(this);
        this.closeWindow = this.closeWindow.bind(this);
        this.windowStyle = this.windowStyle.bind(this);
        this._applyPosScale = this._applyPosScale.bind(this);
        this.refreshPromotions = this.refreshPromotions.bind(this);
        this.schedulePromoRefresh = this.schedulePromoRefresh.bind(this);
        this.selectPromotion = this.selectPromotion.bind(this);
        this.clearPromotion = this.clearPromotion.bind(this);
        this.loadPrinterSettings = this.loadPrinterSettings.bind(this);
        this.openPrinterDialog = this.openPrinterDialog.bind(this);
        this.savePrinterSettings = this.savePrinterSettings.bind(this);
        this.printReceipt = this.printReceipt.bind(this);
        this._buildReceiptHtml = this._buildReceiptHtml.bind(this);
        this._formatReceiptQty = this._formatReceiptQty.bind(this);

        this.shortcutHandlers = new Map([
            ["ArrowDown", this._onHotkeyArrowDown.bind(this)],
            ["ArrowUp", this._onHotkeyArrowUp.bind(this)],
            ["Enter", this._onHotkeyEnter.bind(this)],
        ]);

        useExternalListener(window, "keydown", (ev) => this.onKeydown(ev), {capture: true});
        useExternalListener(window, "resize", () => this._syncWindowToViewport());
        if (window.visualViewport) {
            useExternalListener(window.visualViewport, "resize", () => this._syncWindowToViewport());
        }

        onWillStart(async () => {
            await this.loadStores();
            await this.loadPrinterSettings();
            this.loadCache();
        });

        onMounted(() => {
            if (!this.state.selectedId && this.state.bills.length) {
                this.state.selectedId = this.state.bills[0].id;
            }
            this._syncInputsForBill(this.currentBill);
            this.refreshPromotions(this.currentBill);
            this._syncWindowToViewport();
            this._applyPosScale();
            requestAnimationFrame(() => this._applyPosScale());
            setTimeout(() => this._applyPosScale(), 150);
            const rect = getViewportRect();
            this._lastViewport = {
                width: rect.width,
                height: rect.height,
                ratio: window.devicePixelRatio || 1,
            };
            this._viewportCheckTimer = setInterval(() => {
                const next = getViewportRect();
                const ratio = window.devicePixelRatio || 1;
                if (
                    next.width !== this._lastViewport.width ||
                    next.height !== this._lastViewport.height ||
                    ratio !== this._lastViewport.ratio
                ) {
                    this._lastViewport = {width: next.width, height: next.height, ratio};
                    this._syncWindowToViewport();
                }
            }, 250);
        });

        onWillUnmount(() => {
            if (this._viewportCheckTimer) {
                clearInterval(this._viewportCheckTimer);
                this._viewportCheckTimer = null;
            }
        });
    }

    get currentBill() {
        return this.state.bills.find((b) => b.id === this.state.selectedId) || null;
    }

    loadCache() {
        try {
            const raw = localStorage.getItem(this.cacheKey);
            const bills = raw ? JSON.parse(raw) : [];
            if (Array.isArray(bills)) {
                this.state.bills = bills.map((b) => this._normalizeBill(b));
            }
        } catch {
            this.state.bills = [];
        }
    }

    _syncInputsForBill(bill) {
        if (!bill) {
            this.state.storeQuery = "";
            this.state.customerQuery = "";
            this.state.storeResults = [];
            this.state.customerResults = [];
            return;
        }
        this.state.storeQuery = bill.header.store_name || "";
        if (bill.header.customer_mode === "new") {
            this.state.customerQuery = "";
        } else {
            this.state.customerQuery = bill.header.customer_name || "";
        }
        this.state.storeResults = [];
        this.state.customerResults = [];
    }

    _formatReceiptQty(value) {
        return this._formatCompactNumber(value, 2);
    }

    _buildReceiptHtml(bill, {printerName = "", receiptHeader = "", receiptFooter = ""} = {}) {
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
                    <td class="col-qty">${this._formatReceiptQty(qty)}</td>
                    <td class="col-price">${this.formatMoney2(price)}</td>
                    <td class="col-total">${this.formatMoney2(lineTotal)}</td>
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
            <div class="total-row"><span>Subtotal</span><span>${this.formatMoney2(subtotal)}</span></div>
            ${discount > 0 ? `<div class="total-row"><span>Discount</span><span>${this.formatMoney2(discount)}</span></div>` : ""}
            <div class="total-row bold"><span>Total</span><span>${this.formatMoney2(total)}</span></div>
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
    }

    printReceipt() {
        const bill = this.currentBill;
        if (!bill) {
            this.notification.add("Select a bill to print.", {type: "warning"});
            return;
        }
        if (!bill.lines || !bill.lines.length) {
            this.notification.add("Add products before printing.", {type: "warning"});
            return;
        }
        const receiptHtml = this._buildReceiptHtml(bill, {
            printerName: this.state.printerName,
            receiptHeader: this.state.receiptHeader,
            receiptFooter: this.state.receiptFooter,
        });
        const printWindow = window.open("", "_blank", "width=360,height=800");
        if (!printWindow) {
            this.notification.add("Popup blocked. Allow popups to print.", {type: "warning"});
            return;
        }
        printWindow.document.open();
        printWindow.document.write(receiptHtml);
        printWindow.document.close();
    }

    persistCache() {
        const payload = JSON.stringify(this.state.bills || []);
        localStorage.setItem(this.cacheKey, payload);
    }

    async loadStores() {
        const stores = await this.orm.searchRead(
            "ab_store",
            [["allow_sale", "=", true]],
            ["name", "code", "ip1"]
        );
        this.state.stores = stores || [];
        const byId = {};
        for (const store of this.state.stores) {
            byId[store.id] = store;
        }
        this.state.storeById = byId;
    }

    async loadPrinterSettings() {
        try {
            const result = await this.orm.call("ab_sales_ui_api", "get_printer_settings", [], {});
            this.state.printerName = result?.printer_name || "";
            this.state.receiptHeader = result?.receipt_header || "";
            this.state.receiptFooter = result?.receipt_footer || "";
        } catch {
            this.state.printerName = "";
            this.state.receiptHeader = "";
            this.state.receiptFooter = "";
        }
    }

    openPrinterDialog() {
        this.dialog.add(AbSalesPosPrinterDialog, {
            printerName: this.state.printerName || "",
            receiptHeader: this.state.receiptHeader || "",
            receiptFooter: this.state.receiptFooter || "",
            onSave: async (payload) => {
                await this.savePrinterSettings(payload);
            },
        });
    }

    async savePrinterSettings(payload) {
        const printerName = payload?.printerName || "";
        const receiptHeader = payload?.receiptHeader || "";
        const receiptFooter = payload?.receiptFooter || "";
        try {
            const result = await this.orm.call("ab_sales_ui_api", "set_printer_settings", [], {
                printer_name: printerName,
                receipt_header: receiptHeader,
                receipt_footer: receiptFooter,
            });
            this.state.printerName = result?.printer_name || "";
            this.state.receiptHeader = result?.receipt_header || "";
            this.state.receiptFooter = result?.receipt_footer || "";
            this.notification.add("Default printer saved.", {type: "success"});
        } catch (err) {
            this.notification.add(err?.message || "Failed to save printer.", {type: "danger"});
        }
    }

    openNewBillDialog() {
        if (!this.state.stores.length) {
            this.notification.add("No stores available.", {type: "warning"});
            return;
        }
        this.dialog.add(AbSalesPosStoreDialog, {
            stores: this.state.stores,
            onSelect: (storeId) => this.createNewBill(storeId),
        });
    }

    createNewBill(storeId) {
        const store = this.state.storeById[storeId];
        if (!store) {
            this.notification.add("Select a valid store.", {type: "warning"});
            return;
        }
        const bill = {
            id: generateId("bill"),
            local_number: `${Date.now()}`,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            header: {
                store_id: store.id,
                store_name: store.name,
                store_code: store.code,
                store_ip: store.ip1,
                description: "",
                customer_id: null,
                customer_name: "",
                customer_address: "",
                customer_mobile: "",
                customer_phone: "",
                customer_code: "",
                invoice_address: "",
                new_customer_name: "",
                new_customer_phone: "",
                new_customer_address: "",
                customer_mode: "current",
            },
            lines: [],
            number_of_products: 0,
            total_price: 0,
            total_net_amount: 0,
            promo: this._defaultPromo(),
        };
        this.state.bills.unshift(bill);
        this.state.selectedId = bill.id;
        this._syncInputsForBill(bill);
        this.persistCache();
    }

    _defaultPromo() {
        return {
            available: [],
            applied_id: null,
            applied_name: "",
            selected_id: null,
            selected_name: "",
            message: "",
            discount_amount: 0,
            total_after: 0,
            loading: false,
        };
    }

    _normalizePromo(promo) {
        const normalized = this._defaultPromo();
        const raw = promo || {};
        normalized.available = Array.isArray(raw.available) ? raw.available : [];
        const appliedId = parseInt(raw.applied_id, 10);
        const selectedId = parseInt(raw.selected_id, 10);
        normalized.applied_id = Number.isFinite(appliedId) ? appliedId : null;
        normalized.applied_name = raw.applied_name || "";
        normalized.selected_id = Number.isFinite(selectedId) ? selectedId : null;
        normalized.selected_name = raw.selected_name || "";
        normalized.message = raw.message || "";
        normalized.discount_amount = parseFloat(raw.discount_amount || 0) || 0;
        normalized.total_after = parseFloat(raw.total_after || 0) || 0;
        return normalized;
    }

    _normalizeBill(bill) {
        const normalized = bill || {};
        normalized.header = normalized.header || {};
        normalized.lines = Array.isArray(normalized.lines) ? normalized.lines : [];
        normalized.promo = this._normalizePromo(normalized.promo);
        normalized.header.customer_mode = normalized.header.customer_mode || "current";
        normalized.header.description = normalized.header.description || "";
        normalized.header.invoice_address = normalized.header.invoice_address || "";
        normalized.header.new_customer_name = normalized.header.new_customer_name || "";
        normalized.header.new_customer_phone = normalized.header.new_customer_phone || "";
        normalized.header.new_customer_address = normalized.header.new_customer_address || "";
        normalized.header.customer_name = normalized.header.customer_name || "";
        normalized.header.customer_address = normalized.header.customer_address || "";
        normalized.header.customer_mobile = normalized.header.customer_mobile || "";
        normalized.header.customer_phone = normalized.header.customer_phone || "";
        normalized.header.customer_code = normalized.header.customer_code || "";
        normalized.updated_at = normalized.updated_at || new Date().toISOString();
        normalized.local_number = normalized.local_number || String(Date.now());
        normalized.id = normalized.id || generateId("bill");
        for (const line of normalized.lines) {
            line.id = line.id || generateId("line");
            line.qty_str = line.qty_str || DEFAULT_QTY;
            line.sell_price = Number.isFinite(line.sell_price) ? line.sell_price : parseFloat(line.sell_price || 0) || 0;
            line.cost = Number.isFinite(line.cost) ? line.cost : parseFloat(line.cost || 0) || 0;
            line.target_sell_price =
                Number.isFinite(line.target_sell_price) ? line.target_sell_price : parseFloat(line.target_sell_price || 0) || 0;
            line.balance = Number.isFinite(line.balance) ? line.balance : parseFloat(line.balance || 0) || 0;
            line.available_prices = Array.isArray(line.available_prices) ? line.available_prices : [];
            line.available_prices_html = "";
            line.inventory_table_html = line.inventory_table_html || "";
            line.show_details = !!line.show_details;
            line.loading_details = false;
            if (Array.isArray(line.uom_id)) {
                line.uom_name = line.uom_id[1] || line.uom_name || "";
                line.uom_id = line.uom_id[0] || null;
            }
            if (Array.isArray(line.uom_category_id)) {
                line.uom_category_id = line.uom_category_id[0] || null;
            }
            line.uom_id = line.uom_id || null;
            line.uom_name = line.uom_name || "";
            line.uom_category_id = line.uom_category_id || null;
            line.uom_factor = Number.isFinite(line.uom_factor) ? line.uom_factor : parseFloat(line.uom_factor || 0) || 0;
            line.default_uom_id = line.default_uom_id || line.uom_id || null;
            line.default_uom_factor = Number.isFinite(line.default_uom_factor)
                ? line.default_uom_factor
                : parseFloat(line.default_uom_factor || 0) || line.uom_factor || 1;
            if (line.default_uom_id && line.default_uom_factor > 0) {
                this._uomFactorCache.set(line.default_uom_id, line.default_uom_factor);
            }
            line.default_sell_price = Number.isFinite(line.default_sell_price)
                ? line.default_sell_price
                : parseFloat(line.default_sell_price || 0) || line.sell_price || 0;
            line.base_sell_price = Number.isFinite(line.base_sell_price)
                ? line.base_sell_price
                : parseFloat(line.base_sell_price || 0) || line.default_sell_price || line.sell_price || 0;
            this._recomputeLine(line);
        }
        this._recomputeBill(normalized, {persist: false});
        return normalized;
    }

    selectBill(billId) {
        this.state.selectedId = billId;
        this._syncInputsForBill(this.currentBill);
        this.refreshPromotions(this.currentBill);
    }

    removeBill(billId) {
        this.state.bills = this.state.bills.filter((b) => b.id !== billId);
        if (this.state.selectedId === billId) {
            this.state.selectedId = this.state.bills.length ? this.state.bills[0].id : null;
        }
        this._syncInputsForBill(this.currentBill);
        this.refreshPromotions(this.currentBill);
        this.persistCache();
    }

    removeCurrentBill() {
        if (!this.currentBill) {
            return;
        }
        this.removeBill(this.currentBill.id);
    }

    updateHeaderField(field, value) {
        const bill = this.currentBill;
        if (!bill) {
            return;
        }
        bill.header[field] = value;
        bill.updated_at = new Date().toISOString();
        this.persistCache();
    }

    storeValue() {
        const bill = this.currentBill;
        if (!bill?.header?.store_id) {
            return false;
        }
        return {
            id: bill.header.store_id,
            display_name: bill.header.store_name || "",
        };
    }

    customerValue() {
        const bill = this.currentBill;
        if (!bill || bill.header.customer_mode !== "current" || !bill.header.customer_id) {
            return false;
        }
        return {
            id: bill.header.customer_id,
            display_name: bill.header.customer_name || "",
        };
    }

    lineUomValue(line) {
        if (!line?.uom_id) {
            return false;
        }
        return {
            id: line.uom_id,
            display_name: line.uom_name || "",
        };
    }

    async _getUomFactor(uomId) {
        const id = parseInt(uomId, 10);
        if (!Number.isFinite(id) || id <= 0) {
            return 0;
        }
        if (this._uomFactorCache.has(id)) {
            return this._uomFactorCache.get(id) || 0;
        }
        try {
            const [uom] = await this.orm.read("ab_product_uom", [id], ["factor"]);
            const factor = parseFloat(uom?.factor || 0) || 0;
            if (factor > 0) {
                this._uomFactorCache.set(id, factor);
            }
            return factor;
        } catch {
            return 0;
        }
    }

    async onLineUomUpdate(line, value) {
        const bill = this.currentBill;
        if (!bill || !line) {
            return;
        }
        if (!value || !value.id) {
            line.uom_id = null;
            line.uom_name = "";
        } else {
            line.uom_id = value.id;
            line.uom_name = value.display_name || "";
        }
        if (line.uom_id) {
            const selectedFactor = await this._getUomFactor(line.uom_id);
            const defaultUomId = line.default_uom_id || line.uom_id;
            let defaultFactor = parseFloat(line.default_uom_factor || 0) || 0;
            if (!defaultFactor && defaultUomId) {
                defaultFactor = await this._getUomFactor(defaultUomId);
            }
            if (selectedFactor > 0 && defaultFactor > 0) {
                const ratio = selectedFactor / defaultFactor;
                const basePrice =
                    parseFloat(line.base_sell_price || 0) ||
                    parseFloat(line.default_sell_price || 0) ||
                    parseFloat(line.sell_price || 0) ||
                    0;
                if (!line.base_sell_price && basePrice > 0) {
                    line.base_sell_price = basePrice;
                }
                line.sell_price = basePrice * ratio;
            }
        }
        this._recomputeLine(line);
        this._recomputeBill(this.currentBill);
        this.schedulePromoRefresh(this.currentBill);
        bill.updated_at = new Date().toISOString();
        this.persistCache();
    }

    async onStoreM2OUpdate(value) {
        const bill = this.currentBill;
        if (!bill) {
            return;
        }
        if (!value || !value.id) {
            bill.header.store_id = null;
            bill.header.store_name = "";
            bill.header.store_code = "";
            bill.header.store_ip = "";
        } else {
            const store = this.state.storeById[value.id];
            bill.header.store_id = value.id;
            bill.header.store_name = store?.name || value.display_name || "";
            bill.header.store_code = store?.code || "";
            bill.header.store_ip = store?.ip1 || "";
        }
        bill.updated_at = new Date().toISOString();
        this.persistCache();
        this.schedulePromoRefresh(bill);
        await this.refreshLineInventories(bill);
    }

    async onCustomerM2OUpdate(value) {
        const bill = this.currentBill;
        if (!bill) {
            return;
        }
        if (!value || !value.id) {
            bill.header.customer_id = null;
            bill.header.customer_name = "";
            bill.header.customer_address = "";
            bill.header.customer_mobile = "";
            bill.header.customer_phone = "";
            bill.header.customer_code = "";
            bill.header.invoice_address = "";
            bill.updated_at = new Date().toISOString();
            this.persistCache();
            return;
        }
        try {
            const [cust] = await this.orm.read("ab_customer", [value.id], [
                "name",
                "code",
                "mobile_phone",
                "work_phone",
                "address",
            ]);
            bill.header.customer_id = value.id;
            bill.header.customer_name = cust?.name || value.display_name || "";
            bill.header.customer_address = cust?.address || "";
            bill.header.customer_mobile = cust?.mobile_phone || "";
            bill.header.customer_phone = cust?.work_phone || "";
            bill.header.customer_code = cust?.code || "";
            bill.header.invoice_address = cust?.address || "";
            bill.header.customer_mode = "current";
        } catch (err) {
            this.notification.add(err?.message || "Failed to load customer.", {type: "danger"});
        }
        bill.updated_at = new Date().toISOString();
        this.persistCache();
    }

    _filterStores(query) {
        const q = (query || "").trim().toLowerCase();
        const stores = this.state.stores || [];
        if (!q) {
            return stores.slice(0, 8);
        }
        return stores
            .filter((store) => {
                const name = (store.name || "").toLowerCase();
                const code = (store.code || "").toLowerCase();
                return name.includes(q) || code.includes(q);
            })
            .slice(0, 8);
    }

    toggleStoreDetails() {
        this.state.showStoreDetails = !this.state.showStoreDetails;
    }

    toggleCustomerDetails() {
        this.state.showCustomerDetails = !this.state.showCustomerDetails;
    }

    toggleBillDetails() {
        this.state.showBillDetails = !this.state.showBillDetails;
    }

    toggleSidebar() {
        this.state.sidebarCollapsed = !this.state.sidebarCollapsed;
    }

    setCustomerMode(mode) {
        const bill = this.currentBill;
        if (!bill) {
            return;
        }
        bill.header.customer_mode = mode;
        if (mode === "current") {
            bill.header.new_customer_name = "";
            bill.header.new_customer_phone = "";
            bill.header.new_customer_address = "";
            this.state.customerQuery = bill.header.customer_name || "";
        } else {
            bill.header.customer_id = null;
            bill.header.customer_name = "";
            bill.header.customer_address = "";
            bill.header.customer_mobile = "";
            bill.header.customer_phone = "";
            bill.header.customer_code = "";
            bill.header.invoice_address = "";
            this.state.customerQuery = "";
        }
        this.state.customerResults = [];
        bill.updated_at = new Date().toISOString();
        this.persistCache();
    }

    onCustomerSearch(ev) {
        this.state.customerQuery = ev.target.value || "";
        if (this._customerSearchTimer) {
            clearTimeout(this._customerSearchTimer);
        }
        const query = this.state.customerQuery.trim();
        if (!query) {
            this.state.customerResults = [];
            return;
        }
        this._customerSearchTimer = setTimeout(async () => {
            await this.searchCustomers(query);
        }, 200);
    }

    async searchCustomers(query) {
        this.state.loadingCustomers = true;
        try {
            const domain = [
                "|",
                "|",
                ["name", "ilike", query],
                ["mobile_phone", "ilike", query],
                ["work_phone", "ilike", query],
            ];
            this.state.customerResults = await this.orm.searchRead("ab_customer", domain, [
                "name",
                "code",
                "mobile_phone",
                "work_phone",
                "address",
            ]);
        } catch (err) {
            this.notification.add(err?.message || "Failed to search customers.", {type: "danger"});
        } finally {
            this.state.loadingCustomers = false;
        }
    }

    selectCustomer(cust) {
        const bill = this.currentBill;
        if (!bill || !cust) {
            return;
        }
        bill.header.customer_id = cust.id;
        bill.header.customer_name = cust.name || "";
        bill.header.customer_address = cust.address || "";
        bill.header.customer_mobile = cust.mobile_phone || "";
        bill.header.customer_phone = cust.work_phone || "";
        bill.header.customer_code = cust.code || "";
        bill.header.invoice_address = cust.address || "";
        bill.header.customer_mode = "current";
        this.state.customerResults = [];
        this.state.customerQuery = cust.name || "";
        bill.updated_at = new Date().toISOString();
        this.persistCache();
    }

    onProductHasBalanceChange(ev) {
        this.state.productHasBalanceOnly = !!ev.target.checked;
        if (this.state.productQuery.trim()) {
            this.searchProducts(this.state.productQuery.trim());
        }
    }

    onProductHasPosBalanceChange(ev) {
        this.state.productHasPosBalanceOnly = !!ev.target.checked;
        if (this.state.productQuery.trim()) {
            this.searchProducts(this.state.productQuery.trim());
        }
    }

    onProductSearch(ev) {
        this.state.productQuery = ev.target.value || "";
        if (this._productSearchTimer) {
            clearTimeout(this._productSearchTimer);
        }
        const query = this.state.productQuery.trim();
        if (!query) {
            this.state.productResults = [];
            this.state.selectionIndex = -1;
            this.state.qtyBuffer = "";
            this.state.qtyBufferProductId = null;
            return;
        }
        this._productSearchTimer = setTimeout(async () => {
            await this.searchProducts(query);
        }, 200);
    }

    onProductSearchKeydown(ev) {
        const key = ev.key;
        if (this.state.loadingProducts || this.state.submitting) {
            return;
        }
        if (key === "ArrowDown") {
            const products = this.state.productResults || [];
            if (products.length) {
                ev.preventDefault();
                ev.stopPropagation();
                this._selectNextCard();
            }
            return;
        }
        if (key === "Enter") {
            ev.preventDefault();
            ev.stopPropagation();
            return;
        }
        if (ev.ctrlKey || ev.metaKey || ev.altKey) {
            return;
        }
        if ((key && key.length === 1) || key === "Backspace" || key === "Delete") {
            ev.stopPropagation();
        }
    }

    async searchProducts(query) {
        const bill = this.currentBill;
        const storeId = bill?.header?.store_id || null;
        this.state.loadingProducts = true;
        try {
            const ctx = storeId ? {pos_store_id: storeId} : {};
            this.state.productResults = await this.orm.call(
                "ab_sales_ui_api",
                "search_products",
                [],
                {
                    query,
                    limit: 24,
                    has_balance: this.state.productHasBalanceOnly,
                    has_pos_balance: this.state.productHasPosBalanceOnly,
                    context: ctx,
                }
            );
            this.state.selectionIndex = -1;
            this.state.qtyBuffer = "";
            this.state.qtyBufferProductId = null;
        } catch (err) {
            this.notification.add(err?.message || "Failed to search products.", {type: "danger"});
        } finally {
            this.state.loadingProducts = false;
        }
    }

    _extractUomInfo(product) {
        let uomId = null;
        let uomName = "";
        let uomFactor = parseFloat(product?.uom_factor || product?.default_uom_factor || 0) || 0;
        const rawUom = product?.uom_id;
        if (Array.isArray(rawUom)) {
            uomId = rawUom[0] || null;
            uomName = rawUom[1] || "";
        } else if (rawUom && typeof rawUom === "object") {
            uomId = rawUom.id || null;
            uomName = rawUom.display_name || rawUom.name || "";
        } else if (Number.isFinite(rawUom)) {
            uomId = rawUom;
        }

        let uomCategoryId = null;
        const rawCategory = product?.uom_category_id;
        if (Array.isArray(rawCategory)) {
            uomCategoryId = rawCategory[0] || null;
        } else if (rawCategory && typeof rawCategory === "object") {
            uomCategoryId = rawCategory.id || null;
        } else if (Number.isFinite(rawCategory)) {
            uomCategoryId = rawCategory;
        }

        if (uomId && uomFactor > 0) {
            this._uomFactorCache.set(uomId, uomFactor);
        }
        return {uomId, uomName, uomCategoryId, uomFactor};
    }

    addProduct(product, qty = 1) {
        const bill = this.currentBill;
        if (!bill || !product?.id) {
            return null;
        }
        const existing = bill.lines.find((l) => l.product_id === product.id);
        if (existing) {
            const currentQty = parseQtyExpression(existing.qty_str);
            existing.qty_str = String((currentQty || 0) + qty);
            this._recomputeLine(existing);
            this._recomputeBill(bill);
            this.schedulePromoRefresh(bill);
            return existing;
        } else {
            const {uomId, uomName, uomCategoryId, uomFactor} = this._extractUomInfo(product);
            const defaultPrice = product.default_price || 0;
            const line = {
                id: generateId("line"),
                product_id: product.id,
                product_name: product.name || product.product_card_name || "",
                product_code: product.code || "",
                qty_str: String(qty),
                qty,
                sell_price: defaultPrice,
                balance: product.balance || 0,
                pos_balance: product.pos_balance || 0,
                cost: 0,
                target_sell_price: 0,
                net_amount: defaultPrice * qty,
                available_prices: [],
                inventory_table_html: "",
                show_details: false,
                loading_details: false,
                uom_id: uomId,
                uom_name: uomName,
                uom_category_id: uomCategoryId,
                uom_factor: uomFactor || 0,
                default_uom_id: uomId,
                default_uom_factor: uomFactor || 1,
                default_sell_price: defaultPrice,
                base_sell_price: defaultPrice,
            };
            bill.lines.push(line);
            this.loadLineDetails(line);
            this._recomputeBill(bill);
            this.schedulePromoRefresh(bill);
            return line;
        }
    }

    addProductAndFocus(product, qty = 1) {
        const line = this.addProduct(product, qty);
        if (this.searchInputRef.el) {
            this.searchInputRef.el.blur();
        }
        if (document.activeElement && document.activeElement !== document.body) {
            document.activeElement.blur?.();
        }
        this._focusLineQty(line);
        setTimeout(() => {
            const active = document.activeElement;
            if (active?.matches?.('input[data-field="qty_str"]')) {
                try {
                    active.focus();
                    if (typeof active.select === "function") {
                        active.select();
                    }
                    if (typeof active.setSelectionRange === "function") {
                        active.setSelectionRange(0, active.value?.length || 0);
                    }
                } catch {
                    // Ignore selection errors for non-text inputs.
                }
            }
        }, 60);
    }

    _focusSearchSelectAll() {
        const el = this.searchInputRef.el;
        if (!el) {
            return;
        }
        setTimeout(() => {
            el.focus();
            if (typeof el.select === "function") {
                el.select();
            }
        }, 0);
        this.state.selectionIndex = -1;
        this.state.qtyBuffer = "";
        this.state.qtyBufferProductId = null;
    }

    _selectPreviousCard() {
        const products = this.state.productResults || [];
        if (!products.length) {
            return;
        }
        if (this.state.selectionIndex <= 0) {
            this._focusSearchSelectAll();
            return;
        }
        this._setSelectionIndex(this.state.selectionIndex - 1);
    }

    _selectNextCard() {
        const products = this.state.productResults || [];
        if (!products.length) {
            return;
        }
        if (this.state.selectionIndex < 0) {
            this._setSelectionIndex(0);
            return;
        }
        this._setSelectionIndex(Math.min(this.state.selectionIndex + 1, products.length - 1));
    }

    _getSelectedProduct(products) {
        if (this.state.selectionIndex < 0) {
            return null;
        }
        return (products || [])[this.state.selectionIndex] || null;
    }

    _consumeQtyForProduct(product) {
        let qty = 1;
        if (this.state.qtyBufferProductId === product.id && this.state.qtyBuffer) {
            const parsed = parseFloat(this.state.qtyBuffer);
            if (Number.isFinite(parsed) && parsed > 0) {
                qty = parsed;
            }
        }
        this.state.qtyBuffer = "";
        this.state.qtyBufferProductId = null;
        return qty;
    }

    _isQtyInputKey(key) {
        const isDigit = key.length === 1 && key >= "0" && key <= "9";
        return isDigit || key === "." || key === "Backspace" || key === "Escape";
    }

    _handleQtyInputKey(ev, key, products, isSearchFocused) {
        if (isSearchFocused) {
            return false;
        }
        if (this.state.selectionIndex < 0) {
            return false;
        }
        if (!this._isQtyInputKey(key)) {
            return false;
        }
        const product = this._getSelectedProduct(products);
        if (!product) {
            return true;
        }

        ev.preventDefault();

        if (key === "Escape") {
            this.state.qtyBuffer = "";
            this.state.qtyBufferProductId = null;
            return true;
        }
        if (key === "Backspace") {
            if (this.state.qtyBufferProductId === product.id) {
                this.state.qtyBuffer = (this.state.qtyBuffer || "").slice(0, -1);
                if (!this.state.qtyBuffer) {
                    this.state.qtyBufferProductId = null;
                }
            }
            return true;
        }
        if (key === ".") {
            if ((this.state.qtyBufferProductId === product.id ? this.state.qtyBuffer : "").includes(".")) {
                return true;
            }
        }

        if (this.state.qtyBufferProductId !== product.id) {
            this.state.qtyBuffer = "";
            this.state.qtyBufferProductId = product.id;
        }
        this.state.qtyBuffer = `${this.state.qtyBuffer || ""}${key}`;
        return true;
    }

    _onHotkeyArrowDown(ev, {isSearchFocused} = {}) {
        if (isSearchFocused) {
            return;
        }
        ev.preventDefault();
        this._selectNextCard();
    }

    _onHotkeyArrowUp(ev, {isSearchFocused} = {}) {
        if (isSearchFocused) {
            return;
        }
        ev.preventDefault();
        this._selectPreviousCard();
    }

    _onHotkeyEnter(ev, {isSearchFocused, products} = {}) {
        if (isSearchFocused) {
            return;
        }
        if (this.state.selectionIndex < 0) {
            return;
        }
        ev.preventDefault();
        const product = this._getSelectedProduct(products);
        if (!product) {
            return;
        }
        const qty = this._consumeQtyForProduct(product);
        this.addProductAndFocus(product, qty);

        const container = this.cardsContainerRef.el;
        const card = container?.querySelector?.(`[data-product-id="${product.id}"]`);
        card?.focus?.();
    }

    _setSelectionIndex(index) {
        const products = this.state.productResults || [];
        if (!products.length) {
            this.state.selectionIndex = -1;
            this.state.qtyBuffer = "";
            this.state.qtyBufferProductId = null;
            return;
        }
        const next = Math.max(-1, Math.min(index, products.length - 1));
        this.state.selectionIndex = next;
        this.state.qtyBuffer = "";
        this.state.qtyBufferProductId = null;
        if (next >= 0) {
            const product = products[next];
            const container = this.cardsContainerRef.el;
            if (container && product) {
                const card = container.querySelector(`[data-product-id="${product.id}"]`);
                card?.scrollIntoView?.({block: "nearest"});
                card?.focus?.();
            }
        }
    }

    _isEditableElement(el) {
        if (!el) {
            return false;
        }
        const tag = el.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
            return true;
        }
        return el.isContentEditable === true;
    }

    _resetBarcodeBuffer() {
        this._barcodeActive = false;
        this._barcodeBuffer = "";
    }

    _handleBarcodeKeydown(ev) {
        const key = ev.key;
        if (key === BARCODE_START_KEY) {
            ev.preventDefault();
            ev.stopPropagation();
            ev.stopImmediatePropagation();
            if (document.body.classList.contains("modal-open")) {
                this._resetBarcodeBuffer();
                return true;
            }
            this._barcodeActive = true;
            this._barcodeBuffer = "";
            return true;
        }
        if (!this._barcodeActive) {
            return false;
        }
        ev.preventDefault();
        ev.stopPropagation();
        ev.stopImmediatePropagation();
        if (key === BARCODE_END_KEY) {
            const barcode = (this._barcodeBuffer || "").trim();
            this._resetBarcodeBuffer();
            if (barcode) {
                this._handleBarcodeScan(barcode);
            }
            return true;
        }
        if (key === "Escape") {
            this._resetBarcodeBuffer();
            return true;
        }
        if (key && key.length === 1) {
            this._barcodeBuffer += key;
            return true;
        }
        return true;
    }

    async _handleBarcodeScan(barcode) {
        if (this.state.submitting) {
            return;
        }
        const bill = this.currentBill;
        if (!bill) {
            this.notification.add("Create a bill before scanning.", {type: "warning"});
            return;
        }
        this.state.loadingProducts = true;
        try {
            const storeId = bill.header?.store_id || false;
            const products = await this._fetchBarcodeProducts(barcode, storeId);
            this._applyBarcodeResults(barcode, products);
            if (!products.length) {
                this.notification.add(`No product found for barcode ${barcode}.`, {type: "warning"});
                return;
            }
            if (products.length === 1) {
                this.addProductAndFocus(products[0], 1);
            }
        } catch (err) {
            this.notification.add(err?.message || "Barcode scan failed.", {type: "danger"});
        } finally {
            this.state.loadingProducts = false;
        }
    }

    async _fetchBarcodeProducts(barcode, storeId) {
        const products = await this.orm.call("ab_sales_pos_api", "pos_barcode_products", [], {
            barcode,
            store_id: storeId || false,
        });
        return Array.isArray(products) ? products : [];
    }

    _applyBarcodeResults(barcode, products) {
        this.state.productQuery = barcode || "";
        this.state.productResults = Array.isArray(products) ? products : [];
        this.state.selectionIndex = -1;
        this.state.qtyBuffer = "";
        this.state.qtyBufferProductId = null;
    }

    _clearLineFocusObserver() {
        if (this._lineFocusObserver) {
            this._lineFocusObserver.disconnect();
            this._lineFocusObserver = null;
        }
        if (this._lineFocusTimer) {
            clearTimeout(this._lineFocusTimer);
            this._lineFocusTimer = null;
        }
    }

    _focusLineQty(line) {
        const lineId = line?.id;
        const productId = line?.product_id;
        if (!lineId && !productId) {
            return;
        }
        this._clearLineFocusObserver();
        const findInput = () => {
            const root = this.el || document.querySelector(".o_ab_sales_pos_window");
            if (!root) {
                return null;
            }
            let row = null;
            if (lineId) {
                row = root.querySelector(`tr[data-line-id="${lineId}"]`);
            }
            if (!row && productId) {
                row = root.querySelector(`tr[data-product-id="${productId}"]`);
            }
            return row?.querySelector?.('input[data-field="qty_str"]') || null;
        };
        const focusInput = (input) => {
            if (!input) {
                return false;
            }
            const selectAll = () => {
                try {
                    if (typeof input.select === "function") {
                        input.select();
                    }
                    if (typeof input.setSelectionRange === "function") {
                        input.setSelectionRange(0, input.value?.length || 0);
                    }
                } catch {
                    // Ignore selection errors for non-text inputs.
                }
            };
            input.focus();
            selectAll();
            requestAnimationFrame(selectAll);
            setTimeout(selectAll, 0);
            input.scrollIntoView?.({block: "nearest"});
            return true;
        };

        const immediate = findInput();
        if (focusInput(immediate)) {
            return;
        }

        const observerTarget =
            document.querySelector(".o_ab_sales_pos_lines_table tbody") || document.body;
        this._lineFocusObserver = new MutationObserver(() => {
            const next = findInput();
            if (focusInput(next)) {
                this._clearLineFocusObserver();
            }
        });
        this._lineFocusObserver.observe(observerTarget, {childList: true, subtree: true});
        this._lineFocusTimer = setTimeout(() => {
            this._clearLineFocusObserver();
        }, 2500);
    }

    onKeydown(ev) {
        if (this._handleBarcodeKeydown(ev)) {
            return;
        }
        if (ev.key === "F2") {
            if (!document.body.classList.contains("modal-open")) {
                ev.preventDefault();
                ev.stopPropagation();
                const input = this.searchInputRef.el;
                if (input) {
                    input.focus();
                    if (typeof input.select === "function") {
                        input.select();
                    }
                    if (typeof input.setSelectionRange === "function") {
                        input.setSelectionRange(0, input.value?.length || 0);
                    }
                }
            }
            return;
        }
        if (ev.key === "F10") {
            if (!this.state.submitting && !document.body.classList.contains("modal-open")) {
                ev.preventDefault();
                ev.stopPropagation();
                this.submitCurrentBill();
            }
            return;
        }
        if (this.state.loadingProducts || this.state.submitting) {
            return;
        }
        if (document.body.classList.contains("modal-open")) {
            return;
        }
        const key = ev.key;
        const isSearchFocused = document.activeElement === this.searchInputRef.el;
        if (this._isEditableElement(document.activeElement) && !isSearchFocused) {
            return;
        }
        const products = this.state.productResults || [];

        if (isSearchFocused) {
            return;
        }

        if (this._handleQtyInputKey(ev, key, products, isSearchFocused)) {
            return;
        }

        const handler = this.shortcutHandlers.get(key);
        if (!handler) {
            return;
        }
        handler(ev, {isSearchFocused, products});
    }

    updateLineQty(line, value) {
        line.qty_str = value;
        this._recomputeLine(line);
        this._recomputeBill(this.currentBill);
        this.schedulePromoRefresh(this.currentBill);
    }

    updateLineSellPrice(line, value) {
        const price = parseFloat(value || 0) || 0;
        line.sell_price = price;
        if (line.default_uom_id && line.uom_id === line.default_uom_id) {
            line.base_sell_price = price;
        }
        this._recomputeLine(line);
        this._recomputeBill(this.currentBill);
        this.schedulePromoRefresh(this.currentBill);
    }

    updateLineTargetPrice(line, value) {
        line.target_sell_price = parseFloat(value || 0) || 0;
        this._recomputeBill(this.currentBill);
    }

    onAvailablePriceSelect(line, priceValue) {
        const price = parseFloat(priceValue || "");
        if (!Number.isFinite(price)) {
            return;
        }
        line.sell_price = price;
        if (line.default_uom_id && line.uom_id === line.default_uom_id) {
            line.base_sell_price = price;
        }
        this._recomputeLine(line);
        this._recomputeBill(this.currentBill);
    }

    removeLine(line) {
        const bill = this.currentBill;
        if (!bill) {
            return;
        }
        bill.lines = bill.lines.filter((l) => l.id !== line.id);
        this._recomputeBill(bill);
        this.schedulePromoRefresh(bill);
    }

    schedulePromoRefresh(bill) {
        if (this._promoDisabled) {
            return;
        }
        const target = bill || this.currentBill;
        if (!target) {
            return;
        }
        if (this._promoTimer) {
            clearTimeout(this._promoTimer);
        }
        this._promoTimer = setTimeout(() => {
            this.refreshPromotions(target);
        }, 350);
    }

    _resetPromotions(bill) {
        if (!bill) {
            return;
        }
        bill.promo = this._defaultPromo();
        this.persistCache();
    }

    _promoPayloadLines(bill) {
        const lines = bill?.lines || [];
        return lines
            .filter((line) => line.product_id)
            .map((line) => ({
                product_id: line.product_id,
                qty_str: line.qty_str || DEFAULT_QTY,
                sell_price: line.sell_price,
                uom_id: line.uom_id || false,
            }));
    }

    _findPromoName(promos, promoId) {
        if (!promoId) {
            return "";
        }
        const match = (promos || []).find((promo) => promo.id === promoId);
        return match?.display_name || match?.name || "";
    }

    async refreshPromotions(bill) {
        if (this._promoDisabled) {
            return;
        }
        const target = bill || this.currentBill;
        if (!target) {
            return;
        }
        if (!target.promo) {
            target.promo = this._defaultPromo();
        }
        this._promoTimer = null;
        const storeId = target.header?.store_id;
        const payloadLines = this._promoPayloadLines(target);
        if (!storeId || !payloadLines.length) {
            this._resetPromotions(target);
            return;
        }
        const requestId = ++this._promoRequestId;
        target.promo.loading = true;
        this.persistCache();
        try {
            const result = await this.orm.call("ab_sales_pos_api", "pos_promotions", [], {
                store_id: storeId,
                lines: payloadLines,
                applied_program_id: target.promo.selected_id || false,
            });
            if (requestId !== this._promoRequestId) {
                return;
            }
            target.promo.available = Array.isArray(result?.available_programs) ? result.available_programs : [];
            const appliedId = parseInt(result?.applied_program_id, 10);
            const selectedId = parseInt(result?.selected_program_id, 10);
            target.promo.applied_id = Number.isFinite(appliedId) ? appliedId : null;
            target.promo.applied_name =
                result?.applied_program_name || this._findPromoName(target.promo.available, target.promo.applied_id);
            target.promo.selected_id = Number.isFinite(selectedId) ? selectedId : null;
            target.promo.selected_name =
                result?.selected_program_name || this._findPromoName(target.promo.available, target.promo.selected_id);
            target.promo.message = result?.promo_message || "";
            target.promo.discount_amount = parseFloat(result?.promo_discount_amount || 0) || 0;
            target.promo.total_after = parseFloat(result?.amount_total_after_promo || 0) || 0;
        } catch (err) {
            const message = err?.message || "";
            if (message.includes("does not exist")) {
                this._promoDisabled = true;
                this._resetPromotions(target);
            } else {
                this.notification.add(message || "Failed to load promotions.", {type: "warning"});
            }
        } finally {
            if (requestId === this._promoRequestId) {
                target.promo.loading = false;
                this.persistCache();
            }
        }
    }

    selectPromotion(program) {
        const bill = this.currentBill;
        if (!bill || !program) {
            return;
        }
        const programId = parseInt(program.id, 10);
        if (!Number.isFinite(programId)) {
            return;
        }
        if (bill.promo.selected_id === programId) {
            bill.promo.selected_id = null;
            bill.promo.selected_name = "";
        } else {
            bill.promo.selected_id = programId;
            bill.promo.selected_name = program.display_name || program.name || "";
        }
        if (bill.promo.applied_id !== bill.promo.selected_id) {
            bill.promo.applied_id = null;
            bill.promo.applied_name = "";
        }
        bill.updated_at = new Date().toISOString();
        this.persistCache();
        this.refreshPromotions(bill);
    }

    clearPromotion() {
        const bill = this.currentBill;
        if (!bill) {
            return;
        }
        bill.promo.applied_id = null;
        bill.promo.applied_name = "";
        bill.promo.selected_id = null;
        bill.promo.selected_name = "";
        bill.updated_at = new Date().toISOString();
        this.persistCache();
        this.refreshPromotions(bill);
    }

    async refreshLineInventories(bill) {
        const target = bill || this.currentBill;
        const storeId = target?.header?.store_id;
        const lines = target?.lines || [];
        if (!storeId || !lines.length) {
            return;
        }
        for (const line of lines) {
            if (!line?.product_id) {
                continue;
            }
            await this.loadLineDetails(line, {silent: true});
        }
    }

    async loadLineDetails(line, options = {}) {
        const bill = this.currentBill;
        const storeId = bill?.header?.store_id;
        if (!storeId || !line?.product_id) {
            return;
        }
        line.loading_details = true;
        try {
            const details = await this.orm.call("ab_sales_pos_api", "pos_product_details", [], {
                store_id: storeId,
                product_id: line.product_id,
            });
            line.balance = details.balance || 0;
            line.cost = details.cost || 0;
            const defaultUomId = details.default_uom_id || details.uom_id || null;
            const defaultUomFactor = parseFloat(details.default_uom_factor || details.uom_factor || 0) || 0;
            if (defaultUomId && defaultUomFactor > 0) {
                this._uomFactorCache.set(defaultUomId, defaultUomFactor);
            }
            line.default_uom_id = line.default_uom_id || defaultUomId;
            line.default_uom_factor = line.default_uom_factor || defaultUomFactor || 1;
            if (line.default_uom_id && line.default_uom_factor > 0) {
                this._uomFactorCache.set(line.default_uom_id, line.default_uom_factor);
            }
            const shouldSyncPrice = !line.uom_id || line.uom_id === defaultUomId || !line.base_sell_price;
            if (shouldSyncPrice && Number.isFinite(details.sell_price)) {
                line.sell_price = details.sell_price;
            }
            if (Number.isFinite(details.default_price)) {
                line.default_sell_price = details.default_price;
            }
            if (!line.base_sell_price) {
                line.base_sell_price = line.default_sell_price || line.sell_price || 0;
            }
            line.available_prices = Array.isArray(details.available_prices) ? details.available_prices : [];
            line.inventory_table_html = details.inventory_table_html || "";
            if (details.uom_id) {
                if (!line.uom_id || line.uom_id === details.uom_id) {
                    line.uom_id = details.uom_id;
                    line.uom_name = details.uom_name || line.uom_name || "";
                }
                if (details.uom_factor) {
                    this._uomFactorCache.set(details.uom_id, parseFloat(details.uom_factor || 0) || 0);
                }
            }
            if (details.uom_category_id && !line.uom_category_id) {
                line.uom_category_id = details.uom_category_id;
            }
            this._recomputeLine(line);
            this._recomputeBill(this.currentBill);
            this.schedulePromoRefresh(this.currentBill);
        } catch (err) {
            if (!options?.silent) {
                this.notification.add(err?.message || "Failed to load line details.", {type: "danger"});
            }
        } finally {
            line.loading_details = false;
        }
    }

    _recomputeLine(line) {
        line.qty = parseQtyExpression(line.qty_str);
        line.net_amount = (line.qty || 0) * (line.sell_price || 0);
    }

    _recomputeBill(bill, {persist = true} = {}) {
        if (!bill) {
            return;
        }
        let total = 0;
        for (const line of bill.lines) {
            total += line.net_amount || 0;
        }
        bill.number_of_products = bill.lines.length;
        bill.total_price = total;
        bill.total_net_amount = total;
        bill.updated_at = new Date().toISOString();
        if (persist) {
            this.persistCache();
        }
    }

    formatPrice(value) {
        return this._formatCompactNumber(value, 2);
    }

    formatQty(value) {
        return this._formatCompactNumber(value, 2);
    }

    formatMoney2(value) {
        const numberValue = typeof value === "number" ? value : parseFloat(value ?? 0);
        if (!Number.isFinite(numberValue)) {
            return "0.00";
        }
        return numberValue.toFixed(2);
    }

    _formatCompactNumber(value, decimals = 2) {
        const numberValue = typeof value === "number" ? value : parseFloat(value ?? 0);
        if (!Number.isFinite(numberValue)) {
            return "0";
        }
        const fixed = numberValue.toFixed(decimals);
        return fixed.replace(/(?:\.0+|(\.\d*?)0+)$/, "$1");
    }

    formatDateTime(value) {
        if (!value) {
            return "-";
        }
        try {
            const dt = new Date(value);
            return `${dt.toLocaleDateString()} ${dt.toLocaleTimeString()}`;
        } catch {
            return value;
        }
    }

    _getRpcErrorMessage(err) {
        if (!err) {
            return "Submit failed.";
        }
        const data = err.data || err?.response?.data || {};
        return (
            data?.message ||
            (Array.isArray(data?.arguments) && data.arguments[0]) ||
            err.message ||
            "Submit failed."
        );
    }

    productLabel(product) {
        return product.name || product.product_card_name || `${product.code || ""}`.trim() || `#${product.id}`;
    }

    openStoresBalance(product) {
        if (!product?.id) {
            return;
        }
        this.dialog.add(FormViewDialog, {
            resModel: "ab_product_balance_wizard",
            title: "Store Balances",
            context: {
                default_product_id: product.id,
            },
            readonly: true,
            size: "lg",
        });
    }

    async submitCurrentBill() {
        const bill = this.currentBill;
        if (!bill) {
            return;
        }
        this.state.submitting = true;
        const storeId = bill.header?.store_id;
        try {
            const header = {
                store_id: bill.header.store_id,
                description: bill.header.description,
                customer_id: bill.header.customer_id,
                invoice_address: bill.header.invoice_address,
                new_customer_name: bill.header.new_customer_name,
                new_customer_phone: bill.header.new_customer_phone,
                new_customer_address: bill.header.new_customer_address,
            };
            const lines = bill.lines.map((line) => ({
                product_id: line.product_id,
                qty_str: line.qty_str || DEFAULT_QTY,
                sell_price: line.sell_price,
                target_sell_price: line.target_sell_price,
                uom_id: line.uom_id || false,
            }));
            const result = await this.orm.call("ab_sales_pos_api", "pos_submit", [], {
                header,
                lines,
                applied_program_id: bill.promo?.applied_id || false,
            });
            if (result?.type === "ir.actions.act_window") {
                const headerId = result.pos_header_id;
                if (!result.views) {
                    const mode = (result.view_mode || "form").split(",")[0];
                    result.views = [[result.view_id || false, mode]];
                }
                this.action.doAction(result, {
                    onClose: async () => {
                        if (!headerId) {
                            return;
                        }
                        const rows = await this.orm.read("ab_sales_header", [headerId], ["status"]);
                        const status = rows?.[0]?.status;
                        if (status && status !== "prepending") {
                            this.removeBill(bill.id);
                            if (storeId) {
                                this.createNewBill(storeId);
                            }
                        }
                    },
                });
                return;
            }
            this.notification.add(
                `Submitted invoice #${result?.eplus_serial || result?.id || ""}`,
                {type: "success"}
            );
            this.removeBill(bill.id);
            if (storeId) {
                this.createNewBill(storeId);
            }
        } catch (err) {
            this.notification.add(this._getRpcErrorMessage(err), {type: "danger"});
        } finally {
            this.state.submitting = false;
        }
    }

    onResizeStart(ev) {
        const grid = this.productGridRef.el;
        if (!grid) {
            return;
        }
        ev.preventDefault();
        const rect = grid.getBoundingClientRect();
        const minPct = 20;
        const maxPct = 80;
        const rootEl = this.el || grid;
        const onMove = (moveEv) => {
            const clientX = moveEv.clientX;
            if (!clientX) {
                return;
            }
            const min = (minPct / 100) * rect.width;
            const max = (maxPct / 100) * rect.width;
            let offset = clientX - rect.left;
            if (offset < min) {
                offset = min;
            }
            if (offset > max) {
                offset = max;
            }
            const pct = (offset / rect.width) * 100;
            rootEl.style.setProperty("--pos-product-col", `${pct}%`);
            document.body.style.cursor = "col-resize";
        };
        const onUp = () => {
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onUp);
            document.body.style.cursor = "";
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
    }

    onSidebarResizeStart(ev) {
        if (this.state.sidebarCollapsed) {
            return;
        }
        const sidebar = this.el?.querySelector?.(".o_ab_sales_pos_sidebar");
        const rootEl = this.el?.querySelector?.(".o_ab_sales_pos_app") || this.el;
        if (!sidebar || !rootEl) {
            return;
        }
        ev.preventDefault();
        const rect = sidebar.getBoundingClientRect();
        const startX = ev.clientX;
        const startWidth = rect.width;
        const minWidth = 220;
        const maxWidth = 420;
        const onMove = (moveEv) => {
            const clientX = moveEv.clientX;
            if (!clientX) {
                return;
            }
            let nextWidth = startWidth + (clientX - startX);
            if (nextWidth < minWidth) {
                nextWidth = minWidth;
            }
            if (nextWidth > maxWidth) {
                nextWidth = maxWidth;
            }
            rootEl.style.setProperty("--pos-sidebar-width", `${Math.round(nextWidth)}px`);
            document.body.style.cursor = "col-resize";
        };
        const onUp = () => {
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onUp);
            document.body.style.cursor = "";
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
    }

    windowStyle() {
        if (this.state.windowMaximized) {
            return "";
        }
        const rect = this.state.windowRect;
        if (!rect) {
            return "";
        }
        if (this.state.windowMinimized) {
            return `left:${rect.left}px; top:${rect.top}px;`;
        }
        return `left:${rect.left}px; top:${rect.top}px; width:${rect.width}px; height:${rect.height}px;`;
    }

    toggleWindowMinimize() {
        if (this.state.windowMinimized) {
            this.state.windowMinimized = false;
            return;
        }
        if (this.state.windowMaximized) {
            this.state.windowMaximized = false;
            this.state.windowRect = {...this._lastWindowRect};
        }
        this.state.windowMinimized = true;
    }

    toggleWindowMaximize() {
        if (this.state.windowMaximized) {
            this.state.windowMaximized = false;
            this.state.windowMinimized = false;
            this.state.windowRect = {...this._lastWindowRect};
            return;
        }
        const rect = this.state.windowRect;
        if (rect) {
            this._lastWindowRect = {...rect};
        }
        this.state.windowMaximized = true;
        this.state.windowMinimized = false;
    }

    closeWindow() {
        try {
            this.action.doAction({type: "ir.actions.act_window_close"});
        } finally {
            this.state.windowClosed = true;
        }
    }

    _syncWindowToViewport() {
        const viewport = getViewportRect();
        if (this.state.windowMaximized) {
            this.state.windowRect = {
                left: 0,
                top: 0,
                width: viewport.width,
                height: viewport.height,
            };
        }
        this._applyPosScale();
    }

    _applyPosScale() {
        const elements = document.querySelectorAll(
            ".o_ab_sales_pos_header_row, .o_ab_sales_pos_layout, .o_ab_sales_pos_topbar"
        );
        elements.forEach((el) => {
            if (window.innerWidth <= POS_SCALE_BREAKPOINT) {
                el.style.transform = `scale(${POS_SCALE_VALUE})`;
                el.style.transformOrigin = "top left";
            } else {
                el.style.transform = "scale(1)";
                el.style.transformOrigin = "";
            }
        });
    }

    onWindowDragStart(ev) {
        if (this.state.windowMaximized) {
            return;
        }
        if (ev.target?.closest?.(".o_ab_sales_pos_window_controls")) {
            return;
        }
        if (ev.button !== 0) {
            return;
        }
        const rect = this.state.windowRect;
        if (!rect) {
            return;
        }
        ev.preventDefault();
        this._dragState = {
            startX: ev.clientX,
            startY: ev.clientY,
            startLeft: rect.left,
            startTop: rect.top,
        };
        const onMove = (moveEv) => {
            if (!this._dragState) {
                return;
            }
            const viewport = getViewportRect();
            const nextLeft = this._dragState.startLeft + (moveEv.clientX - this._dragState.startX);
            const nextTop = this._dragState.startTop + (moveEv.clientY - this._dragState.startY);
            const maxLeft = Math.max(0, viewport.width - rect.width);
            const maxTop = Math.max(0, viewport.height - rect.height);
            this.state.windowRect = {
                ...rect,
                left: Math.min(Math.max(0, nextLeft), maxLeft),
                top: Math.min(Math.max(0, nextTop), maxTop),
            };
            document.body.style.cursor = "move";
        };
        const onUp = () => {
            this._dragState = null;
            if (!this.state.windowMaximized) {
                this._lastWindowRect = {...this.state.windowRect};
            }
            document.body.style.cursor = "";
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onUp);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
    }

    onWindowResizeStart(ev) {
        if (this.state.windowMaximized || this.state.windowMinimized) {
            return;
        }
        if (ev.button !== 0) {
            return;
        }
        const rect = this.state.windowRect;
        if (!rect) {
            return;
        }
        ev.preventDefault();
        this._resizeState = {
            startX: ev.clientX,
            startY: ev.clientY,
            startWidth: rect.width,
            startHeight: rect.height,
        };
        const onMove = (moveEv) => {
            if (!this._resizeState) {
                return;
            }
            const viewport = getViewportRect();
            const nextWidth = Math.min(
                Math.max(MIN_WINDOW_WIDTH, this._resizeState.startWidth + (moveEv.clientX - this._resizeState.startX)),
                viewport.width - rect.left
            );
            const nextHeight = Math.min(
                Math.max(MIN_WINDOW_HEIGHT, this._resizeState.startHeight + (moveEv.clientY - this._resizeState.startY)),
                viewport.height - rect.top
            );
            this.state.windowRect = {
                ...rect,
                width: nextWidth,
                height: nextHeight,
            };
            document.body.style.cursor = "nwse-resize";
        };
        const onUp = () => {
            this._resizeState = null;
            if (!this.state.windowMaximized) {
                this._lastWindowRect = {...this.state.windowRect};
            }
            document.body.style.cursor = "";
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
            window.removeEventListener("pointercancel", onUp);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
    }
}

registry.category("actions").add("ab_sales.pos", AbSalesPosAction);
