/** @odoo-module **/
import {browserStorage} from "@ab_widgets/browser_storage";


import {Component, onMounted, onWillDestroy, onWillStart, useEffect, useExternalListener, useRef, useState} from "@odoo/owl";
import {StoreTotalsDialog} from "@ab_sales/pos/store_totals_dialog";
import {Dialog} from "@web/core/dialog/dialog";
import {Domain} from "@web/core/domain";
import {DomainSelector} from "@web/core/domain_selector/domain_selector";
import {_t} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";
import {formatFloat} from "@web/core/utils/numbers";
import {useDebounced} from "@web/core/utils/timing";
import {useService} from "@web/core/utils/hooks";
import {user} from "@web/core/user";
import {session} from "@web/session";
import {ABMany2one} from "@ab_widgets/ab_many2one";
import {PendingTransferReceipt} from "./pending_stock";
import {printTransferSlip} from "./transfer_slip";
import {stockMoveReasonLabel, stockMoveReasons} from "./stock_move_reason";
import {batchPlan, normalizeTransferQuantity, parseTransferQuantity, quantityInUnit, transferPieces} from "./transfer_batch_tools";
import {savePaste, TransferPasteDialog} from "./transfer_paste_dialog";
import {expiryOrder, MAX_TRANSFER_PIECES, planTransferPaste, returnPieceStep} from "./transfer_paste_tools";

const TRANSFER = "ab_transfer_header";
const RECEIPT = "ab_transfer_pending_receipt";
const SETTINGS = "ab_transfer.window.layout.v2";
const SLOTS = Array.from({length: 10}, (_, index) => index + 1);
const EMPTY_FILTERS = {item_type: "all", in_stock: false, price_from: "", price_to: "", custom_domain: []};
const openWindows = new Set();
// Register before the Sales action mounts its window-capture shortcuts.
window.addEventListener("keydown", (event) => {
    [...openWindows].reverse().find((view) => !view.s.minimized)?.handleKey(event);
}, true);

class ActiveProductDomainSelector extends DomainSelector {
    getShowArchivedCheckBox() { return false; }
}

class TransferAdvancedSearch extends Component {
    static template = "ab_transfer.TransferAdvancedSearch";
    static components = {Dialog, ActiveProductDomainSelector};
    static props = {filters: Object, expression: String, apply: Function, close: Function};

    setup() {
        this.s = useState({filters: {...this.props.filters}, expression: this.props.expression, busy: false, error: ""});
    }

    get title() { return _t("Advanced Search"); }

    clearFilters() {
        Object.assign(this.s, {filters: {...EMPTY_FILTERS}, expression: "[]", error: ""});
    }

    async apply() {
        if (this.s.busy) return;
        const {price_from: min, price_to: max} = this.s.filters;
        if (min !== "" && max !== "" && Number(min) > Number(max)) {
            this.s.error = _t("Minimum price cannot exceed maximum price.");
            return;
        }
        Object.assign(this.s, {busy: true, error: ""});
        try {
            const custom_domain = new Domain(this.s.expression).toList(user.context);
            if (await this.props.apply({...this.s.filters, custom_domain}, this.s.expression)) this.props.close();
        } catch (error) {
            this.s.error = error.data?.message || _t("Invalid product search.");
        } finally {
            this.s.busy = false;
        }
    }
}

class TransferDistribution extends Component {
    static template = "ab_transfer.TransferDistribution";
    static components = {Dialog};
    static props = {product: Object, plan: Object, balance: Function, apply: Function, close: Function};

    setup() {
        this.rows = useState(this.props.plan.rows);
    }

    get title() { return _t("Distribute Stock by Batch"); }
    get total() { return this.rows.reduce((sum, row) => sum + Number(row.allocated || 0), 0); }
    get valid() {
        return this.total === this.props.plan.total && this.rows.every(row =>
            Number.isSafeInteger(Number(row.allocated)) && row.allocated >= 0 && row.allocated <= row.capacity);
    }

    apply() {
        if (!this.valid) return;
        this.props.apply(this.rows.filter(row => Number(row.allocated) > 0));
        this.props.close();
    }
}

class ReceiptPicker extends Component {
    static template = "ab_transfer.ReceiptPicker";
    static components = {Dialog};
    static props = {call: Function, storeId: Number, usedBatches: Array, balance: Function, onAdd: Function, close: Function};

    setup() {
        this.s = useState({
            number: "", from: "", to: "", rows: [], next: 0, searched: false,
            receipt: null, lines: [], picked: {}, busy: false, error: "",
        });
    }

    get title() {
        return _t("Add from Previous Receipt");
    }

    get selectedLines() {
        return Object.values(this.s.picked);
    }

    get addLabel() {
        return _t("Add selected lines (%s)", this.selectedLines.length);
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
            this.s.error = error.data?.message || error.message || _t("Could not load transfers.");
        } finally {
            this.s.busy = false;
        }
    }

    search(event) {
        event.preventDefault();
        return this.findReceipts(false);
    }

    more() {
        return this.findReceipts(true);
    }

    findReceipts(more) {
        return this.run(async () => {
            if (!more) {
                this.filters = [this.s.number, this.s.from || false, this.s.to || false];
            }
            let next = more ? this.s.next : 0;
            let rows;
            do {
                ({rows, next} = await this.props.call("return_receipt_search", [
                    this.props.storeId, ...this.filters, next,
                ]));
            } while (!rows.length && next);
            Object.assign(this.s, {rows: more ? [...this.s.rows, ...rows] : rows, next, searched: true});
        });
    }

    openReceipt(receipt) {
        return this.run(async () => {
            const lines = await this.props.call("receipt_picker_lines", [this.props.storeId, receipt.id]);
            Object.assign(this.s, {receipt, lines});
        });
    }

    backToReceipts() {
        Object.assign(this.s, {receipt: null, lines: [], error: ""});
    }

    batchAlreadyUsed(line) {
        return this.props.usedBatches.includes(line.batch)
            || this.selectedLines.some((other) => other.id !== line.id && other.batch === line.batch);
    }

    toggleLine(line, checked) {
        if (checked && line.batch && line.available > 0 && !this.batchAlreadyUsed(line)) {
            this.s.picked[line.id] = {...line, receiptId: this.s.receipt.id,
                receiptNumber: this.s.receipt.number};
        } else {
            delete this.s.picked[line.id];
        }
    }

    addLines() {
        if (this.selectedLines.length && !this.s.busy) {
            this.props.onAdd(this.selectedLines);
            this.props.close();
        }
    }
}

