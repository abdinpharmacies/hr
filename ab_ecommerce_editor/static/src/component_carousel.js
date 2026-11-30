import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

export class EditorCarousel extends Interaction {
    static selector = "[data-ae-carousel]";

    start() {
        this.track = this.el.querySelector("[data-ab-history-products]");
        if (!this.track) return;
        this.controls = document.createElement("div");
        this.controls.className = "ab-editor-carousel__controls";
        const arrows = document.createElement("div");
        arrows.className = "ab-editor-carousel__arrows";
        const rtl = getComputedStyle(this.track).direction === "rtl";
        for (const [direction, label, text] of [[-1, _t("Previous items"), rtl ? "→" : "←"], [1, _t("Next items"), rtl ? "←" : "→"]]) {
            const button = document.createElement("button");
            button.type = "button";
            button.className = "ab-editor-carousel__arrow";
            button.setAttribute("aria-label", label);
            button.textContent = text;
            button.addEventListener("click", () => this.track.scrollBy({ left: direction * (rtl ? -1 : 1) * this.track.clientWidth, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" }));
            arrows.append(button);
        }
        this.dots = document.createElement("div");
        this.dots.className = "ab-editor-carousel__dots";
        this.controls.append(arrows, this.dots);
        this.track.after(this.controls);
        this.refreshDots = () => {
            const width = Math.max(1, this.track.clientWidth);
            const count = Math.min(30, Math.max(1, Math.ceil(this.track.scrollWidth / width)));
            const max = Math.max(0, this.track.scrollWidth - width);
            const offsets = Array.from({ length: count }, (_, index) => Math.min(index * width, max));
            const position = Math.abs(this.track.scrollLeft);
            const current = offsets.reduce((best, offset, index) => Math.abs(offset - position) < Math.abs(offsets[best] - position) ? index : best, 0);
            if (this.dots.childElementCount !== count) {
                this.dots.replaceChildren(...Array.from({ length: count }, (_, index) => {
                    const button = document.createElement("button");
                    button.type = "button";
                    button.className = "ab-editor-carousel__dot";
                    button.setAttribute("aria-label", _t("Show group %s", index + 1));
                    button.addEventListener("click", () => this.track.scrollTo({ left: Math.min(index * this.track.clientWidth, Math.max(0, this.track.scrollWidth - this.track.clientWidth)) * (rtl ? -1 : 1), behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" }));
                    return button;
                }));
            }
            [...this.dots.children].forEach((dot, index) => dot.setAttribute("aria-current", index === current ? "true" : "false"));
            this.controls.hidden = count <= 1;
        };
        this.track.addEventListener("scroll", this.refreshDots, { passive: true });
        this.resize = new ResizeObserver(this.refreshDots);
        this.resize.observe(this.track);
        this.mutations = new MutationObserver(this.refreshDots);
        this.mutations.observe(this.track, { childList: true });
        this.refreshDots();
    }

    destroy() {
        this.resize?.disconnect();
        this.mutations?.disconnect();
        this.track?.removeEventListener("scroll", this.refreshDots);
        this.controls?.remove();
    }
}

registry.category("public.interactions").add("ab_ecommerce_editor.carousel", EditorCarousel);
