import { Component, onMounted, onWillDestroy, useEffect, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export async function loadThemes() {
    const response = await fetch("/ab_ecommerce_editor/static/src/themes.json");
    if (!response.ok) throw new Error(_t("Themes could not be loaded."));
    return response.json();
}

export function themeStyle(theme, palettes, overrides = {}) {
    const base = !theme || theme === "standard" ? (Object.keys(overrides).length ? palettes?.standard : {}) : palettes?.[theme];
    return Object.entries({ ...base, ...overrides }).map(([key, value]) => `--ae-theme-${key}:${value}${key === "radius" && typeof value === "number" ? "px" : ""}`).join(";");
}

export function renderSeasonal(root, style, language) {
    if (!root) return;
    root.querySelector(":scope > .ae-seasonal")?.remove();
    const settings = style.seasonal || {};
    if (!settings.enabled) return;
    const doc = root.ownerDocument;
    const banner = doc.createElement("div");
    banner.className = "ae-seasonal";
    banner.dataset.snow = settings.snow || "light";
    banner.dataset.garland = String(settings.garland !== false);
    banner.dataset.position = settings.position || "end";
    const message = doc.createElement("span");
    message.className = "ae-seasonal__message";
    message.textContent = (language.startsWith("ar") ? settings.message_ar : settings.message_en) ?? (root.dataset.aeNewYearGreeting || _t("Happy New Year!"));
    banner.append(message);
    if (settings.santa !== false) {
        const santa = doc.createElement("img");
        santa.className = "ae-seasonal__santa";
        santa.src = "/ab_ecommerce_editor/static/src/img/new-year-santa.svg";
        santa.alt = "";
        santa.width = 144;
        santa.height = 128;
        banner.append(santa);
    }
    root.prepend(banner);
}

export class ThemeSettingsDialog extends Component {
    static template = "ab_ecommerce_editor.ThemeSettingsDialog";
    static components = { Dialog };
    static props = { close: Function, tokens: Object, palettes: Object, apply: Function };

    setup() {
        this.title = _t("Theme settings");
        this.state = useState(JSON.parse(JSON.stringify(this.props.tokens)));
        this.labels = { primary: _t("Primary color"), dark: _t("Hover color"), background: _t("Page background"), surface: _t("Card background"), ink: _t("Content color"), soft: _t("Soft background"), border: _t("Card border") };
        this.themeNames = { standard: _t("Standard"), new_year: _t("New Year"), ocean: _t("Ocean"), violet: _t("Violet"), sand: _t("Sand") };
    }
    get radius() { return parseInt(this.palette.radius) || 0; }
    get seasonal() { return this.state.seasonal || {}; }
    get palette() { return { ...this.props.palettes[this.state.theme || "standard"], ...this.state.palette }; }
    change(key, event, group) {
        const value = event.target.type === "checkbox" ? event.target.checked : event.target.type === "range" ? Number(event.target.value) : event.target.value;
        if (group) this.state[group] = { ...this.state[group], [key]: value };
        else this.state[key] = value;
    }
    reset() { delete this.state.palette; }
    apply() { this.props.apply(JSON.parse(JSON.stringify(this.state))); this.props.close(); }
}

export async function loadHomepageThemePreview(websiteId, theme, language, signal) {
    const response = await fetch(`/editor/theme-preview/${websiteId}/${theme}?lang=${language}`, { signal, cache: "no-store" });
    if (!response.ok) throw new Error(_t("Preview unavailable"));
    const html = await response.text();
    const doc = new DOMParser().parseFromString(html, "text/html");
    if (!doc.querySelector("#wrap.ab-editor-homepage")) throw new Error(_t("Preview unavailable"));
    doc.querySelectorAll("script, iframe, object, embed, base, meta[http-equiv], .o_frontend_to_backend_nav, #ab-speed-launcher").forEach((node) => node.remove());
    for (const element of doc.querySelectorAll("*")) {
        for (const attribute of [...element.attributes]) {
            if (attribute.name.toLowerCase().startsWith("on")) element.removeAttribute(attribute.name);
        }
    }
    for (const image of doc.images) image.loading = "eager";
    const reset = doc.createElement("style");
    reset.textContent = "html,body{margin:0;overflow:hidden}*,*::before,*::after{animation:none!important;transition:none!important}";
    doc.head.append(reset);
    return "<!doctype html>" + doc.documentElement.outerHTML;
}

export class ThemeHomepagePreview extends Component {
    static template = "ab_ecommerce_editor.ThemeHomepagePreview";
    static props = { html: String, failed: Boolean, expanded: { type: Boolean, optional: true } };

    setup() {
        this.root = useRef("preview");
        this.state = useState({ scale: 0.25, loaded: false, failed: false, height: 1000 });
        onMounted(() => {
            this.resize = new ResizeObserver(([entry]) => {
                if (entry.contentRect.width > 0) {
                    const scale = entry.contentRect.width / 1200;
                    this.state.scale = scale;
                    if (this.props.expanded) this.state.height = entry.contentRect.height / scale;
                }
            });
            this.resize.observe(this.root.el);

        });
        useEffect(() => {
            this.state.loaded = false;
            this.state.failed = false;
            clearTimeout(this.timer);
            if (this.props.html && !this.props.failed) this.timer = setTimeout(() => { this.state.failed = true; }, 15000);
        }, () => [this.props.html, this.props.failed]);
        onWillDestroy(() => { this.resize?.disconnect(); clearTimeout(this.timer); });
    }

    loaded() {
        if (this.props.expanded) {
            const doc = this.root.el.querySelector("iframe")?.contentDocument;
            doc?.documentElement.style.setProperty("overflow-y", "auto", "important");
            doc?.body.style.setProperty("overflow", "visible", "important");
        }
        clearTimeout(this.timer);
        this.state.loaded = true;
        this.state.failed = false;
    }
}

export class HomepageThemeDialog extends Component {
    static template = "ab_ecommerce_editor.HomepageThemeDialog";
    static components = { Dialog, ThemeHomepagePreview };
    static props = { close: Function, html: String };

    setup() { this.title = _t("Homepage preview"); }
}

export class ThemePicker extends Component {
    static template = "ab_ecommerce_editor.ThemePicker";
    static components = { Dialog, ThemeHomepagePreview };
    static props = { close: Function, websiteId: Number, language: String, info: Object, canPublish: Boolean, palettes: Object, rename: Function, setDefault: Function, copy: Function, choose: Function };

    setup() {
        this.dialog = useService("dialog");
        this.title = _t("Themes");
        this.state = useState({ selected: this.props.info.working, editing: this.props.info.working, info: { ...this.props.info }, busy: false, error: "", previews: {}, failures: {} });
        this.controllers = new Set();
        onMounted(() => this.loadPreviews());
        onWillDestroy(() => { this.destroyed = true; this.previewClose?.(); for (const controller of this.controllers) controller.abort(); });
    }

    get themes() {
        return [{ id: "standard", label: this.state.info.standard_name || _t("Standard"), hint: _t("The original production storefront."), document_id: false },
            ...this.state.info.themes.map((theme) => ({ ...theme, label: theme.name, hint: _t("Independent homepage copy.") }))];
    }

    get selectedTheme() { return this.themes.find((theme) => theme.id === this.state.selected); }
    get canSetDefault() { return this.props.canPublish && !!this.selectedTheme && this.state.selected !== this.state.info.default; }

    async loadPreviews() {
        const pending = this.themes.map((theme) => theme.id);
        const worker = async () => { while (!this.destroyed && pending.length) await this.loadPreview(pending.shift()); };
        await Promise.all([worker(), worker()]);
    }

    async loadPreview(id) {
        if (this.destroyed) return;
        const controller = new AbortController();
        this.controllers.add(controller);
        const timer = setTimeout(() => controller.abort(), 12000);
        try {
            const html = await loadHomepageThemePreview(this.props.websiteId, id, this.props.language, controller.signal);
            if (this.destroyed) return;
            this.state.previews[id] = html;
            this.state.failures[id] = false;
        } catch {
            if (!this.destroyed) this.state.failures[id] = true;
        } finally { clearTimeout(timer); this.controllers.delete(controller); }
    }

    openPreview(id) {
        if (this.state.busy || !this.state.previews[id] || this.previewClose) return;
        this.previewClose = this.dialog.add(HomepageThemeDialog, { html: this.state.previews[id] }, { onClose: () => { this.previewClose = null; } });
    }

    async run(action) {
        if (this.state.busy) return;
        this.state.busy = true;
        this.state.error = "";
        try { await action(); }
        catch (error) { if (!this.destroyed) this.state.error = error.data?.message || error.message; }
        finally { if (!this.destroyed) this.state.busy = false; }
    }

    async selectTheme(id) {
        if (this.state.busy || this.destroyed) return;
        const theme = this.themes.find((item) => item.id === id);
        if (!theme) return;
        if (this.state.editing === id) { this.state.selected = id; return; }
        return this.run(async () => {
            const info = await this.props.choose(theme.document_id);
            if (info && !this.destroyed) {
                this.state.info = info;
                this.state.selected = info.working;
                this.state.editing = info.working;
            }
        });
    }

    async rename(id) {
        if (this.state.busy) return;
        const theme = this.themes.find((item) => item.id === id);
        if (!theme) return;
        const name = window.prompt(_t("Theme name"), theme.label);
        if (!name?.trim()) return;
        return this.run(async () => { const info = await this.props.rename(theme.document_id, name.trim()); if (!this.destroyed) { this.state.info = info; this.state.editing = info.working; } });
    }

    async setDefault() {
        if (!this.canSetDefault) return;
        return this.run(async () => {
            const info = await this.props.setDefault(this.selectedTheme.document_id);
            if (!this.destroyed && info) { this.state.info = info; this.state.editing = info.working; await this.loadPreview(this.state.selected); }
        });
    }

    async copy() {
        if (this.state.busy || !this.selectedTheme) return;
        const source = this.selectedTheme;
        const name = window.prompt(_t("Theme name"), `${source.label} ${_t("Copy")}`);
        if (!name?.trim()) return;
        return this.run(async () => {
            const result = await this.props.copy(source.document_id, name.trim());
            if (this.destroyed || !result) return;
            this.state.info = result.info;
            this.state.editing = result.info.working;
            this.state.selected = `theme_${result.document_id}`;
            await this.loadPreview(this.state.selected);
            if (source.document_id) await this.loadPreview(source.id);
        });
    }
}