export class TransferWindow extends Component {
    static template = "ab_transfer.TransferWindow";
    static components = {ABMany2one, PendingTransferReceipt};
    static props = {
        close: Function,
        storeId: {type: Number, optional: true},
        initialStoreId: {type: Number, optional: true},
        openOutgoing: {type: Boolean, optional: true},
        transferKey: {type: String, optional: true},
        sessionToken: {type: String, optional: true},
        onPosted: {type: Function, optional: true},
        prefill: {type: Object, optional: true},
        savePrefill: {type: Function, optional: true},
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.root = useRef("window");
        this.search = useRef("productSearch");
        this.s = useState({
            stores: [], storeId: 0, rights: {}, outgoing: [], receipts: [], next: 0,
            history: [], historyNext: 0, tab: "outgoing", selected: null, draft: null,
            reservationAvailable: false, legacyMoveReason: "",
            confirmation: "", receiptReturn: null, storeName: "", operator: "", showCost: false, destinations: [],
            products: [], query: "", searching: false, searchError: "", searchDirty: false,
            filters: {...EMPTY_FILTERS, in_stock: true}, filterExpression: "[]", refreshingProducts: {},
            barcode: false, productIndex: -1, lineFocus: null, slot: 1, drafts: {},
            busy: false, error: "", available: true, minimized: false, maximized: true, collapsed: true,
            x: 0, y: 0, w: 1150, h: 720,
        });
        this.centerWindow();
        this.loadLayout();
        this.searchCatalog = useDebounced(this.loadCatalog, 220);
        this.catalogRequest = 0;
        useExternalListener(window, "resize", () => this.fitWindow());
        useEffect(() => { this.rememberDraft(); }, () => [this.draftSnapshot]);
        onMounted(() => openWindows.add(this));
        onWillDestroy(() => {
            openWindows.delete(this);
            this.catalogRequest += 1;
            this.rememberDraft();
            this.closeReceiptPicker?.();
            this.closeStockDialog?.();
            if (this.ownsFullscreen && document.fullscreenElement === document.documentElement) {
                document.exitFullscreen().catch(() => {});
            }
        });
        onWillStart(() => this.run(async () => {
            this.s.stores = this.props.storeId ? [{id: this.props.storeId, name: ""}]
                : await this.call(TRANSFER, "pending_stock_stores", []);
            const store = this.s.stores.find(({id}) => id === this.props.initialStoreId) || this.s.stores[0];
            if (store) {
                await this.loadStore(store.id, this.props.openOutgoing);
                if (this.props.prefill && this.s.rights.dispatch) {
                    await this.applyPrefill();
                }
            }
        }));
    }

