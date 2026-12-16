/** @odoo-module **/

import {Component, onWillStart, reactive, useState} from "@odoo/owl";
import {browser} from "@web/core/browser/browser";
import {Dialog} from "@web/core/dialog/dialog";
import {_t} from "@web/core/l10n/translation";
import {useService} from "@web/core/utils/hooks";
import {registry} from "@web/core/registry";
import {user} from "@web/core/user";
import {session} from "@web/session";
import {TransferWindow} from "@ab_transfer/transfer_window";

const MODEL = "ab_transfer_header";
const validPieces = (qty) => Number.isInteger(qty) && qty > 0 && qty < 2 ** 31;

function cartKey(scope) {
    return JSON.stringify(["ab_transfer_requests", session.db, user.userId, scope.employee.id, scope.store.id]);
}

class StockRequestRow extends Component {
    static template = "ab_transfer_requests.StockRequestRow";
    static props = {scope: Object, row: Object, code: String, name: String};

    setup() {
        this.service = useService("ab_transfer_requests");
        this.notification = useService("notification");
        this.cart = useState(this.service.cart(this.props.scope));
        this.state = useState({pieces: "", eligible: false});
        onWillStart(async () => {
            if (!this.props.row.current) {
                try {
                    const suppliers = await this.service.suppliers(this.props.scope);
                    this.state.eligible = suppliers.has(this.props.row.code);
                } catch {
                    this.state.eligible = false;
                }
            }
        });
    }

    get canAdd() {
        return this.state.eligible && validPieces(Number(this.state.pieces)) && !this.cart.pending;
    }

    add() {
        if (!this.canAdd) return;
        const {scope, row, code, name} = this.props;
        try {
            this.service.add(scope, row, code, name, Number(this.state.pieces));
            this.state.pieces = "";
            this.notification.add(_t("Added to transfer request cart."), {type: "success"});
        } catch (error) {
            this.notification.add(error.message, {type: "warning"});
        }
    }
}

class IncomingRequests extends Component {
    static template = "ab_transfer_requests.IncomingRequests";
    static components = {Dialog};
    static props = {scope: Object, onProceed: Function, close: Function};

    setup() {
        this.service = useService("ab_transfer_requests");
        this.state = useState({rows: [], next: 0, request: null, quantities: {}, busy: false, error: ""});
        onWillStart(() => this.load());
    }

    get title() { return _t("Transfer Requests"); }

    async run(task) {
        if (this.state.busy) return;
        Object.assign(this.state, {busy: true, error: ""});
        try {
            await task();
        } catch (error) {
            this.state.error = error.data?.message || error.message || _t("Could not load transfer requests.");
        } finally {
            this.state.busy = false;
        }
    }

    load(more = false) {
        return this.run(async () => {
            const {rows, next} = await this.service.call(this.props.scope, "list_transfer_requests",
                [more ? this.state.next : 0]);
            Object.assign(this.state, {rows: more ? [...this.state.rows, ...rows] : rows, next, request: null});
        });
    }

    open(row) {
        return this.run(async () => {
            const request = await this.service.call(this.props.scope, "inspect_transfer_request", [row.key]);
            Object.assign(this.state, {request, quantities: {}});
        });
    }

    maximum(line) {
        return Math.min(line.pieces, line.available);
    }

    get canProceed() {
        if (!this.state.request) return false;
        const lines = this.state.request.lines;
        const units = (line) => Number(this.state.quantities[line.product] || 0);
        return lines.some((line) => units(line) > 0) && lines.every((line) => {
            const count = units(line);
            return count === 0 || (validPieces(count) && count <= this.maximum(line));
        });
    }

    proceed() {
        return this.run(async () => {
            if (!this.canProceed) return;
            const {key, lines} = this.state.request;
            const selected = lines.map((line) => ({product: line.product,
                pieces: Number(this.state.quantities[line.product] || 0)})).filter((line) => line.pieces > 0);
            const prefill = await this.service.call(this.props.scope, "prepare_transfer_request", [key, selected]);
            this.props.onProceed(key, prefill);
            this.props.close();
        });
    }
}

class RequestControls extends Component {
    static template = "ab_transfer_requests.Controls";
    static components = {TransferWindow};
    static props = {scope: Object, onPosted: Function};

    setup() {
        this.service = useService("ab_transfer_requests");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.cart = useState(this.service.cart(this.props.scope));
        this.state = useState({cartOpen: false, review: null, error: ""});
    }

    get count() {
        return this.cart.groups.reduce((total, group) => total + group.lines.length, 0);
    }

    get canSend() {
        return !this.cart.sending && (Boolean(this.cart.pending) || (this.count > 0 &&
            this.cart.groups.every((group) => this.canSendGroup(group))));
    }

    isGroupRetry(group) {
        return this.cart.pending?.length === 1 && this.cart.pending[0].supplier === group.code;
    }

    canSendGroup(group) {
        if (this.cart.sending) return false;
        if (this.cart.pending) return this.isGroupRetry(group);
        return group.lines.length > 0 && group.lines.every((line) => validPieces(Number(line.pieces)));
    }

    toggleCart() {
        this.state.cartOpen = !this.state.cartOpen;
    }

    edit(line, value) {
        line.pieces = value;
        this.saveCart();
    }

