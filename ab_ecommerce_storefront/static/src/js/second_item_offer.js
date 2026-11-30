/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

function element(tag, className, textValue) {
    const node = document.createElement(tag);
    node.className = className;
    if (textValue !== undefined) {
        node.textContent = textValue;
    }
    return node;
}

export class StorefrontSecondItemOffer extends Interaction {
    static selector = ".ab-storefront-second-offer-trigger";

    setup() {
        this.onOpen = this.onOpen.bind(this);
    }

    start() {
        this.el.addEventListener("click", this.onOpen);
    }

    destroy() {
        this.el.removeEventListener("click", this.onOpen);
        if (this.dialog) {
            this.dialog.close();
            this.dialog.remove();
            document.documentElement.classList.remove("ab-storefront-second-picker-open");
        }
    }

    async onOpen(event) {
        event.preventDefault();
        if (this.el.disabled || this.dialog) {
            return;
        }
        const container = this.el.closest(".ab-storefront-product-card, #product_detail");
        const purchaseInput = container?.querySelector('input[name="add_qty"]');
        const desiredQuantity = Number(purchaseInput?.value);
        const minimumQuantity = Math.max(
            Number(this.el.dataset.buyQty) || Number(purchaseInput?.min) || 1,
            1,
        );
        this.purchaseQuantity = purchaseInput
            ? Math.max(Number.isInteger(desiredQuantity) ? desiredQuantity : minimumQuantity, minimumQuantity)
            : null;
        if (purchaseInput) {
            purchaseInput.value = String(this.purchaseQuantity);
        }
        if (["same", "auto_cheapest"].includes(this.el.dataset.offerMode)) {
            await this.addOffer();
            return;
        }
        const selectedId = Number(container?.querySelector(".ab-storefront-benefit-options")?.dataset.selectedBenefitId);
        if (selectedId && this.el.dataset.pickerOnly !== "true" && this.el.dataset.offerType !== "gift") {
            await this.addOffer(selectedId);
            return;
        }
        this.initialSelectedId = selectedId;
        this.openPicker();
        await this.loadItems();
    }