    call(model, method, args, kwargs = {}) {
        return this.orm.call(model, method, args, {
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
            this.s.error = error.data?.message || error.message || _t("Could not load transfers.");
        } finally {
            this.s.busy = false;
        }
    }

    printSlip(row) {
        return this.run(() => printTransferSlip(
            () => this.call(TRANSFER, "transfer_slip_html", [this.s.storeId, row.key]), this.notification));
    }

    async loadStore(storeId, openOutgoing = false) {
        this.rememberDraft();
        this.draftScope = null;
        Object.assign(this.s, {storeId, rights: {}, selected: null, draft: null, receipts: [], outgoing: [],
            next: 0, history: [], historyNext: 0, available: true, reservationAvailable: false,
            products: [], destinations: [], query: "", legacyMoveReason: "", drafts: {}, slot: 1, barcode: false});
        const {store, rights, operator, show_cost, draft_owner} = await this.call(RECEIPT, "desk_access", [storeId]);
        this.s.rights = rights;
        this.s.storeName = store.name;
        this.s.operator = operator;
        this.s.showCost = show_cost;
        this.s.receiptReturn = null;
        if (rights.dispatch) {
            if (!this.props.prefill) {
                this.draftScope = `ab_transfer.drafts.v1:${session.db}:${draft_owner}:${storeId}`;
                await this.restoreDrafts();
            }
            this.initDraft();
        }
        this.s.tab = openOutgoing ? "outgoing" : (rights.dispatch ? "editor" : "receipts");
        if (!rights.dispatch) {
            await this.refresh();
        } else {
            const responses = await Promise.allSettled([
                this.refresh(), this.loadDestinations(), this.loadCatalog(), this.refreshActiveDraft(),
            ]);
            const error = responses.find((response) => response.status === "rejected");
            if (error) {
                throw error.reason;
            }
        }
        if (openOutgoing && this.s.outgoing.some((row) => row.key === this.props.transferKey)) {
            this.s.selected = this.props.transferKey;
        }
    }

    tab(name) {
        return this.run(async () => {
            Object.assign(this.s, {tab: name, selected: null});
            if (name === "history") {
                await this.refresh();
            }
        });
    }

    async refresh(more = false) {
        if (this.s.tab === "history") {
            const {rows, next} = await this.call(RECEIPT, "desk_history",
                [this.s.storeId, more ? this.s.historyNext : 0]);
            this.s.history = more ? this.merge(this.s.history, rows) : rows;
            this.s.historyNext = next;
            return;
        }
        if (!more) {
            Object.assign(this.s, {outgoing: [], receipts: [], next: 0, available: false});
        }
        const page = await this.call(RECEIPT, "desk_page", [this.s.storeId, more ? this.s.next : 0]);
        this.s.available = page.enabled;
        this.s.outgoing = more ? this.merge(this.s.outgoing, page.outgoing) : page.outgoing;
        this.s.receipts = more ? this.merge(this.s.receipts, page.receipts) : page.receipts;
        this.s.next = page.next;
    }

    merge(oldRows, newRows) {
        const rows = new Map(oldRows.map((row) => [row.key, row]));
        for (const row of newRows) {
            rows.set(row.key, row);
        }
        return [...rows.values()];
    }

    select(row) {
        this.s.selected = row.key;
        this.s.legacyMoveReason = "";
        this.s.error = "";
        this.s.confirmation = "";
    }

    discardDraft() {
        return this.run(async () => {
            if (this.draftLocked) return;
            if (this.props.prefill) return this.props.close();
            await this.clearDraft();
            this.initDraft();
        });
    }

    get selected() {
        return this.rows.find((row) => row.key === this.s.selected);
    }

    get rows() {
        return {editor: [], return: [], outgoing: this.s.outgoing, receipts: this.s.receipts, history: this.s.history}[this.s.tab];
    }

    get hasMore() {
        return this.s.tab === "history" ? this.s.historyNext : this.s.next;
    }

    statusLabel(status) {
        return {
            draft: _t("Draft"), pending: _t("In Transit"), saved: _t("Received"),
            cancelled: _t("Cancelled"),
            rejected: _t("Rejected"), refused: _t("Rejected"),
            reservation_queued: _t("Reservation Awaiting Central"),
            reserved: _t("Reserved on Central"),
            reservation_cancel_queued: _t("Cancellation Awaiting Central"),
            reservation_used: _t("Reservation Used"),
            reservation_released: _t("Reservation Released"),
        }[status] || status;
    }

    actionLabel(action) {
        return {
            dispatch: _t("Submit Transfer"), cancel: _t("Cancel Transfer"),
            receive: _t("Confirm Receipt"),
            cancel_reservation: _t("Cancel Reservation"),
        }[action];
    }

    outgoingAction(row) {
        if (row.reservation) {
            return this.s.rights.dispatch && (row.retry || (row.status === "reserved" ? "cancel_reservation" : false));
        }
        return this.s.rights.dispatch && (
            row.retry || {draft: "dispatch", pending: "cancel"}[row.status]
        );
    }

    async post(row, action) {
        if (row.reservation) {
            const {status} = await this.call(TRANSFER, "act_stock_reservation", [this.s.storeId, row.key, action]);
            this.notifyReservation(status);
            await this.posted();
            return;
        }
        const options = {};
        if (action === "dispatch" && row.status === "draft" && !row.retry && !row.stock_move_reason) {
            if (!this.s.legacyMoveReason) return;
            options.stock_move_reason = this.s.legacyMoveReason;
        }
        const {state} = await this.call(TRANSFER, "confirm_pending_stock", [this.s.storeId, action, row.key], options);
        this.notification.add(this.statusLabel(state), {type: state === "refused" ? "warning" : "success"});
        await this.posted();
    }

    act(row, action) {
        return this.run(() => this.post(row, action));
    }

    async posted() {
        this.s.selected = null;
        this.s.confirmation = "";
        await this.refresh();
        await this.props.onPosted?.();
    }

    initDraft() {
        Object.assign(this.s, {tab: "editor", selected: null, confirmation: ""});
        this.s.draft ||= this.s.drafts[this.s.slot] || {mode: "transfer", to: false, transport: "delivery",
            delivery: "", description: "", stockMoveReason: "", lines: [], key: globalThis.crypto.randomUUID()};
    }

    get slots() { return SLOTS; }

    get draftLocked() {
        return !!(this.s.draft?.reservationAttempt || this.s.draft?.submission || this.s.draft?.prefillKey);
    }

    hasDraft(draft) {
        return !!(draft && (draft.lines.length || draft.to || draft.stockMoveReason || draft.description
            || draft.delivery || draft.transport !== "delivery" || draft.mode !== "transfer"));
    }

    get draftSnapshot() {
        const draft = this.s.draft;
        if (!this.draftScope || !this.hasDraft(draft)) return null;
        return JSON.stringify({...draft, lines: draft.lines.map(line => ({
            ...line, product: {...line.product, batches: []},
        }))});
    }

    storageWarning() {
        if (!this.storageWarned) {
            this.storageWarned = true;
            this.notification.add(_t("Could not save transfer drafts in this browser."), {type: "warning"});
        }
    }

    async restoreDrafts() {
        this.snapshots = new Map();
        this.draftWrites = new Map();
        try {
            await browserStorage.initialize();
            for (const slot of SLOTS) {
                const value = browserStorage.getItem(`${this.draftScope}:${slot}`);
                if (!value) continue;
                const draft = JSON.parse(value);
                if (!Array.isArray(draft?.lines)) continue;
                this.s.drafts[slot] = draft;
                this.snapshots.set(`${this.draftScope}:${slot}`, value);
                for (const line of draft.lines) this.lineSerial = Math.max(this.lineSerial || 0, line.uid);
            }
            this.s.slot = SLOTS.find(slot => this.s.drafts[slot]) || 1;
        } catch {
            this.storageWarning();
        }
    }

    rememberDraft() {
        if (!this.draftScope || !this.s.draft) return;
        const value = this.draftSnapshot;
        const slot = this.s.slot;
        const key = `${this.draftScope}:${slot}`;
        if (value) this.s.drafts[slot] = this.s.draft;
        if ((this.snapshots.get(key) ?? null) === value) return this.draftWrites.get(key);
        this.snapshots.set(key, value);
        const write = value ? browserStorage.setItem(key, value) : browserStorage.removeItem(key);
        this.draftWrites.set(key, write);
        write.catch(() => {
            if (this.snapshots.get(key) === value) this.snapshots.delete(key);
            this.storageWarning();
        }).finally(() => {
            if (this.draftWrites.get(key) === write) this.draftWrites.delete(key);
        });
        return write;
    }

    saveLocalDraft() {
        return this.run(async () => {
            await this.rememberDraft();
            this.notification.add(_t("Transfer draft saved in this browser."), {type: "success"});
        });
    }

    async clearDraft() {
        if (this.draftScope) {
            const key = `${this.draftScope}:${this.s.slot}`;
            await browserStorage.removeItem(key);
            await savePaste(this.pasteKey(`slot:${this.s.slot}`)).catch(() => this.storageWarning());
            this.snapshots.delete(key);
            delete this.s.drafts[this.s.slot];
        }
        Object.assign(this.s, {draft: null, lineFocus: null});
    }

    selectSlot(slot) {
        return this.run(async () => {
            if (!this.draftScope) return;
            this.rememberDraft();
            if (this.s.slot !== slot) Object.assign(this.s, {slot, draft: null, lineFocus: null});
            this.initDraft();
            await Promise.all([this.refreshActiveDraft(), this.loadCatalog()]);
        });
    }

    get stockMoveReasonOptions() {
        return stockMoveReasons();
    }

    stockMoveReasonLabel(value) {
        return stockMoveReasonLabel(value);
    }

    applyPrefill() {
        const {to, lines} = this.props.prefill;
        const destination = this.s.destinations.find((store) => store.code === to);
        if (!destination) {
            throw new Error(_t("This transfer destination is not authorized."));
        }
        Object.assign(this.s.draft, {to: destination, fromPrefill: true,
            lines: lines.map(line => ({...line, quantity: line.pieces, units: [], uid: this.nextLineId()}))});
        return this.refreshActiveDraft();
    }

    newDraft() {
        const next = SLOTS.find(slot => !this.hasDraft(slot === this.s.slot ? this.s.draft : this.s.drafts[slot]));
        if (next) return this.selectSlot(next);
        this.notification.add(_t("All transfer slots are in use."), {type: "warning"});
    }

    openReceiptPicker() {
        if (this.s.busy || this.closeReceiptPicker || !this.s.rights.dispatch || this.draftLocked
                || this.props.prefill) {
            return;
        }
        this.initDraft();
        const draft = this.s.draft;
        this.closeReceiptPicker = this.dialog.add(ReceiptPicker, {
            call: (method, args) => this.call(TRANSFER, method, args),
            storeId: this.s.storeId,
            usedBatches: draft.lines.map((line) => line.batch),
            balance: (line) => this.stockLabel(line, "available"),
            onAdd: (lines) => {
                if (this.s.draft !== draft) {
                    return;
                }
                if (lines.length + draft.lines.length > 100) {
                    this.notification.add(_t("A transfer can contain at most 100 lines."), {type: "warning"});
                    return;
                }
                const used = new Set(draft.lines.map((line) => line.batch));
                for (const line of lines) {
                    if (!used.has(line.batch)) {
                        used.add(line.batch);
                        draft.lines.push({
                            ...this.returnLine({...line, maximum: Math.min(line.maximum, line.available)}, null, true),
                            uid: this.nextLineId(),
                            product: {product: line.product, code: line.code, batches: []},
                            batch: line.batch, available: line.available, expiry: line.expiry,
                            price: line.price, cost: line.cost, receiptLine: line.id,
                            receiptId: line.receiptId, receiptNumber: line.receiptNumber,
                        });
                    }
                }
            },
        }, {onClose: () => { this.closeReceiptPicker = null; }});
    }

    setDraftMode(mode) {
        return this.run(async () => {
            if (this.draftLocked) return;
            this.s.draft.mode = mode;
            if (mode === "reservation") {
                this.s.reservationAvailable = false;
                this.s.reservationAvailable = await this.call(TRANSFER, "stock_reservation_available", [this.s.storeId]);
            }
        });
    }

    notifyReservation(status) {
        const type = status === "reserved" || status === "cancelled" ? "success" : "warning";
        this.notification.add(this.statusLabel(status), {type});
    }

    sendReservation() {
        return this.run(async () => {
            const draft = this.s.draft;
            if (draft.mode !== "reservation" || (!draft.reservationAttempt && !this.s.reservationAvailable)) {
                return;
            }
            if (!draft.reservationAttempt) {
                const lines = draft.lines.map((line) => ({batch: line.batch, pieces: this.linePieces(line),
                    receipt: line.receiptId || false, move: line.receiptLine || false, available: line.available}))
                    .filter((line) => line.pieces !== 0);
                if (!lines.length || new Set(lines.map(line => line.batch)).size !== lines.length
                        || lines.some(({pieces, available}) => !pieces || pieces > available)) {
                    throw new Error(_t("Choose a batch once and enter an available quantity in whole pieces."));
                }
                draft.reservationAttempt = {key: draft.key,
                    lines: lines.map(({batch, pieces, receipt, move}) => ({batch, pieces, receipt, move})),
                    description: draft.description};
            }
            await this.rememberDraft();
            const {key, lines: original, description} = draft.reservationAttempt;
            let result;
            try {
                result = await this.call(TRANSFER, "submit_stock_reservation",
                    [this.s.storeId, key, original, description]);
            } catch (error) {
                // Keep the exact selection after a lost connection; the Branch
                // may already have staged it. Explicit server validation can
                // still be corrected without resending a different payload.
                if (error.data?.name === "odoo.exceptions.ValidationError") {
                    draft.reservationAttempt = null;
                }
                throw error;
            }
            await this.clearDraft();
            this.s.tab = "outgoing";
            this.s.selected = result.key;
            this.notifyReservation(result.status);
            await this.refresh();
            await this.props.onPosted?.();
        });
    }

    openReceiptReturn() {
        this.s.error = "";
        this.s.receiptReturn ||= {
            number: "", from: "", to: "", found: [], next: 0, receipt: null, lines: [], key: null,
            searched: false, changed: false, submitted: false,
        };
        this.s.tab = "return";
    }

    exitReceiptReturn() {
        return this.run(async () => {
            this.s.tab = "outgoing";
            await this.refresh();
        });
    }

    searchReturnReceipts(event, more = false) {
        event.preventDefault();
        return this.run(async () => {
            const view = this.s.receiptReturn;
            let next = more ? view.next : 0;
            let rows;
            do {
                ({rows, next} = await this.call(TRANSFER, "return_receipt_search", [
                    this.s.storeId, view.number, view.from || false, view.to || false, next,
                ]));
            } while (!rows.length && next);
            view.found = more ? [...view.found, ...rows] : rows;
            view.next = next;
            view.searched = true;
        });
    }

    returnUnit(line) {
        return line.units?.find((unit) => unit.id === Number(line.unitId));
    }

    returnBalance(line, field) {
        const unit = this.returnUnit(line);
        return unit ? formatFloat(line[field] / unit.pieces_per_unit,
            {digits: [16, 6], trailingZeros: false}) : "—";
    }

    returnMaximum(line) {
        const unit = this.returnUnit(line);
        return unit ? Math.max(0, Math.floor(line.maximum / unit.pieces_per_unit + 1e-8)) : 0;
    }

    returnPieces(line) {
        const quantity = Number(line.quantity);
        if (!Number.isSafeInteger(quantity) || quantity < 0) {
            throw new Error(_t("Enter return quantities as whole numbers in the selected unit."));
        }
        if (!quantity) return 0;
        const unit = this.returnUnit(line);
        const pieces = quantity * (unit?.pieces_per_unit || 0);
        const rounded = Math.round(pieces);
        if (!unit || !Number.isFinite(pieces) || !Number.isSafeInteger(rounded)
                || rounded <= 0 || Math.abs(pieces - rounded) > 1e-8) {
            throw new Error(_t("The selected quantity must represent whole pieces."));
        }
        return rounded;
    }

    returnLine(row, previous = null, preferSalesUnit = false) {
        const units = row.units || [];
        const sales = preferSalesUnit && units.find(unit => unit.id === row.sales_unit_id);
        const line = {...row, units, unitId: sales?.id || row.default_unit_id || false, quantity: 0, unitMessage: ""};
        if (previous && row.units?.some((unit) => unit.id === Number(previous.unitId))) {
            line.unitId = previous.unitId;
        }
        if (previous?.pieces) {
            const quantity = previous.pieces / (this.returnUnit(line)?.pieces_per_unit || 0);
            if (Number.isSafeInteger(Math.round(quantity)) && Math.abs(quantity - Math.round(quantity)) <= 1e-8) {
                line.quantity = Math.round(quantity);
            } else {
                line.unitMessage = _t("The quantity was cleared because it cannot be expressed as a whole number in the selected unit.");
            }
        }
        return line;
    }

    changeReturnUnit(line, value) {
        let pieces;
        try {
            pieces = this.returnPieces(line);
        } catch {
            pieces = null;
        }
        line.unitId = Number(value);
        line.quantity = 0;
        line.unitMessage = "";
        const quantity = pieces / (this.returnUnit(line)?.pieces_per_unit || 0);
        if (pieces !== null && Number.isSafeInteger(Math.round(quantity))
                && Math.abs(quantity - Math.round(quantity)) <= 1e-8) {
            line.quantity = Math.round(quantity);
        } else {
            line.unitMessage = _t("The quantity was cleared because it cannot be expressed as a whole number in the selected unit.");
        }
    }

    selectReturnReceipt(receipt) {
        return this.run(async () => {
            const {key, rows} = await this.call(TRANSFER, "return_receipt_lines", [this.s.storeId, receipt.id]);
            Object.assign(this.s.receiptReturn, {
                receipt, lines: rows.map((line) => this.returnLine(line)), attempt: null,
                key, changed: false, submitted: false,
            });
        });
    }

    submitReceiptReturn() {
        return this.run(async () => {
            const view = this.s.receiptReturn;
            const lines = view.attempt?.lines || view.lines.map((line) => ({id: line.id, pieces: this.returnPieces(line)}));
            if (!lines.some((line) => line.pieces > 0)
                || lines.some((line) => !Number.isInteger(line.pieces) || line.pieces < 0)) {
                throw new Error(_t("Enter valid return quantities in whole pieces."));
            }
            if (!view.attempt && lines.some((line) => line.pieces > view.lines.find((row) => row.id === line.id).maximum)) {
                throw new Error(_t("Return quantity exceeds the available return limit."));
            }
            view.attempt ||= {storeId: this.s.storeId, receiptId: view.receipt.id, key: view.key,
                lines: lines.filter((line) => line.pieces > 0)};
            view.submitted = true;
            let result;
            try {
                result = await this.call(TRANSFER, "confirm_receipt_return", [
                    view.attempt.storeId, view.attempt.receiptId, view.attempt.key, view.attempt.lines,
                ]);
            } catch (error) {
                // Odoo validation errors roll back the confirmation. A connection failure may follow a commit.
                view.submitted = !error.data;
                if (error.data) view.attempt = null;
                throw error;
            }
            if (result.state === "changed") {
                const previous = new Map(view.lines.map((line) => [line.id, {...line,
                    pieces: lines.find((item) => item.id === line.id)?.pieces || 0}]));
                view.lines = result.rows.map((line) => this.returnLine(line, previous.get(line.id)));
                view.attempt = null;
                view.changed = true;
                view.submitted = false;
                return;
            }
            if (this.draftScope) {
                await savePaste(this.pasteKey(`receipt:${view.receipt.id}`)).catch(() => this.storageWarning());
            }
            this.s.receiptReturn = null;
            this.s.tab = "outgoing";
            this.s.selected = result.key;
            this.notification.add(_t("Return %s confirmed.", result.name), {type: "success"});
            await this.refresh();
            await this.props.onPosted?.();
        });
    }

    async loadDestinations() {
        this.s.destinations = await this.call(RECEIPT, "desk_destinations", [this.s.storeId]);
    }

    get originDomain() {
        return [["id", "in", this.s.stores.map((store) => store.id)]];
    }

    get destinationDomain() {
        return [["id", "in", this.s.destinations.map((store) => store.id)]];
    }

    get origin() {
        return this.s.storeId ? {id: this.s.storeId, display_name: this.s.storeName} : false;
    }

    get originPlaceholder() {
        return _t("From Store...");
    }

    get destinationPlaceholder() {
        return _t("To Store...");
    }

    chooseOrigin(value) {
        if (!value || value.id === this.s.storeId || this.props.storeId || this.s.draft?.lines.length) {
            return;
        }
        return this.run(() => this.loadStore(value.id));
    }

    chooseDestination(value) {
        if (this.s.busy || this.draftLocked) {
            return;
        }
        this.s.draft.to = this.s.destinations.find((destination) => destination.id === value?.id) || false;
    }

    searchInput(event) {
        this.s.query = event.target.value;
        this.s.searchDirty = true;
        this.catalogRequest += 1;
        this.s.searching = false;
        if (this.s.barcode) {
            this.s.products = [];
        } else {
            this.searchCatalog();
        }
    }

    findStock(event) {
        event.preventDefault();
        if (!this.s.searchDirty && !this.s.searching && this.selectedProduct) {
            if (!this.s.barcode || this.s.products.length > 1) return this.addProduct(this.selectedProduct);
            return;
        }
        return this.loadCatalog(true);
    }

    get filtersActive() {
        const {item_type, in_stock, price_from, price_to, custom_domain} = this.s.filters;
        return item_type !== "all" || in_stock || price_from !== "" || price_to !== "" || !!custom_domain.length;
    }

    openAdvancedSearch() {
        if (this.s.barcode || this.s.busy || this.closeStockDialog) return;
        this.closeStockDialog = this.dialog.add(TransferAdvancedSearch, {
            filters: this.s.filters, expression: this.s.filterExpression,
            apply: (filters, expression) => this.loadCatalog(false, {filters, expression}),
        }, {onClose: () => { this.closeStockDialog = null; }});
    }

    get searchPlaceholder() {
        return this.s.barcode ? _t("Scan a barcode and press Enter...") : _t("Type name/code...");
    }

    refreshLiveStock() {
        return this.run(() => Promise.all([this.loadCatalog(this.s.barcode), this.refreshActiveDraft()]));
    }

    toggleBarcode(enabled = !this.s.barcode) {
        if (this.s.busy || this.draftLocked || !this.search.el) return;
        Object.assign(this.s, {barcode: enabled, query: "", products: [], productIndex: -1, searchDirty: true,
            searching: false, searchError: ""});
        this.catalogRequest += 1;
        this.search.el.focus();
        if (!enabled) return this.loadCatalog();
    }

    async loadCatalog(submit = false, advanced = null) {
        const {storeId, query, barcode} = this.s;
        const draft = this.s.draft;
        if (barcode && (!submit || !query.trim())) return;
        if (submit || advanced) this.searchCatalog.cancel();
        const request = ++this.catalogRequest;
        this.s.searching = true;
        this.s.searchError = "";
        this.s.searchDirty = false;
        const current = () => this.catalogRequest === request && storeId === this.s.storeId
            && query === this.s.query && barcode === this.s.barcode;
        try {
            const filters = barcode ? {barcode: true} : {...(advanced?.filters || this.s.filters)};
            for (const key of ["price_from", "price_to"]) {
                const value = filters[key];
                if (value === "" || value === undefined) delete filters[key];
                else filters[key] = Number(value);
            }
            const products = await this.call(RECEIPT, "desk_catalog", [storeId, query.trim()], {filters});
            if (!current()) return false;
            if (advanced) Object.assign(this.s, {filters: advanced.filters, filterExpression: advanced.expression});
            Object.assign(this.s, {products, productIndex: products.length ? 0 : -1, searching: false});
            this.updateDraftStock(this.s.draft, products);
            if (barcode && submit === true && draft === this.s.draft && products.length === 1
                    && this.canAddProduct(products[0])) {
                this.addProduct(products[0]);
                this.search.el?.select();
            }
            if (products.length) this.loadCachedTotals(products, storeId, current);
            return true;
        } catch (error) {
            if (advanced) throw error;
            if (current()) {
                this.s.products = [];
                this.s.searchError = error.data?.message || error.message || _t("Could not load transfers.");
            }
        } finally {
            if (this.catalogRequest === request) {
                this.s.searching = false;
            }
        }
    }

    async loadCachedTotals(products, storeId, current) {
        try {
            const totals = await this.orm.call("ab_sales_pos_api", "pos_local_store_totals", [], {
                product_ids: products.map(product => product.id), store_id: storeId,
            });
            if (current()) {
                for (const product of this.s.products) {
                    const balance = totals[product.id];
                    product.cached_stock = Number.isFinite(balance) && product.cached_uom_ratio > 0
                        ? balance * product.cached_uom_ratio : null;
                }
            }
        } catch {
            // A missing display cache is not a zero balance and never blocks a transfer.
        }
    }

    async refreshProductStock(product) {
        if (!product.code || this.s.refreshingProducts[product.id]) return;
        const request = this.catalogRequest;
        this.s.refreshingProducts[product.id] = true;
        try {
            const [fresh] = await this.call(RECEIPT, "desk_catalog", [this.s.storeId], {codes: [product.code]});
            if (request !== this.catalogRequest || !this.s.products.includes(product)) return;
            Object.assign(product, fresh || {current_stock: null, batches: []});
            this.updateDraftStock(this.s.draft, fresh ? [fresh] : [], [product.code]);
        } catch (error) {
            this.notification.add(error.data?.message || _t("Could not load transfers."), {type: "warning"});
        } finally {
            delete this.s.refreshingProducts[product.id];
        }
    }

    stockTitle(product, cached = false) {
        const title = cached ? _t("All Stores (Cached)") : _t("Store Stock (Live)");
        return product.stock_uom ? `${title} · ${product.stock_uom}` : title;
    }

    openStoreBalances(product) {
        if (this.closeStockDialog || !product?.id) return;
        this.closeStockDialog = this.dialog.add(StoreTotalsDialog, {
            productId: product.id, storeId: this.s.storeId,
        }, {onClose: () => { this.closeStockDialog = null; }});
    }

    get selectedProduct() { return this.s.products[this.s.productIndex]; }

    selectProduct(index, scroll = false) {
        this.s.productIndex = index;
        if (scroll) this.root.el?.querySelector(`[data-transfer-result="${index}"]`)?.scrollIntoView({block: "nearest"});
    }

    handleKey(event) {
        if (event.isComposing) return;
        const modal = this.closeReceiptPicker || this.closeStockDialog || document.body.classList.contains("modal-open");
        const editor = this.s.tab === "editor" && this.s.draft;
        const search = this.search.el;
        const key = event.key;
        const quantity = event.target.closest?.(".ab_transfer_quantity");
        let action;
        // Never dispatch a transfer (or the bill underneath) from a Sales shortcut.
        if (key === "F10" || key === "F12" || key === "F9" || key === "F8" || key === "F2") {
            if (editor && !modal && !event.repeat) {
                if (key === "F2" && search) action = () => {
                    if (this.s.barcode) this.toggleBarcode(false);
                    search.focus();
                    search.select();
                };
                if ((key === "F9" || key === "F12") && search) action = () => this.toggleBarcode(true);
                if (key === "F8") action = () => this.distribute(this.focusedLine);
            }
        } else if (!modal && key === "Escape" && this.s.barcode && event.target === search) {
            action = () => this.toggleBarcode(false);
        } else if (!modal && event.target === search && ["ArrowUp", "ArrowDown"].includes(key)) {
            action = () => this.selectProduct(Math.max(0, Math.min(this.s.products.length - 1,
                this.s.productIndex + (key === "ArrowUp" ? -1 : 1))), true);
        } else if (!modal && event.target === search && key === "Enter") {
            action = () => this.findStock(event);
        } else if (!modal && quantity && event.ctrlKey && key === "Delete") {
            action = () => this.removeLine(this.focusedLine);
        } else if (!modal && this.props.sessionToken && !event.target.closest?.("input, textarea, select, [contenteditable=true]")
                && (["Enter", "Escape", "ArrowUp", "ArrowDown", "Delete"].includes(key) || /^[0-9.]$/.test(key))) {
            // Keep Sales' global shortcuts from editing the bill under this window.
            if (key === "Enter" && event.target.closest?.("button")) action = () => event.target.closest("button").click();
        } else {
            return;
        }
        if (modal && key !== "F12") return;
        event.preventDefault();
        event.stopImmediatePropagation();
        action?.();
    }

    nextLineId() { return (this.lineSerial = (this.lineSerial || 0) + 1); }

    async refreshActiveDraft() {
        const draft = this.s.draft;
        if (!draft || this.draftLocked) return;
        const codes = [...new Set(draft.lines.map(line => line.product.code).filter(Boolean))];
        if (codes.length) {
            const products = await this.call(RECEIPT, "desk_catalog", [this.s.storeId], {codes});
            if (this.s.draft === draft) this.updateDraftStock(draft, products, codes);
        }
        if (draft.mode === "reservation") {
            this.s.reservationAvailable = await this.call(TRANSFER, "stock_reservation_available", [this.s.storeId]);
        }
    }

    updateDraftStock(draft, products, requestedCodes = []) {
        if (!draft || this.draftLocked) return;
        const byCode = new Map(products.map(product => [product.code, product]));
        for (const line of draft.lines) {
            const product = byCode.get(line.product.code);
            if (!product && !requestedCodes.includes(line.product.code)) continue;
            const batch = product?.batches.find(item => item.batch === line.batch);
            if (product && !line.receiptLine) line.product = product;
            if (batch) this.assignBatch(line, batch, this.linePieces(line));
            else Object.assign(line, {available: 0, stock_pieces: 0});
        }
    }

    batchesFor(product, line = null) {
        const used = new Set(this.s.draft.lines.filter((other) => other.uid !== line?.uid).map((other) => other.batch));
        return product.batches.filter(batch => batch.pieces > 0 && !used.has(batch.batch));
    }

    canAddProduct(product) {
        return this.s.tab === "editor" && !!this.s.draft
            && !this.s.busy && !this.draftLocked && !this.s.searching && !this.s.searchDirty
            && !this.s.refreshingProducts[product.id] && this.batchesFor(product).length > 0;
    }

    selectAndAddProduct(product, index) {
        this.selectProduct(index);
        this.addProduct(product);
    }

    get focusedLine() { return this.s.draft?.lines.find(line => line.uid === this.s.lineFocus); }

    focusLine(line) {
        this.s.lineFocus = line.uid;
    }

    get pieceUnit() { return {id: 0, name: _t("Pieces"), pieces_per_unit: 1}; }

    lineUnits(line) { return line.units?.length ? line.units : [this.pieceUnit]; }
    lineUnit(line) { return this.lineUnits(line).find(unit => unit.id === Number(line.unitId)) || this.lineUnits(line)[0]; }
    linePieces(line) { return transferPieces(line.quantity, this.lineUnit(line)); }

    normalizeLineQuantity(line, input) {
        if (this.draftLocked) return;
        const value = normalizeTransferQuantity(line.quantity);
        if (value !== line.quantity) {
            line.quantity = value;
            input.value = value;
        }
    }

    keepLinePieces(line, pieces) {
        // Preserve the typed expression when a stock refresh keeps the same conversion.
        if (pieces !== null && this.linePieces(line) !== pieces) {
            line.quantity = quantityInUnit(pieces, this.lineUnit(line));
        }
    }

    stockLabel(batch, field = "pieces") {
        const unit = batch.units?.[0] || this.pieceUnit;
        const pieces = ["pieces", "available"].includes(field) ? batch.stock_pieces ?? batch[field] : batch[field];
        return `${this.stockNumber(pieces / unit.pieces_per_unit)} ${unit.name}`;
    }

    transferableLabel(line) {
        const unit = line.units?.[0] || this.pieceUnit;
        return _t("Transferable: %s %s", this.stockNumber(line.available / unit.pieces_per_unit), unit.name);
    }

    lineUnitHint(line) {
        const unit = this.lineUnit(line);
        return _t("1 %s = %s stock pieces", unit.name, this.stockNumber(unit.pieces_per_unit));
    }

    stockNumber(qty) {
        return qty == null ? "—" : formatFloat(qty, {digits: [16, 6], trailingZeros: false});
    }

    assignBatch(line, batch, pieces) {
        const units = batch.units || [];
        const selected = units.find(unit => unit.id === Number(line.unitId));
        const sales = units.find(unit => unit.id === line.product.sales_unit_id);
        const unitId = selected?.id || sales?.id || batch.default_unit_id || 0;
        Object.assign(line, {batch: batch.batch, available: batch.pieces, stock_pieces: batch.stock_pieces ?? batch.pieces,
            expiry: batch.expiry,
            price: batch.price, cost: batch.cost, units, unitId});
        this.keepLinePieces(line, pieces);
    }

    pasteKey(suffix) {
        return `ab.transfer.paste.v1:${this.draftScope}:${suffix}`;
    }

    get canPasteTransfer() {
        const draft = this.s.draft;
        return Boolean(this.draftScope && this.s.rights.dispatch && this.s.tab === "editor"
            && draft?.mode === "transfer" && !draft.fromPrefill && !this.draftLocked && !this.s.busy);
    }

    get canPasteReturn() {
        const view = this.s.receiptReturn;
        return Boolean(this.draftScope && this.s.rights.dispatch && this.s.tab === "return"
            && view?.receipt && !view.submitted && !view.attempt && !this.s.busy);
    }

    openPaste(returning) {
        if (this.closeStockDialog || this.closeReceiptPicker || !(returning ? this.canPasteReturn : this.canPasteTransfer)) return;
        const {storeId, draft, slot, receiptReturn: view} = this.s;
        const receiptId = view?.receipt?.id;
        const checkContext = () => {
            const valid = returning
                ? this.canPasteReturn && this.s.receiptReturn === view && view.receipt.id === receiptId
                : this.canPasteTransfer && this.s.draft === draft && this.s.slot === slot;
            if (this.s.storeId !== storeId || !valid) throw new Error(_t("The transfer or receipt changed. Reopen the paste dialog."));
        };
        this.closeStockDialog = this.dialog.add(TransferPasteDialog, {
            cacheKey: this.pasteKey(returning ? `receipt:${receiptId}` : `slot:${slot}`),
            returning,
            preview: async rows => {
                checkContext();
                const codes = [...new Set(rows.filter(row => !row.issue).map(row => row.code))];
                if (!codes.length) return planTransferPaste(rows, new Map());
                if (returning) {
                    const {rows: fresh} = await this.call(TRANSFER, "return_receipt_lines", [storeId, receiptId]);
                    checkContext();
                    return planTransferPaste(rows, this.pasteReturnProducts(view, fresh, codes));
                }
                const products = await this.call(RECEIPT, "desk_catalog", [storeId], {codes});
                checkContext();
                return planTransferPaste(rows, this.pasteTransferProducts(draft, products), 100 - draft.lines.length);
            },
            apply: lines => {
                checkContext();
                if (returning) {
                    for (const {data: {row, target, previous, used}, pieces} of lines) {
                        Object.assign(previous, row, {unitId: target.id, unitMessage: "",
                            quantity: Math.round((used + pieces) / target.pieces_per_unit)});
                    }
                } else {
                    let first;
                    for (const {data: {product, batchInfo, previous, used}, pieces} of lines) {
                        const line = previous || {uid: this.nextLineId(), product};
                        line.product = product;
                        this.assignBatch(line, batchInfo, used + pieces);
                        if (!previous) draft.lines.push(line);
                        first ||= line;
                    }
                    if (first) this.focusLine(first);
                }
            },
        }, {onClose: () => { this.closeStockDialog = null; }});
    }

    pasteTransferProducts(draft, products) {
        const existing = new Map(draft.lines.map(line => [line.batch, line]));
        const byCode = new Map();
        for (const product of products) {
            const candidates = [];
            let convertible = !product.batches.length && product.sales_unit_id;
            for (const batch of product.batches) {
                const sales = batch.units.find(unit => unit.id === product.sales_unit_id)
                    || (batch.recount_sales_unit_id === product.sales_unit_id
                        && batch.units.find(unit => unit.id === batch.default_unit_id));
                if (!sales) continue;
                convertible = true;
                const previous = existing.get(batch.batch);
                const used = previous ? this.linePieces(previous) : 0;
                if (previous?.receiptLine || used === null) continue;
                candidates.push({id: batch.batch, batch: batch.batch, batchInfo: batch, product, previous, used,
                    expiry: batch.expiry, createsLine: !previous, factor: sales.pieces_per_unit,
                    capacity: Math.min(batch.pieces, MAX_TRANSFER_PIECES) - used,
                    revision: [previous?.uid, used, sales.id, sales.pieces_per_unit]});
            }
            byCode.set(product.code, {unit: product.uom, candidates: candidates.sort(expiryOrder),
                issue: byCode.has(product.code) ? "missing" : !convertible ? "unit" : ""});
        }
        return byCode;
    }

    pasteReturnProducts(view, fresh, codes) {
        const wanted = new Set(codes);
        const byId = new Map(), usedByBatch = new Map(), usedByProduct = new Map();
        const products = new Map();
        for (const line of view.lines) {
            if (!wanted.has(line.code)) continue;
            const pieces = this.returnPieces(line);
            byId.set(line.id, {line, pieces});
            usedByBatch.set(line.batch, (usedByBatch.get(line.batch) || 0) + pieces);
            usedByProduct.set(line.code, (usedByProduct.get(line.code) || 0) + pieces);
        }
        for (const row of fresh) {
            if (!wanted.has(row.code)) continue;
            if (!products.has(row.code)) {
                products.set(row.code, {unit: "", issue: "unit", candidates: [],
                    room: row.product_available - (usedByProduct.get(row.code) || 0)});
            }
            const product = products.get(row.code);
            const sales = row.units.find(unit => unit.id === row.sales_unit_id);
            if (!sales) continue;
            product.unit = sales.name;
            const current = byId.get(row.id);
            if (!current || current.line.batch !== row.batch) continue;
            const {line: previous, pieces: used} = current;
            const target = used ? row.units.find(unit => unit.id === Number(previous.unitId)) : sales;
            const step = returnPieceStep(target?.pieces_per_unit);
            if (!step) continue;
            const fits = pieces => {
                const total = used + pieces;
                const qty = Math.round(total / target.pieces_per_unit);
                return Number.isSafeInteger(qty) && Math.abs(qty * target.pieces_per_unit - total) <= 1e-8;
            };
            if (!fits(0)) continue;
            product.issue = "";
            product.candidates.push({id: row.id, batch: row.batch, row, target, previous, used, step, fits,
                expiry: row.expiry, factor: sales.pieces_per_unit, capacity: Math.min(row.maximum, MAX_TRANSFER_PIECES) - used,
                batchRoom: row.available - (usedByBatch.get(row.batch) || 0),
                revision: [row.batch, used, target.id, target.pieces_per_unit, sales.id, sales.pieces_per_unit]});
        }
        for (const product of products.values()) product.candidates.sort(expiryOrder);
        return products;
    }

    addProduct(product) {
        if (!this.canAddProduct(product)) return;
        if (this.s.draft.lines.length >= 100) {
            this.notification.add(_t("A transfer can contain at most 100 lines."), {type: "warning"});
            return;
        }
        const [batch] = this.batchesFor(product);
        const line = {uid: this.nextLineId(), product, quantity: 0};
        this.assignBatch(line, batch, 0);
        const pieces = transferPieces(1, this.lineUnit(line));
        line.quantity = quantityInUnit(pieces && pieces <= batch.pieces ? pieces : 1, this.lineUnit(line));
        this.s.draft.lines.push(line);
        this.focusLine(line);
        this.s.error = "";
    }

    canDuplicateLine(line) {
        return !!line && !this.s.busy && !this.draftLocked && !line.receiptLine
            && !this.s.refreshingProducts[line.product.id]
            && this.s.draft.lines.length < 100 && this.batchesFor(line.product).length > 0;
    }

    duplicateLine(line) {
        if (!this.canDuplicateLine(line)) return;
        const candidates = this.batchesFor(line.product);
        const requested = this.linePieces(line);
        const batch = candidates.find(item => item.pieces >= (requested || 1)) || candidates[0];
        const copy = {...line, uid: this.nextLineId()};
        this.assignBatch(copy, batch, Math.min(requested || 1, batch.pieces));
        if (requested > batch.pieces) {
            this.notification.add(_t("The new batch has less stock. Review the duplicated quantity."), {type: "warning"});
        }
        this.s.draft.lines.splice(this.s.draft.lines.indexOf(line) + 1, 0, copy);
        this.focusLine(copy);
    }

    removeLine(line) {
        if (!line || this.s.busy || this.draftLocked) return;
        this.s.draft.lines = this.s.draft.lines.filter(other => other.uid !== line.uid);
        if (this.s.lineFocus === line.uid) this.s.lineFocus = null;
    }

    changeBatch(line, value) {
        const batch = this.batchesFor(line.product, line).find((item) => item.batch === Number(value));
        if (batch) {
            this.assignBatch(line, batch, this.linePieces(line));
        }
    }

    changeLineUnit(line, value) {
        const pieces = this.linePieces(line);
        line.unitId = Number(value);
        this.keepLinePieces(line, pieces);
    }

    distribute(line) {
        if (!line?.product.code || line.receiptLine || this.draftLocked || this.closeStockDialog) return;
        return this.run(async () => {
            const draft = this.s.draft;
            const [product] = await this.call(RECEIPT, "desk_catalog", [this.s.storeId], {codes: [line.product.code]});
            if (!product) return;
            const lines = draft.lines.filter(row => !row.receiptLine && row.product.code === product.code);
            if (lines.some(row => this.linePieces(row) === null)) {
                throw new Error(_t("Enter quantities that represent whole pieces before distributing."));
            }
            const fixed = draft.lines.filter(row => !lines.includes(row));
            const fixedBatches = new Set(fixed.map(row => row.batch));
            const plan = batchPlan(product.batches.filter(batch => batch.pieces > 0 && !fixedBatches.has(batch.batch)),
                lines, row => this.linePieces(row));
            this.closeStockDialog = this.dialog.add(TransferDistribution, {
                product, plan, balance: row => this.stockLabel(row, "capacity"),
                apply: rows => {
                    if (this.s.draft !== draft || fixed.length + rows.length > 100) {
                        this.notification.add(_t("A transfer can contain at most 100 lines."), {type: "warning"});
                        return;
                    }
                    const replacements = rows.map(batch => {
                        const previous = lines.find(row => row.batch === batch.batch) || line;
                        const replacement = {uid: this.nextLineId(), product, unitId: previous.unitId};
                        this.assignBatch(replacement, batch, Number(batch.allocated));
                        return replacement;
                    });
                    draft.lines = [...fixed, ...replacements];
                    if (replacements.length) this.focusLine(replacements[0]);
                },
            }, {onClose: () => { this.closeStockDialog = null; }});
        });
    }

    get totals() {
        return this.s.draft.lines.reduce((totals, line) => {
            const pieces = this.linePieces(line) || 0;
            totals.pieces += pieces;
            totals.sale += pieces * line.price;
            totals.cost += pieces * (line.cost || 0);
            return totals;
        }, {pieces: 0, sale: 0, cost: 0});
    }

    money(amount) {
        return formatFloat(amount, {digits: [16, 2]});
    }

    validatedTransferLines(draft) {
        const lines = [];
        const taken = new Set();
        for (const line of draft.lines) {
            const batch = line.batch;
            const product = line.product.product;
            const quantity = parseTransferQuantity(line.quantity);
            const unit = this.lineUnit(line);
            if (quantity === null) {
                throw new Error(_t("Enter a number or a division such as 1/2 for %s (batch %s).", product, batch));
            }
            const pieces = transferPieces(quantity, unit);
            if (line.receiptLine && pieces === 0) continue;
            if (pieces === null) {
                throw new Error(_t("The quantity in %s for %s (batch %s) must equal a whole number of stock pieces.",
                    unit.name, product, batch));
            }
            if (!pieces) {
                throw new Error(_t("Enter a quantity greater than zero for %s (batch %s).", product, batch));
            }
            if (!Number.isInteger(batch) || batch <= 0) {
                throw new Error(_t("Choose a source batch for %s.", product));
            }
            if (taken.has(batch)) {
                throw new Error(_t("Choose each source batch only once."));
            }
            if (!(pieces <= line.available)) {
                throw new Error(_t("The quantity for %s exceeds the transferable stock in batch %s.", product, batch));
            }
            taken.add(batch);
            lines.push({batch, pieces});
        }
        if (!lines.length) {
            throw new Error(_t("Add at least one transfer line with a quantity."));
        }
        return lines;
    }

    submitDraft() {
        return this.run(async () => {
            const d = this.s.draft;
            if (d.mode !== "transfer" || d.reservationAttempt) return;
            if (!d.submission && !d.prefillKey) {
                if (!d.to?.code) {
                    throw new Error(_t("Select a destination store."));
                }
                if (!this.stockMoveReasonOptions.some(({value}) => value === d.stockMoveReason)) {
                    throw new Error(_t("Select a stock move reason."));
                }
                const args = [d.to.code, this.validatedTransferLines(d), d.description, d.transport];
                const options = {delivery_name: d.delivery, stock_move_reason: d.stockMoveReason};
                if (d.fromPrefill) {
                    const saved = await this.props.savePrefill([this.s.storeId, ...args], options);
                    d.prefillKey = saved.key;
                } else {
                    d.submission = {key: d.key, args, options};
                }
            }
            let result;
            if (d.fromPrefill) {
                const {state} = await this.call(TRANSFER, "confirm_pending_stock", [this.s.storeId, "dispatch", d.prefillKey]);
                result = {state, key: d.prefillKey};
            } else {
                await this.rememberDraft();
                const {key, args, options} = d.submission;
                try {
                    result = await this.call(TRANSFER, "submit_pos_transfer", [this.s.storeId, key, ...args], options);
                } catch (error) {
                    if (error.data && !await this.call(TRANSFER, "pos_transfer_submitted", [this.s.storeId, key])
                            .catch(() => true)) {
                        d.submission = null;
                        await this.refreshActiveDraft().catch(() => {});
                    }
                    throw error;
                }
            }
            await this.clearDraft();
            Object.assign(this.s, {tab: "outgoing", selected: result.key});
            this.notification.add(this.statusLabel(result.state), {type: result.state === "refused" ? "warning" : "success"});
            await this.refresh();
            await this.props.onPosted?.();
        });
    }

    centerWindow() {
        this.s.x = Math.round((window.innerWidth - this.s.w) / 2);
        this.s.y = Math.round((window.innerHeight - this.s.h) / 2);
    }

    fitWindow() {
        this.s.w = Math.min(window.innerWidth, Math.max(440, this.s.w));
        this.s.h = Math.min(window.innerHeight, Math.max(320, this.s.h));
        this.s.x = Math.max(0, Math.min(this.s.x, window.innerWidth - this.s.w));
        this.s.y = Math.max(0, Math.min(this.s.y, window.innerHeight - this.s.h));
    }

    loadLayout() {
        try {
            const layout = JSON.parse(browserStorage.getItem(SETTINGS));
            for (const field of ["x", "y", "w", "h"]) {
                if (Number.isFinite(layout?.[field])) {
                    this.s[field] = layout[field];
                }
            }
            if (layout) {
                this.s.collapsed = layout.collapsed === true;
                this.s.maximized = layout.maximized === true;
            }
        } catch {}
        this.fitWindow();
    }

    saveLayout() {
        try {
            const {x, y, w, h, collapsed, maximized} = this.s;
            browserStorage.setItem(SETTINGS, JSON.stringify({x, y, w, h, collapsed, maximized}));
            this.notification.add(_t("Transfer window layout saved."), {type: "success"});
        } catch {
            this.notification.add(_t("Could not save the transfer window layout."), {type: "warning"});
        }
    }

    get windowStyle() {
        const {x, y, w, h, maximized, minimized} = this.s;
        if (maximized && !minimized) {
            return "";
        }
        return `left:${x}px;top:${y}px;width:${w}px;${minimized ? "" : `height:${h}px;`}`;
    }

    beginPointer(event, resize = false) {
        if (this.s.maximized || event.button !== 0 || event.target.closest("button")) {
            return;
        }
        event.preventDefault();
        event.currentTarget.setPointerCapture(event.pointerId);
        this.pointer = {resize, id: event.pointerId, clientX: event.clientX, clientY: event.clientY,
            x: this.s.x, y: this.s.y, w: this.s.w, h: this.s.h};
    }

    movePointer(event) {
        const start = this.pointer;
        if (!start || start.id !== event.pointerId) {
            return;
        }
        const dx = event.clientX - start.clientX;
        const dy = event.clientY - start.clientY;
        if (start.resize) {
            this.s.w = Math.min(window.innerWidth - start.x, start.w + dx);
            this.s.h = Math.min(window.innerHeight - start.y, start.h + dy);
        } else {
            Object.assign(this.s, {x: start.x + dx, y: start.y + dy});
        }
        this.fitWindow();
    }

    endPointer() {
        this.pointer = null;
    }

    async fullscreen() {
        try {
            if (document.fullscreenElement) {
                await document.exitFullscreen();
                this.ownsFullscreen = false;
            } else if (document.documentElement.requestFullscreen) {
                await document.documentElement.requestFullscreen();
                this.ownsFullscreen = true;
                Object.assign(this.s, {maximized: true, minimized: false});
            } else {
                Object.assign(this.s, {maximized: true, minimized: false});
            }
        } catch {
            Object.assign(this.s, {maximized: true, minimized: false});
        }
    }

    toggleMaximize() {
        Object.assign(this.s, {maximized: !this.s.maximized, minimized: false});
    }
}

class TransferWindowAction extends Component {
    static template = "ab_transfer.TransferWindowAction";
    static props = ["*"];
    static components = {TransferWindow};

    setup() {
        this.open = useState({value: true});
    }
}

class TransferWindowLauncher extends Component {
    static template = "ab_transfer.TransferWindowLauncher";
    static props = {storeId: Number, sessionToken: String, onPosted: Function};
    static components = {TransferWindow};

    setup() {
        this.open = useState({value: false});
    }
}

registry.category("actions").add("ab_transfer.pos", TransferWindowAction);
registry.category("services").add("ab_transfer_pos_launcher", {start: () => TransferWindowLauncher});
