import { Dialog } from "@web/core/dialog/dialog";
import { Component, onMounted, onWillUnmount, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

export class TemplatePreview extends Component {
    static template = "ab_ecommerce_editor.TemplatePreview";
    static props = { templateId: Number, language: String, expanded: { type: Boolean, optional: true } };

    setup() {
        this.root = useRef("preview");
        this.state = useState({ html: "", loaded: false, failed: false, scale: 0.25 });
        this.controller = new AbortController();
        onMounted(() => {
            this.resize = new ResizeObserver(([entry]) => {
                if (entry.contentRect.width > 0) this.state.scale = entry.contentRect.width / 1200;
            });
            this.resize.observe(this.root.el);
            this.observer = new IntersectionObserver((entries) => {
                if (!this.started && entries.some((entry) => entry.isIntersecting)) {
                    this.started = true;
                    this.observer.disconnect();
                    this.load();
                }
            });
            this.observer.observe(this.root.el);
        });
        onWillUnmount(() => {
            this.destroyed = true;
            this.controller.abort();
            clearTimeout(this.timer);
            this.observer?.disconnect();
            this.resize?.disconnect();
        });
    }

    get previewUrl() { return `/editor/template-preview/${this.props.templateId}?lang=${encodeURIComponent(this.props.language)}`; }
    get previewTitle() { return _t("Template preview"); }
    acceptsPreview(doc) { return doc.body.dataset.aeTemplateId === String(this.props.templateId); }

    async load() {
        this.timer = setTimeout(() => {
            this.controller.abort();
            this.state.failed = true;
        }, 20000);
        try {
            const response = await fetch(this.previewUrl, {
                credentials: "same-origin", cache: "no-store", signal: this.controller.signal,
            });
            if (!response.ok) throw new Error();
            const html = await response.text();
            if (this.destroyed) return;
            const doc = new DOMParser().parseFromString(html, "text/html");
            if (!this.acceptsPreview(doc, response)) throw new Error();
            this.preparePreview?.(doc);
            doc.querySelectorAll("script, iframe, object, embed, base, meta[http-equiv]").forEach((element) => element.remove());
            for (const image of doc.images) image.loading = "eager";
            this.state.html = "<!doctype html>" + doc.documentElement.outerHTML;
        } catch {
            if (!this.destroyed) this.state.failed = true;
            clearTimeout(this.timer);
        }
    }

    loaded() {
        if (this.destroyed || this.state.failed) return;
        clearTimeout(this.timer);
        if (this.props.expanded) {
            const doc = this.root.el.querySelector("iframe")?.contentDocument;
            doc?.documentElement.style.setProperty("overflow-y", "auto", "important");
            doc?.body.style.setProperty("overflow", "visible", "important");
        }
        this.state.loaded = true;
    }
}

export class DocumentPreview extends TemplatePreview {
    static props = { documentId: Number, language: String };

    get previewUrl() { return `/editor/preview/${this.props.documentId}?lang=${encodeURIComponent(this.props.language)}`; }
    get previewTitle() { return _t("Content preview"); }
    acceptsPreview(doc, response) {
        const identity = response.headers.get("X-Ab-Editor-Document");
        if (identity) return identity === String(this.props.documentId);
        const catalog = doc.getElementById("ae-native-catalog");
        return catalog && JSON.parse(catalog.textContent).document_id === this.props.documentId;
    }
    preparePreview(doc) {
        doc.querySelectorAll('header#top, footer#bottom, .o_frontend_to_backend_nav, .ab-editor-public > .alert').forEach((element) => element.remove());
        const style = doc.createElement("style");
        style.textContent = 'html,body{margin:0;overflow:hidden}html,body,#wrapwrap{min-height:0!important}#wrapwrap{padding:0!important}*,*::before,*::after{animation:none!important;transition:none!important}';
        doc.head.append(style);
    }
}

export class ReusableTemplatePreview extends Component {
    static template = "ab_ecommerce_editor.ReusableTemplatePreview";
    static components = { Dialog, TemplatePreview };
    static props = { close: Function, templateId: Number, language: String, name: String };
}
