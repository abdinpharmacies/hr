/** @odoo-module **/

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";

const PosAction = registry.category("actions").get("ab_sales.pos");

if (PosAction) {
    const originalSetup = PosAction.prototype.setup;
    const originalNormalizeBill = PosAction.prototype._normalizeBill;
    const originalCreateNewBill = PosAction.prototype.createNewBill;

    patch(PosAction.prototype, {
        setup() {
            originalSetup.call(this, ...arguments);
            this.contractValue = this.contractValue.bind(this);
            this.onContractM2OUpdate = this.onContractM2OUpdate.bind(this);
        },

        _normalizeBill(bill) {
            const normalized = originalNormalizeBill.call(this, bill);
            normalized.header.contract_id = normalized.header.contract_id || null;
            normalized.header.contract_name = normalized.header.contract_name || "";
            return normalized;
        },

        createNewBill(storeId) {
            const result = originalCreateNewBill.call(this, storeId);
            const bill = this.currentBill;
            if (bill?.header) {
                if (!("contract_id" in bill.header)) {
                    bill.header.contract_id = null;
                }
                if (!("contract_name" in bill.header)) {
                    bill.header.contract_name = "";
                }
                bill.updated_at = new Date().toISOString();
                this.persistCache();
            }
            return result;
        },

        contractValue() {
            const bill = this.currentBill;
            if (!bill?.header?.contract_id) {
                return false;
            }
            return {
                id: bill.header.contract_id,
                display_name: bill.header.contract_name || "",
            };
        },

        onContractM2OUpdate(value) {
            const bill = this.currentBill;
            if (!bill) {
                return;
            }
            if (!value || !value.id) {
                bill.header.contract_id = null;
                bill.header.contract_name = "";
            } else {
                bill.header.contract_id = value.id;
                bill.header.contract_name = value.display_name || "";
            }
            bill.updated_at = new Date().toISOString();
            this.persistCache();
        },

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
                    contract_id: bill.header.contract_id || false,
                };
                const lines = bill.lines.map((line) => ({
                    product_id: line.product_id,
                    qty_str: line.qty_str || "1",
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
                    { type: "success" }
                );
                this.removeBill(bill.id);
                if (storeId) {
                    this.createNewBill(storeId);
                }
            } catch (err) {
                const message = this._getRpcErrorMessage ? this._getRpcErrorMessage(err) : (err?.message || "Submit failed.");
                this.notification.add(message, { type: "danger" });
            } finally {
                this.state.submitting = false;
            }
        },
    });
}