    remove(group, line) {
        group.lines = group.lines.filter((item) => item.product !== line.product);
        this.cart.groups = this.cart.groups.filter((item) => item.lines.length);
        this.saveCart();
    }

    saveCart() {
        try {
            this.service.persist(this.props.scope, this.cart);
            this.state.error = "";
        } catch (error) {
            this.state.error = error.message;
        }
    }

    async submit(group = null) {
        if (group ? !this.canSendGroup(group) : !this.canSend) return;
        this.state.error = "";
        try {
            await this.service.submit(this.props.scope, this.cart, group);
            this.notification.add(group ? _t("Transfer request sent.") : _t("Transfer requests sent."),
                {type: "success"});
            if (!group) this.state.cartOpen = false;
        } catch (error) {
            this.state.error = error.data?.message || error.message || _t("Could not send transfer requests.");
        }
    }

    incoming() {
        this.dialog.add(IncomingRequests, {
            scope: this.props.scope,
            onProceed: (key, prefill) => { this.state.review = {key, prefill}; },
        });
    }

    savePrefill(args, options) {
        return this.service.savePrefill(this.props.scope, this.state.review.key, args, options);
    }
}

registry.category("services").add("ab_transfer_requests", {
    dependencies: ["orm"],
    start(env, {orm}) {
        const carts = new Map();
        const supplierQueries = new Map();
        const call = (scope, method, args = []) => orm.call(MODEL, method, [scope.store.id, ...args], {
            session_token: scope.token,
        });

        function cart(scope) {
            const key = cartKey(scope);
            if (!carts.has(key)) {
                let saved;
                try {
                    saved = JSON.parse(browser.sessionStorage.getItem(key));
                } catch {
                    saved = null;
                }
                carts.set(key, reactive({groups: saved?.groups || [], pending: saved?.pending || null, sending: false}));
            }
            return carts.get(key);
        }

        function persist(scope, draft) {
            try {
                browser.sessionStorage.setItem(cartKey(scope), JSON.stringify({groups: draft.groups, pending: draft.pending}));
            } catch {
                throw new Error(_t("The transfer request cart could not be saved in this browser tab."));
            }
        }

        async function submit(scope, draft, group = null) {
            const isRetry = Boolean(draft.pending);
            if (draft.sending || (isRetry && group &&
                    (draft.pending.length !== 1 || draft.pending[0].supplier !== group.code))) return;
            const selected = group ? [group] : draft.groups;
            draft.pending ||= selected.map((entry) => ({key: window.crypto.randomUUID(), supplier: entry.code,
                lines: entry.lines.map((line) => ({product: line.product, pieces: Number(line.pieces)}))}));
            try {
                persist(scope, draft);
            } catch (error) {
                if (!isRetry) draft.pending = null;
                throw error;
            }
            draft.sending = true;
            try {
                const result = await call(scope, "send_transfer_requests", [draft.pending]);
                const expected = new Set(draft.pending.map(({key}) => key));
                if (!Array.isArray(result?.keys) || result.keys.length !== expected.size
                        || !result.keys.every((key) => expected.delete(key))) {
                    throw new Error(_t("Central did not confirm the transfer requests. Retry the original cart."));
                }
                const sentSuppliers = new Set(draft.pending.map(({supplier}) => supplier));
                const remaining = draft.groups.filter((entry) => !sentSuppliers.has(entry.code));
                persist(scope, {groups: remaining, pending: null});
                Object.assign(draft, {groups: remaining, pending: null});
            } catch (error) {
                if (!isRetry && ["odoo.exceptions.ValidationError", "odoo.exceptions.AccessError"].includes(error.data?.name)) {
                    draft.pending = null;
                    persist(scope, draft);
                }
                throw error;
            } finally {
                draft.sending = false;
            }
        }

        function add(scope, row, product, name, pieces) {
            const draft = cart(scope);
            if (draft.pending) return;
            let group = draft.groups.find((entry) => entry.code === row.code);
            if (!group) {
                if (draft.groups.length >= 100) throw new Error(_t("A cart can contain up to 100 supplying branches."));
                draft.groups.push({code: row.code, name: row.name, lines: []});
                group = draft.groups.at(-1);
            }
            const existing = group.lines.find((entry) => entry.product === product);
            if (existing) {
                const total = Number(existing.pieces) + pieces;
                if (!validPieces(total)) throw new Error(_t("Enter a valid quantity in whole pieces."));
                existing.pieces = total;
            } else {
                if (group.lines.length >= 100) throw new Error(_t("A branch request can contain up to 100 items."));
                group.lines.push({product, name, pieces});
            }
            persist(scope, draft);
        }

        function suppliers(scope) {
            const key = JSON.stringify([cartKey(scope), scope.token]);
            const cached = supplierQueries.get(key);
            if (cached && cached.expires > Date.now()) return cached.promise;
            const promise = call(scope, "request_suppliers").then(({rows}) => new Set(rows.map((row) => row.code)));
            supplierQueries.set(key, {promise, expires: Date.now() + 60000});
            return promise;
        }

        return {StockRequestRow, RequestControls, call, cart, persist, submit, add, suppliers,
            savePrefill: (scope, key, args, options) => orm.call(MODEL, "create_transfer_draft", args, {
                ...options, session_token: scope.token, request_key: key,
            })};
    },
});
