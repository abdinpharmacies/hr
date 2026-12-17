/** @odoo-module **/

import {Component, onWillStart, useState} from "@odoo/owl";
import {useService} from "@web/core/utils/hooks";
import {deserializeDate, formatDate} from "@web/core/l10n/dates";
import {_t} from "@web/core/l10n/translation";

export class InventoryPendingStock extends Component {
    static template = "ab_inventory.PendingStock";
    static props = {
        storeId: {type: Number, optional: true},
        onPosted: {type: Function, optional: true},
        showInventory: {type: Boolean, optional: true},
    };

    setup() {
        this.notification = useService("notification");
        this.s = useState({stores: [], activeStore: 0, groups: [], busy: false, error: "", inventoryReceipt: null});
        onWillStart(() => this.run(async () => {
            this.s.stores = this.props.storeId ? [{id: this.props.storeId, name: ""}] : await this.loadStores();
            this.s.activeStore = this.props.storeId || 0;
            await this.refresh();
            this.afterInitialLoad();
        }));
    }

    afterInitialLoad() {}

    resetSelections() {
        this.s.inventoryReceipt = null;
    }

    pageKinds() {
        return this.props.showInventory !== false ? ["inventory"] : [];
    }

    date(value) {
        return value ? formatDate(deserializeDate(value)) : "—";
    }

    errorMessage(error) {
        return error?.data?.message || error?.message || _t("Could not load pending stock.");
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
            this.s.error = this.errorMessage(error);
        } finally {
            this.s.busy = false;
        }
    }

    async refresh() {
        this.resetSelections();
        const stores = this.s.stores.filter((store) => !this.s.activeStore || store.id === this.s.activeStore);
        const kinds = this.pageKinds();
        const groups = [];
        for (const store of stores) {
            const results = await Promise.allSettled(kinds.map((kind) => this.fetchPage(store.id, kind)));
            const pages = Object.fromEntries(kinds.map((kind, index) => {
                const result = results[index];
                return [kind, result.status === "fulfilled" ? result.value : {error: this.errorMessage(result.reason)}];
            }));
            groups.push({store, pages});
        }
        this.s.groups = groups;
    }

    changeStore(event) {
        return this.run(async () => {
            this.s.activeStore = Number(event.target.value);
            await this.refresh();
        });
    }

    receiveInventory(store, header) {
        return this.run(async () => {
            const {state} = await this.submitInventory(store, header);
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
}
