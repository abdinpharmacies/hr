/** @odoo-module **/

import {registry} from "@web/core/registry";
import {Component, onMounted, onWillStart, onWillUnmount, useRef, useState} from "@odoo/owl";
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

        this.searchInputRef = useRef("searchInput");
        this._searchTimer = null;

        this.state = useState({
            query: "",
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

        this.onSearchInput = this.onSearchInput.bind(this);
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
            this.searchInputRef.el?.focus?.();
        });
        onWillUnmount(() => {
            if (this._searchTimer) {
                clearTimeout(this._searchTimer);
                this._searchTimer = null;
            }
        });
    }

    async loadBills() {
        if (this.state.loadingList) {
            return;
        }
        this.state.loadingList = true;
        try {
            const result = await this.orm.call("ab_sales_ui_api", "bill_wizard_search", [], {
                query: this.state.query || "",
                limit: 80,
            });
            const items = Array.isArray(result?.items) ? result.items : [];
            this.state.items = items;
            this.state.isSearch = !!result?.is_search;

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
            this.notification.add(err?.message || "Failed to load bills.", {type: "danger"});
        } finally {
            this.state.loadingList = false;
        }
    }

    onSearchInput(ev) {
        this.state.query = ev.target.value || "";
        if (this._searchTimer) {
            clearTimeout(this._searchTimer);
        }
        this._searchTimer = setTimeout(() => {
            this.loadBills();
        }, 220);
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
            this.notification.add(err?.message || "Failed to load bill details.", {type: "danger"});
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
            this.notification.add(err?.message || "Failed to save notes.", {type: "danger"});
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
            this.notification.add(err?.message || "Return action is not available.", {type: "warning"});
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
