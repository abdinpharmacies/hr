/** @odoo-module **/

import {Component, onMounted, onPatched, onWillDestroy, useState} from "@odoo/owl";
import {InventoryPendingStock} from "@ab_inventory/pending_stock";
import {pendingStockCards} from "@ab_inventory/pending_stock_cards";
import {Many2One} from "@web/views/fields/many2one/many2one";
import {Dialog} from "@web/core/dialog/dialog";
import {registry} from "@web/core/registry";
import {useOwnedDialogs, useService} from "@web/core/utils/hooks";
import {deserializeDate, formatDate} from "@web/core/l10n/dates";
import {formatInteger} from "@web/views/fields/formatters";
import {_t} from "@web/core/l10n/translation";
import {pendingInventoryPage, writePendingInventoryPrint} from "./pending_stock_presentation";

const model = "ab_transfer_header";
const inbox = "ab_transfer_pending_receipt";
const transferReference = /^transfer(?:-return)?\/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
let pendingPopupId = 0;

export class PendingTransferReceipt extends Component {
    static template = "ab_transfer.TransferReceipt";
    static components = {Many2One};
    static props = {
        receipt: Object,
        canReceive: Boolean,
        highlighted: {type: Boolean, optional: true},
        actionsOnly: {type: Boolean, optional: true},
        storeId: Number,
        sessionToken: {type: String, optional: true},
        onPosted: Function,
        onActivity: {type: Function, optional: true},
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.deliverySelection = 0;
        this.s = useState({confirming: "", reason: "", busy: false, error: "", employee: null, employeeFloating: false, noRepresentative: false});
        onWillDestroy(() => {
            this.destroyed = true;
            this.props.onActivity?.(false);
        });
    }

    get deliveryMissing() {
        return !this.s.noRepresentative && (!this.s.employee || this.s.employeeFloating);
    }

    get deliveryContext() {
        return {active_test: false, list_view_ref: "ab_hr.ab_hr_employee_view_tree",
            search_view_ref: "ab_hr.ab_hr_employee_view_search"};
    }

    deliveryDomain() {
        return [["name", "not in", [false, "", " ", "  ", "   "]]];
    }

    async updateDeliveryEmployee(value) {
        const selection = ++this.deliverySelection;
        this.s.employee = null;
        this.s.employeeFloating = true;
        if (value?.id) {
            const employee = value.display_name ? value : (await this.orm.read(
                "ab_hr_employee", [value.id], ["display_name"], {context: this.deliveryContext}))[0];
            if (selection !== this.deliverySelection || this.s.noRepresentative) return;
            this.s.employee = employee || null;
        }
        this.s.employeeFloating = false;
    }

    toggleNoRepresentative(event) {
        this.deliverySelection++;
        this.s.noRepresentative = event.target.checked;
        this.s.employee = null;
        this.s.employeeFloating = false;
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
        this.props.onActivity?.(Boolean(action));
    }

    async confirm() {
        const {receipt, storeId, sessionToken} = this.props;
        const reject = !receipt.retry && !receipt.return_receipt && this.s.confirming === "reject";
        if (this.s.busy || !this.props.canReceive || (reject && !this.s.reason.trim())) {
            return;
        }
        if (!receipt.retry && !reject && this.deliveryMissing) {
            this.s.error = _t("Select a delivery employee or choose No delivery representative.");
            return;
        }
        const kwargs = sessionToken ? {session_token: sessionToken} : {};
        this.s.error = "";
        this.s.busy = true;
        this.props.onActivity?.(true);
        try {
            const request = reject
                ? this.orm.call(model, "reject_pending_transfer",
                    [storeId, receipt.key, receipt.revision, this.s.reason.trim()], kwargs)
                : this.orm.call(model, "confirm_pending_stock", [storeId, receipt.retry || "receive", receipt.key],
                    {...kwargs, revision: receipt.revision, delivery_employee_id: this.s.employee?.id || false,
                        no_delivery_representative: this.s.noRepresentative});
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
            if (!this.destroyed) {
                this.props.onActivity?.(Boolean(this.s.confirming));
            }
        }
    }
}

