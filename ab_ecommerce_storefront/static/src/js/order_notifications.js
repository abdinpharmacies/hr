/** @odoo-module **/

import { Component, reactive, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

const EVENT = "ab_ecommerce_storefront/order_notification";
const MODELS = new Set(["sale.order", "ab.prescription.order"]);
const LIFETIME = 12000;

export class OrderNotificationCenter {
    constructor({ bus_service, action, multi_tab }, enabled) {
        this.action = action;
        this.multiTab = multi_tab;
        this.preferenceKey = `ab.order_alerts.sound.${session.db}.${user.userId}`;
        this.state = reactive({
            enabled,
            alerts: [],
            soundEnabled: browser.localStorage.getItem(this.preferenceKey) !== "off",
            soundReady: false,
            audioSupported: Boolean(browser.Audio),
        });
        this.seen = new Set();
        this.timers = new Map();
        this.lastSound = 0;
        this.onStorage = (event) => {
            if (event.key !== this.preferenceKey) return;
            this.state.soundEnabled = event.newValue !== "off";
            if (!this.state.soundEnabled) this.audio?.pause();
        };
        this.onGesture = (event) => {
            if (event.target?.closest?.(".ab-order-alert-toggle, .ab-order-alerts__enable-sound")) return;
            if (this.state.soundEnabled && !this.state.soundReady && !this.unlocking) {
                this.unlocking = this.playSound(true).finally(() => { this.unlocking = null; });
            }
        };
        if (enabled) {
            this.onNotification = (payload) => this.receive(payload);
            bus_service.subscribe(EVENT, this.onNotification);
            bus_service.start();
            browser.addEventListener("pointerdown", this.onGesture, { capture: true });
            browser.addEventListener("keydown", this.onGesture, { capture: true });
            browser.addEventListener("storage", this.onStorage);
            browser.addEventListener("pagehide", () => {
                bus_service.unsubscribe(EVENT, this.onNotification);
                browser.removeEventListener("pointerdown", this.onGesture, { capture: true });
                browser.removeEventListener("keydown", this.onGesture, { capture: true });
                browser.removeEventListener("storage", this.onStorage);
                for (const timer of this.timers.values()) browser.clearTimeout(timer);
                this.audio?.pause();
            }, { once: true });
        }
    }

    async playSound(silent = false) {
        if (!this.state.audioSupported || !this.state.soundEnabled) return false;
        try {
            if (!this.audio) {
                this.audio = new browser.Audio();
                const extension = this.audio.canPlayType("audio/ogg; codecs=vorbis") ? "ogg" : "mp3";
                this.audio.src = `/mail/static/src/audio/new-message.${extension}`;
                this.audio.preload = "auto";
            }
            this.audio.volume = silent ? 0 : 0.65;
            this.audio.currentTime = 0;
            await this.audio.play();
            this.state.soundReady = true;
            if (silent) {
                this.audio.pause();
                this.audio.currentTime = 0;
            }
            return true;
        } catch {
            this.state.soundReady = false;
            return false;
        }
    }

    async enableSound() {
        this.state.soundEnabled = true;
        browser.localStorage.setItem(this.preferenceKey, "on");
        if (this.unlocking) await this.unlocking;
        return this.playSound();
    }

    toggleSound() {
        if (!this.state.soundEnabled || !this.state.soundReady) return this.enableSound();
        this.state.soundEnabled = false;
        browser.localStorage.setItem(this.preferenceKey, "off");
        this.audio?.pause();
    }

    async receive(payload) {
        if (!this.state.enabled || !payload || !MODELS.has(payload.model)
            || !Number.isSafeInteger(payload.res_id) || payload.res_id <= 0
            || typeof payload.reference !== "string") return;
        const key = `${payload.model}:${payload.res_id}`;
        if (this.seen.has(key)) return;
        this.seen.add(key);
        if (this.seen.size > 200) this.seen.delete(this.seen.values().next().value);
        while (this.state.alerts.length >= 3) this.dismiss(this.state.alerts[0].key);
        this.state.alerts.push({
            key, model: payload.model, resId: payload.res_id,
            reference: payload.reference.slice(0, 120),
            title: payload.title || _t("New Website Order"), opening: false, error: "",
        });
        this.resume(key);
        if (!(await this.multiTab.isOnMainTab())) return;
        const now = Date.now();
        if (now - this.lastSound < 1500) return;
        this.lastSound = now;
        if (this.unlocking) await this.unlocking;
        await this.playSound();
    }

    pause(key) {
        browser.clearTimeout(this.timers.get(key));
        this.timers.delete(key);
    }

    resume(key) {
        this.pause(key);
        if (!this.state.alerts.some((alert) => alert.key === key)) return;
        this.timers.set(key, browser.setTimeout(() => this.dismiss(key), LIFETIME));
    }

    dismiss(key) {
        this.pause(key);
        this.state.alerts = this.state.alerts.filter((alert) => alert.key !== key);
    }

    async open(alert) {
        if (alert.opening) return;
        this.pause(alert.key);
        alert.opening = true;
        alert.error = "";
        try {
            await this.action.doAction({
                type: "ir.actions.act_window", res_model: alert.model, res_id: alert.resId,
                views: [[false, "form"]], target: "current",
                context: { ab_call_center_workspace: true },
            });
            this.dismiss(alert.key);
        } catch {
            alert.error = _t("The order could not be opened. Check your access and try again.");
        } finally {
            alert.opening = false;
        }
    }
}

export const orderNotificationService = {
    dependencies: ["bus_service", "action", "multi_tab"],
    async start(env, services) {
        const groups = await Promise.all([
            user.hasGroup("ab_ecommerce_storefront.group_staff_orders"),
            user.hasGroup("ab_ecommerce_storefront.group_staff_call_center_manager"),
        ]);
        return new OrderNotificationCenter(services, groups.some(Boolean));
    },
};

export class OrderNotificationStack extends Component {
    static template = "ab_ecommerce_storefront.OrderNotificationStack";
    static props = {};

    setup() {
        this.alerts = useService("ab_storefront_order_notifications");
        this.state = useState(this.alerts.state);
        this.direction = user.lang?.startsWith("ar") ? "rtl" : "ltr";
    }

    dismiss(alert) {
        this.alerts.dismiss(alert.key);
        document.querySelector(".ab-order-alert-toggle")?.focus();
    }

    onFocusOut(event, alert) {
        if (!event.currentTarget.contains(event.relatedTarget) && !event.currentTarget.matches(":hover")) {
            this.alerts.resume(alert.key);
        }
    }

    onMouseLeave(event, alert) {
        if (!event.currentTarget.contains(document.activeElement)) this.alerts.resume(alert.key);
    }

    onKeydown(event, alert) {
        if (event.key === "Escape") {
            event.stopPropagation();
            this.dismiss(alert);
        }
    }
}

export class OrderAlertSoundToggle extends Component {
    static template = "ab_ecommerce_storefront.OrderAlertSoundToggle";
    static props = {};

    setup() {
        this.alerts = useService("ab_storefront_order_notifications");
        this.state = useState(this.alerts.state);
    }

    get label() {
        if (!this.state.audioSupported) return _t("Order alert sound is unavailable in this browser.");
        return this.state.soundEnabled && this.state.soundReady
            ? _t("Mute order alert sound") : _t("Enable order alert sound");
    }
}

registry.category("services").add("ab_storefront_order_notifications", orderNotificationService);
registry.category("main_components").add("ab_ecommerce_storefront.OrderNotificationStack", {
    Component: OrderNotificationStack,
});
registry.category("systray").add("ab_ecommerce_storefront.OrderAlertSoundToggle", {
    Component: OrderAlertSoundToggle,
}, { sequence: 30 });
