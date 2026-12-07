/** @odoo-module **/

import {Component, onMounted, onWillDestroy, onWillStart, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {registry} from "@web/core/registry";
import {useOwnedDialogs, useService} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";

const model = "ab_transfer_header";

class PendingStock extends Component {
    static template = "ab_transfer.PendingStock";
    static props = {
        storeId: {type: Number, optional: true},
        sessionToken: {type: String, optional: true},
        onPosted: {type: Function, optional: true},
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.s = useState({
            stores: [], activeStore: 0, groups: [], busy: false, error: "",
            confirmation: null, draft: null, discrepancy: null,
        });
        onWillStart(() => this.run(async () => {
            this.s.stores = this.props.storeId
                ? [{id: this.props.storeId, name: ""}]
                : await this.call("pending_stock_stores");
            if (this.props.storeId) {
                this.s.activeStore = this.props.storeId;
            }
            await this.refresh();
        }));
    }

    call(method, args = [], kwargs = {}) {
        return this.orm.call(model, method, args, {
            ...kwargs,
            ...(this.props.sessionToken ? {session_token: this.props.sessionToken} : {}),
        });
    }

    async run(fn) {
        if (this.s.busy) {
            return;
        }
        this.s.busy = true;
        this.s.error = "";
        try {
            await fn();
        } catch (error) {
            this.s.error = error.data?.message || error.message || _t("Could not load pending stock.");
        } finally {
            this.s.busy = false;
        }
    }

    async refresh() {
        this.s.confirmation = null;
        const selected = this.s.stores.filter((store) => !this.s.activeStore || store.id === this.s.activeStore);
        this.s.groups = [];
        for (const store of selected) {
            const pages = await Promise.allSettled(
                ["transfer", "purchase"].map((kind) => this.call("pending_stock_page", [store.id, kind]))
            );
            const group = {store, error: "", pages: {}};
            for (const [index, kind] of ["transfer", "purchase"].entries()) {
                const page = pages[index];
                if (page.status === "fulfilled") {
                    group.pages[kind] = page.value;
                } else {
                    group.error = _t("One or more pending stock lists are unavailable.");
                    group.pages[kind] = {enabled: false, rows: [], next: 0, rights: {}};
                }
            }
            this.s.groups.push(group);
        }
    }

    changeStore(event) {
        return this.run(async () => {
            this.s.activeStore = Number(event.target.value);
            this.s.draft = null;
            this.s.discrepancy = null;
            await this.refresh();
        });
    }

    more(group, kind) {
        return this.run(async () => {
            const page = group.pages[kind];
            const {rows, next} = await this.call("pending_stock_page", [group.store.id, kind, page.next]);
            const keys = new Set(page.rows.map((row) => row.key));
            page.rows.push(...rows.filter((row) => !keys.has(row.key)));
            page.next = next;
        });
    }

    message(state) {
        return {
            saved: _t("Stock received."),
            pending: _t("Transfer is in transit."),
            cancel_pending: _t("Cancelled for the receiver. Confirm the physical return at the sending store."),
            cancelled: _t("Return confirmed. The sending store can sell the stock again."),
            queued: _t("Receipt queued. Stock is not available until confirmed."),
            already_received: _t("This receipt was already confirmed."),
            refused: _t("Central refused the transfer because the batch is no longer available."),
            changed: _t("The receipt changed. Review the refreshed document."),
            unavailable: _t("The receipt is no longer available."),
        }[state] || _t("Stock operation updated.");
    }

    label(action) {
        return {
            dispatch: _t("Dispatch"),
            purchase: _t("Confirm Purchase Receipt"),
            receive: _t("Confirm Full Receipt"),
            cancel: _t("Cancel Transfer"),
            return: _t("Confirm Physical Return"),
            discrepancy: _t("Report Discrepancy"),
        }[action];
    }

    actions(row, rights) {
        if (row.retry) {
            const permitted = row.retry === "receive" || row.retry === "discrepancy" ? rights.receive : rights.dispatch;
            return permitted ? [row.retry] : [];
        }
        if (row.direction === "incoming" && row.status === "pending" && rights.receive) {
            return ["receive"];
        }
        if (row.direction === "outgoing" && rights.dispatch) {
            return {draft: ["dispatch"], pending: ["cancel"], cancel_pending: ["return"]}[row.status] || [];
        }
        return [];
    }

    ask(store, row, action) {
        this.s.confirmation = {store, row, action};
    }

    confirm() {
        return this.run(async () => {
            const {store, row, action} = this.s.confirmation;
            const {state} = await this.call("confirm_pending_stock", [store.id, action, row.key], {
                revision: row.revision || false,
            });
            this.notification.add(this.message(state), {type: state === "refused" ? "warning" : "info"});
            if (this.props.onPosted) {
                await this.props.onPosted();
            }
            await this.refresh();
        });
    }

    startDraft(store) {
        return this.run(async () => {
            const {rows} = await this.call("transfer_options", [store.id]);
            this.s.draft = {store, destinations: rows, to: "", description: "", transport: "delivery", delivery: "",
                query: "", options: [], selected: 0, qty: 1, lines: []};
            this.s.discrepancy = null;
        });
    }

    searchBatches() {
        return this.run(async () => {
            const d = this.s.draft;
            if (!d.query.trim()) {
                throw new Error(_t("Enter a product code or name."));
            }
            const {rows} = await this.call("transfer_options", [d.store.id, d.query]);
            d.options = rows;
            d.selected = rows[0]?.batch || 0;
        });
    }

    addBatch() {
        const d = this.s.draft;
        const batch = d.options.find((row) => row.batch === Number(d.selected));
        const qty = Number(d.qty);
        if (!batch || !Number.isInteger(qty) || qty <= 0 || qty > batch.pieces
            || d.lines.some((line) => line.batch === batch.batch)) {
            this.s.error = _t("Choose a batch once and enter an available quantity in whole pieces.");
            return;
        }
        this.s.error = "";
        d.lines.push({...batch, pieces: qty});
    }

    saveDraft() {
        return this.run(async () => {
            const d = this.s.draft;
            await this.call("create_transfer_draft", [
                d.store.id, d.to, d.lines.map(({batch, pieces}) => ({batch, pieces})), d.description, d.transport,
            ], {delivery_name: d.delivery});
            this.s.draft = null;
            await this.refresh();
        });
    }

    report(store, row, line) {
        this.s.discrepancy = {store, row, line, qty: line.rejected || 1,
            reason: line.reason || "wrong_quantity", note: line.note || ""};
        this.s.draft = null;
    }

    saveDiscrepancy() {
        return this.run(async () => {
            const d = this.s.discrepancy;
            await this.call("confirm_pending_stock", [d.store.id, "discrepancy", d.row.key], {
                discrepancy: {line: d.line.line, pieces: Number(d.qty), reason: d.reason, note: d.note},
            });
            this.s.discrepancy = null;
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
    static props = {close: Function, storeId: Number, sessionToken: String, onPosted: Function};

    get title() {
        return _t("Pending Stock");
    }
}

class PendingStockBadge extends Component {
    static template = "ab_transfer.PendingStockBadge";
    static props = {storeId: Number, sessionToken: String, onPosted: Function};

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
            const count = await this.orm.call(model, "pending_stock_count", [this.props.storeId, this.props.sessionToken]);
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
