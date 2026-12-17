/** @odoo-module **/

import {Component, onMounted, onWillDestroy, onWillStart, useState} from "@odoo/owl";
import {PurchaseReceiptTable} from "@ab_sales/pos/purchase_receipt_dialog";
import {Dialog} from "@web/core/dialog/dialog";
import {registry} from "@web/core/registry";
import {useOwnedDialogs, useService} from "@web/core/utils/hooks";
import {deserializeDate, formatDate} from "@web/core/l10n/dates";
import {_t} from "@web/core/l10n/translation";

const model = "ab_transfer_header";
const inbox = "ab_transfer_pending_receipt";

export class PendingTransferReceipt extends Component {
    static template = "ab_transfer.TransferReceipt";
    static props = {
        receipt: Object,
        canReceive: Boolean,
        highlighted: {type: Boolean, optional: true},
        storeId: Number,
        sessionToken: {type: String, optional: true},
        onPosted: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.s = useState({confirming: "", reason: "", busy: false, error: ""});
    }

    date(value) {
        return value ? formatDate(deserializeDate(value)) : "—";
    }

    get totalPieces() {
        return this.props.receipt.lines.reduce((total, line) => total + line.pieces, 0);
    }

    choose(action) {
        this.s.confirming = action;
        this.s.reason = "";
        this.s.error = "";
    }

    async confirm() {
        const {receipt, storeId, sessionToken} = this.props;
        const reject = !receipt.retry && !receipt.return_receipt && this.s.confirming === "reject";
        if (this.s.busy || !this.props.canReceive || (reject && !this.s.reason.trim())) {
            return;
        }
        const kwargs = sessionToken ? {session_token: sessionToken} : {};
        this.s.error = "";
        this.s.busy = true;
        try {
            const request = reject
                ? this.orm.call(model, "reject_pending_transfer",
                    [storeId, receipt.key, receipt.revision, this.s.reason.trim()], kwargs)
                : this.orm.call(model, "confirm_pending_stock", [storeId, receipt.retry || "receive", receipt.key],
                    {...kwargs, revision: receipt.revision});
            const {state} = await request;
            const message = {
                saved: _t("Stock received."),
                cancelled: reject ? _t("Transfer rejected. A return receipt is pending at the sending store.")
                    : _t("The receipt changed. Review the refreshed document."),
                changed: _t("The receipt changed. Review the refreshed document."),
            }[state] || _t("Stock operation updated.");
            this.notification.add(message, {type: state === "changed" || (state === "cancelled" && !reject)
                ? "warning" : "success"});
            await this.props.onPosted();
        } catch (error) {
            this.s.error = error.data?.message || error.message || _t("Could not load pending stock.");
        } finally {
            this.s.busy = false;
        }
    }
}

class PendingStock extends Component {
    static template = "ab_transfer.PendingStock";
    static components = {PendingTransferReceipt, PurchaseReceiptTable};
    static props = {
        storeId: {type: Number, optional: true},
        sessionToken: {type: String, optional: true},
        onPosted: {type: Function, optional: true},
        showPurchases: {type: Boolean, optional: true},
        showTransfers: {type: Boolean, optional: true},
        initialReceiptKey: {type: String, optional: true},
        showInventory: {type: Boolean, optional: true},
        showReservations: {type: Boolean, optional: true},
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.s = useState({stores: [], activeStore: 0, groups: [], busy: false, error: "",
            confirmation: null, selected: null, release: null, inventoryReceipt: null});
        onWillStart(() => this.run(async () => {
            this.s.stores = this.props.storeId ? [{id: this.props.storeId, name: ""}]
                : await this.call("pending_stock_stores");
            this.s.activeStore = this.props.storeId || 0;
            await this.refresh();
            if (this.props.storeId && this.props.initialReceiptKey) {
                this.s.selected = this.props.storeId + ":" + this.props.initialReceiptKey;
            }
        }));
    }

    call(method, args = [], kwargs = {}, target = model) {
        return this.orm.call(target, method, args, {
            ...kwargs,
            ...(this.props.sessionToken ? {session_token: this.props.sessionToken} : {}),
        });
    }

    async run(task) {
        if (this.s.busy) {
            return;
        }
        this.s.busy = true;
        this.s.error = "";
        try {
            await task();
        } catch (error) {
            this.s.error = error.data?.message || error.message || _t("Could not load pending stock.");
        } finally {
            this.s.busy = false;
        }
    }

    async refresh() {
        this.s.confirmation = null;
        this.s.selected = null;
        this.s.release = null;
        this.s.inventoryReceipt = null;
        const stores = this.s.stores.filter((store) => !this.s.activeStore || store.id === this.s.activeStore);
        const kinds = [];
        if (this.props.showInventory) {
            kinds.push("inventory");
        }
        if (this.props.showReservations) {
            kinds.push("reservation");
        }
        if (this.props.showPurchases !== false) {
            kinds.push("purchase");
        }
        if (this.props.showTransfers !== false) {
            kinds.push("transfer");
        }
        this.s.groups = [];
        for (const store of stores) {
            const results = await Promise.allSettled(kinds.map((kind) => this.fetchPage(store.id, kind)));
            const pages = {};
            kinds.forEach((kind, index) => {
                const result = results[index];
                pages[kind] = result.status === "fulfilled" ? result.value
                    : {error: result.reason?.data?.message || result.reason?.message || _t("Could not load pending stock.")};
            });
            this.s.groups.push({store, pages});
        }
    }

