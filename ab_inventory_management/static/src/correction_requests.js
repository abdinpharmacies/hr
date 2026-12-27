/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

class CorrectionRequests extends Component {
    static template = "ab_inventory_management.CorrectionRequests";
    static components = { Dialog };
    static props = { storeId: Number, sessionToken: String, onPosted: Function, close: Function };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ rows: [], busy: false, synced: true, error: "" });
        this.title = _t("Correction Requests");
        onWillStart(() => this.refresh());
    }

    call(method, args = []) {
        return this.orm.call("ab_transfer_header", method, [this.props.storeId, ...args], {
            session_token: this.props.sessionToken,
        });
    }

    async run(operation) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        this.state.error = "";
        try {
            await operation();
        } catch (error) {
            this.state.error = error.data?.message || _t("The correction request could not be updated.");
        } finally {
            this.state.busy = false;
        }
    }

    async load() {
        const result = await this.call("inventory_management_correction_requests");
        this.state.synced = result.synced;
        if (result.synced) {
            this.state.rows = result.rows;
        }
    }

    refresh() {
        return this.run(() => this.load());
    }

    apply(key) {
        return this.run(async () => {
            await this.call("inventory_management_apply_correction", [key]);
            await this.load();
            await this.props.onPosted();
        });
    }

    label(state) {
        return {
            awaiting: _t("Awaiting Branch"),
            acknowledgement: _t("Waiting for Central Confirmation"),
            applied: _t("Applied"),
        }[state];
    }
}

registry.category("services").add("ab_inventory_management_correction_requests", {
    dependencies: ["dialog"],
    start(env, { dialog }) {
        return {
            open(storeId, sessionToken, onPosted) {
                dialog.add(CorrectionRequests, { storeId, sessionToken, onPosted });
            },
        };
    },
});
