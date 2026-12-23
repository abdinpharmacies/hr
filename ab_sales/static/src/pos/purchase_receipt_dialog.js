/** @odoo-module **/
import {browserStorage} from "@ab_widgets/browser_storage";


import {Component, onMounted, onWillDestroy, useEffect, useRef, useState} from "@odoo/owl";
import {browser} from "@web/core/browser/browser";
import {Dialog} from "@web/core/dialog/dialog";
import {deserializeDate, formatDate} from "@web/core/l10n/dates";
import {_t} from "@web/core/l10n/translation";
import {useService} from "@web/core/utils/hooks";
import {formatFloat} from "@web/core/utils/numbers";

const RECEIPT_REFRESH_MS = 10 * 60 * 1000;
const RECEIPT_SOUND_KEY = "ab_sales.purchase_receipt_sound";

export class PendingCountTag extends Component {
    static props = {storeId: Number, sessionToken: String, onReceived: Function};

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.state = useState({access: false, count: null});
        onMounted(() => {
            this.poll();
            this.timer = setInterval(() => this.poll(), RECEIPT_REFRESH_MS);
        });
        onWillDestroy(() => {
            this.destroyed = true;
            clearInterval(this.timer);
            this.countRequest = null;
            this.closeDialog?.();
        });
    }

    get sessionArgs() { return {}; }

    async poll() {
        if (this.pollDialog?.() || this.countRequest) return;
        const request = {};
        this.countRequest = request;
        try {
            const access = await this.orm.call("ab_sales_pos_api", this.constructor.accessMethod, [], {
                store_id: this.props.storeId, ...this.sessionArgs,
            });
            if (this.countRequest !== request) return;
            this.state.access = access;
            if (!access) {
                this.state.count = null;
                this.closeDialog?.();
                return;
            }
            const result = await this.orm.call("ab_sales_pos_api", this.constructor.pendingMethod, [], {
                store_id: this.props.storeId, count_only: true, ...this.sessionArgs,
            });
            if (this.countRequest === request) this.state.count = result.pending_count;
        } catch {
            if (this.countRequest === request) this.state.count = null;
        } finally {
            if (this.countRequest === request) this.countRequest = null;
        }
    }
}

export class PurchaseReceiptTag extends PendingCountTag {
    static template = "ab_sales.PurchaseReceiptTag";
    static pendingMethod = "pos_pending_purchase_receipt";
    static accessMethod = "pos_purchase_receipt_access";

    get sessionArgs() { return {session_token: this.props.sessionToken}; }

    setup() {
        super.setup();
        const button = useRef("receiptButton");
        const sound = useService("mail.sound_effects");
        let lastCount = null;
        useEffect((element, count) => {
            if (!element) {
                lastCount = null;
                return;
            }
            // Compare with the last successful count, including after a connection error.
            if (count == null) return;
            const previous = lastCount;
            lastCount = count;
            if (count <= (previous ?? 0)) return;
            if (previous !== null && !document.hidden && browserStorage.getItem(RECEIPT_SOUND_KEY) === "on") {
                sound.play("new-message", {volume: 0.15});
            }
            if (previous > 0) {
                // Start the next pair immediately when more receipts arrive during the rest period.
                const pulse = element.getAnimations().find(animation => animation.animationName === "ab_sales_online_receipt_pulse");
                if (pulse) pulse.currentTime = 0;
            }
        }, () => [button.el, this.state.count]);
    }

    openReceipts() {
        if (this.closeDialog) return;
        this.countRequest = null;
        const close = this.dialog.add(PurchaseReceiptDialog, {
            storeId: this.props.storeId, getSessionToken: () => this.props.sessionToken,
            onReceived: () => {
                if (!this.destroyed) this.props.onReceived();
            },
            isCurrent: () => this.closeDialog === close,
            onReady: (poll) => { this.pollDialog = poll; },
            onCount: (count) => {
                this.countRequest = null;
                this.state.count = count;
            },
        }, {onClose: () => {
            this.closeDialog = null;
            this.pollDialog = null;
        }});
        this.closeDialog = close;
    }
}

export class PurchaseReceiptTable extends Component {
    static template = "ab_sales.PurchaseReceiptTable";
    static props = {
        receipt: Object,
        invoiceDate: {type: [String, Boolean], optional: true},
        slots: {type: Object, optional: true},
    };

    date(value) {
        return value ? formatDate(deserializeDate(value)) : "—";
    }

    quantity(value) {
        return formatFloat(value, {digits: [16, 6], trailingZeros: false});
    }

    unitPrice(line) {
        // Central quotes the price per reference unit. Use the batch's recorded conversion.
        const price = line.reference_price * line.factor;
        if (!Number.isFinite(line.reference_price) || !(line.factor > 0)) return "—";
        const digits = Math.round(price * 1000) % 10 ? 3 : 2;
        return formatFloat(price, {digits: [16, digits]});
    }