    fetchPage(storeId, kind, after = 0) {
        return kind === "transfer" ? this.call("pending_receipts_page", [storeId, after], {}, inbox)
            : this.call("pending_stock_page", [storeId, kind, after]);
    }

    changeStore(event) {
        return this.run(async () => {
            this.s.activeStore = Number(event.target.value);
            await this.refresh();
        });
    }

    more(group, kind) {
        return this.run(async () => {
            const page = group.pages[kind];
            const {rows, next} = await this.fetchPage(group.store.id, kind, page.next);
            const keys = new Set(page.rows.map((row) => row.key));
            page.rows.push(...rows.filter((row) => !keys.has(row.key)));
            page.next = next;
        });
    }

    transferPosted() {
        return this.run(async () => {
            await this.refresh();
            await this.props.onPosted?.();
        });
    }

    receiveInventory(store, header) {
        return this.run(async () => {
            const {state} = await this.call("receive_standalone_pending_stock",
                [store.id, header.header_id, header.revision]);
            const message = {
                saved: _t("Stock received."),
                changed: _t("The receipt changed. Review the refreshed document."),
                queued: _t("Receipt queued. Stock is not available until confirmed."),
            }[state];
            this.notification.add(message, {type: state === "saved" ? "success" : "warning"});
            await this.refresh();
            if (state === "saved") {
                await this.props.onPosted?.();
            }
        });
    }

    confirmRelease() {
        return this.run(async () => {
            const {store, row, reject, reason} = this.s.release;
            const args = [store.id, row.header_id, row.batch_id, row.revision, row.reservations];
            const {state} = reject
                ? await this.call("reject_pending_reservation_release", [...args, reason.trim()])
                : await this.call("receive_pending_reservation_release", args);
            const message = {
                saved: _t("Stock received."),
                rejected: _t("Reservation release rejected."),
                changed: _t("The receipt changed. Review the refreshed document."),
            }[state] || _t("Stock operation updated.");
            this.notification.add(message, {type: state === "changed" ? "warning" : "success"});
            await this.refresh();
            await this.props.onPosted?.();
        });
    }

    confirm() {
        return this.run(async () => {
            const {store, row, reject, reason} = this.s.confirmation;
            const action = reject ? "reject_purchase" : "purchase";
            let {state} = await this.call("confirm_pending_stock", [store.id, action, row.key], {
                revision: row.revision || false, reason: reject ? reason.trim() : false,
            });
            if (!reject && state === "queued") {
                ({state} = await this.call("confirm_pending_stock", [store.id, "deliver_purchase", row.key], {
                    revision: row.revision,
                }));
            }
            const message = {
                received: _t("Stock received."),
                rejected: _t("Purchase receipt rejected."),
                queued: _t("Receipt queued. Stock is not available until confirmed."),
                already_received: _t("This receipt was already confirmed."),
                changed: _t("The receipt changed. Review the refreshed document."),
                unavailable: _t("The receipt is no longer available."),
            }[state] || _t("Stock operation updated.");
            this.notification.add(message, {type: "info"});
            await this.props.onPosted?.();
            await this.refresh();
        });
    }
}

class PendingStockAction extends Component {
    static template = "ab_transfer.PendingStockAction";
    static components = {PendingStock};
    static props = ["*"];
}

class PendingStockDialog extends Component {
    static template = "ab_transfer.PendingStockDialog";
    static components = {Dialog, PendingStock};
    static props = {
        close: Function, storeId: Number, sessionToken: String, onPosted: Function,
        showPurchases: Boolean, showTransfers: Boolean,
    };

    get title() {
        return _t("Pending Stock");
    }
}

class PendingStockBadge extends Component {
    static template = "ab_transfer.PendingStockBadge";
    static props = {
        storeId: Number, sessionToken: String, onPosted: Function,
        showPurchases: Boolean, showTransfers: Boolean,
    };

    setup() {
        this.orm = useService("orm");
        this.dialog = useOwnedDialogs();
        this.s = useState({count: null});
        onMounted(() => {
            this.poll();
            this.timer = setInterval(() => this.poll(), 60000);
        });
        onWillDestroy(() => {
            this.closed = true;
            clearInterval(this.timer);
        });
    }

    async poll() {
        try {
            const count = await this.orm.call(model, "pending_stock_count", [
                this.props.storeId, this.props.sessionToken, "incoming",
            ]);
            if (!this.closed) {
                this.s.count = count;
            }
        } catch {
            if (!this.closed) {
                this.s.count = null;
            }
        }
    }

    open() {
        if (this.closeDialog) {
            return;
        }
        this.closeDialog = this.dialog(PendingStockDialog, {
            ...this.props,
            onPosted: async () => {
                await this.props.onPosted();
                await this.poll();
            },
        }, {onClose: () => { this.closeDialog = null; }});
    }
}

registry.category("actions").add("ab_transfer.pending_stock", PendingStockAction);
registry.category("services").add("ab_transfer_pending_badge", {start: () => PendingStockBadge});
