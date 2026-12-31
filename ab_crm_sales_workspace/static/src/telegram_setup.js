import {Component, onWillUnmount, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";
import {_t} from "@web/core/l10n/translation";

class TelegramSetupDialog extends Component {
    static template = "ab_crm_sales_workspace.TelegramSetupDialog";
    static components = {Dialog};
    static props = ["close"];

    setup() {
        this.orm = useService("orm");
        this.state = useState({token: "", accountId: 0, accounts: [], identity: "", code: "", busy: false, error: "", checks: null,
            connectionReady: false, enabled: false, polling: false});
        this.load();
        onWillUnmount(() => { this.state.token = ""; });
    }

    async call(method, args = []) {
        return this.orm.call("ab_crm_chatter_telegram_setup", method, args);
    }

    async load() {
        try {
            const data = await this.call("setup_accounts");
            Object.assign(this.state, {connectionReady: data.connection_ready, accounts: data.accounts});
        } catch (error) { this.state.error = _t("Could not load Telegram settings."); }
    }

    async run(action) {
        this.state.busy = true;
        this.state.error = "";
        try { await action(); }
        catch (error) { this.state.error = error?.data?.message || _t("Telegram setup failed. Review the settings and retry."); }
        finally { this.state.busy = false; }
    }

    pair() {
        return this.run(async () => {
            const token = this.state.token.trim();
            this.state.token = "";
            this.state.checks = null;
            const result = await this.call("pair", [token]);
            Object.assign(this.state, {accountId: result.account_id, identity: result.username,
                code: result.code, checks: null, enabled: false, polling: false});
            await this.load();
            this.state.checks = await this.call("check", [result.account_id]);
        });
    }

    selectAccount() {
        const selected = this.state.accounts.find(account => account.id === Number(this.state.accountId));
        this.state.error = "";
        this.state.polling = false;
        this.state.code = selected?.code || "";
        this.state.identity = selected?.name || "";
        this.state.enabled = Boolean(selected?.enabled);
        this.state.checks = null;
    }

    check() {
        return this.run(async () => {
            this.state.checks = await this.call("check", [this.state.accountId]);
            this.state.polling = this.state.checks.polling;
        });
    }

    enable() {
        return this.run(async () => {
            this.state.checks = await this.call("enable", [this.state.accountId]);
            this.state.enabled = true;
            await this.load();
            this.state.polling = await this.call("activate", [this.state.accountId]);
        });
    }

    activate() {
        return this.run(async () => { this.state.polling = await this.call("activate", [this.state.accountId]); });
    }

    status(value) { return value ? _t("Ready") : _t("Failed"); }
}

class TelegramAdvancedDialog extends Component {
    static template = "ab_crm_sales_workspace.TelegramAdvancedDialog";
    static components = {Dialog};
    static props = ["close"];

    setup() {
        this.orm = useService("orm");
        this.state = useState({url: "", key: "", busy: false, error: "", saved: false});
        this.load();
        onWillUnmount(() => { this.state.key = ""; });
    }

    async load() {
        try {
            const data = await this.orm.call("ab_crm_chatter_telegram_setup", "setup_defaults", []);
            this.state.url = data.service_url;
        } catch (error) { this.state.error = _t("Could not load Telegram settings."); }
    }

    async save() {
        this.state.busy = true;
        this.state.error = "";
        this.state.saved = false;
        try {
            await this.orm.call("ab_crm_chatter_telegram_setup", "save_connection",
                [this.state.url, this.state.key]);
            this.state.key = "";
            this.state.saved = true;
        } catch (error) { this.state.error = error?.data?.message || _t("Telegram setup failed. Review the settings and retry."); }
        finally { this.state.busy = false; }
    }
}

registry.category("actions").add("ab_crm_sales_workspace.telegram_setup", (env) => {
    env.services.dialog.add(TelegramSetupDialog, {});
});

registry.category("actions").add("ab_crm_sales_workspace.telegram_advanced_setup", (env) => {
    env.services.dialog.add(TelegramAdvancedDialog, {});
});