    openPicker() {
        this.dialog?.remove();
        this.giftAllocations = null;
        this.giftRows = new Map();
        this.isGift = false;
        this.isGroup = false;
        this.previewRequestNumber = (this.previewRequestNumber || 0) + 1;
        this.previewSelectionKey = null;
        this.currentPreview = null;
        this.lastPreview = null;
        this.previewLoading = false;
        this.dialog = element("dialog", "ab-storefront-second-picker");
        this.dialog.setAttribute("aria-labelledby", "ab-second-picker-title");
        const panel = element("div", "ab-storefront-second-picker-panel");
        const header = element("div", "ab-storefront-second-picker-header");
        const title = element("h2", "", _t("Choose your benefit product"));
        title.id = "ab-second-picker-title";
        this.dialogTitle = title;
        const close = element("button", "ab-storefront-second-picker-close", "×");
        close.type = "button";
        close.setAttribute("aria-label", _t("Close"));
        close.addEventListener("click", () => this.dialog.close());
        header.append(title, close);
        const content = element("div", "ab-storefront-second-picker-content ab-storefront-scroll-region");
        const description = element("p", "ab-storefront-second-picker-description", _t("Pick your favorites. Your offer will be applied in the cart."));
        this.description = description;
        const details = element("details", "ab-storefront-offer-details");
        details.append(
            element("summary", "", _t("Offer details")),
            element("p", "", this.el.dataset.offerDescription),
        );
        details.hidden = !this.el.dataset.offerDescription;
        const searchLabel = element("label", "visually-hidden", _t("Search eligible items"));
        searchLabel.htmlFor = "ab-second-picker-search";
        this.search = element("input", "ab-storefront-second-picker-search");
        this.search.id = searchLabel.htmlFor;
        this.search.type = "search";
        this.search.placeholder = _t("Search eligible items");
        this.search.setAttribute("aria-label", _t("Search eligible items"));
        this.search.addEventListener("input", () => {
            window.clearTimeout(this.searchTimer);
            this.searchTimer = window.setTimeout(() => this.loadItems(), 250);
        });
        this.message = element("p", "ab-storefront-second-picker-message");
        this.message.setAttribute("role", "status");
        this.giftSummary = element("div", "ab-storefront-second-picker-summary");
        this.giftSummary.hidden = true;
        this.selectionLabel = element("span", "", _t("Gifts selected"));
        this.giftSummary.append(this.selectionLabel);
        this.giftCount = element("strong", "", "0 / 0");
        this.giftSummary.setAttribute("role", "status");
        this.giftSummary.setAttribute("aria-atomic", "true");
        this.giftSummary.append(this.giftCount);
        this.list = element("div", "ab-storefront-second-picker-list");
        this.more = element("button", "ab-storefront-second-picker-more btn btn-outline-primary", _t("Show more"));
        this.more.type = "button";
        this.more.hidden = true;
        this.more.addEventListener("click", () => this.loadItems(true));
        this.confirm = element("button", "ab-storefront-second-picker-confirm btn btn-primary", _t("Add selected gifts to cart"));
        this.confirm.type = "button";
        this.confirm.hidden = true;
        this.confirm.disabled = true;
        this.confirm.addEventListener("click", () => this.addOffer());
        this.footer = element("div", "ab-storefront-second-picker-footer");
        this.footer.hidden = true;
        this.previewRegion = element("div", "ab-storefront-second-picker-preview");
        this.previewRegion.hidden = true;
        this.priceSummary = element("div", "ab-storefront-second-picker-prices");
        this.priceSummary.classList.add("is-empty");
        this.priceSummary.setAttribute("role", "status");
        this.priceSummary.setAttribute("aria-atomic", "true");
        const total = element("div", "");
        this.offerTotal = element("strong", "ab-storefront-second-picker-total", "—");
        total.append(element("span", "", _t("Offer products total")), this.offerTotal);
        const savings = element("div", "ab-storefront-second-picker-total-saving");
        this.offerSaving = element("strong", "", "—");
        savings.append(element("span", "", _t("Offer savings")), this.offerSaving);
        this.priceSummary.append(total, savings);
        this.previewMessage = element("p", "ab-storefront-second-picker-preview-message");
        this.previewMessage.hidden = true;
        this.previewMessage.setAttribute("role", "status");
        this.previewRegion.append(this.priceSummary, this.previewMessage);
        this.footer.append(this.previewRegion, this.confirm);
        content.append(description, details, this.giftSummary, searchLabel, this.search, this.message, this.list, this.more);
        panel.append(header, content, this.footer);
        this.dialog.append(panel);
        this.dialog.addEventListener("close", () => {
            window.clearTimeout(this.searchTimer);
            this.requestNumber = (this.requestNumber || 0) + 1;
            this.previewRequestNumber = (this.previewRequestNumber || 0) + 1;
            this.dialog.remove();
            this.dialog = null;
            this.message = null;
            this.list = null;
            this.isGift = false;
            this.isGroup = false;
            document.documentElement.classList.remove("ab-storefront-second-picker-open");
        });
        document.body.append(this.dialog);
        this.dialog.showModal();
        document.documentElement.classList.add("ab-storefront-second-picker-open");
    }

