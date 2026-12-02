/** @odoo-module **/

import { Component, onWillUnmount, useEffect, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

class OfferCardPreview extends Component {
    static template = "ab_ecommerce_storefront.OfferCardPreview";
    static props = { ...standardWidgetProps };

    setup() {
        this.state = useState({ html: "", loading: false, error: false, editing: false });
        this.labels = {
            title: _t("Storefront card preview"),
            note: _t("Click offer text on the card to edit it. Save the offer to publish changes."),
            error: _t("The card preview could not be loaded."),
        };
        this.requestId = 0;
        this.pendingChanges = {};
        this.updatePromise = Promise.resolve();
        useEffect(() => {
            const requestId = ++this.requestId;
            if (this.state.editing) {
                return;
            }
            const draft = this.previewValues;
            this.state.loading = true;
            const timer = setTimeout(() => this.load(draft, requestId), this.state.html ? 300 : 0);
            return () => clearTimeout(timer);
        }, () => [JSON.stringify(this.previewValues), this.state.editing]);
        onWillUnmount(() => {
            this.requestId++;
            clearTimeout(this.editTimer);
        });
    }

    relationId(value) {
        return value?.id ?? value?.[0] ?? false;
    }

    relationIds(value) {
        return value?.records?.map((record) => record.resId).filter(Number.isInteger) || [];
    }

    get previewValues() {
        const data = this.props.record.data;
        return {
            offer_id: Number.isInteger(this.props.record.resId) ? this.props.record.resId : false,
            website_id: this.relationId(data.website_id),
            product_id: this.relationId(data.product_id),
            name: data.name || "",
            offer_type: data.offer_type,
            use_odoo_promotion: Boolean(data.use_odoo_promotion),
            second_item_mode: data.second_item_mode,
            second_product_ids: this.relationIds(data.second_product_ids),
            collection_product_ids: data.collection_product_line_ids?.records?.map(
                (line) => this.relationId(line.data.product_id)
            ).filter(Number.isInteger) || [],
            buy_qty: data.buy_qty,
            gift_qty: data.gift_qty,
            second_discount_rate: data.second_discount_rate,
            sheet_group_qty: data.sheet_group_qty,
            sheet_discount_qty: data.sheet_discount_qty,
            sheet_rate: data.sheet_rate,
            sheet_fixed_price: data.sheet_fixed_price,
            price_before: data.price_before,
            price_after: data.price_after,
            price_discount_mode: data.price_discount_mode,
            price_rate: data.price_rate,
            percentage_rate: data.percentage_rate,
            amount_discount: data.amount_discount,
            custom_amount_discount: data.custom_amount_discount,
            card_badge_text: data.card_badge_text || "",
            card_summary_text: data.card_summary_text || "",
            card_description: data.card_description || "",
            card_button_text: data.card_button_text || "",
        };
    }

    onFrameLoad(event) {
        const frameDocument = event.currentTarget.contentDocument;
        if (!frameDocument) {
            return;
        }
        const button = frameDocument.querySelector(
            ".ab-storefront-card-buy-now, .ab-storefront-card-configure, .ab-storefront-card-view"
        );
        let buttonText;
        if (button) {
            buttonText = frameDocument.createElement("span");
            buttonText.textContent = button.textContent.trim();
            button.replaceChildren(buttonText);
        }
        const editables = [
            [frameDocument.querySelector(".ab-storefront-offer-badge"), ["name", "card_badge_text"], 100, false],
            [frameDocument.querySelector(".ab-storefront-card-offer-terms > strong"), ["card_summary_text"], 200, false],
            [frameDocument.querySelector(".ab-storefront-offer-details > p"), ["card_description"], 2000, true],
            [buttonText, ["card_button_text"], 100, false],
        ];
        for (const [element, fields, limit, multiline] of editables) {
            if (!element) {
                continue;
            }
            element.contentEditable = "true";
            element.setAttribute("data-ab-offer-preview-editable", "");
            element.setAttribute("role", "textbox");
            element.setAttribute("tabindex", "0");
            element.addEventListener("focus", () => {
                this.requestId++;
                this.state.editing = true;
                this.state.loading = false;
            });
            element.addEventListener("input", () => {
                let value = element.innerText;
                if (value.length > limit) {
                    value = value.slice(0, limit);
                    element.textContent = value;
                    const range = frameDocument.createRange();
                    range.selectNodeContents(element);
                    range.collapse(false);
                    const selection = frameDocument.getSelection();
                    selection.removeAllRanges();
                    selection.addRange(range);
                }
                for (const field of fields) {
                    this.pendingChanges[field] = value.trim();
                }
                clearTimeout(this.editTimer);
                this.editTimer = setTimeout(() => this.commitPendingChanges(), 180);
            });
            element.addEventListener("blur", async () => {
                await this.commitPendingChanges();
                if (!frameDocument.activeElement?.isContentEditable) {
                    this.state.editing = false;
                }
            });
            element.addEventListener("keydown", (keyEvent) => {
                if (!multiline && keyEvent.key === "Enter") {
                    keyEvent.preventDefault();
                    element.blur();
                }
            });
            element.addEventListener("click", (clickEvent) => {
                clickEvent.stopPropagation();
                if (button?.tagName === "A" && button.contains(element)) {
                    clickEvent.preventDefault();
                }
            });
        }
    }

    async commitPendingChanges() {
        clearTimeout(this.editTimer);
        const changes = this.pendingChanges;
        this.pendingChanges = {};
        if (Object.keys(changes).length) {
            this.updatePromise = this.updatePromise.catch(() => {}).then(
                () => this.props.record.update(changes)
            );
        }
        try {
            await this.updatePromise;
            this.state.error = false;
        } catch {
            this.state.error = true;
            this.state.editing = false;
        }
    }

    async load(draft, requestId) {
        try {
            const html = await rpc("/ab/storefront/offer/card-preview", { draft });
            if (requestId === this.requestId) {
                this.state.html = html;
                this.state.error = false;
            }
        } catch {
            if (requestId === this.requestId) {
                this.state.html = "";
                this.state.error = true;
            }
        } finally {
            if (requestId === this.requestId) {
                this.state.loading = false;
            }
        }
    }
}

registry.category("view_widgets").add("ab_storefront_offer_card_preview", {
    component: OfferCardPreview,
});
