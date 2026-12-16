import { Component, onWillStart, onWillDestroy, useEffect, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { rpc } from "@web/core/network/rpc";

export const PRODUCT_PRESETS = [
    { source: "best_sellers", label: _t("Best sellers"), icon: "fa fa-star", hint: _t("Automatically ranked by sales on this website.") },
    { source: "selected", label: _t("Selected products"), icon: "fa fa-check-square-o", hint: _t("Choose products and arrange them yourself.") },
    { source: "new_arrivals", label: _t("New arrivals"), icon: "fa fa-clock-o", hint: _t("Automatically show the newest published products.") },
    { source: "offers", label: _t("Current offers"), icon: "fa fa-tags", hint: _t("Show products with active storefront offers.") },
    { source: "category", label: _t("Category products"), icon: "fa fa-th-large", hint: _t("Show products from a category and its subcategories.") },
];
export const PRODUCT_LAYOUTS = [
    { value: "grid", label: _t("Product grid") },
    { value: "carousel", label: _t("Product carousel") },
    { value: "banner", label: _t("Banner and products") },
    { value: "banner_top", label: _t("Top banner and products") },
    { value: "compact", label: _t("Compact list") },
];

export class StorefrontSectionLayout extends Component {
    static template = "ab_ecommerce_editor.StorefrontSectionLayout";
    static components = { Dialog };
    static props = { close: Function, apply: Function, block: Object, markup: String, direction: String, label: String };

    setup() {
        this.title = this.props.label;
        this.layouts = [
            { value: "standard", label: _t("Original layout") },
            { value: "cards", label: _t("Section cards") },
            { value: "stacked", label: _t("Stacked layout") },
        ];
        this.state = useState({ layout: this.props.block.style?.section_layout || "standard", busy: false, error: "" });
        this.previews = new Map();
        onWillDestroy(() => { this.destroyed = true; });
    }

    preview(layout) {
        if (!this.previews.has(layout)) {
            const doc = new DOMParser().parseFromString(this.props.markup, "text/html");
            const root = doc.querySelector("#wrap, [data-ae-native-page]") || doc.body;
            root.dataset.aeSectionLayout = layout;
            for (const node of doc.querySelectorAll("script, header#top, footer#bottom, .o_frontend_to_backend_nav")) node.remove();
            const reset = doc.createElement("style");
            reset.textContent = "html,body,#wrapwrap{margin:0!important;padding:0!important;min-height:0!important}html,body{overflow:auto!important}*,*::before,*::after{animation:none!important;transition:none!important}";
            doc.head.append(reset);
            for (const image of doc.querySelectorAll("img")) image.loading = "eager";
            for (const nested of root.querySelectorAll("[data-ae-section-layout]")) nested.removeAttribute("data-ae-section-layout");
            this.previews.set(layout, "<!DOCTYPE html>" + doc.documentElement.outerHTML);
        }
        return this.previews.get(layout);
    }

    async apply() {
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            await this.props.apply({ ...this.props.block, style: { ...this.props.block.style, section_layout: this.state.layout } });
            this.props.close();
        } catch (error) { if (!this.destroyed) this.state.error = error.message; }
        finally { if (!this.destroyed) this.state.busy = false; }
    }
}

export function productSectionUrl(block, websiteId, language) {
    const value = { ...block };
    delete value.sourceId;
    return `/editor/product-section/${websiteId}?${new URLSearchParams({ block: JSON.stringify(value), lang: language })}`;
}

export function loadProductSection(block, websiteId, language) {
    const value = { ...block };
    delete value.sourceId;
    return rpc('/editor/product-section/render', { website_id: websiteId, block: value, lang: language });
}