    async loadItems(append = false) {
        const offerId = Number(this.el.dataset.offerId);
        const search = this.search.value.trim();
        const offset = append ? this.list.children.length : 0;
        const requestNumber = this.requestNumber = (this.requestNumber || 0) + 1;
        this.loading = true;
        this.confirm.disabled = true;
        this.list.setAttribute("aria-busy", "true");
        this.list.querySelectorAll("button").forEach((button) => button.disabled = true);
        this.message.textContent = _t("Loading eligible items...");
        this.more.hidden = true;
        try {
            const response = await this.waitFor(rpc("/shop/offer/second-items", {
                offer_id: offerId, search, offset, purchase_quantity: this.purchaseQuantity,
                primary_product_id: Number(this.el.dataset.primaryProductId) || null,
            }));
            if (!this.dialog || requestNumber !== this.requestNumber) {
                return;
            }
            if (!append) {
                this.list.replaceChildren();
                this.giftRows = new Map();
            }
            this.isGroup = ["sheet", "mix_discount"].includes(response.offer_type);
            this.isGift = response.offer_type === "gift" || this.isGroup;
            this.dialogTitle.textContent = this.isGroup ? _t("Complete your offer")
                : this.isGift ? _t("Choose your gifts") : _t("Choose your benefit product");
            this.description.textContent = this.isGroup && response.offer_rule
                ? response.offer_rule : _t("Pick your favorites. Your offer will be applied in the cart.");
            this.description.classList.toggle("is-group-rule", this.isGroup);
            this.previewSelectionKey = null;
            this.selectionLabel.textContent = this.isGroup ? _t("Additional items selected") : _t("Gifts selected");
            if (this.isGift) {
                this.giftSlots = response.gift_slots;
                if (!this.giftAllocations) {
                    this.giftAllocations = new Map(
                        Object.entries(response.allocations).map(([id, quantity]) => [Number(id), quantity]),
                    );
                    if (!this.giftAllocations.size && this.initialSelectedId) {
                        this.giftAllocations.set(this.initialSelectedId, Math.min(1, this.giftSlots));
                    }
                }
            }
            this.giftSummary.hidden = !this.isGift;
            this.footer.hidden = !this.isGift;
            this.previewRegion.hidden = !this.isGroup;
            this.confirm.hidden = !this.isGift;
            const primaryId = Number(this.el.dataset.primaryProductId);
            const items = this.isGroup ? [...response.items].sort((first, second) =>
                Number(first.id === primaryId) - Number(second.id === primaryId)) : response.items;
            for (const item of items) {
                if (this.isGift) {
                    this.renderGiftItem(item);
                    continue;
                }
                const row = element("button", "ab-storefront-second-picker-item");
                row.type = "button";
                const image = element("img", "");
                image.src = item.image;
                image.alt = "";
                image.loading = "lazy";
                this.setImageFallback(image);
                const copy = element("span", "ab-storefront-second-picker-item-copy");
                copy.append(
                    element("strong", "", item.name),
                    element("span", "", `${item.price} → ${item.discounted_price}`),
                );
                row.append(image, copy);
                row.addEventListener("click", () => this.addOffer(item.id));
                this.list.append(row);
            }
            this.message.textContent = this.list.children.length ? "" : _t("No eligible items found. Try another search.");
            this.more.hidden = !response.has_more;
        } catch {
            if (this.dialog && requestNumber === this.requestNumber) {
                this.message.textContent = _t("Could not load eligible items. Please try again.");
            }
        } finally {
            if (this.dialog && requestNumber === this.requestNumber) {
                this.loading = false;
                this.list.setAttribute("aria-busy", "false");
                this.list.querySelectorAll("button").forEach((button) => button.disabled = this.adding);
                if (this.isGift) {
                    this.updateGiftSelection();
                }
            }
        }
    }

    setImageFallback(image) {
        image.addEventListener("error", () => {
            image.src = "/ab_website_sale_product/static/src/img/placeholders/product_placeholder.jpeg";
        }, { once: true });
    }

