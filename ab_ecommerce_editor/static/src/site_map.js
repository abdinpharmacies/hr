/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { Component, onMounted, onWillUnmount, useRef, useState } from "@odoo/owl";

export class EditorSiteMap extends Component {
    static template = "ab_ecommerce_editor.SiteMap";
    static props = { nodes: Array, sharedNodes: { type: Array, optional: true }, onOpen: Function, onBack: Function, previewCache: Map, cacheScope: String };

    setup() {
        this.root = useRef("map");
        this.sharedAccessHint = _t("Studio editor access is required to edit shared sections.");
        this.state = useState({ source: "/", links: {}, loaded: {}, failed: {}, requested: {}, html: {}, generation: 0 });
        this.visible = new Set();
        this.active = null;
        this.destroyed = false;
        onMounted(() => {
            this.observer = new IntersectionObserver((entries) => {
                for (const entry of entries) {
                    const url = entry.target.dataset.url;
                    if (entry.isIntersecting) this.visible.add(url);
                    else this.visible.delete(url);
                }
                this.loadVisible();
            }, { root: this.root.el });
            for (const card of this.root.el.querySelectorAll("[data-url]")) this.observer.observe(card);
        });
        onWillUnmount(() => {
            this.destroyed = true;
            this.observer?.disconnect();
            clearTimeout(this.active?.timer);
        });
    }

    get nodes() {
        const offset = this.props.sharedNodes?.length ? 350 : 0;
        const shared = (this.props.sharedNodes || []).map((node, index) => ({ ...node, x: 240 + index * 360, y: 30 }));
        return [...shared, ...this.props.nodes.map((node, index) => ({
            ...node,
            x: index === 0 ? 420 : 60 + ((index - 1) % 3) * 360,
            y: offset + (index === 0 ? 30 : 390 + Math.floor((index - 1) / 3) * 360),
        }))];
    }

    get height() { return (this.props.sharedNodes?.length ? 350 : 0) + 420 + Math.ceil((this.props.nodes.length - 1) / 3) * 360; }

    get connections() {
        const source = this.nodes.find((node) => node.url === this.state.source);
        if (!source) return [];
        return (this.state.links[source.url] || []).map((url) => {
            const target = this.nodes.find((node) => node.url === url);
            const x1 = source.x + 150;
            const y1 = source.y + 282;
            const x2 = target.x + 150;
            const y2 = target.y - 8;
            const bend = Math.max(60, Math.abs(y2 - y1) / 2);
            return { url, path: `M ${x1} ${y1} C ${x1} ${y1 + bend}, ${x2} ${y2 - bend}, ${x2} ${y2}` };
        });
    }

    outgoing(node) {
        if (node.kind === "shared") return [];
        return this.nodes.filter((target) => (this.state.links[node.url] || []).includes(target.url));
    }

    cacheKey(node) {
        return JSON.stringify(["shared-regions-v1", this.props.cacheScope, node.preview_url, node.document_id]);
    }

    loadVisible() {
        if (this.destroyed || this.active) return;
        const node = this.nodes.find((item) => this.visible.has(item.url) && !this.state.requested[item.url]);
        if (!node) return;
        const key = this.cacheKey(node);
        const cached = this.props.previewCache.get(key);
        if (cached && Date.now() - cached.created < 300000) {
            this.state.html[node.url] = cached.html;
            this.state.links[node.url] = cached.links;
        } else {
            this.props.previewCache.delete(key);
        }
        this.active = { url: node.url, timer: setTimeout(() => this.failPreview(node), 20000) };
        this.state.requested[node.url] = true;
    }

    finishPreview(node) {
        if (this.active?.url !== node.url) return;
        clearTimeout(this.active.timer);
        this.active = null;
        this.loadVisible();
    }

    failPreview(node) {
        if (this.destroyed || this.active?.url !== node.url) return;
        this.state.failed[node.url] = true;
        this.finishPreview(node);
    }

    refreshPreviews() {
        this.props.previewCache.clear();
        clearTimeout(this.active?.timer);
        this.active = null;
        Object.assign(this.state, { links: {}, loaded: {}, failed: {}, requested: {}, html: {}, generation: this.state.generation + 1 });
        this.loadVisible();
    }

    previewLoaded(node, event) {
        const frame = event.currentTarget;
        if (this.destroyed || !frame.isConnected || this.state.failed[node.url]) return;
        try {
            const doc = frame.contentDocument;
            const location = new URL(frame.contentWindow.location.href);
            if (location.href === "about:blank") return;
            const cached = location.href === "about:srcdoc" && this.state.html[node.url];
            if (!doc?.body || (!cached && location.origin !== window.location.origin) || !doc.querySelector("#wrapwrap")) {
                this.failPreview(node);
                return;
            }
            doc.querySelectorAll("#ab-speed-launcher, .o_frontend_to_backend_nav, .ab-storefront-page-loader").forEach((element) => element.remove());
            const normalize = (path) => path.replace(/^\/(?:ar|ar_001|en|en_US)(?=\/|$)/, "").replace(/\/$/, "") || "/";
            const links = new Set();
            const base = cached ? doc.baseURI : location.href;
            for (const anchor of doc.querySelectorAll("a[href]")) {
                const url = new URL(anchor.getAttribute("href"), base);
                if (url.origin !== window.location.origin) continue;
                const normalized = normalize(url.pathname);
                const path = normalized === "/shop/category" && url.searchParams.get("deal") === "discount" ? "/shop/offers" : { "/offers": "/shop/offers", "/categories": "/shop/category" }[normalized] || normalized;
                if (path !== node.url && this.props.nodes.some((target) => target.url === path)) links.add(path);
            }
            if (!doc.getElementById("ae-map-preview-style")) {
                const style = doc.createElement("style");
                style.id = "ae-map-preview-style";
                style.textContent = "html,body{overflow:hidden!important}header.o_main_navbar,.o_frontend_to_backend_nav{display:none!important}*,*::before,*::after{animation:none!important;transition:none!important}";
                doc.head.appendChild(style);
            }
            for (const image of doc.querySelectorAll("img")) {
                if (image.getBoundingClientRect().top < 752) image.loading = "eager";
            }
            if (node.kind === "shared") {
                const height = Math.max(1, doc.querySelector("#wrapwrap").getBoundingClientRect().height);
                const scale = Math.min(.25, 188 / height);
                frame.style.height = `${Math.max(752, height)}px`;
                frame.style.transform = `scale(${scale})`;
                frame.style.left = `${(300 - 1200 * scale) / 2}px`;
            }
            this.state.links[node.url] = [...links];
            this.state.loaded[node.url] = true;
            this.state.failed[node.url] = false;
            if (!cached) {
                const snapshot = doc.documentElement.cloneNode(true);
                snapshot.querySelectorAll("script, base, meta[http-equiv], iframe, object, embed, input, textarea, select").forEach((element) => element.remove());
                const baseElement = doc.createElement("base");
                baseElement.href = location.href;
                snapshot.querySelector("head").prepend(baseElement);
                const html = "<!DOCTYPE html>" + snapshot.outerHTML;
                if (html.length < 2000000) {
                    const cache = this.props.previewCache;
                    const key = this.cacheKey(node);
                    cache.delete(key);
                    while (cache.size >= 24) cache.delete(cache.keys().next().value);
                    cache.set(key, { html, links: [...links], created: Date.now() });
                }
            }
            this.finishPreview(node);
        } catch {
            this.failPreview(node);
        }
    }
}