class PendingStock extends InventoryPendingStock {
    static template = "ab_transfer.PendingStock";
    static components = {PendingTransferReceipt};
    static props = {
        ...InventoryPendingStock.props,
        sessionToken: {type: String, optional: true},
        showPurchases: {type: Boolean, optional: true},
        showTransfers: {type: Boolean, optional: true},
        initialReceiptKey: {type: String, optional: true},
        showReservations: {type: Boolean, optional: true},
    };

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.cardCache = new WeakMap();
        Object.assign(this.s, {confirmation: null, selected: null, release: null, inventoryPages: {}});
    }

    loadStores() {
        return this.call("pending_stock_stores");
    }

    afterInitialLoad() {
        if (this.props.storeId && this.props.initialReceiptKey) {
            this.s.selected = this.props.storeId + ":" + this.props.initialReceiptKey;
        }
    }

    resetSelections() {
        super.resetSelections();
        this.s.confirmation = this.s.selected = this.s.release = null;
        this.s.inventoryPages = {};
    }

    pageKinds() {
        const kinds = super.pageKinds();
        if (this.props.showReservations) {
            kinds.push("reservation");
        }
        if (this.props.showPurchases !== false) {
            kinds.push("purchase");
        }
        if (this.props.showTransfers !== false) {
            kinds.push("transfer");
        }
        return kinds;
    }

    call(method, args = [], kwargs = {}, target = model) {
        return this.orm.call(target, method, args, {
            ...kwargs,
            ...(this.props.sessionToken ? {session_token: this.props.sessionToken} : {}),
        });
    }

    fetchPage(storeId, kind, after = 0) {
        return kind === "transfer" ? this.call("pending_receipts_page", [storeId, after], {}, inbox)
            : this.call("pending_stock_page", [storeId, kind, after]);
    }

    submitInventory(store, header) {
        return this.call("receive_standalone_pending_stock", [store.id, header.header_id, header.revision],
            header.registration ? {registration: true} : {});
    }

    receiveInventory(store, header) {
        if (!header.registration) {
            return super.receiveInventory(store, header);
        }
        return this.run(async () => {
            const {state} = await this.submitInventory(store, header);
            this.notification.add({
                saved: _t("Batch registered."),
                changed: _t("The receipt changed. Review the refreshed document."),
                queued: _t("Batch registration queued for Central confirmation."),
            }[state], {type: state === "saved" ? "success" : "warning"});
            await this.refresh();
            if (state === "saved") {
                await this.props.onPosted?.();
            }
        });
    }

    cardTitle(card) {
        return card.receipts[0]?.row?.registration ? _t("Batch Registration") : super.cardTitle(card);
    }

    cards(group) {
        if (!this.cardCache.has(group)) {
            const inventory = group.pages.inventory;
            const rows = inventory?.rows || [];
            const registrations = rows.filter((row) => row.registration);
            const ordinary = registrations.length ? {...group, pages: {...group.pages, inventory: {
                ...inventory, rows: rows.filter((row) => !row.registration),
            }}} : group;
            const registrationCards = pendingStockCards([], registrations.map((row) => ({
                kind: "standalone", key: row.header_id, headerId: row.header_id, references: [],
                reference: row.reference, lines: row.lines, row, allowed: !!inventory.rights.receive,
            }))).map((card) => ({...card, key: `${card.key}:registration`}));
            this.cardCache.set(group, [...super.cards(ordinary), ...registrationCards]);
        }
        return this.cardCache.get(group);
    }

    inventoryLinePage(group, card) {
        if (!card.key.startsWith("inventory:")) {
            return null;
        }
        const key = `${group.store.id}:${card.key}`;
        return {...pendingInventoryPage(card.lines, this.s.inventoryPages[key]), key};
    }

    changeInventoryLinePage(page, direction) {
        this.s.inventoryPages[page.key] = Math.max(1, Math.min(page.pages, page.page + direction));
    }

    inventoryPageLabel(page) {
        return _t("Lines %(first)s–%(last)s of %(total)s · Page %(page)s of %(pages)s", {
            first: formatInteger(page.first), last: formatInteger(page.last), total: formatInteger(page.total),
            page: formatInteger(page.page), pages: formatInteger(page.pages),
        });
    }

    async printInventory(group, card) {
        const popup = window.open("", "_blank", "width=1050,height=760");
        if (!popup) {
            this.notification.add(_t("Popup blocked. Allow popups to print."), {type: "warning"});
            return;
        }
        try {
            popup.opener = null;
            const transfers = card.receipts.filter((operation) => operation.kind === "transfer");
            const transferOnly = transfers.length > 0 && transfers.length === card.receipts.length;
            writePendingInventoryPrint(popup.document, {
                title: transferOnly ? _t("Stock Transfer Slip") : _t("Pending Stock"),
                details: transfers.flatMap((operation) => [
                    [_t("Reference"), operation.document],
                    [_t("From Store"), operation.from],
                    [_t("To Store"), group.store.name],
                ]).filter(([, value]) => value),
                signatures: transferOnly ? [
                    _t("Sender Signature: __________________"),
                    _t("Receiver Signature: __________________"),
                ] : [],
                caption: [group.store.name, card.reference || card.details[0]?.document,
                    _t("Total lines: %s", formatInteger(card.lines.length))].filter(Boolean).join(" · "),
                headings: [_t("Product"), _t("Batch"), _t("Expiry"), _t("Pieces"), _t("Quantity"), _t("Unit"),
                    _t("Price (Largest UoM)"), _t("Price (Smallest UoM)")],
                lines: card.lines,
                cells: (line) => [
                    [line.product, line.product_code].filter(Boolean).join(" · ") || "—",
                    line.batch_id || "—", this.date(line.expiry),
                    [line.pieces, line.rejected ? _t("Discrepancy: %s", line.rejected) : null]
                        .filter((value) => value != null).join("\n"),
                    line.quantity ?? "—", line.unit || "—", this.price(line, "large"), this.price(line, "small"),
                ],
                lang: document.documentElement.lang,
                dir: document.documentElement.dir || "ltr",
            });
            await popup.document.fonts?.ready;
            if (!popup.closed) {
                popup.focus();
                popup.print();
            }
        } catch {
            popup.close();
            this.notification.add(_t("Could not print pending stock."), {type: "warning"});
        }
    }

    workflowReceipts(group) {
        const {purchase, transfer, reservation} = group.pages;
        return [
            ...(purchase?.rows || []).map((row) => ({
                key: row.key, kind: "purchase", references: [`P${row.key}`],
                document: row.invoice, supplier: row.supplier, date: row.invoice_date,
                lines: row.lines, row, allowed: !!purchase.rights.approve,
            })),
            ...(transfer?.rows || []).map((row) => ({
                key: row.key, kind: "transfer", references: [`transfer/${row.key}`, `transfer-return/${row.key}`],
                document: row.name, from: row.sender, lines: row.lines, row, allowed: !!transfer.rights.receive,
            })),
            ...(reservation?.rows || []).map((row) => ({
                key: row.key, kind: "reservation", headerId: row.header_id, reference: row.reference,
                references: [], batch: row.batch_id, lines: [row], row, allowed: !!reservation.rights.receive,
            })),
        ];
    }

    isHighlighted(group, card) {
        return card.receipts.some((operation) => operation.kind === "transfer"
            && this.s.selected === `${group.store.id}:${operation.key}`);
    }

    more(group, kind) {
        return this.run(() => this.loadMoreReceipts(group, kind));
    }

    async loadMoreReceipts(group, kind) {
        const page = group.pages[kind];
        const after = page.next;
        const {rows, next, enabled} = await this.fetchPage(group.store.id, kind, after);
        if (enabled === false || (next && (!Number.isSafeInteger(next) || next <= after))) {
            // Keep the cursor available for retry if Central did not return a usable page.
            throw new Error(this.errorMessage());
        }
        const keys = new Set(page.rows.map((row) => row.key));
        this.cardCache.delete(group);
        page.rows.push(...rows.filter((row) => !keys.has(row.key)));
        page.next = next;
    }

    transferPosted() {
        return this.run(async () => {
            await this.refresh();
            await this.props.onPosted?.();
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

class PopupPendingStock extends PendingStock {
    static template = "ab_transfer.PopupPendingStock";

    setup() {
        super.setup();
        this.popupId = ++pendingPopupId;
        this.s.openCard = null;
        this.s.loadingTransfer = null;
        this.activeTransfers = useState(new Set());
        onWillDestroy(() => {
            this.destroyed = true;
        });
        onPatched(() => {
            if (this.toggledSummary?.isConnected) {
                this.toggledSummary.scrollIntoView({block: "nearest", inline: "nearest"});
            }
            this.toggledSummary = null;
        });
    }

    get cardLocked() {
        return Boolean(this.s.busy || this.s.inventoryReceipt || this.s.confirmation ||
            this.s.release || this.activeTransfers.size);
    }

    cardId(group, card) {
        return `ab-pending-${this.popupId}-${group.store.id}-${encodeURIComponent(card.key)}`;
    }

    cardSources(card) {
        return [...new Set(card.details.map((detail) => detail.supplier || detail.from).filter(Boolean))].join(" · ");
    }

    lineCount(card) {
        return formatInteger(card.lines.length);
    }

    canLookupTransfer(group, card) {
        const page = group.pages.transfer;
        return Boolean(card && !card.receipts.length && page?.enabled && page.next &&
            transferReference.test(card.reference));
    }

    async toggleCard(group, card, event) {
        if (this.cardLocked) {
            return;
        }
        const id = this.cardId(group, card);
        this.toggledSummary = event.currentTarget;
        this.s.openCard = this.s.openCard === id ? null : id;
        if (!this.s.openCard || !this.canLookupTransfer(group, card)) {
            return;
        }
        this.s.loadingTransfer = id;
        try {
            await this.run(async () => {
                let current = card;
                while (!this.destroyed && this.canLookupTransfer(group, current)) {
                    await this.loadMoreReceipts(group, "transfer");
                    if (!this.destroyed) {
                        current = this.cards(group).find(({key}) => key === card.key);
                    }
                }
            });
        } finally {
            this.s.loadingTransfer = null;
        }
    }

    trackTransferActivity(key, active) {
        if (active) {
            this.activeTransfers.add(key);
        } else {
            this.activeTransfers.delete(key);
        }
    }
}

class PendingStockAction extends Component {
    static template = "ab_transfer.PendingStockAction";
    static components = {PendingStock};
    static props = ["*"];
}

class PendingStockDialog extends Component {
    static template = "ab_transfer.PendingStockDialog";
    static components = {Dialog, PopupPendingStock};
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
