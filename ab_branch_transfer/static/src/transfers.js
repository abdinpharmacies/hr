/** @odoo-module **/

import {Component, onWillStart, onWillUpdateProps, status, useState} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {useOwnedDialogs, useService} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";
import {Dialog} from "@web/core/dialog/dialog";
import {AutoComplete} from "@web/core/autocomplete/autocomplete";
import {session} from "@web/session";
import {user} from "@web/core/user";
import {uuid} from "@web/core/utils/strings";

class TransferDialog extends Component {
    static template = "ab_branch_transfer.Dialog";
    static components = {Dialog, AutoComplete};
    static props = {storeId: Number, storeName: String, employeeId: Number, sessionToken: String, close: Function};

    get title() { return _t("Transfers"); }

    setup() {
        this.orm = useService("orm");
        this.s = useState({home: null, tab: "requests", rows: [], more: false,
            doc: null, form: "", lines: [], product: null, unit: 0,
            batches: [], batch: 0, peer: 0, quantity: "", requestLine: 0, receive: {}, pending: null,
            busy: false, error: ""});
        this.storageKey = JSON.stringify(["ab_branch_transfer", session.db, user.userId, this.props.employeeId, this.props.storeId]);
        onWillStart(() => this.run(async () => {
            const pending = sessionStorage.getItem(this.storageKey);
            if (pending) this.s.pending = JSON.parse(pending);
            await this.refresh();
        }));
    }

    async run(fn) {
        if (this.s.busy) return;
        this.s.busy = true;
        this.s.error = "";
        try { await fn(); }
        catch (e) {
            if (e.data?.name === "odoo.exceptions.AccessError") {
                Object.assign(this.s, {home: null, rows: [], doc: null, form: ""});
            }
            this.s.error = e.data?.message || e.message || _t("Central is unavailable.");
        }
        finally { this.s.busy = false; }
    }

    call(action, data = {}, key = null) {
        return this.orm.call("ab_branch_transfer_api", "call_transfer", [this.props.storeId, action, data, key, this.props.sessionToken]);
    }

    async refresh() {
        Object.assign(this.s, {home: null, doc: null, form: "", rows: [], more: false});
        this.s.home = await this.call("home");
        await this.list(this.s.tab);
    }

    async list(tab, more = false) {
        Object.assign(this.s, {tab, doc: null, form: ""});
        if (!more) Object.assign(this.s, {rows: [], more: false});
        const result = await this.call("list", {tab, before: more ? this.s.rows.at(-1).id : 0});
        this.s.rows = more ? [...this.s.rows, ...result.rows] : result.rows;
        this.s.more = result.more;
    }

    async back() {
        if (this.s.pending) return;
        await this.list(this.s.tab);
    }

    async detail(id) {
        this.s.doc = await this.call("detail", {id});
        Object.assign(this.s, {form: "", receive: {}});
    }

    role(name) { return this.s.home?.roles.includes(name); }
    label(key) {
        return {request: _t("Request"), shipment: _t("Shipment"), receive: _t("Receive"),
            dispatch: _t("Dispatch"), cancel: _t("Cancel"), decline: _t("Decline"),
            open: _t("Open"), complete: _t("Complete"), cancelled: _t("Cancelled"),
            declined: _t("Declined")}[key];
    }

    start(form, linked = false) {
        if (!linked) this.s.doc = null;
        Object.assign(this.s, {form, lines: [], product: null, unit: 0,
            peer: 0, requestLine: 0, batches: [], batch: 0, quantity: "", receive: {}});
    }

    get productSources() {
        return [{options: term => this.productOptions(term), placeholder: _t("Searching products…")}];
    }

    async productOptions(term) {
        try {
            const products = await this.call("products", {term});
            if (!products.length) return [{label: _t("No matching products.")}];
            return products.map(product => ({
                label: product.name,
                onSelect: () => this.run(() => this.selectProduct(product)),
            }));
        } catch (error) {
            return [{label: error.data?.message || error.message || _t("Central is unavailable.")}];
        }
    }

    selectRequestLine(value) {
        const line = this.s.doc.lines.find(l => l.id === Number(value));
        this.s.requestLine = line?.id || 0;
        return this.selectProduct(line && {id: line.product_id, name: line.product,
            default_unit: line.unit_id, units: [{id: line.unit_id, name: line.unit}]});
    }

