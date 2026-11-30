/** @odoo-module **/
import { Component, onWillDestroy, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const EVENT = "web_progress.update";

class ExplicitProgress extends Component {
    static template = "web_progress.ExplicitProgress";
    static props = {};

    setup() {
        this.rows = useState({});
        this.orm = useService("orm");
        const bus = useService("bus_service");
        const timers = new Map();
        const forget = (code) => {
            clearTimeout(timers.get(code));
            timers.delete(code);
            delete this.rows[code];
        };
        const receive = (row) => {
            if (row.phase === "start" || row.phase === "update") {
                clearTimeout(timers.get(row.code));
                this.rows[row.code] = row;
                timers.set(row.code, setTimeout(() => forget(row.code), 60000));
            } else {
                forget(row.code);
            }
        };
        bus.subscribe(EVENT, receive);
        bus.start();
        onWillDestroy(() => {
            bus.unsubscribe(EVENT, receive);
            for (const timer of timers.values()) {
                clearTimeout(timer);
            }
        });
    }

    async cancel(row) {
        await this.orm.silent.call("web.progress", "cancel_progress", [row.code]);
    }
}

registry.category("main_components").add("web_progress.ExplicitProgress", {
    Component: ExplicitProgress,
});
