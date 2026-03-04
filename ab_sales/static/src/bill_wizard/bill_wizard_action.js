/** @odoo-module **/

import {registry} from "@web/core/registry";
import {Component, onMounted, onWillStart, useRef, useState} from "@odoo/owl";
import {useService} from "@web/core/utils/hooks";

const escapeHtml = (raw) =>
    String(raw || "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");

class AbSalesBillWizardAction extends Component {
    static template = "ab_sales.BillWizardAction";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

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
        this.formatMoney = this.formatMoney.bind(this);
        this.formatDateTime = this.formatDateTime.bind(this);

        onWillStart(async () => {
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

    printReceipt() {
        const bill = this.state.details;
        if (!bill) {
            this.notification.add("Select a bill first.", {type: "warning"});
            return;
        }
        const lines = Array.isArray(bill.lines) ? bill.lines : [];
        const linesHtml = lines
            .map(
                (line) => `
                    <tr>
                        <td>${escapeHtml(line.product_code || "")}</td>
                        <td>${escapeHtml(line.product_name || "")}</td>
                        <td style="text-align:right">${this.formatMoney(line.qty || 0)}</td>
                        <td style="text-align:right">${this.formatMoney(line.sell_price || 0)}</td>
                        <td style="text-align:right">${this.formatMoney(line.net_amount || 0)}</td>
                    </tr>
                `
            )
            .join("");

        const receiptHtml = `
            <html>
                <head>
                    <title>Bill ${escapeHtml(bill.eplus_serial || bill.id)}</title>
                    <style>
                        body { font-family: Segoe UI, Arial, sans-serif; padding: 16px; color: #111; }
                        h2 { margin: 0 0 8px 0; }
                        .meta { margin-bottom: 12px; line-height: 1.5; }
                        table { border-collapse: collapse; width: 100%; font-size: 12px; }
                        th, td { border: 1px solid #ddd; padding: 6px; }
                        th { background: #f8f8f8; text-align: left; }
                        .totals { margin-top: 12px; font-weight: 700; }
                    </style>
                </head>
                <body>
                    <h2>Sales Bill Receipt</h2>
                    <div class="meta">
                        <div><strong>Bill:</strong> ${escapeHtml(bill.eplus_serial || bill.id)}</div>
                        <div><strong>Status:</strong> ${escapeHtml(bill.status || "")}</div>
                        <div><strong>Date:</strong> ${escapeHtml(this.formatDateTime(bill.create_date))}</div>
                        <div><strong>Store:</strong> ${escapeHtml(bill.store_name || "")}</div>
                        <div><strong>Customer:</strong> ${escapeHtml(bill.customer_name || "")}</div>
                    </div>
                    <table>
                        <thead>
                            <tr>
                                <th>Code</th>
                                <th>Product</th>
                                <th>Qty</th>
                                <th>Price</th>
                                <th>Net</th>
                            </tr>
                        </thead>
                        <tbody>${linesHtml}</tbody>
                    </table>
                    <div class="totals">Net Total: ${escapeHtml(this.formatMoney(bill.total_net_amount || 0))}</div>
                </body>
            </html>
        `;
        const win = window.open("", "_blank", "width=900,height=720");
        if (!win) {
            this.notification.add("Popup blocked. Allow popups to print.", {type: "warning"});
            return;
        }
        win.document.open();
        win.document.write(receiptHtml);
        win.document.close();
        win.focus();
        win.print();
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
