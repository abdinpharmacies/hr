/** @odoo-module **/
import { Component, reactive, useState } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { localization } from "@web/core/l10n/localization";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

const titles = {
    products: (n) => _t("Replicating products · Part %s", n),
    suppliers: (n) => _t("Replicating suppliers · Part %s", n),
    customers: (n) => _t("Replicating customers · Part %s", n),
    costcenters: (n) => _t("Replicating cost centers · Part %s", n),
    barcodes: (n) => _t("Replicating barcodes · Part %s", n),
    purchases: (n) => _t("Replicating purchases · Part %s", n),
    purchase_lines: (n) => _t("Replicating purchase lines · Part %s", n),
    return_lines: (n) => _t("Replicating purchase return line · Part %s", n),
    payroll: () => _t("Processing payroll"),
    balances: () => _t("Rechecking balances"),
    notices: () => _t("Processing purchase notices"),
    purchase_records: () => _t("Processing purchases"),
    tax_pdfs: () => _t("Retrieving tax invoice PDFs"),
    tax_invoices: () => _t("Sending tax invoices"),
    submit_purchases: () => _t("Submitting purchases to inventory"),
    submit_notices: () => _t("Submitting notices to inventory"),
    pull_sales: () => _t("Retrieving sales"),
    push_sales: () => _t("Sending sales"),
    transactions: () => _t("Retrieving transactions"),
};

registry.category("services").add("web_progress.store", {
    dependencies: ["bus_service", "orm", "localization"],
    start(env, { bus_service: bus, orm }) {
        const state = reactive({ rows: {}, focus: null, last: null });
        const requests = new Map(); // only requests actually launched in this tab
        const expiry = new Map();
        const key = (row) => requests.has(row.request) ? row.request : row.code;
        function forget(code, expired = false) {
            const row = state.rows[code];
            clearTimeout(expiry.get(code));
            expiry.delete(code);
            delete state.rows[code];
            if (row && state.focus === key(row)) {
                const next = Object.values(state.rows).find((r) => key(r) === state.focus);
                if (next) {
                    state.last = next;
                } else if (!requests.has(state.focus) || expired) {
                    state.focus = state.last = null;
                }
                // During a tagged action keep the window between iterators;
                // the action's finally, not an individual end event, closes it.
            }
        }
        function minimize() {
            const request = requests.get(state.focus);
            if (request) {
                request.minimized = true;
            }
            state.focus = state.last = null;
        }
        function open(row) {
            minimize();
            state.focus = key(row);
            state.last = row;
            if (requests.has(state.focus)) {
                requests.get(state.focus).minimized = false;
            }
        }
        bus.subscribe("web_progress.update", (event) => {
            if (!["start", "update"].includes(event.phase)) {
                forget(event.code);
                return;
            }
            const row = {
                ...event, label: titles[event.title]?.(event.part) || _t("Operation progress"),
                requested: state.rows[event.code]?.requested || false,
            };
            state.rows[row.code] = row;
            clearTimeout(expiry.get(row.code));
            expiry.set(row.code, setTimeout(() => forget(row.code, true), 60000));
            if (state.focus === key(row)) {
                state.last = row;
            }
            const request = requests.get(row.request);
            if (request && !request.minimized && !request.timer && !state.focus) {
                request.timer = setTimeout(() => {
                    request.timer = null;
                    const active = Object.values(state.rows).find((r) => r.request === row.request);
                    if (active && !request.minimized && !state.focus) {
                        open(active);
                    }
                }, 650);
            }
        });
        bus.start();
        return {
            state, minimize, open,
            async cancel(row) {
                if (row.requested) {
                    return;
                }
                if (await orm.silent.call("web.progress", "cancel_progress", [row.code])) {
                    if (state.rows[row.code]) {
                        state.rows[row.code].requested = true;
                    }
                }
            },
            async run(callback) {
                const token = Array.from(crypto.getRandomValues(new Uint8Array(16)),
                    (n) => n.toString(16).padStart(2, "0")).join("");
                const request = { minimized: false, timer: null };
                requests.set(token, request);
                try {
                    return await callback(token);
                } finally {
                    clearTimeout(request.timer);
                    if (state.focus === token) {
                        state.focus = state.last = null;
                    }
                    requests.delete(token);
                }
            },
        };
    },
});

// Only the optional, existing Replicate ePlus menu is adapted. Run the
// original server action through its normal authenticated route exactly once.
registry.category("actions").add("web_progress.replicate", async (env) => {
    if (!env.services.menu.getAll().some((m) =>
        m.xmlid === "ab_eplus_replication_purchase.eplus_replicate_menu")) {
        return;
    }
    const action = await env.services.action.loadAction("ab_eplus_replication_purchase.eplus_replicate_action");
    const next = await env.services["web_progress.store"].run((token) => rpc("/web/action/run", {
        action_id: action.id,
        context: { ...user.context, ...action.context, web_progress_request: token },
    }));
    return next || { type: "ir.actions.act_window_close" };
});

class ProgressView extends Component {
    static props = {};
    setup() {
        this.store = useService("web_progress.store");
        this.state = useState(this.store.state);
        this.direction = localization.direction;
    }
}

class ProgressMenu extends ProgressView {
    static template = "web_progress.Menu";
    static components = { Dropdown };
    setup() {
        super.setup();
        this.dropdown = useDropdownState();
    }
    open(row) {
        this.dropdown.close();
        this.store.open(row);
    }
}
class ProgressWindow extends ProgressView {
    static template = "web_progress.Window";
}
registry.category("systray").add("web_progress.Menu", { Component: ProgressMenu }, { sequence: 21 });
registry.category("main_components").add("web_progress.Window", { Component: ProgressWindow });