    renderGiftItem(item) {
        const row = element("article", "ab-storefront-second-picker-item ab-storefront-second-picker-gift");
        const pick = element("button", "ab-storefront-second-picker-pick");
        pick.type = "button";
        pick.addEventListener("mousedown", (event) => {
            if (event.button === 0) {
                event.preventDefault();
                pick.focus({ preventScroll: true });
            }
        });
        pick.setAttribute("aria-pressed", "false");
        pick.addEventListener("click", () => this.selectGiftItem(item.id));
        const check = element("span", "ab-storefront-second-picker-check");
        check.setAttribute("aria-hidden", "true");
        const checkIcon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        checkIcon.setAttribute("viewBox", "0 0 24 24");
        const checkPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
        checkPath.setAttribute("d", "M5 12l4 4L19 6");
        checkIcon.append(checkPath);
        check.append(checkIcon);
        const image = element("img", "");
        image.src = item.image;
        image.alt = "";
        image.loading = "lazy";
        image.width = 160;
        image.height = 160;
        this.setImageFallback(image);
        const copy = element("div", "ab-storefront-second-picker-item-copy");
        copy.append(element("strong", "", item.name), element("span", "", this.isGroup ? item.price : _t("Free gift")));
        const saving = element("span", "ab-storefront-second-picker-saving");
        saving.hidden = !this.isGroup || !item.preview;
        if (item.preview) {
            saving.textContent = item.preview.available
                ? _t("Save %(amount)s with this choice", { amount: item.preview.saving_display })
                : _t("No offer savings with this choice");
        }
        copy.append(saving);
        const isPrimary = this.isGroup && item.id === Number(this.el.dataset.primaryProductId);
        const state = element("span", "ab-storefront-second-picker-state");
        pick.append(check, image, copy, state);
        const controls = element("div", "ab-storefront-second-picker-controls");
        const stepper = element("div", "ab-storefront-second-picker-stepper");
        const minus = element("button", "ab-storefront-second-picker-step", "−");
        minus.type = "button";
        minus.setAttribute("aria-label", `${this.isGroup ? _t("Decrease quantity") : _t("Remove one gift")}: ${item.name}`);
        minus.addEventListener("click", () => this.setGiftQuantity(item.id, (this.giftAllocations.get(item.id) || 0) - 1));
        const count = element("output", "ab-storefront-second-picker-quantity", "0");
        count.setAttribute("aria-label", `${_t("Quantity")}: ${item.name}`);
        const plus = element("button", "ab-storefront-second-picker-step", "+");
        plus.type = "button";
        plus.setAttribute("aria-label", `${this.isGroup ? _t("Increase quantity") : _t("Add one gift")}: ${item.name}`);
        plus.addEventListener("click", () => this.setGiftQuantity(item.id, (this.giftAllocations.get(item.id) || 0) + 1));
        stepper.append(minus, count, plus);
        controls.append(stepper);
        row.append(pick, controls);
        this.giftRows.set(item.id, { row, pick, state, check, saving, quantityControls: controls, count, minus, plus, isPrimary });
        this.list.append(row);
    }

    selectGiftItem(productId) {
        if (this.adding || this.loading || !this.giftSlots) {
            return;
        }
        const selected = this.giftAllocations.get(productId) || 0;
        if (this.giftSlots === 1) {
            this.giftAllocations.clear();
        }
        this.setGiftQuantity(productId, this.giftSlots === 1 || !selected ? 1 : 0);
        if (!selected && this.giftAllocations.get(productId)) {
            this.celebrateSelection(productId);
        }
    }