export class ProductSectionPreview extends Component {
    static template = 'ab_ecommerce_editor.ProductSectionPreview';
    static props = { block: Object, websiteId: Number, language: String, loaded: { type: Function, optional: true }, scrollable: { type: Boolean, optional: true }, decorative: { type: Boolean, optional: true }, rendered: { type: Function, optional: true } };
    setup() {
        this.state = useState({ html: '', error: '' });
        onWillDestroy(() => { this.destroyed = true; this.previewObserver?.disconnect(); });
        useEffect(() => {
            let cancelled = false;
            const timer = setTimeout(async () => {
                try {
                    const html = await loadProductSection(this.props.block, this.props.websiteId, this.props.language);
                    if (!cancelled) { this.state.html = html; this.state.error = ''; this.props.rendered?.(html); }
                } catch (error) { if (!cancelled) { this.state.error = error.message; this.props.rendered?.('', error.message); } }
            }, 120);
            return () => { cancelled = true; clearTimeout(timer); };
        }, () => [JSON.stringify(this.props.block), this.props.websiteId, this.props.language]);
    }
    loaded(event) {
        if (this.props.decorative) {
            const frame = event.currentTarget;
            this.previewObserver?.disconnect();
            const section = frame.contentDocument?.querySelector('.ab-editor-products, .ab-editor-products__empty');
            if (section) {
                const fit = () => {
                    if (this.destroyed || !frame.isConnected) return;
                    const bounds = section.getBoundingClientRect();
                    const host = frame.parentElement;
                    if (!bounds.width || !bounds.height || !host.clientWidth || !host.clientHeight) return;
                    const scale = Math.min(host.clientWidth / bounds.width, host.clientHeight / bounds.height);
                    Object.assign(frame.style, {
                        height: `${Math.ceil(bounds.bottom)}px`,
                        left: `${(host.clientWidth - bounds.width * scale) / 2 - bounds.left * scale}px`,
                        top: `${(host.clientHeight - bounds.height * scale) / 2 - bounds.top * scale}px`,
                        transform: `scale(${scale})`,
                    });
                    frame.classList.add('is-loaded');
                };
                this.previewObserver = new ResizeObserver(fit);
                this.previewObserver.observe(frame.parentElement);
                this.previewObserver.observe(section);
                for (const image of section.querySelectorAll('img')) image.loading = 'eager';
                fit();
            }
        }
        if (this.props.scrollable && event.target.contentDocument) {
            event.target.contentDocument.documentElement.style.setProperty('overflow-y', 'auto', 'important');
            event.target.contentDocument.body.style.setProperty('overflow', 'visible', 'important');
        }
        this.props.loaded?.(event);
    }
}

export class SectionLibrary extends Component {
    static template = "ab_ecommerce_editor.SectionLibrary";
    static components = { Dialog, ProductSectionPreview };
    static props = { close: Function, apply: Function, websiteId: Number, language: String, direction: String, kind: String, allowLinked: Boolean, source: { type: String, optional: true }, block: { type: Object, optional: true }, templates: Array, save: Function };

    setup() {
        this.orm = useService("orm");
        this.presets = PRODUCT_PRESETS;
        this.layouts = PRODUCT_LAYOUTS;
        this.title = _t("Section library");
        const block = this.props.block;
        this.state = useState({
            search: "", results: [], selected: [], categories: [],
            busy: false, searching: false, error: "", layoutPreviews: {},
            config: { source: this.props.source || "best_sellers", layout: "grid", limit: 8, product_ids: [], category_id: 0, title: "", label: "", url: "/shop", banner_title: "", banner_image: "", ...block?.config },
            design: JSON.parse(JSON.stringify(block?.design || {})),
        });
        this.sequence = 0;
        onWillStart(async () => {
            try {
                const [categories, selected] = await Promise.all([
                    this.choices({ categories: true }),
                    this.state.config.product_ids.length ? this.choices({ product_ids: this.state.config.product_ids }) : [],
                ]);
                if (this.destroyed) return;
                this.state.categories = categories;
                this.state.selected = selected;
                if (this.state.config.category_id && !categories.some((item) => item.id === this.state.config.category_id)) {
                    const extra = await this.choices({ categories: true, product_ids: [this.state.config.category_id] });
                    if (!this.destroyed) this.state.categories.push(...extra);
                }
            } catch (error) { if (!this.destroyed) this.state.error = error.data?.message || error.message; }
        });
        onWillDestroy(() => { this.destroyed = true; this.sequence++; this.categorySequence = (this.categorySequence || 0) + 1; clearTimeout(this.searchTimer); clearTimeout(this.categoryTimer); });
    }

    previewRendered(layout, html, error = "") {
        if (!this.destroyed) this.state.layoutPreviews[layout] = { html, error };
    }

    layoutBlock(layout) {
        const block = this.draftBlock;
        block.config.layout = layout;
        return block;
    }

    previewLoaded(event) {
        const doc = event.target.contentDocument;
        if (doc) {
            doc.documentElement.style.setProperty('overflow-y', 'auto', 'important');
            doc.body.style.setProperty('overflow', 'visible', 'important');
        }
    }

