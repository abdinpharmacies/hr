/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

const PAYMENT_SCENE_DURATION = 900;
const PAYMENT_SCENE_PAUSE = 1000;

export class AbPaymentMethodMotion extends Interaction {
    static selector = ".ab-payment-status-page .ab-payment-method-scene";

    dynamicContent = {
        _root: {
            "t-on-pointerenter": this.onPointerEnter,
            "t-on-pointerdown": this.play,
            "t-on-focusin": this.play,
        },
    };

    start() {
        this.motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");
        this.onMotionChange = () => {
            if (this.motionPreference.matches) {
                this.stop();
            }
        };
        this.motionPreference.addEventListener("change", this.onMotionChange);
        this.automaticTimers = [];
        if (!this.motionPreference.matches) {
            this.play();
            for (let run = 1; run < 3; run++) {
                this.automaticTimers.push(this.waitForTimeout(
                    this.play,
                    run * (PAYMENT_SCENE_DURATION + PAYMENT_SCENE_PAUSE)
                ));
            }
        }
    }

    onPointerEnter(ev) {
        if (ev.pointerType !== "touch") {
            this.play();
        }
    }

    play() {
        if (this.motionPreference.matches) {
            return;
        }
        window.clearTimeout(this.animationTimer);
        this.el.classList.add("is-animating");
        for (const animation of this.el.getAnimations({ subtree: true })) {
            animation.currentTime = 0;
        }
        this.animationTimer = this.waitForTimeout(() => {
            this.el.classList.remove("is-animating");
        }, PAYMENT_SCENE_DURATION);
    }

    stop() {
        for (const timer of this.automaticTimers) {
            window.clearTimeout(timer);
        }
        window.clearTimeout(this.animationTimer);
        this.el.classList.remove("is-animating");
    }

    destroy() {
        this.stop();
        this.motionPreference.removeEventListener("change", this.onMotionChange);
    }
}

registry
    .category("public.interactions")
    .add("ab_ecommerce_storefront.payment_method_motion", AbPaymentMethodMotion);

export class AbPaymentReferenceCopy extends Interaction {
    static selector = ".ab-payment-status-page";

    setup() {
        this.onClick = this.onClick.bind(this);
    }

    start() {
        this.el.addEventListener("click", this.onClick);
    }

    destroy() {
        this.el.removeEventListener("click", this.onClick);
        window.clearTimeout(this.feedbackTimer);
        window.clearTimeout(this.toastTimer);
    }

    async onClick(ev) {
        const button = ev.target.closest("[data-ab-copy-value]");
        if (!button) {
            return;
        }
        ev.preventDefault();
        const copiedValue = button.dataset.abCopyValue || "";
        if (!copiedValue) {
            return;
        }
        await this.copyText(copiedValue);
        const label = button.querySelector("span");
        const originalLabel = label?.textContent || "";
        button.classList.add("is-copied");
        if (label) {
            label.textContent = _t("Copied");
        }
        this.showCopyToast({
            title: button.classList.contains("ab-payment-order-copy")
                ? _t("Order number copied")
                : _t("Payment reference copied"),
            detail: button.classList.contains("ab-payment-order-copy")
                ? _t("The order number is ready to paste.")
                : _t("The payment reference is ready to paste."),
            value: copiedValue,
        });
        window.clearTimeout(this.feedbackTimer);
        this.feedbackTimer = window.setTimeout(() => {
            button.classList.remove("is-copied");
            if (label) {
                label.textContent = originalLabel || _t("Copy");
            }
        }, 1600);
    }

    async copyText(value) {
        if (navigator.clipboard?.writeText && window.isSecureContext) {
            await navigator.clipboard.writeText(value);
            return;
        }
        const input = document.createElement("textarea");
        input.value = value;
        input.setAttribute("readonly", "");
        input.style.position = "fixed";
        input.style.inset = "0 auto auto 0";
        input.style.width = "1px";
        input.style.height = "1px";
        input.style.opacity = "0";
        document.body.appendChild(input);
        input.select();
        input.setSelectionRange(0, value.length);
        try {
            document.execCommand("copy");
        } finally {
            input.remove();
        }
    }

    showCopyToast({ title, detail, value }) {
        document.querySelector(".ab-storefront-copy-toast")?.remove();
        window.clearTimeout(this.toastTimer);

        const toast = document.createElement("div");
        toast.className = "ab-storefront-action-toast ab-storefront-copy-toast";
        toast.setAttribute("role", "status");
        toast.setAttribute("aria-live", "polite");

        const media = document.createElement("span");
        media.className = "ab-storefront-action-toast-media";

        const iconWrap = document.createElement("span");
        iconWrap.className = "ab-storefront-action-toast-icon";
        const icon = document.createElement("i");
        icon.className = "fa fa-copy";
        icon.setAttribute("aria-hidden", "true");
        iconWrap.appendChild(icon);
        media.appendChild(iconWrap);

        const copy = document.createElement("span");
        copy.className = "ab-storefront-action-toast-copy";
        const heading = document.createElement("strong");
        heading.textContent = title;
        const message = document.createElement("small");
        message.textContent = value ? `${detail} ${value}` : detail;
        copy.append(heading, message);

        const check = document.createElement("span");
        check.className = "ab-storefront-action-toast-check";
        const checkIcon = document.createElement("i");
        checkIcon.className = "fa fa-check";
        checkIcon.setAttribute("aria-hidden", "true");
        check.appendChild(checkIcon);

        toast.append(media, copy, check);
        document.body.appendChild(toast);
        window.requestAnimationFrame(() => toast.classList.add("is-visible"));
        this.toastTimer = window.setTimeout(() => {
            toast.classList.remove("is-visible");
            window.setTimeout(() => toast.remove(), 260);
        }, 2400);
    }
}

registry
    .category("public.interactions")
    .add("ab_ecommerce_storefront.payment_reference_copy", AbPaymentReferenceCopy);
