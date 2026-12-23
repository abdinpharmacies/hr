/** @odoo-module **/
import {browserStorage} from "@ab_widgets/browser_storage";


import {Component, onWillDestroy, onWillStart, useExternalListener, useState} from "@odoo/owl";
import {browser} from "@web/core/browser/browser";
import {Dialog} from "@web/core/dialog/dialog";
import {_t} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";
import {formatFloat} from "@web/core/utils/numbers";
import {useDebounced} from "@web/core/utils/timing";
import {useService} from "@web/core/utils/hooks";
import {ABMany2one} from "@ab_widgets/ab_many2one";
import {PendingTransferReceipt} from "./pending_stock";
import {printTransferSlip} from "./transfer_slip";
import {stockMoveReasonLabel, stockMoveReasons} from "./stock_move_reason";

const TRANSFER = "ab_transfer_header";
const RECEIPT = "ab_transfer_pending_receipt";
const SETTINGS = "ab_transfer.window.layout.v2";

class ReceiptPicker extends Component {
    static template = "ab_transfer.ReceiptPicker";
    static components = {Dialog};
    static props = {call: Function, storeId: Number, usedBatches: Array, onAdd: Function, close: Function};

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
        this.s = useState({
            stores: [], storeId: 0, rights: {}, outgoing: [], receipts: [], next: 0,
            history: [], historyNext: 0, tab: "outgoing", selected: null, draft: null,
            reservationAvailable: false, legacyMoveReason: "",
            confirmation: "", receiptReturn: null, storeName: "", operator: "", showCost: false, destinations: [],
            products: [], query: "", searching: false, searchError: "",
            busy: false, error: "", available: true, minimized: false, maximized: true, collapsed: true,
            x: 0, y: 0, w: 1150, h: 720,
        });
        this.centerWindow();
        this.loadLayout();
        this.searchCatalog = useDebounced(this.loadCatalog, 220);
        this.catalogRequest = 0;
        useExternalListener(window, "resize", () => this.fitWindow());
        onWillDestroy(() => {
            this.closeReceiptPicker?.();
            if (this.ownsFullscreen && document.fullscreenElement === document.documentElement) {
                document.exitFullscreen().catch(() => {});
            }
        });
        onWillStart(() => this.run(async () => {
            this.s.stores = this.props.storeId ? [{id: this.props.storeId, name: ""}]
                : await this.call(TRANSFER, "pending_stock_stores", []);
            if (this.s.stores.length) {
                await this.loadStore(this.s.stores[0].id, this.props.openOutgoing);
                if (this.props.prefill && this.s.rights.dispatch) {
                    this.applyPrefill();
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
        Object.assign(this.s, {storeId, rights: {}, selected: null, draft: null, receipts: [], outgoing: [],
            next: 0, history: [], historyNext: 0, available: true, reservationAvailable: false,
            products: [], destinations: [], query: "", legacyMoveReason: ""});
        const {store, rights, operator, show_cost} = await this.call(RECEIPT, "desk_access", [storeId]);
        this.s.rights = rights;
        this.s.storeName = store.name;
        this.s.operator = operator;
        this.s.showCost = show_cost;
        this.s.receiptReturn = null;
        if (rights.dispatch) {
            this.initDraft();
        }
        this.s.tab = openOutgoing ? "outgoing" : (rights.dispatch ? "editor" : "receipts");
        if (!rights.dispatch) {
            await this.refresh();
        } else {
            const responses = await Promise.allSettled([this.refresh(), this.loadDestinations(), this.loadCatalog()]);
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

    openDraftRecord(row) {
        this.s.tab = "outgoing";
        this.select(row);
    }

    discardDraft() {
        Object.assign(this.s, {draft: null, tab: "outgoing"});
    }

    get selected() {
        return this.rows.find((row) => row.key === this.s.selected);
    }

    get rows() {
        return {editor: [], return: [], outgoing: this.s.outgoing, receipts: this.s.receipts, history: this.s.history}[this.s.tab];
    }

    get savedDrafts() {
        return this.s.outgoing.filter((row) => row.status === "draft" || row.retry === "dispatch");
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
        this.s.draft ||= {mode: "transfer", to: false, transport: "delivery", delivery: "", description: "",
            stockMoveReason: "", lines: []};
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
            lines: lines.map((line, index) => ({...line, uid: index + 1}))});
    }

    newDraft() {
        return this.run(async () => {
            this.initDraft();
            if (!this.s.destinations.length) {
                await this.loadDestinations();
            }
        });
    }

    openReceiptPicker() {
        if (this.s.busy || this.closeReceiptPicker || !this.s.rights.dispatch || this.s.draft?.reservationAttempt) {
            return;
        }
        this.initDraft();
        const draft = this.s.draft;
        this.closeReceiptPicker = this.dialog.add(ReceiptPicker, {
            call: (method, args) => this.call(TRANSFER, method, args),
            storeId: this.s.storeId,
            usedBatches: draft.lines.map((line) => line.batch),
            onAdd: (lines) => {
                if (this.s.draft !== draft) {
                    return;
                }
                const used = new Set(draft.lines.map((line) => line.batch));
                for (const line of lines) {
                    if (!used.has(line.batch)) {
                        used.add(line.batch);
                        draft.lines.push({
                            ...this.returnLine({...line, maximum: Math.min(line.maximum, line.available)}),
                            uid: (this.lineSerial = (this.lineSerial || 0) + 1),
                            product: {product: line.product, batches: []},
                            batch: line.batch, available: line.available, expiry: line.expiry,
                            price: line.price, cost: line.cost, pieces: 0, receiptLine: line.id,
                            receiptId: line.receiptId, receiptNumber: line.receiptNumber,
                        });
                    }
                }
            },
        }, {onClose: () => { this.closeReceiptPicker = null; }});
    }

    setDraftMode(mode) {
        return this.run(async () => {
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
            if (draft.mode !== "reservation" || !this.s.reservationAvailable) {
                return;
            }
            if (!draft.reservationAttempt) {
                const lines = draft.lines.map((line) => ({batch: line.batch, pieces: this.returnPieces(line),
                    receipt: line.receiptId || false, move: line.receiptLine || false, available: line.available}))
                    .filter((line) => line.pieces !== 0);
                if (!lines.length || lines.some(({pieces, available}) => pieces > available)) {
                    throw new Error(_t("Choose a batch once and enter an available quantity in whole pieces."));
                }
                draft.reservationAttempt = {key: window.crypto.randomUUID(),
                    lines: lines.map(({batch, pieces, receipt, move}) => ({batch, pieces, receipt, move})),
                    description: draft.description};
            }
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
            this.s.draft = null;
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

    returnLine(row, previous = null) {
        const line = {...row, units: row.units || [], unitId: row.default_unit_id || false, quantity: 0, unitMessage: ""};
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
        if (this.s.busy) {
            return;
        }
        this.s.draft.to = this.s.destinations.find((destination) => destination.id === value?.id) || false;
    }

    searchInput(event) {
        this.s.query = event.target.value;
        this.searchCatalog();
    }

    findStock(event) {
        event.preventDefault();
        return this.loadCatalog();
    }

    async loadCatalog() {
        const {storeId, query} = this.s;
        const request = ++this.catalogRequest;
        this.s.searching = true;
        this.s.searchError = "";
        try {
            const products = await this.call(RECEIPT, "desk_catalog", [storeId, query.trim()]);
            if (this.catalogRequest === request && storeId === this.s.storeId && query === this.s.query) {
                this.s.products = products;
            }
        } catch (error) {
            if (this.catalogRequest === request) {
                this.s.products = [];
                this.s.searchError = error.data?.message || error.message || _t("Could not load transfers.");
            }
        } finally {
            if (this.catalogRequest === request) {
                this.s.searching = false;
            }
        }
    }

    batchesFor(product, line = null) {
        const used = new Set(this.s.draft.lines.filter((other) => other.uid !== line?.uid).map((other) => other.batch));
        return product.batches.filter((batch) => !used.has(batch.batch));
    }

    addProduct(product) {
        const item = this.batchesFor(product)[0];
        if (item && !this.s.busy && !this.s.draft.reservationAttempt) {
            this.s.draft.lines.push({...this.returnLine({...item, maximum: item.pieces}),
                uid: (this.lineSerial = (this.lineSerial || 0) + 1), product,
                batch: item.batch, available: item.pieces, expiry: item.expiry, price: item.price,
                cost: item.cost, pieces: 1});
            this.s.error = "";
        }
    }

    changeBatch(line, value) {
        const batch = this.batchesFor(line.product, line).find((item) => item.batch === Number(value));
        if (batch) {
            const pieces = Number(line.pieces) || 1;
            Object.assign(line, this.returnLine({...batch, maximum: batch.pieces}),
                {batch: batch.batch, available: batch.pieces, expiry: batch.expiry,
                    price: batch.price, cost: batch.cost});
            line.pieces = Math.min(pieces, batch.pieces);
        }
    }

    get totals() {
        return this.s.draft.lines.reduce((totals, line) => {
            const pieces = this.s.draft.mode === "reservation"
                ? (Number(line.quantity) || 0) * (this.returnUnit(line)?.pieces_per_unit || 0)
                : Number(line.pieces) || 0;
            totals.pieces += pieces;
            totals.sale += pieces * line.price;
            totals.cost += pieces * (line.cost || 0);
            return totals;
        }, {pieces: 0, sale: 0, cost: 0});
    }

    money(amount) {
        return formatFloat(amount, {digits: [16, 2]});
    }

    saveDraft(submit = false) {
        return this.run(async () => {
            const d = this.s.draft;
            if (d.mode !== "transfer" || !d.to || !d.stockMoveReason || d.reservationAttempt) {
                return;
            }
            const lines = d.lines.filter((line) => !(line.receiptLine && Number(line.pieces) === 0))
                .map(({batch, pieces, available}) => ({batch, pieces: Number(pieces), available}));
            if (!lines.length || lines.some(({pieces, available}) => !Number.isInteger(pieces)
                || pieces < 1 || pieces > available)) {
                throw new Error(_t("Choose a batch once and enter an available quantity in whole pieces."));
            }
            const args = [this.s.storeId, d.to.code, lines.map(({batch, pieces}) => ({batch, pieces})),
                d.description, d.transport];
            const options = {delivery_name: d.delivery, stock_move_reason: d.stockMoveReason};
            const saved = d.fromPrefill
                ? await this.props.savePrefill(args, options)
                : await this.call(TRANSFER, "create_transfer_draft", args, options);
            this.s.draft = null;
            this.s.tab = "outgoing";
            this.s.selected = saved.key;
            if (submit) {
                try {
                    await this.post(saved, "dispatch");
                } catch (error) {
                    try {
                        await this.refresh();
                    } catch {
                        // The saved draft remains available by reference when Central recovers.
                    }
                    throw error;
                }
                return;
            }
            this.notification.add(_t("Transfer draft saved."), {type: "success"});
            await this.refresh();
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