    get totalPieces() {
        return this.props.receipt.lines.reduce((total, line) => total + line.pieces, 0);
    }
}

export class PurchaseReceiptDialog extends Component {
    static template = "ab_sales.PurchaseReceiptDialog";
    static components = {Dialog, PurchaseReceiptTable};
    static props = {
        storeId: Number, getSessionToken: Function, isCurrent: Function, onReceived: Function,
        onReady: Function, onCount: Function, close: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({page: null, busy: true, error: ""});
        this.requestVersion = 0;
        onMounted(() => {
            this.props.onReady(() => {
                if (document.hidden || this.state.error) return false;
                this.checkPending();
                return true;
            });
            this.load("next", 0);
        });
        onWillDestroy(() => { this.requestVersion++; });
    }

    get title() {
        return _t("Purchase receipts");
    }

    get soundEnabled() {
        return browserStorage.getItem(RECEIPT_SOUND_KEY) === "on";
    }

    toggleSound(event) {
        browserStorage.setItem(RECEIPT_SOUND_KEY, event.target.checked ? "on" : "off");
    }

    get receipt() {
        return this.state.page?.receipt;
    }

    fetchPage(direction, cursor) {
        return this.orm.call("ab_sales_pos_api", "pos_pending_purchase_receipt", [], {
            store_id: this.props.storeId, session_token: this.props.getSessionToken(), cursor, direction,
        });
    }

    async checkPending() {
        if (document.hidden || this.state.busy || this.checking || this.state.error || !this.props.isCurrent()) return;
        this.checking = true;
        const version = this.requestVersion;
        const current = this.receipt;
        try {
            const page = await this.fetchPage("refresh", current?.cursor || 0);
            if (version !== this.requestVersion || !this.props.isCurrent()) return;
            this.props.onCount(page.pending_count);
            // Never replace the invoice under the receiver's pointer with a different one.
            if (current && current.key !== page.receipt?.key) {
                this.state.error = _t("This receipt is no longer pending.");
            } else if (current && current.revision !== page.receipt?.revision) {
                this.state.error = _t("The invoice changed. Review the updated lines before approving.");
            } else {
                this.state.page = page;
            }
        } catch (error) {
            if (version === this.requestVersion && this.props.isCurrent()) {
                this.onReadError(error);
                this.state.error = error.data?.message || _t("Could not fetch pending receipts. Try refreshing.");
            }
        } finally {
            this.checking = false;
        }
    }

    async load(direction, cursor) {
        if (!this.props.isCurrent()) return;
        this.requestVersion++;
        this.state.busy = true;
        this.state.error = "";
        try {
            const page = await this.fetchPage(direction, cursor);
            if (!this.props.isCurrent()) return;
            this.props.onCount(page.pending_count);
            this.state.page = page;
        } catch (error) {
            if (!this.props.isCurrent()) return;
            this.onReadError(error);
            this.state.error = error.data?.message || _t("Could not fetch pending receipts. Try refreshing.");
        } finally {
            this.state.busy = false;
        }
    }

    onReadError(error) {
        this.props.onCount(null);
        if (error.data?.name === "odoo.exceptions.AccessError") this.state.page = null;
    }

    navigate(direction) {
        if (!this.state.busy) return this.load(direction, this.receipt?.cursor || 0);
    }

    async approve() {
        const receipt = this.receipt;
        if (!receipt || !this.state.page.can_approve || this.state.busy || this.state.error || !this.props.isCurrent()) return;
        this.requestVersion++;
        this.state.busy = true;
        try {
            const request = {
                store_id: this.props.storeId, session_token: this.props.getSessionToken(),
                receipt_key: receipt.key, revision: receipt.revision,
            };
            const approve = (deliver) => this.orm.call("ab_sales_pos_api", "pos_approve_purchase_receipt", [],
                {...request, deliver});
            let state = await approve(false);
            if (state === "queued") state = await approve(true);
            const received = state === "received" || state === "already_received";
            if (received) this.props.onReceived();
            if (!this.props.isCurrent()) return;
            const message = {
                received: _t("Receipt approved."),
                already_received: _t("This receipt has already been approved."),
                queued: _t("Receipt queued for Central confirmation."),
                changed: _t("The invoice changed. Review the updated lines before approving."),
                unavailable: _t("This receipt is no longer pending."),
            }[state];
            this.notification.add(message, {type: received ? "success" : "warning"});
            await this.load(state === "changed" ? "refresh" : "next", receipt.cursor);
        } catch (error) {
            if (error.data?.name === "odoo.exceptions.AccessError") this.state.page = null;
            this.state.error = error.data?.message || _t("Approval could not be confirmed. Refresh before trying again.");
        } finally {
            this.state.busy = false;
        }
    }
}