    choices(options = {}) {
        return this.orm.call("ab_ecommerce_editor_document", "product_section_choices", [this.props.websiteId], options);
    }
    get cardDesigns() { return this.props.templates.filter((item) => item.website_id[0] === this.props.websiteId && item.scope === "product_card"); }
    get cardVariant() {
        const values = this.state.design.product_card || {};
        return values.variant || this.cardDesigns.find((item) => item.id === values.template_id)?.blocks[0]?.design?.product_card?.variant || 'standard';
    }
    get sourceHint() { return this.presets.find((item) => item.source === this.state.config.source)?.hint; }
    get draftBlock() { return { ...(this.props.block?.layer_name ? { layer_name: this.props.block.layer_name } : {}), id: this.props.block?.id || "product_preview", type: "product_section", active: this.props.block?.active !== false, style: this.props.block?.style || {}, ...(this.props.block?.content ? { content: this.props.block.content } : {}), ...(this.props.block?.rich_text ? { rich_text: this.props.block.rich_text } : {}), config: JSON.parse(JSON.stringify(this.state.config)), design: JSON.parse(JSON.stringify(this.state.design)) }; }
    get previewUrl() { return productSectionUrl(this.draftBlock, this.props.websiteId, this.props.language); }
    get selectedProducts() { return this.state.config.product_ids.map((id) => this.state.selected.find((item) => item.id === id) || { id, name: _t("Product unavailable on this website") }); }

    update(key, event) { this.state.config[key] = ["limit", "category_id"].includes(key) ? Number(event.target.value) : event.target.value; this.state.error = ""; }
    updateCard(event) { this.state.design.product_card = event.target.value ? { template_id: Number(event.target.value) } : { variant: "standard" }; }
    updateVariant(event) { this.state.design.product_card = { ...this.state.design.product_card, variant: event.target.value }; }

    searchProducts(event) {
        this.state.search = event.target.value;
        clearTimeout(this.searchTimer);
        const sequence = ++this.sequence;
        this.searchTimer = setTimeout(async () => {
            this.state.searching = true;
            try {
                const results = await this.choices({ query: this.state.search });
                if (!this.destroyed && sequence === this.sequence) this.state.results = results;
            } catch (error) { if (!this.destroyed && sequence === this.sequence) this.state.error = error.message; }
            finally { if (!this.destroyed && sequence === this.sequence) this.state.searching = false; }
        }, 250);
    }
    searchCategories(event) {
        const query = event.target.value;
        const sequence = this.categorySequence = (this.categorySequence || 0) + 1;
        clearTimeout(this.categoryTimer);
        this.categoryTimer = setTimeout(async () => {
            try {
                const results = await this.choices({ query, categories: true });
                if (this.destroyed || sequence !== this.categorySequence) return;
                const selected = this.state.categories.find((item) => item.id === this.state.config.category_id);
                this.state.categories = selected && !results.some((item) => item.id === selected.id) ? [selected, ...results] : results;
            } catch (error) { if (!this.destroyed && sequence === this.categorySequence) this.state.error = error.message; }
        }, 250);
    }
    addProduct(product) {
        if (this.state.config.product_ids.includes(product.id) || this.state.config.product_ids.length >= 24) return;
        this.state.config.product_ids.push(product.id);
        if (!this.state.selected.some((item) => item.id === product.id)) this.state.selected.push(product);
    }
    removeProduct(id) { this.state.config.product_ids = this.state.config.product_ids.filter((item) => item !== id); }
    moveProduct(index, delta) {
        const ids = this.state.config.product_ids;
        if (index + delta < 0 || index + delta >= ids.length) return;
        [ids[index], ids[index + delta]] = [ids[index + delta], ids[index]];
    }
    validate() {
        if (!Number.isInteger(this.state.config.limit) || this.state.config.limit < 1 || this.state.config.limit > 24) this.state.error = _t("Choose between 1 and 24 products.");
        else if (this.state.config.source === "selected" && !this.state.config.product_ids.length) this.state.error = _t("Choose at least one product.");
        else if (this.state.config.source === "category" && !this.state.config.category_id) this.state.error = _t("Choose a category.");
        else this.state.error = "";
        return !this.state.error;
    }
    async apply() {
        if (this.state.busy || !this.validate()) return;
        this.state.busy = true;
        try { await this.props.apply(this.draftBlock); this.props.close(); }
        catch (error) { this.state.error = error.message; }
        finally { if (!this.destroyed) this.state.busy = false; }
    }
    async save() {
        if (this.state.busy || !this.validate()) return;
        const name = window.prompt(_t("Reusable block name"));
        if (!name?.trim()) return;
        this.state.busy = true;
        try { await this.props.save(name.trim(), this.draftBlock); }
        catch (error) { this.state.error = error.message; }
        finally { if (!this.destroyed) this.state.busy = false; }
    }

}