    celebrateSelection(productId) {
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            return;
        }
        const row = this.giftRows.get(productId)?.row;
        if (!row) {
            return;
        }
        row.querySelector(".ab-storefront-second-picker-burst")?.remove();
        const burst = element("span", "ab-storefront-second-picker-burst");
        burst.setAttribute("aria-hidden", "true");
        const paths = [
            "M3 8h18v4H3z M5 12v9h14v-9 M12 8v13 M12 8H7a3 3 0 1 1 3-3z M12 8h5a3 3 0 1 0-3-3z",
            "M12 3l2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z",
        ];
        const positions = [[-48, -48], [48, -44], [-58, 4], [58, 8], [-38, 54], [40, 50]];
        positions.forEach(([x, y], index) => {
            const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
            icon.setAttribute("viewBox", "0 0 24 24");
            icon.style.setProperty("--ab-burst-x", `${x}px`);
            icon.style.setProperty("--ab-burst-y", `${y}px`);
            icon.style.setProperty("--ab-burst-rotation", `${index % 2 ? 24 : -24}deg`);
            const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
            path.setAttribute("d", paths[index % paths.length]);
            icon.append(path);
            burst.append(icon);
        });
        burst.addEventListener("animationend", () => burst.remove(), { once: true });
        burst.addEventListener("animationcancel", () => burst.remove(), { once: true });
        row.append(burst);
    }

    setGiftQuantity(productId, quantity) {
        if (this.adding || this.loading) {
            return;
        }
        const current = this.giftAllocations.get(productId) || 0;
        const otherTotal = [...this.giftAllocations.values()].reduce((sum, value) => sum + value, 0) - current;
        const allowed = Math.max(0, Math.min(this.giftSlots - otherTotal, quantity));
        if (allowed) {
            this.giftAllocations.set(productId, allowed);
        } else {
            this.giftAllocations.delete(productId);
        }
        this.updateGiftSelection();
    }

    updateGiftSelection() {
        const selected = [...this.giftAllocations.values()].reduce((sum, value) => sum + value, 0);
        const remaining = Math.max(0, this.giftSlots - selected);
        const alreadyQualified = this.isGroup && this.giftSlots === 0;
        this.dialog.classList.toggle("is-already-qualified", alreadyQualified);
        if (alreadyQualified && this.giftSummary.parentElement !== this.footer) {
            this.footer.prepend(this.giftSummary);
        } else if (!alreadyQualified && this.giftSummary.parentElement === this.footer) {
            this.list.before(this.giftSummary);
        }
        this.giftCount.textContent = remaining
            ? _t("Choose %(count)s more", { count: remaining }) : _t("Ready to go!");
        this.selectionLabel.textContent = this.isGroup
            ? _t("Your offer selection: %(selected)s / %(total)s", { selected, total: this.giftSlots })
            : _t("Your gifts: %(selected)s / %(total)s", { selected, total: this.giftSlots });
        if (!this.giftSlots && this.isGroup) {
            this.selectionLabel.textContent = _t("Your selected quantities complete this offer");
        }
        this.confirm.disabled = this.adding || this.loading || selected !== this.giftSlots || (!selected && !this.isGroup);
        this.confirm.textContent = this.adding ? _t("Adding offer...") : remaining
            ? _t("Choose %(count)s more", { count: remaining })
            : this.isGroup ? _t("Let's add your offer") : _t("Let's add your gifts");
        for (const [productId, controls] of this.giftRows) {
            const quantity = this.giftAllocations.get(productId) || 0;
            controls.quantityControls.hidden = this.giftSlots <= 1 || !quantity;
            controls.check.hidden = !quantity;
            controls.count.value = String(quantity);
            controls.minus.disabled = this.adding || this.loading || !quantity;
            controls.plus.disabled = this.adding || this.loading || selected >= this.giftSlots;
            controls.pick.disabled = this.adding || this.loading
                || (!quantity && selected >= this.giftSlots && this.giftSlots !== 1);
            controls.pick.setAttribute("aria-pressed", String(Boolean(quantity)));
            controls.state.hidden = alreadyQualified;
            controls.state.textContent = quantity ? _t("Selected")
                : controls.isPrimary ? _t("Add the same product") : _t("Tap to choose");
            controls.row.classList.toggle("is-selected", Boolean(quantity));
            if (!quantity) {
                controls.row.querySelector(".ab-storefront-second-picker-burst")?.remove();
            }
        }
        if (this.isGroup) {
            this.updateGroupPreview(selected === this.giftSlots);
        }
    }

    updateGroupPreview(complete) {
        if (!complete) {
            this.previewRequestNumber = (this.previewRequestNumber || 0) + 1;
            this.previewSelectionKey = null;
            this.currentPreview = null;
            this.previewLoading = false;
            this.renderGroupPreview(null, _t("Choose the remaining items to see your offer total."));
            this.confirm.disabled = true;
            return;
        }
        const allocations = [...this.giftAllocations].sort(([first], [second]) => first - second)
            .map(([product_id, quantity]) => ({ product_id, quantity }));
        const key = JSON.stringify(allocations);
        if (key === this.previewSelectionKey) {
            this.confirm.disabled ||= this.previewLoading || !this.currentPreview?.available;
            if (this.previewLoading) {
                this.confirm.textContent = _t("Calculating your savings...");
            }
            return;
        }
        this.previewSelectionKey = key;
        const requestNumber = this.previewRequestNumber = (this.previewRequestNumber || 0) + 1;
        this.previewLoading = true;
        this.currentPreview = null;
        this.renderGroupPreview(this.lastPreview, _t("Calculating your savings..."), true);
        this.confirm.textContent = _t("Calculating your savings...");
        this.confirm.disabled = true;
        this.loadGroupPreview(allocations, requestNumber);
    }

    renderGroupPreview(preview, message = "", pending = false) {
        const height = this.previewRegion.getBoundingClientRect().height;
        if (height) {
            this.previewRegion.style.minBlockSize = `${height}px`;
        }
        this.previewRegion.classList.toggle("is-pending", pending);
        this.priceSummary.classList.toggle("is-empty", !preview?.available);
        this.priceSummary.setAttribute("aria-busy", String(pending));
        this.offerTotal.textContent = preview?.available ? preview.total_display : "—";
        this.offerSaving.textContent = preview?.available ? preview.saving_display : "—";
        this.previewMessage.hidden = Boolean(preview?.available);
        this.previewMessage.textContent = message;
    }

    async loadGroupPreview(allocations, requestNumber) {
        try {
            const preview = await this.waitFor(rpc("/shop/offer/preview", {
                offer_id: Number(this.el.dataset.offerId),
                primary_product_id: Number(this.el.dataset.primaryProductId),
                purchase_quantity: this.purchaseQuantity,
                gift_allocations: allocations,
            }));
            if (!this.dialog || requestNumber !== this.previewRequestNumber) {
                return;
            }
            this.currentPreview = preview;
            this.renderGroupPreview(preview, preview.available ? "" : preview.reason);
            if (preview.available) {
                this.lastPreview = preview;
                if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
                    this.priceSummary.animate([{ opacity: .65 }, { opacity: 1 }], { duration: 180 });
                }
            }
        } catch {
            if (this.dialog && requestNumber === this.previewRequestNumber) {
                this.renderGroupPreview(null, _t("Could not calculate savings. Please select your items again."));
            }
        } finally {
            if (this.dialog && requestNumber === this.previewRequestNumber) {
                this.previewLoading = false;
                this.confirm.disabled = this.adding || this.loading || !this.currentPreview?.available;
                if (!this.adding) {
                    this.confirm.textContent = _t("Let's add your offer");
                }
            }
        }
    }

    async addOffer(secondProductId = null) {
        if (this.adding || (this.isGift && this.confirm.disabled)) {
            return;
        }
        this.adding = true;
        if (this.dialog) {
            this.search.disabled = true;
            this.more.disabled = true;
        }
        const button = this.el;
        const previousLabel = button.textContent;
        const isIconButton = button.classList.contains("ab-storefront-card-add");
        button.disabled = true;
        button.setAttribute("aria-busy", "true");
        if (!isIconButton) {
            button.textContent = _t("Adding offer...");
        }
        if (this.message) {
            this.message.textContent = _t("Adding offer...");
        }
        this.list?.querySelectorAll("button").forEach((item) => item.disabled = true);
        if (this.isGift) {
            this.confirm.disabled = true;
            this.confirm.textContent = _t("Adding offer...");
        }
        try {
            const payload = {
                offer_id: Number(button.dataset.offerId),
                second_product_id: secondProductId,
                purchase_quantity: this.purchaseQuantity,
                primary_product_id: Number(button.dataset.primaryProductId) || null,
            };
            if (this.isGift) {
                payload.gift_allocations = [...this.giftAllocations].map(([product_id, quantity]) => ({
                    product_id, quantity,
                }));
            } else if (button.dataset.offerMode === "group" && secondProductId) {
                const selection = await this.waitFor(rpc("/shop/offer/second-items", {
                    offer_id: payload.offer_id,
                    primary_product_id: payload.primary_product_id,
                    purchase_quantity: payload.purchase_quantity,
                }));
                payload.gift_allocations = selection.gift_slots
                    ? [{ product_id: secondProductId, quantity: selection.gift_slots }]
                    : [];
            }
            const result = await this.waitFor(rpc("/shop/offer/add-second-item", payload));
            window.location.assign(result.url);
        } catch {
            if (this.message) {
                this.message.textContent = _t("Could not add the offer. Check availability and try again.");
            } else {
                let feedback = button.parentElement.querySelector(".ab-storefront-second-offer-feedback");
                if (!feedback) {
                    feedback = element("span", "ab-storefront-second-offer-feedback");
                    feedback.setAttribute("role", "status");
                    button.parentElement.after(feedback);
                }
                feedback.textContent = _t("Could not add the offer. Check availability and try again.");
            }
        } finally {
            this.adding = false;
            if (this.dialog) {
                this.search.disabled = false;
                this.more.disabled = false;
            }
            this.list?.querySelectorAll("button").forEach((item) => item.disabled = false);
            if (this.isGift) {
                this.updateGiftSelection();
            }
            button.disabled = false;
            button.setAttribute("aria-busy", "false");
            if (!isIconButton) {
                button.textContent = previousLabel;
            }
        }
    }
}

