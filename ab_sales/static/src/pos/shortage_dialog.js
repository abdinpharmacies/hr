/** @odoo-module **/

import {Component, onMounted, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {_t} from "@web/core/l10n/translation";
import {useService} from "@web/core/utils/hooks";
import {PendingCountTag} from "./purchase_receipt_dialog";

export class ShortageTag extends PendingCountTag {
    static template = "ab_sales.ShortageTag";
    static accessMethod = "pos_shortage_access";
    static pendingMethod = "pos_pending_shortage";

    openShortages() {
        if (this.closeDialog) return;
        const close = this.dialog.add(ShortageDialog, {
            storeId: this.props.storeId,
            onCount: count => {
                this.countRequest = null;
                this.state.count = count;
            },
            onIssued: this.props.onReceived,
            recovery: this.recovery || false,
            remember: recovery => { this.recovery = recovery; },
        }, {onClose: () => { this.closeDialog = null; }});
        this.closeDialog = close;
    }
}

class ShortageDialog extends Component {
    static template = "ab_sales.ShortageDialog";
    static components = {Dialog};
    static props = {storeId: Number, onCount: Function, onIssued: Function, recovery: [Object, Boolean], remember: Function, close: Function};

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({page: null, busy: false, error: "", source: "", quantity: "", note: "", pending: null});
        onMounted(async () => {
            const saved = this.props.recovery;
            if (!saved) return this.load("next");
            Object.assign(this.state, saved, {busy: true});
            try {
                if (await this.status(saved.pending) === "issued") {
                    this.props.remember(false);
                    this.state.pending = null;
                    this.props.onIssued();
                }
            } catch (error) {
                this.state.error = error.data?.message || _t("Check confirmation before retrying.");
            } finally {
                this.state.busy = false;
            }
            if (!this.state.pending) await this.load("refresh");
        });
    }

    get title() { return _t("Sold Without Stock"); }
    get row() { return this.state.page?.shortage; }
    get selectedBatch() { return this.row?.batches.find(batch => batch.id === Number(this.state.source)); }

    call(method, args) {
        return this.orm.call("ab_sales_pos_api", method, [], {store_id: this.props.storeId, ...args});
    }

    async load(direction) {
        if (this.state.busy || this.state.pending) return;
        this.state.busy = true;
        const cursor = this.row?.id || 0;
        try {
            const page = await this.call("pos_pending_shortage", {cursor, direction});
            Object.assign(this.state, {page, source: "", quantity: "", note: "", error: ""});
            if (page.pending && page.can_confirm) {
                const {actor, ...pending} = page.pending;
                Object.assign(this.state, {pending, source: String(pending.source_id),
                    quantity: String(pending.quantity), note: pending.note});
            }
            this.props.onCount(page.pending_count);
        } catch (error) {
            this.state.page = null;
            this.state.error = error.data?.message || _t("Could not load shortages.");
        } finally {
            this.state.busy = false;
        }
    }

    status(request) {
        return this.call("pos_shortage_confirmation", {
            shortage_id: request.shortage_id, request_id: request.request_id,
        });
    }

    async confirm() {
        if (this.state.busy) return;
        const checking = Boolean(this.state.pending);
        const request = this.state.pending || {
            shortage_id: this.row.id, request_id: this.state.page.request_id, revision: this.row.revision,
            source_id: Number(this.state.source), quantity: Number(this.state.quantity), note: this.state.note.trim(),
        };
        this.state.pending = request;
        const {page, source, quantity, note} = this.state;
        this.props.remember({page, source, quantity, note, pending: request});
        this.state.busy = true;
        this.state.error = "";
        let result;
        try {
            if (checking) {
                const state = await this.status(request);
                if (state === "issued") result = {state};
            }
            if (!result && !checking && this.state.page.local) {
                try {
                    await this.call("pos_prepare_local_shortage", request);
                } catch (error) {
                    this.state.pending = null;
                    this.props.remember(false);
                    this.state.busy = false;
                    await this.load("refresh");
                    throw error;
                }
            }
            if (!result) result = await this.call("pos_confirm_shortage", request);
            this.state.pending = null;
            this.props.remember(false);
        } catch (error) {
            this.state.error = error.data?.message || _t("Check confirmation before retrying.");
            return;
        } finally {
            this.state.busy = false;
        }
        if (result.state === "issued") {
            this.notification.add(_t("Stock issue confirmed."), {type: "success"});
            this.props.onIssued();
        } else {
            this.notification.add(result.message || _t("The shortage changed. Review it again."), {type: "warning"});
        }
        await this.load("refresh");
    }
}
