/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class AbStorefrontPriceRangeLazy extends Interaction {
    static selector = "[data-ab-price-range-lazy]";

    dynamicContent = {
        "[data-ab-price-range-open]": { "t-on-click.prevent": this.onOpen },
    };

    async onOpen(event) {
        if (this.loading) {
            return;
        }
        this.loading = true;
        const placeholder = this.el;
        const fallback = event.currentTarget.href;
        try {
            const response = await fetch(placeholder.dataset.abPriceRangeUrl, {
                credentials: "same-origin", cache: "no-store",
            });
            if (!response.ok || !response.headers.get("Content-Type")?.includes("text/html")) {
                throw new Error("Price range unavailable");
            }
            const document = new DOMParser().parseFromString(await response.text(), "text/html");
            const range = document.querySelector("#o_wsale_price_range_option");
            if (!range || range.hasAttribute("data-ab-price-range-lazy")) {
                throw new Error("Invalid price range");
            }
            const parent = placeholder.parentElement;
            const interactions = this.services["public.interactions"];
            interactions.stopInteractions(placeholder);
            placeholder.replaceWith(range);
            await interactions.startInteractions(parent);
            window.document.dispatchEvent(new Event("ab-storefront:price-range-loaded"));
        } catch {
            window.location.assign(fallback);
        }
    }
}

registry.category("public.interactions").add(
    "ab_ecommerce_storefront.price_range_lazy", AbStorefrontPriceRangeLazy
);