    async selectProduct(product) {
        Object.assign(this.s, {product, unit: product?.default_unit || 0, quantity: "", batch: 0, batches: []});
        if (product && this.s.form === "dispatch") {
            this.s.batches = await this.call("batches", {product: product.id});
        }
    }

    addLine() {
        const s = this.s;
        const unit = s.product?.units.find(u => u.id === Number(s.unit));
        const qty = Number(s.quantity);
        if (!unit || !Number.isFinite(qty) || qty <= 0 || (s.form === "dispatch" && !Number(s.batch))) return;
        s.lines.push({name: s.product.name, unitName: unit.name, values: {product: s.product.id, unit: unit.id,
            qty, batch: Number(s.batch), request_line: s.requestLine}});
        s.quantity = "";
    }

    async confirm() {
        const s = this.s;
        if (!s.pending) {
            const data = s.doc ? {id: s.doc.id, revision: s.doc.revision} : {peer: Number(s.peer)};
            if (s.form === "receive") {
                if (Object.values(s.receive).some(v => !Number.isInteger(Number(v)) || Number(v) < 0)) {
                    throw new Error(_t("Enter whole, nonnegative receipt quantities."));
                }
                data.lines = Object.entries(s.receive).filter(([,v]) => Number(v)>0)
                    .map(([id,v]) => ({line: Number(id), physical: Number(v)}));
            } else if (["request","dispatch"].includes(s.form)) {
                data.lines = s.lines.map(l => ({...l.values}));
            }
            const pending = {action: s.form, key: uuid() + uuid(), data};
            sessionStorage.setItem(this.storageKey, JSON.stringify(pending));
            s.pending = pending;
        }
        const {action,data,key} = s.pending;
        let result;
        try { result = await this.call(action, data, key); }
        catch (e) {
            if (e.data?.name === "odoo.exceptions.ValidationError") {
                sessionStorage.removeItem(this.storageKey);
                s.pending = null;
            }
            throw e;
        }
        sessionStorage.removeItem(this.storageKey);
        s.pending = null;
        s.form = "";
        await this.detail(result.id);
    }
}

class TransferLauncher extends Component {
    static template = "ab_branch_transfer.Launcher";
    static props = {billStoreId: Number, session: Object, changeStore: Function};

    setup() {
        this.addDialog = useOwnedDialogs();
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.opening = false;
        this.activeDialog = null;
        onWillUpdateProps(({billStoreId, session}) => {
            if (this.activeDialog && this.activeDialog.storeId !== (billStoreId || session.store.id)) {
                this.activeDialog.close();
            }
        });
    }

    async storeWithoutBill() {
        const {session} = this.props;
        const options = await this.orm.call("ab_sales_pos_api", "pos_draft_store_options", [], {
            pos_hr_session_token: session.token,
        });
        return options.stores.find(store => store.id === session.store.id)?.id || options.default_store_id;
    }

    isCurrentStore(storeId) {
        return status(this) === "mounted" && (!this.props.billStoreId || this.props.billStoreId === storeId);
    }

    async open() {
        if (this.opening || this.activeDialog) return;
        this.opening = true;
        try {
            const storeId = this.props.billStoreId || await this.storeWithoutBill();
            if (!this.isCurrentStore(storeId)) return;
            if (!storeId) throw new Error(_t("No POS store is available for this employee."));
            const session = await this.props.changeStore(storeId);
            if (!this.isCurrentStore(storeId) || session?.state !== "active" || session.store.id !== storeId) return;
            const close = this.addDialog(TransferDialog, {
                storeId, storeName: session.store.name, employeeId: session.employee.id, sessionToken: session.token,
            }, {onClose: () => { this.activeDialog = null; }});
            this.activeDialog = {storeId, close};
        } catch (error) {
            if (status(this) === "mounted") {
                this.notification.add(error.data?.message || error.message, {type: "warning"});
            }
        } finally {
            this.opening = false;
        }
    }
}

// Expose the module-owned component to the inherited template without replacing the POS action.
registry.category("services").add("ab_branch_transfer_launcher", {start: () => TransferLauncher});