registry.category("public.interactions").add("ab_ecommerce_storefront.second_item_offer", StorefrontSecondItemOffer);

export class StorefrontBenefitOptions extends Interaction {
    static selector = ".ab-storefront-benefit-options";

    setup() {
        this.onSelect = this.onSelect.bind(this);
    }

    start() {
        this.el.addEventListener("click", this.onSelect);
    }

    destroy() {
        this.el.removeEventListener("click", this.onSelect);
    }

    onSelect(event) {
        const option = event.target.closest(".ab-storefront-benefit-option");
        if (!option || !this.el.contains(option)) {
            return;
        }
        const selected = option.getAttribute("aria-pressed") !== "true";
        for (const item of this.el.querySelectorAll(".ab-storefront-benefit-option")) {
            item.setAttribute("aria-pressed", String(selected && item === option));
        }
        this.el.dataset.selectedBenefitId = selected ? option.dataset.benefitId : "";
    }
}

registry.category("public.interactions").add("ab_ecommerce_storefront.benefit_options", StorefrontBenefitOptions);

export class StorefrontProductOfferCart extends Interaction {
    static selector = ".ab-storefront-product-page #product_detail";

    setup() {
        this.onCartClick = this.onCartClick.bind(this);
    }

    start() {
        this.el.addEventListener("click", this.onCartClick, true);
    }

    destroy() {
        this.el.removeEventListener("click", this.onCartClick, true);
    }

    onCartClick(event) {
        const button = event.target.closest("#add_to_cart, .o_we_buy_now");
        if (!button || !this.el.contains(button)) {
            return;
        }
        const offer = this.el.querySelector(".ab-storefront-product-second-offer[data-primary-product-id]");
        const productId = this.el.querySelector("input[name='product_id']")?.value;
        if (!offer || offer.dataset.primaryProductId !== productId) {
            return;
        }
        const trigger = offer.querySelector(
            ".ab-storefront-second-offer-trigger[data-offer-mode='choice'], " +
            ".ab-storefront-second-offer-trigger[data-offer-mode='auto_cheapest']",
        );
        if (trigger) {
            event.preventDefault();
            event.stopImmediatePropagation();
            trigger.click();
        }
    }
}

registry.category("public.interactions").add("ab_ecommerce_storefront.product_offer_cart", StorefrontProductOfferCart);
