/** @odoo-module **/

import { Component, markRaw, onMounted, onPatched, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { getBundle, loadBundle } from "@web/core/assets";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { useSetupAction } from "@web/search/action_hook";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

import { ThemePicker, ThemeSettingsDialog, renderSeasonal, HomepageThemeDialog, loadHomepageThemePreview, loadThemes, themeStyle } from "./themes";

import { EditorSiteMap } from "./site_map";
import { TemplatePreview, DocumentPreview, ReusableTemplatePreview } from "./template_preview";
import { loadIconCatalog, renderAddedIcons } from "./section_icon";
import { loadNativePage, nativeFieldValue, nativeSectionDocument } from "./native_page_parts";
import { InlineTextEditor } from "./inline_text";
import { useEditorNotification } from "./notifications";
import { reconcileRichText, renderRichText, textRuns } from "./rich_text";
import { synchronizeDesign } from "./bilingual_design";
import { StorefrontSectionLayout, SectionLibrary, ProductSectionPreview, PRODUCT_PRESETS, productSectionUrl, loadProductSection } from "./section_library";

const clone = (value) => JSON.parse(JSON.stringify(value));
const LAYOUT_FIELDS = ["tools_open", "layers_open", "inspector_open", "canvas_toolbar_open", "dark_mode", "tools_width", "layers_height", "inspector_width"];

const DOCUMENT_FIELDS = [
    "name", "kind", "native_path", "shared_theme_id", "website_id", "slug", "category", "image_url", "title_en", "title_ar",
    "summary_en", "summary_ar", "blocks_en", "blocks_ar", "design_tokens", "web_overrides",
    "flutter_overrides", "seo_title_en", "seo_title_ar", "seo_description_en", "seo_description_ar",
    "state", "scheduled_at", "published_at", "published_revision_id", "version", "active", "write_date", "draft_token",
];
const EDITABLE_FIELDS = DOCUMENT_FIELDS.filter((field) => ![
    "state", "scheduled_at", "published_at", "published_revision_id", "version", "active", "write_date", "draft_token", "native_path", "shared_theme_id",
].includes(field));
const BLOCKS = [
    { type: "website_section", label: _t("Website section"), icon: "fa fa-columns" },
    { type: "hero", label: _t("Hero"), icon: "fa fa-window-maximize" },
    { type: "heading", label: _t("Heading"), icon: "fa fa-header" },
    { type: "text", label: _t("Text"), icon: "fa fa-align-left" },
    { type: "image", label: _t("Image"), icon: "fa fa-image" },
    { type: "button", label: _t("Button"), icon: "fa fa-hand-pointer-o" },
    { type: "divider", label: _t("Divider"), icon: "fa fa-minus" },
];
const HOME_BLOCKS = [
    { type: "home_slider", label: _t("Banner slider"), icon: "fa fa-picture-o" },
    { type: "home_offers", label: _t("Current offers"), icon: "fa fa-tags" },
    { type: "home_services", label: _t("Service benefits"), icon: "fa fa-shield" },
    { type: "home_categories", label: _t("Shop categories"), icon: "fa fa-th-large" },
    { type: "home_best_sellers", label: _t("Best sellers"), icon: "fa fa-star" },
    { type: "home_history", label: _t("Recently viewed"), icon: "fa fa-history" },
    { type: "home_feedback", label: _t("Pharmacy highlights"), icon: "fa fa-heart-o" },
    { type: "home_reviews", label: _t("Customer reviews"), icon: "fa fa-comments-o" },
    { type: "home_support", label: _t("Customer support"), icon: "fa fa-phone" },
];
const FONTS = ["system", "arabic", "georgia", "monospace"];
const DEFAULT_BLOCK = {
    hero: { title: _t("A fresh story starts here"), body: _t("Share a clear message with your customers."), label: _t("Explore"), url: "/shop" },
    heading: { title: _t("Your heading") },
    text: { body: _t("Write your story here.") },
    image: { url: "", alt: "" },
    button: { label: _t("Explore"), url: "/shop" },
    divider: {},
};

export class EditorWorkspace extends Component {
    static template = "ab_ecommerce_editor.Workspace";
    static props = { ...standardActionServiceProps };
    static components = { EditorSiteMap, TemplatePreview, DocumentPreview, ProductSectionPreview, Dropdown, DropdownItem };

    setup() {
        this.orm = useService("orm");
        this.previewStyles = "";
        this.siteMapPreviewCache = new Map();
        this.nativeSectionDocuments = new Map();
        onPatched(() => { this.refreshNativePreviews(); this.ensureNativeEditor(); });
        this.dialog = useService("dialog");
        this.notification = useEditorNotification();
        this.root = useRef("root");
        this.motionAnimations = new Set();
        this.panelAnimations = new Set();
        this.panelTransition = null;
        this.nativeObservers = new Map();
        this.stageObserver = new ResizeObserver(() => this.resizePreview());
        this.motionPositions = null;
        this.pressTimer = null;
        this.pressStart = null;
        this.ignorePreviewClickId = null;
        this.removingIds = new Set();
        this.savedDraftSnapshot = null;
        this.destroyed = false;
        this.layoutId = null;
        this.layoutTimer = null;
        this.layoutSaving = Promise.resolve();
        this.resizeSession = null;
        this.state = useState({
            layoutSession: null, layoutKey: 0, layoutDirty: false, layoutReady: false, layoutCanUndo: false, layoutCanRedo: false, layoutOutline: [], layoutMutation: false, layoutSaving: false, pageSettingsOpen: false, editorError: "",
            inlineActiveId: null, inlineToolbar: null, inlineColor: null, inlineColorValue: "", nativeSources: {}, componentSchema: {}, previewScale: 1, nativeFields: {}, siteMap: null, workingTheme: "", ready: false, workspaceOpen: false, view: "library", filter: "all", documents: [], templates: [], websites: [], templateId: null, websiteId: null,
            sectionThumbnails: {}, homeFields: [], paletteDragType: null, currentId: null, draft: null, selectedId: null, armedDeleteId: null, actionMenuId: null, deletedBlocks: [], trashOpen: false, inspector: "content", language: "en_US",
            device: "desktop", toolsOpen: true, layersOpen: true, inspectorOpen: true, canvasToolbarOpen: true, darkMode: false, toolsWidth: 224, layersHeight: 180, inspectorWidth: 290, history: [], future: [], dirty: false, busy: false, canReview: false,
            canPublish: false, scheduleAt: "", dragId: null, templateDragId: null, trashDragId: null, trashDropActive: false, dropId: null, dropAfter: false, navigating: false, versions: [],
        });
        this.inlineText = new InlineTextEditor({
            canEdit: (context) => !this.isLocked && context.scope === this.trashScope && context.language === this.state.language,
            canResume: (context) => this.state.selectedId === context.id,
            formatting: (element, context) => this.blocks.find((block) => block.id === context.id)?.rich_text?.[context.key],
            toolbarContains: (element) => !!element?.closest?.(".ab_editor__inline-toolbar"),
            toolbar: (session) => this.updateInlineToolbar(session),
            value: (element, context) => {
                const block = this.blocks.find((item) => item.id === context.id);
                return context.native ? block?.content?.[context.key] ?? element.dataset.aeSaved ?? element.textContent : block?.[context.key];
            },
            start: (session) => {
                session.before = { draft: clone(this.state.draft), history: [...this.state.history], future: [...this.state.future] };
                this.cancelPreviewPress();
                this.state.inlineActiveId = session.context.id;
                this.state.selectedId = session.context.id;
                this.state.armedDeleteId = null;
                this.state.actionMenuId = null;
            },
            change: (session, value, first, formatting) => {
                if (this.isLocked || session.context.scope !== this.trashScope) return;
                const update = (draft) => {
                    const field = session.context.language === "ar_001" ? "blocks_ar" : "blocks_en";
                    if (field === "blocks_ar" && !draft.blocks_ar?.length && draft.kind !== "homepage") draft.blocks_ar = clone(draft.blocks_en || []);
                    const block = draft[field]?.find((item) => item.id === session.context.id);
                    if (!block) return;
                    if (session.context.native) block.content = { ...block.content, [session.context.key]: value };
                    else block[session.context.key] = value;
                    block.rich_text = { ...block.rich_text };
                    if (formatting) block.rich_text[session.context.key] = formatting;
                    else delete block.rich_text[session.context.key];
                    if (!Object.keys(block.rich_text).length) delete block.rich_text;
                };
                if (first) this.edit(update);
                else {
                    const draft = clone(this.state.draft);
                    update(draft);
                    this.state.draft = draft;
                    this.refreshDirty();
                }
            },
            finish: (session, cancel) => {
                if (cancel && session.changed && session.context.scope === this.trashScope) {
                    this.state.draft = session.before.draft;
                    this.state.history = session.before.history;
                    this.state.future = session.before.future;
                    this.refreshDirty();
                }
                this.state.inlineActiveId = null;
                this.state.inlineToolbar = null;
                this.state.inlineColor = null;
            },
            save: () => this.saveDraft(),
            history: (redo) => {
                if (this.isLocked || !(redo ? this.state.future : this.state.history).length) return false;
                redo ? this.redo() : this.undo();
                return true;
            },
        });
        useSetupAction({
            beforeLeave: () => { this.inlineText.finish(); return !(this.state.dirty || this.state.layoutDirty) || window.confirm(_t("Discard unsaved changes?")); },
            beforeUnload: this.beforeUnload,
        });
        onWillStart(async () => {
            const [review, publish] = await Promise.all([
                user.hasGroup("ab_ecommerce_editor.group_editor_reviewer"),
                user.hasGroup("ab_ecommerce_editor.group_editor_publisher"),
            ]);
            this.state.canReview = review;
            this.state.canPublish = publish;
            this.themes = await loadThemes();
            this.state.componentSchema = await this.orm.call("ab_ecommerce_editor_document", "component_palette", []);
            const [, , assets] = await Promise.all([this.loadLibrary(), this.loadLayout(), getBundle("web.assets_frontend")]);
            this.previewStyles = assets.cssLibs.map((url) => {
                const link = document.createElement("link");
                link.rel = "stylesheet";
                link.href = url;
                return link.outerHTML;
            }).join("");
            this.state.ready = true;
        });
        onMounted(() => {
            this.ensureNativeEditor();
            window.addEventListener("keydown", this.onKeydown);
            window.addEventListener("pointermove", this.onResizeMove);
            window.addEventListener("pointerup", this.endResize);
            window.addEventListener("pointercancel", this.endResize);
        });
        onWillUnmount(() => {
            if (this.layoutTimer) this.saveLayout(true);
            this.destroyed = true;
            this.themePickerClose?.();
            this.themeSettingsClose?.();
            this.standardThemeController?.abort();
            this.reusablePreviewClose?.();
            this.addIconClose?.();
            this.inlineText.destroy();
            this.siteMapPreviewCache.clear();
            this.nativeSectionDocuments.clear();
            this.stageObserver.disconnect();
            for (const { observer } of this.nativeObservers.values()) observer.disconnect();
            this.nativeObservers.clear();
            this.cancelPreviewPress();
            for (const animation of this.motionAnimations) animation.cancel();
            this.panelAnimations.clear();
            this.panelTransition?.workspace.removeAttribute("data-panel-motion");
            this.panelTransition = null;
            document.body.classList.remove("ab_editor_active");
            window.removeEventListener("keydown", this.onKeydown);
            window.removeEventListener("pointermove", this.onResizeMove);
            window.removeEventListener("pointerup", this.endResize);
            window.removeEventListener("pointercancel", this.endResize);
        });
        onPatched(() => { this.animatePanelTransition(); this.animatePositions(); this.resizePreview(); });
    }

    get reducedMotion() { return window.matchMedia("(prefers-reduced-motion: reduce)").matches; }
    get workspaceToggleLabel() { return this.state.workspaceOpen ? _t("Close workspace") : _t("Open workspace"); }
    get toolsToggleLabel() { return this.state.toolsOpen ? _t("Hide tools panel") : _t("Show tools panel"); }
    get layersToggleLabel() { return this.state.layersOpen ? _t("Hide deleted blocks panel") : _t("Show deleted blocks panel"); }
    get inspectorToggleLabel() { return this.state.inspectorOpen ? _t("Hide inspector panel") : _t("Show inspector panel"); }
    get themeToggleLabel() { return this.state.darkMode ? _t("Switch to light theme") : _t("Switch to dark theme"); }
    get canvasToolbarToggleLabel() { return this.state.canvasToolbarOpen ? _t("Hide preview controls") : _t("Show preview controls"); }
    get layoutStyle() {
        return `--ae-tools-width:${this.state.toolsWidth}px;--ae-inspector-width:${this.state.inspectorWidth}px;--ae-layers-height:${this.state.layersHeight}px`;
    }

    async loadLayout() {
        const layouts = await this.orm.searchRead("ab_ecommerce_editor_layout", [["user_id", "=", user.userId]], LAYOUT_FIELDS, { limit: 1 });
        if (!layouts.length) return;
        const layout = layouts[0];
        this.layoutId = layout.id;
        this.state.toolsOpen = layout.tools_open;
        this.state.layersOpen = layout.layers_open;
        this.state.inspectorOpen = layout.inspector_open;
        this.state.canvasToolbarOpen = layout.canvas_toolbar_open;
        this.state.darkMode = layout.dark_mode;
        this.state.toolsWidth = layout.tools_width;
        this.state.layersHeight = layout.layers_height;
        this.state.inspectorWidth = layout.inspector_width;
    }

    saveLayout(immediate = false) {
        clearTimeout(this.layoutTimer);
        const persist = () => {
            this.layoutTimer = null;
            const values = {
                tools_open: this.state.toolsOpen,
                layers_open: this.state.layersOpen,
                inspector_open: this.state.inspectorOpen,
                canvas_toolbar_open: this.state.canvasToolbarOpen,
                dark_mode: this.state.darkMode,
                tools_width: this.state.toolsWidth,
                layers_height: this.state.layersHeight,
                inspector_width: this.state.inspectorWidth,
            };
            this.layoutSaving = this.layoutSaving.then(async () => {
                if (this.layoutId) await this.orm.write("ab_ecommerce_editor_layout", [this.layoutId], values);
                else [this.layoutId] = await this.orm.create("ab_ecommerce_editor_layout", [values]);
            }).catch(() => this.notification.add(_t("Could not save the editor layout."), { type: "warning" }));
        };
        if (immediate) persist();
        else this.layoutTimer = setTimeout(persist, 300);
    }

    capturePanelTransition() {
        const workspace = this.root.el?.querySelector(".ab_editor__workspace");
        const elements = workspace?.querySelectorAll(".ab_editor__canvas-area, .ab-editor-section-builder__canvas, #ab-editor-tools, #ab-editor-inspector, #ab-editor-trash") || [];
        const positions = new Map([...elements].filter((element) => element.getClientRects().length).map((element) => [element, element.getBoundingClientRect()]));
        for (const animation of this.panelAnimations) animation.cancel();
        this.panelAnimations.clear();
        this.panelTransition = null;
        if (!workspace || this.reducedMotion) return;
        workspace.dataset.panelMotion = "";
        this.panelTransition = { workspace, positions, pending: true };
    }

    animatePanelTransition() {
        const transition = this.panelTransition;
        if (!transition?.pending) return;
        transition.pending = false;
        const elements = transition.workspace.querySelectorAll(".ab_editor__canvas-area, .ab-editor-section-builder__canvas, #ab-editor-tools, #ab-editor-inspector, #ab-editor-trash");
        const movements = [...elements].filter((element) => element.getClientRects().length).map((element) => ({ element, previous: transition.positions.get(element), next: element.getBoundingClientRect() }));
        const animations = [];
        for (const { element, previous, next } of movements) {
            if (!next.width || !next.height) continue;
            const frames = previous ? [
                { transformOrigin: "top left", transform: `translate(${previous.left - next.left}px,${previous.top - next.top}px) scale(${previous.width / next.width},${previous.height / next.height})` },
                { transformOrigin: "top left", transform: "none" },
            ] : [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }];
            if (previous && Math.abs(previous.left - next.left) < 1 && Math.abs(previous.top - next.top) < 1 && Math.abs(previous.width - next.width) < 1 && Math.abs(previous.height - next.height) < 1) continue;
            const animation = this.animateElement(element, frames, 220);
            if (animation) { animations.push(animation); this.panelAnimations.add(animation); }
        }
        Promise.all(animations.map((animation) => animation.finished.catch(() => {}))).then(() => {
            if (this.panelTransition !== transition) return;
            this.panelTransition = null;
            this.panelAnimations.clear();
            if (this.destroyed) return;
            if (this.layoutBuilder) this.layoutBuilder.scheduleThumbnails();
            else this.refreshNativePreviews();
        });
    }

    togglePanel(panel) {
        this.capturePanelTransition();
        const field = { tools: "toolsOpen", layers: "layersOpen", inspector: "inspectorOpen" }[panel];
        this.state[field] = !this.state[field];
        this.saveLayout(true);
    }

    toggleTheme() {
        this.state.darkMode = !this.state.darkMode;
        this.saveLayout(true);
    }

    toggleCanvasToolbar() {
        this.state.canvasToolbarOpen = !this.state.canvasToolbarOpen;
        this.saveLayout(true);
        requestAnimationFrame(() => this.root.el?.querySelector(this.state.canvasToolbarOpen ? ".ab_editor__canvas-toolbar-toggle" : ".ab_editor__canvas-toolbar-reveal")?.focus({ preventScroll: true }));
    }

    startResize(panel, event) {
        if (event.button !== 0) return;
        const workspace = this.root.el?.querySelector(".ab_editor__workspace");
        if (!workspace) return;
        event.preventDefault();
        event.currentTarget.setPointerCapture(event.pointerId);
        const panelElement = workspace.querySelector({ tools: ".ab_editor__rail", layers: ".ab_editor__layers-panel", inspector: ".ab_editor__inspector" }[panel]);
        const otherElement = workspace.querySelector(panel === "tools" ? ".ab_editor__inspector" : ".ab_editor__rail");
        this.resizeSession = {
            panel, pointerId: event.pointerId, x: event.clientX, y: event.clientY,
            value: panel === "layers" ? panelElement.clientHeight : panelElement.clientWidth,
            width: workspace.clientWidth, height: workspace.clientHeight,
            rtl: this.interfaceDirection === "rtl",
            other: otherElement?.hidden ? 0 : otherElement?.clientWidth || 0,
        };
        this.root.el.classList.add("is-resizing");
    }

    onResizeMove = (event) => {
        const resize = this.resizeSession;
        if (!resize || event.pointerId !== resize.pointerId) return;
        const clamp = (value, min, max) => Math.round(Math.max(min, Math.min(max, value)));
        if (resize.panel === "layers") {
            this.state.layersHeight = clamp(resize.value + resize.y - event.clientY, 100, Math.min(500, resize.height - 240));
            return;
        }
        const direction = resize.rtl ? -1 : 1;
        const delta = (event.clientX - resize.x) * direction * (resize.panel === "tools" ? 1 : -1);
        const minimum = resize.panel === "tools" ? 150 : 180;
        const maximum = resize.panel === "tools" ? 500 : 520;
        this.state[resize.panel === "tools" ? "toolsWidth" : "inspectorWidth"] = clamp(resize.value + delta, minimum, Math.min(maximum, resize.width - resize.other - 280));
    };

    endResize = (event) => {
        if (!this.resizeSession || event.pointerId !== this.resizeSession.pointerId) return;
        this.resizeSession = null;
        this.root.el?.classList.remove("is-resizing");
        this.saveLayout(true);
    };

    onResizeKeydown(panel, event) {
        const increment = event.shiftKey ? 20 : 10;
        let delta = 0;
        if (panel === "layers") delta = event.key === "ArrowUp" ? increment : event.key === "ArrowDown" ? -increment : 0;
        else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
            const direction = this.interfaceDirection === "rtl" ? -1 : 1;
            delta = (event.key === "ArrowRight" ? 1 : -1) * direction * (panel === "tools" ? 1 : -1) * increment;
        }
        if (!delta) return;
        event.preventDefault();
        const field = { tools: "toolsWidth", layers: "layersHeight", inspector: "inspectorWidth" }[panel];
        const minimum = panel === "tools" ? 150 : panel === "inspector" ? 180 : 100;
        const maximum = panel === "tools" ? 500 : panel === "inspector" ? 520 : 500;
        this.state[field] = Math.max(minimum, Math.min(maximum, this.state[field] + delta));
        this.saveLayout();
    }

    toggleWorkspace() {
        return this.state.workspaceOpen ? this.closeWorkspace() : this.openWorkspace();
    }

    openWorkspace() {
        if (this.state.workspaceOpen || this.state.navigating) return;
        this.state.workspaceOpen = true;
        document.body.classList.add("ab_editor_active");
        requestAnimationFrame(() => this.root.el?.querySelector(".ab_editor__brand")?.focus());
    }

    async closeWorkspace() {
        if (!this.state.workspaceOpen || this.state.navigating) return;
        this.state.navigating = true;
        const animation = this.animateElement(this.root.el, [
            { opacity: 1, transform: "none" },
            { opacity: 0, transform: "scale(.985) translateY(10px)" },
        ], 180);
        if (animation) await animation.finished.catch(() => {});
        if (this.destroyed) return;
        this.state.workspaceOpen = false;
        document.body.classList.remove("ab_editor_active");
        this.state.navigating = false;
        requestAnimationFrame(() => this.root.el?.querySelector(".ab_editor__brand")?.focus());
    }

    animateElement(element, frames, duration = 320, fill = "none") {
        if (!element || this.reducedMotion || this.destroyed) return null;
        const animation = element.animate(frames, { duration, easing: "cubic-bezier(.22, 1, .36, 1)", fill });
        this.motionAnimations.add(animation);
        animation.finished.then(() => this.motionAnimations.delete(animation), () => this.motionAnimations.delete(animation));
        return animation;
    }

    capturePositions() {
        if (this.reducedMotion) return;
        this.motionPositions = new Map(Array.from(this.root.el?.querySelectorAll("[data-motion-id]") || [], (element) => [element.dataset.motionId, element.getBoundingClientRect()]));
        for (const animation of this.motionAnimations) {
            if (animation.effect?.target?.dataset.motionId) animation.cancel();
        }
    }

    animatePositions() {
        const positions = this.motionPositions;
        this.motionPositions = null;
        if (!positions || this.reducedMotion) return;
        const elements = Array.from(this.root.el.querySelectorAll("[data-motion-id]"));
        const movements = elements.map((element) => ({ element, previous: positions.get(element.dataset.motionId), next: element.getBoundingClientRect() }));
        for (const { element, previous, next } of movements) {
            if (!previous) {
                this.animateElement(element, [{ opacity: 0, transform: "translateY(12px) scale(.98)" }, { opacity: 1, transform: "none" }]);
            } else if (Math.abs(previous.top - next.top) > 1 || Math.abs(previous.left - next.left) > 1) {
                const x = previous.left - next.left;
                const y = previous.top - next.top;
                const hop = y > 0 ? 16 : -16;
                this.animateElement(element, [
                    { transform: `translate(${x}px, ${y}px) scale(1)`, offset: 0 },
                    { transform: `translate(${x / 2 + hop}px, ${y / 2 - 10}px) scale(1.025)`, offset: .45 },
                    { transform: "translate(0, 0) scale(1)", offset: 1 },
                ], 520);
            }
        }
    }

    async navigate(prepare) {
        if (this.state.navigating) return;
        this.state.navigating = true;
        let animation;
        try {
            const commit = await prepare();
            if (!commit || this.destroyed) return;
            const element = this.root.el.querySelector(".ab_editor__workspace, .ab_editor__library, .ab_editor__sitemap");
            animation = this.animateElement(element, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(10px) scale(.985)" }], 160, "forwards");
            if (animation) await animation.finished.catch(() => {});
            if (!this.destroyed) {
                commit();
                if (animation) await new Promise(requestAnimationFrame);
            }
        } finally {
            animation?.cancel();
            if (!this.destroyed) this.state.navigating = false;
        }
    }

    get siteMapCacheScope() {
        return JSON.stringify([this.state.websiteId, user.userId, user.context, this.state.workingTheme]);
    }

    async openSiteMap() {
        if (!this.state.websiteId || this.state.busy) return;
        await this.navigate(async () => {
            const siteMap = await this.orm.call("ab_ecommerce_editor_document", "get_site_map", [this.state.websiteId]);
            return () => {
                this.state.workingTheme = siteMap.working_theme;
                this.state.siteMap = siteMap;
                this.state.view = "sitemap";
            };
        });
    }

    async openSiteMapPage(node) {
        if (node.kind === "shared") {
            if (!node.editable) return;
        }
        if (node.kind === "homepage") return this.openHomepage();
        if (node.document_id) return this.openDocument(node.document_id);
        if (this.state.busy) return;
        this.state.busy = true;
        try {
            const id = await this.orm.call("ab_ecommerce_editor_document", "open_site_page", [this.state.websiteId, node.url]);
            await this.loadLibrary();
            await this.openDocument(id);
        } finally { this.state.busy = false; }
    }

    get previewWidth() { return { desktop: 1280, tablet: 768, mobile: 390 }[this.state.device]; }

    resizePreview() {
        const stage = this.root.el?.querySelector(".ab_editor__stage");
        if (!stage) return;
        if (this.observedStage !== stage) {
            this.stageObserver.disconnect();
            this.stageObserver.observe(stage);
            this.observedStage = stage;
        }
        const width = this.previewWidth;
        const available = Math.max(240, stage.clientWidth - 32);
        const scale = Math.min(1, available / width);
        if (Math.abs(this.state.previewScale - scale) > .001) this.state.previewScale = scale;
    }

    get previewViewportStyle() {
        return this.isHomepage || this.state.draft?.native_path
            ? `width:${this.previewWidth}px;max-width:none;zoom:${this.state.previewScale}` : "";
    }

    async loadLibrary() {
        const [documents, templates, websites] = await Promise.all([
            this.orm.searchRead("ab_ecommerce_editor_document", [], ["name", "kind", "native_path", "website_id", "slug", "title_en", "title_ar", "state", "version", "write_date", "draft_token", "published_revision_id"], { order: "write_date desc" }),
            this.orm.searchRead("ab_ecommerce_editor_template", [], ["name", "website_id", "scope", "blocks", "design_tokens", "write_date", "active"], { context: { active_test: false } }),
            this.orm.searchRead("website", [], ["name", "company_id"]),
        ]);
        this.state.documents = documents;
        this.state.templates = templates;
        this.state.websites = websites.filter((website) => user.context.allowed_company_ids.includes(website.company_id[0]));
        if (!this.state.websites.some((website) => website.id === this.state.websiteId)) {
            this.state.websiteId = (this.state.websites.find((website) => website.company_id[0] === user.context.allowed_company_ids[0]) || this.state.websites[0])?.id || null;
        }
    }

    get filteredDocuments() {
        return this.state.documents.filter((document) => !["/#top", "/#bottom"].includes(document.native_path) && document.website_id[0] === this.state.websiteId && (this.state.filter === "all" || document.kind === this.state.filter));
    }
    selectWebsite(event) {
        this.state.websiteId = Number(event.target.value);
    }

    get filteredTemplates() { return this.state.templates.filter((template) => template.active !== false && template.website_id[0] === this.state.websiteId && !["product_card", "product_list", "carousel"].includes(template.scope)); }

    get blocks() {
        if (!this.state.draft) return [];
        if (this.state.language === "ar_001" && this.isHomepage) return this.state.draft.blocks_ar || [];
        if (this.state.language === "ar_001") return this.state.draft.blocks_ar?.length ? this.state.draft.blocks_ar : this.state.draft.blocks_en || [];
        return this.state.draft.blocks_en || [];
    }

    get layerBlocks() { return this.state.layoutSession ? this.state.layoutOutline : this.blocks; }
    get storefrontPalette() {
        return [...PRODUCT_PRESETS.map((item) => ({ type: `product_source_${item.source}`, label: item.label, icon: item.icon })), ...this.blockPalette.filter((item) => this.isNativeBlock(item.type) && !["home_best_sellers", "home_offers"].includes(item.type))];
    }
    get contentEditable() { return !["review", "scheduled"].includes(this.state.draft?.state); }

    ensureNativeEditor() {
        if (this.destroyed || this.state.view !== "editor" || !this.state.draft || !this.contentEditable ||
            this.state.busy || this.state.navigating || this.state.layoutSession || this.state.layoutMutation || this.layoutFinish || this.state.editorError || this.sectionLibraryOpen || this.addingIcon) return;
        this.designSection(null, null, true).catch((error) => { if (!this.destroyed) this.state.editorError = error.message; });
    }

    async changeLayout(change) {
        if (this.isLocked || this.state.layoutMutation || this.layoutFinish) return;
        this.state.layoutMutation = true;
        try {
            if (this.state.layoutSession && !await this.finishLayout()) return;
            return await change();
        } finally {
            this.state.layoutMutation = false;
        }
    }

    get previewBlocks() {
        const templates = new Map(this.state.templates.map((template) => [template.id, template]));
        return this.blocks.flatMap((block) => {
            if (block.type !== "template") return [{ ...block, sourceId: block.id }];
            const template = templates.get(block.template_id);
            return (template?.blocks || []).map((item) => ({ ...item, style: { ...template.design_tokens, ...item.style }, id: `${block.id}_${item.id}`, sourceId: block.id }));
        });
    }

    get selectedBlock() {
        return this.blocks.find((block) => block.id === this.state.selectedId);
    }

    get sessionTrash() {
        const scope = this.state.templateId ? `template:${this.state.templateId}` : `document:${this.state.currentId}`;
        const activeIds = new Set(this.blocks.map((block) => block.id));
        return this.state.deletedBlocks.filter((entry) => entry.scope === scope && entry.language === this.state.language && !activeIds.has(entry.block.id) && !this.paletteContains(entry.block.type));
    }

    get trashScope() {
        return this.state.templateId ? `template:${this.state.templateId}` : `document:${this.state.currentId}`;
    }

    trashTitle(entry) {
        return this.layerBlockLabel(entry.block);
    }

    loadTrashThumbnail(entry, event) {
        const frame = event.currentTarget;
        const width = entry.thumbnail?.width || 1200;
        const height = entry.thumbnail?.height || Math.max(1, frame.contentDocument?.body?.scrollHeight || 675);
        const target = frame.parentElement;
        const scale = Math.min(target.clientWidth / width, target.clientHeight / height);
        Object.assign(frame.style, { width: `${width}px`, height: `${height}px`, left: `${(target.clientWidth - width * scale) / 2}px`, top: `${(target.clientHeight - height * scale) / 2}px`, transform: `scale(${scale})` });
        frame.classList.add("is-loaded");
    }

    get activeLabel() { return _t("Active"); }
    get inactiveLabel() { return _t("Inactive"); }
    get inlineTextHint() { return _t("Click text to edit in place. Press Escape to cancel."); }
    updateInlineToolbar(session) {
        if (!session.toolbarVisible || !this.root.el || this.isLocked) return;
        const root = this.root.el;
        const bounds = root.getBoundingClientRect();
        let text = session.element.getBoundingClientRect();
        if (session.context.frame) {
            const frame = session.context.frame;
            const outer = frame.getBoundingClientRect();
            const scaleX = outer.width / frame.clientWidth;
            const scaleY = outer.height / frame.clientHeight;
            text = { left: outer.left + text.left * scaleX, top: outer.top + text.top * scaleY, width: text.width * scaleX, bottom: outer.top + text.bottom * scaleY };
        }
        const width = Math.min(420, root.clientWidth - 24);
        const height = Math.ceil((10 * (window.innerWidth <= 768 ? 46 : 38) + 13) / (width - 12)) * (window.innerWidth <= 768 ? 46 : 38) + 12 + (this.state.inlineColor ? window.innerWidth <= 768 ? 180 : 120 : 0);
        const x = Math.max(12, Math.min(root.clientWidth - width - 12, text.left - bounds.left + text.width / 2 - width / 2));
        const y = Math.max(12, Math.min(root.clientHeight - height - 12, text.top - bounds.top > height + 12 ? text.top - bounds.top - height - 8 : text.bottom - bounds.top + 8));
        let offset = 0;
        const selection = session.selection || { start: 0, end: 0 };
        const selected = textRuns(session.element).filter((run) => {
            const start = offset;
            offset += run.text.length;
            return start < selection.end && offset > selection.start;
        });
        const computed = session.element.ownerDocument.defaultView.getComputedStyle(session.element);
        const toolbar = {
            style: `left:${x + root.scrollLeft}px;top:${y + root.scrollTop}px;width:${width}px`,
            hasSelection: selected.length > 0,
            bold: selected.length > 0 && selected.every((run) => run.bold ?? Number(computed.fontWeight) >= 600),
            italic: selected.length > 0 && selected.every((run) => run.italic ?? computed.fontStyle === "italic"),
            underline: selected.length > 0 && selected.every((run) => run.underline ?? computed.textDecorationLine.includes("underline")),
            color: selected[0]?.color || "#172554",
            background: selected[0]?.background || "#fff099",
            align: session.align || computed.textAlign,
        };
        if (JSON.stringify(toolbar) !== JSON.stringify(this.state.inlineToolbar)) this.state.inlineToolbar = toolbar;
    }
    formatInlineText(key, value) {
        this.state.inlineColor = null;
        this.inlineText.format(key, value);
    }
    get inlineColorLabel() { return this.state.inlineColor === "background" ? _t("Highlight color") : _t("Text color"); }
    get inlineColorValid() { return /^#[\da-f]{6}$/i.test(this.state.inlineColorValue); }
    get inlineColorSwatches() { return ["#172554", "#ffffff", "#315bea", "#7652df", "#08785c", "#e5484d", "#ff7a45", "#fff099"]; }
    toggleInlineColor(key) {
        if (this.state.inlineColor === key) {
            this.state.inlineColor = null;
            this.inlineText.focus();
        } else {
            this.state.inlineColor = key;
            this.state.inlineColorValue = this.state.inlineToolbar[key];
        }
        if (this.inlineText.session) this.updateInlineToolbar(this.inlineText.session);
    }
    setInlineColor(value) {
        this.state.inlineColorValue = value;
        if (this.inlineColorValid) this.inlineText.format(this.state.inlineColor, value, true);
    }
    onInlineToolbarKeydown(event) {
        if (event.key === "Escape") {
            event.preventDefault();
            event.stopPropagation();
            if (this.state.inlineColor) {
                this.state.inlineColor = null;
                this.inlineText.focus();
                if (this.inlineText.session) this.updateInlineToolbar(this.inlineText.session);
                return;
            }
            const target = this.inlineText.session?.context.focusTarget;
            this.inlineText.finish();
            target?.focus({ preventScroll: true });
        }
    }
    inlineTextValue(block, key) {
        const session = this.inlineText.session;
        return session && session.context.id === block.sourceId && session.context.key === key && !session.context.native ? session.initial : block[key];
    }
    inlineTextTarget(wrapper, event) {
        if (this.isLocked) return null;
        const block = this.blocks.find((item) => item.id === wrapper.dataset.sourceId);
        if (!block || block.type === "template") return null;
        const frame = wrapper.querySelector("iframe[data-native-id]");
        if (frame) {
            const page = this.nativePreviewDocument(frame, block);
            if (!page) return null;
            const bounds = frame.getBoundingClientRect();
            const point = event ? { x: (event.clientX - bounds.left) * frame.clientWidth / bounds.width, y: (event.clientY - bounds.top) * frame.clientHeight / bounds.height } : null;
            const element = point ? page.elementFromPoint(point.x, point.y)?.closest("[data-ae-field]") : page.querySelector("[data-ae-field]");
            if (!element) return null;
            return { element, point, context: { id: block.id, key: element.dataset.aeField, native: true, language: this.state.language, scope: this.trashScope, frame, focusTarget: wrapper } };
        }
        const element = event ? event.target.closest("[data-ae-block-field]") : wrapper.querySelector("[data-ae-block-field]");
        if (!element || !wrapper.contains(element)) return null;
        return { element, point: event ? { x: event.clientX, y: event.clientY } : null, context: { id: block.id, key: element.dataset.aeBlockField, native: false, language: this.state.language, scope: this.trashScope, focusTarget: wrapper } };
    }
    get isHomepage() { return this.state.draft?.kind === "homepage"; }
    get isSharedRegion() { return ["/#top", "/#bottom"].includes(this.state.draft?.native_path); }
    get nativePartPalette() { return (this.state.nativeSources[this.state.language]?.catalog.parts || []).map((part) => ({ ...part, label: part.column === "filters" ? _t("Product filters") : part.column === "products" ? _t("Product list") : part.label })); }
    get blockPalette() {
        return [...HOME_BLOCKS, ...this.nativePartPalette.map((part) => ({ ...part, icon: "fa fa-puzzle-piece" })), ...BLOCKS];
    }
    isPagePart(type) { return /^native_[a-f0-9]{24}$/.test(type); }
    partDefinition(type) { return this.nativePartPalette.find((part) => part.type === type) || this.blocks.find((block) => block.type === type); }
    nativePartClass(block) {
        const column = this.partDefinition(block.type)?.column;
        const hasFilters = this.previewBlocks.some((item) => this.partDefinition(item.type)?.column === "filters");
        return column === "filters" ? " ab_editor__native-column--filters" : column === "products" && hasFilters ? " ab_editor__native-column--products" : "";
    }
    pagePartDocument(block) {
        const source = this.state.nativeSources[this.state.language];
        if (!source) return "";
        const viewport = this.previewWidth;
        const classes = this.nativePartClass(block);
        const width = this.state.device === "mobile" ? viewport : classes.includes("--filters") ? viewport / 4 : classes.includes("--products") ? viewport * .75 : viewport;
        const key = `${this.state.currentId}:${this.state.language}:${block.type}:${width}`;
        if (!this.nativeSectionDocuments.has(key)) this.nativeSectionDocuments.set(key, nativeSectionDocument(source, block.type, this.state.currentId, this.state.language, width));
        return this.nativeSectionDocuments.get(key);
    }
    isNativeBlock(type) { return this.isPagePart(type) || type === "storefront_page" || HOME_BLOCKS.some((block) => block.type === type); }
    productSource(type) { return PRODUCT_PRESETS.find((item) => type === `product_source_${item.source}`)?.source; }
    matchesStorefrontType(block, type) {
        const source = this.productSource(type);
        if (source) return block.type === "product_section" && block.config?.source === source || source === "best_sellers" && block.type === "home_best_sellers" || source === "offers" && block.type === "home_offers";
        return block.type === type || type === "home_best_sellers" && block.type === "product_section" && block.config?.source === "best_sellers";
    }
    paletteContains(type) { return (this.isNativeBlock(type) || !!this.productSource(type)) && this.previewBlocks.some((block) => this.matchesStorefrontType(block, type)); }
    fieldsFor(block) {
        if (this.isPagePart(block?.type || "")) return this.partDefinition(block.type)?.fields || [];
        if (block?.type === "storefront_page") return this.state.nativeFields[this.state.language] || [];
        return this.state.homeFields.find((section) => section.type === block?.type)?.fields || [];
    }
    get nativeFields() { return this.fieldsFor(this.selectedBlock); }
    nativeContentValue(field) {
        const block = this.selectedBlock;
        const frame = this.root.el?.querySelector(`iframe[data-native-id="${CSS.escape(block.id)}"]`);
        const page = frame && this.nativePreviewDocument(frame, block);
        return nativeFieldValue(field, block.content, page || undefined, this.state.language);
    }
    get componentKinds() {
        const block = this.selectedBlock;
        if (!block || block.type === "template") return [];
        if (this.isPagePart(block.type)) return this.partDefinition(block.type)?.components || [];
        if (block.type === "home_slider") return ["carousel"];
        if (["home_offers", "home_best_sellers"].includes(block.type)) return ["product_card", "product_list"];
        if (block.type === "home_history") return ["product_card", "carousel"];
        return [];
    }
    componentLabel(kind) {
        return { product_card: _t("Product card"), product_list: _t("Product list"), carousel: _t("Carousel") }[kind];
    }
    componentTemplates(kind) {
        return this.state.templates.filter((template) => template.active !== false && template.scope === kind && template.website_id[0] === this.state.draft.website_id[0]);
    }
    componentValues(kind, block = this.selectedBlock) {
        const values = block?.design?.[kind] || {};
        const template = this.state.templates.find((item) => item.id === values.template_id && item.scope === kind);
        return { ...Object.fromEntries((this.state.componentSchema[kind] || []).map((field) => [field.key, field.default])), ...template?.blocks[0]?.design?.[kind], ...values };
    }
    updateComponent(kind, field, event) {
        const value = field.kind === "checkbox" ? event.target.checked : field.kind === "number" ? Number(event.target.value) : event.target.value;
        if (field.kind === "number" && (!Number.isInteger(value) || value < field.min || value > field.max)) {
            event.target.value = this.componentValues(kind)[field.key];
            return;
        }
        this.edit((draft) => {
            const block = this.editableBlocks(draft).find((item) => item.id === this.state.selectedId);
            if (block) block.design = { ...block.design, [kind]: { ...this.componentValues(kind, block), [field.key]: value } };
        });
    }
    selectComponentTemplate(kind, event) {
        this.edit((draft) => {
            const block = this.editableBlocks(draft).find((item) => item.id === this.state.selectedId);
            if (!block) return;
            block.design = { ...block.design };
            if (event.target.value) block.design[kind] = { template_id: Number(event.target.value) };
            else delete block.design[kind];
        });
    }
    async saveComponentDesign(kind) {
        if (this.isLocked) return;
        const name = window.prompt(_t("Design name"));
        if (!name) return;
        const { template_id, ...values } = this.componentValues(kind);
        await this.orm.create("ab_ecommerce_editor_template", [{ name, website_id: this.state.draft.website_id[0], scope: kind, blocks: [{ id: "design", type: "component_design", design: { [kind]: values } }] }]);
        await this.loadLibrary();
        this.notification.add(_t("Component design saved."), { type: "success" });
    }
    applyComponentDesign(target, block) {
        if (!target) return;
        for (const attribute of [...target.attributes]) if (attribute.name.startsWith("data-ae-product-") || attribute.name.startsWith("data-ae-carousel")) target.removeAttribute(attribute.name);
        for (const property of [...target.style]) if (property.startsWith("--ae-product-") || property.startsWith("--ae-carousel-")) target.style.removeProperty(property);
        for (const kind of Object.keys(block.design || {})) {
            const prefix = kind.replaceAll("_", "-");
            const values = this.componentValues(kind, block);
            target.setAttribute(`data-ae-${prefix}`, values.variant);
            for (const [key, value] of Object.entries(values)) {
                if (["variant", "template_id"].includes(key)) continue;
                if (typeof value === "boolean") target.setAttribute(`data-ae-${prefix}-${key}`, value ? "1" : "0");
                else target.style.setProperty(`--ae-${prefix}-${key.replaceAll("_", "-")}`, `${value}${["radius", "padding", "font_size", "gap"].includes(key) ? "px" : ""}`);
            }
        }
    }
    templateCompatible(template) {
        if (template.active === false) return false;
        if (["product_card", "product_list", "carousel"].includes(template.scope)) return false;
        return (template.blocks || []).every((block) => !this.isNativeBlock(block.type) || this.blockPalette.some((item) => item.type === block.type));
    }

    templateUsageCount(template) {
        return this.layerBlocks.filter((block) => block.type === "template" && block.template_id === template.id).length;
    }

    refreshNativePreview(event, block) {
        const frame = event.target;
        try {
            const page = this.nativePreviewDocument(frame, block);
            if (!page) return;
            page.getElementById("ab-speed-launcher")?.remove();
            if (block.type === "storefront_page") {
                const fields = [...page.querySelectorAll("[data-ae-field]")].map((element) => ({
                    key: element.dataset.aeField, label: element.dataset.aeOriginal || element.textContent, kind: "text",
                }));
                if (JSON.stringify(fields) !== JSON.stringify(this.state.nativeFields[this.state.language])) this.state.nativeFields[this.state.language] = fields;
            }
            for (const element of page.querySelectorAll("[data-ae-field]")) {
                if (!element.hasAttribute("data-ae-saved")) element.setAttribute("data-ae-saved", element.textContent);
                const value = block.content?.[element.dataset.aeField] ?? element.dataset.aeSaved;
                if (!this.inlineText.isEditing(element)) this.refreshRichText(element, value, block.rich_text?.[element.dataset.aeField]);
            }
            for (const element of page.querySelectorAll("[data-ae-url]")) {
                if (!element.hasAttribute("data-ae-saved-url")) element.setAttribute("data-ae-saved-url", element.getAttribute("href") || "");
                element.setAttribute("href", block.content?.[element.dataset.aeUrl] ?? element.dataset.aeSavedUrl);
            }
            const section = this.isPagePart(block.type) ? page.querySelector(`[data-ae-native-type="${block.type}"]`) : page.querySelector("[data-ae-native-page], .ab-editor-homepage, #wrap.ab-storefront-home");
            if (section?.matches(".ab-editor-homepage")) renderSeasonal(section, { ...this.state.draft.design_tokens, ...this.state.draft.web_overrides }, this.state.language);
            if (this.isPagePart(block.type)) {
                const target = page.querySelector("[data-ae-native-page]");
                this.applyComponentDesign(target, block);
                loadIconCatalog().then((catalog) => {
                    if (!this.destroyed && frame.isConnected && frame.contentDocument === page) renderAddedIcons(page.querySelector(`[data-ae-native-type="${block.type}"]`), block.style?.icons, block.style?.icon_colors, catalog);
                }).catch(() => {});
                frame.style.width = `${this.previewWidth}px`;
            }
            if (this.isPagePart(block.type) && section) {
                if (!section.hasAttribute("data-ae-saved-style")) section.setAttribute("data-ae-saved-style", section.getAttribute("style") || "");
                section.setAttribute("style", section.dataset.aeSavedStyle + ";" + this.styleFor({ ...this.state.draft.design_tokens, ...this.state.draft.web_overrides, ...block.style }));
            } else if (block.type !== "storefront_page") section?.setAttribute("style", this.styleFor({ ...this.state.draft.design_tokens, ...this.state.draft.web_overrides }));
            const layoutTarget = this.isPagePart(block.type) ? section : section?.querySelector(":scope > [data-ae-section-layout]") || section;
            if (layoutTarget) layoutTarget.dataset.aeSectionLayout = block.style?.section_layout || "standard";
            if (block.type === "storefront_page" && section) {
                if (!section.hasAttribute("data-ae-saved-style")) section.setAttribute("data-ae-saved-style", section.getAttribute("style") || "");
                section.setAttribute("style", section.dataset.aeSavedStyle + ";" + this.styleFor(block.style));
            } else section?.querySelector(":scope > [class*=ae-visibility-]")?.setAttribute("style", this.styleFor(block.style));
            const componentTarget = this.isPagePart(block.type) ? section : section?.querySelector(":scope > [class*=ae-visibility-]") || section;
            this.applyComponentDesign(componentTarget, block);
            const resize = () => {
                if (!frame.isConnected || this.destroyed) return;
                const height = Math.max(1, Math.ceil(section?.getBoundingClientRect().height || 180));
                if (frame.style.height !== `${height}px`) frame.style.height = `${height}px`;
            };
            resize();
            for (const [oldFrame, { observer }] of this.nativeObservers) {
                if (!oldFrame.isConnected) { observer.disconnect(); this.nativeObservers.delete(oldFrame); }
            }
            if (section && this.nativeObservers.get(frame)?.section !== section) {
                this.nativeObservers.get(frame)?.observer.disconnect();
                const observer = new ResizeObserver(resize);
                observer.observe(section);
                this.nativeObservers.set(frame, { observer, section });
            }
            if (this.state.inlineActiveId !== block.sourceId) this.refreshSectionThumbnail(frame, block);
        } catch { return; }
    }
    nativePreviewDocument(frame, block) {
        if (this.destroyed || !frame.isConnected) return null;
        const page = frame.contentDocument;
        if (!page) return null;
        if (this.isPagePart(block.type)) {
            return page.URL === "about:srcdoc" && page.documentElement.lang === this.state.language.replace("_", "-") && page.querySelector(`[data-ae-document="${this.state.currentId}"][data-ae-type="${block.type}"]`) ? page : null;
        }
        const expected = new URL(this.nativePreviewUrl(block), window.location.href);
        const actual = new URL(page.URL);
        if (block.type === "product_section") {
            return actual.href === 'about:srcdoc' && page.documentElement.lang === this.state.language.replace('_', '-')
                && page.querySelector('[data-ae-product-id]')?.dataset.aeProductId === block.id ? page : null;
        }
        if (this.state.templateId) {
            return actual.origin === expected.origin && actual.pathname === expected.pathname
                && ["section", "lang", "v"].every((key) => actual.searchParams.get(key) === expected.searchParams.get(key))
                && page.body.dataset.aeTemplateId === String(this.state.templateId) ? page : null;
        }
        if (block.type === "storefront_page") {
            return actual.origin === expected.origin && actual.searchParams.get("ae_preview") === String(this.state.currentId)
                && ["section", "lang", "v"].every((key) => actual.searchParams.get(key) === expected.searchParams.get(key))
                && page.querySelector("[data-ae-native-page]") ? page : null;
        }
        const previewPath = /^\/(?:[^/]+\/)?editor\/preview\/(\d+)\/?$/;
        if (actual.origin !== expected.origin || actual.pathname.match(previewPath)?.[1] !== String(this.state.currentId)) return null;
        if (["section", "lang", "v"].some((key) => actual.searchParams.get(key) !== expected.searchParams.get(key))) return null;
        return page;
    }
    sectionThumbnailKey(block) {
        return `${this.state.templateId ? "template_" + this.state.templateId : this.state.currentId}:${this.state.language}:${block.id}`;
    }
    sectionThumbnail(block) {
        return this.state.sectionThumbnails[this.sectionThumbnailKey(block)];
    }
    patchSectionThumbnail(frame, html) {
        const doc = frame?.contentDocument;
        if (!doc?.body) return;
        const source = new DOMParser().parseFromString(html, "text/html");
        const patch = (current, next) => {
            if (current.nodeType !== next.nodeType || current.nodeName !== next.nodeName) {
                current.replaceWith(doc.importNode(next, true));
                return;
            }
            if (current.nodeType !== 1) {
                if (current.nodeValue !== next.nodeValue) current.nodeValue = next.nodeValue;
                return;
            }
            for (const attribute of [...current.attributes]) {
                if (!next.hasAttribute(attribute.name)) current.removeAttribute(attribute.name);
            }
            for (const attribute of next.attributes) {
                if (current.getAttribute(attribute.name) !== attribute.value) current.setAttribute(attribute.name, attribute.value);
            }
            const children = [...current.childNodes];
            [...next.childNodes].forEach((child, index) => {
                if (children[index]) patch(children[index], child);
                else current.appendChild(doc.importNode(child, true));
            });
            for (const child of children.slice(next.childNodes.length)) child.remove();
        };
        doc.documentElement.dir = source.documentElement.dir;
        doc.documentElement.lang = source.documentElement.lang;
        if (doc.head.innerHTML !== source.head.innerHTML) doc.head.replaceChildren(...[...source.head.childNodes].map((node) => doc.importNode(node, true)));
        patch(doc.body, source.body);
    }
    loadSectionThumbnail(block, event) {
        const frame = event.currentTarget;
        const thumbnail = this.sectionThumbnail(block);
        if (thumbnail) this.patchSectionThumbnail(frame, thumbnail.html);
        frame.classList.add("is-loaded");
    }
    refreshSectionThumbnail(frame, block) {
        const page = this.nativePreviewDocument(frame, block);
        if (!page) return;
        const section = this.isPagePart(block.type) ? page.querySelector(`[data-ae-native-type="${block.type}"]`) : page.querySelector("[data-ae-native-page], .ab-editor-homepage, #wrap.ab-storefront-home");
        if (!section) return;
        const width = Math.max(1, this.isPagePart(block.type) ? section.getBoundingClientRect().width : frame.clientWidth);
        const height = Math.max(1, section.scrollHeight, section.getBoundingClientRect().height);
        this.updateSectionThumbnail(block, section, width, height);
    }
    updateSectionThumbnail(block, section, width, height) {
        if (this.panelTransition) return;
        if (!section.isConnected || width <= 0 || height <= 0) return;
        const page = section.ownerDocument;
        const target = this.root.el?.querySelector(`.ab_editor__layer[data-source-id="${block.id}"] .ab_editor__layer-thumbnail--live`);
        const targetWidth = Math.max(1, (target?.clientWidth || 82));
        const targetHeight = Math.max(1, (target?.clientHeight || 52));
        const scale = Math.min(targetWidth / width, targetHeight / height);
        const key = this.sectionThumbnailKey(block);
        const signature = JSON.stringify([page.URL, width, height, targetWidth, targetHeight, section.outerHTML, block.content, block.style, block.design, Object.keys(block.design || {}).map((kind) => this.componentValues(kind, block)), this.state.draft.design_tokens, this.state.draft.web_overrides]);
        if (this.state.sectionThumbnails[key]?.signature === signature) return;
        let snapshot = section.cloneNode(true);
        for (let ancestor = section.parentElement; ancestor && ancestor !== page.body; ancestor = ancestor.parentElement) {
            const wrapper = ancestor.cloneNode(false);
            wrapper.dataset.aeThumbnailShell = "";
            wrapper.appendChild(snapshot);
            snapshot = wrapper;
        }
        for (const node of snapshot.querySelectorAll("script, iframe, object, embed, audio, video")) node.remove();
        for (const node of [snapshot, ...snapshot.querySelectorAll("*")]) {
            node.removeAttribute("contenteditable");
            node.classList.remove("ab-editor-inline-active");
            for (const attribute of [...node.attributes]) {
                if (attribute.name.startsWith("on")) node.removeAttribute(attribute.name);
            }
        }
        for (const img of snapshot.querySelectorAll("img")) img.loading = "eager";
        const thumbnail = page.implementation.createHTMLDocument("");
        thumbnail.documentElement.dir = page.documentElement.dir || (this.state.language === "ar_001" ? "rtl" : "ltr");
        thumbnail.documentElement.lang = page.documentElement.lang;
        const base = thumbnail.createElement("base");
        base.href = page.baseURI;
        thumbnail.head.appendChild(base);
        for (const style of page.head.querySelectorAll('link[rel="stylesheet"], style')) thumbnail.head.appendChild(style.cloneNode(true));
        const reset = thumbnail.createElement("style");
        reset.textContent = `html,body{margin:0!important;padding:0!important;min-height:0!important;overflow:hidden!important}body{width:${width}px!important}[data-ae-thumbnail-shell]{display:block!important;position:static!important;width:100%!important;max-width:none!important;min-height:0!important;margin:0!important;padding:0!important;transform:none!important}#wrapwrap{min-height:0!important}*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important}`;
        thumbnail.head.appendChild(reset);
        thumbnail.body.className = page.body.className;
        thumbnail.body.appendChild(snapshot);
        const html = "<!doctype html>" + thumbnail.documentElement.outerHTML;
        const initialHtml = this.state.sectionThumbnails[key]?.initialHtml || html;
        const frame = target?.querySelector(":scope > iframe");
        if (frame?.classList.contains("is-loaded")) this.patchSectionThumbnail(frame, html);
        this.state.sectionThumbnails[key] = {
            signature, html, initialHtml, width, height,
            style: `width:${width}px;height:${height}px;left:${(targetWidth - width * scale) / 2}px;top:${(targetHeight - height * scale) / 2}px;transform:scale(${scale})`,
        };
    }
    refreshNativePreviews() {
        if (this.panelTransition) return;
        const session = this.inlineText.session;
        if (session && (!session.element.isConnected || session.context.language !== this.state.language || session.context.scope !== this.trashScope || this.isLocked)) this.inlineText.finish();
        for (const element of this.root.el?.querySelectorAll("[data-ae-block-field]") || []) {
            if (this.inlineText.isEditing(element)) continue;
            const block = this.blocks.find((item) => item.id === element.closest("[data-source-id]")?.dataset.sourceId);
            const key = element.dataset.aeBlockField;
            if (block && block.type !== "template") this.refreshRichText(element, block[key] || "", block.rich_text?.[key]);
        }
        for (const frame of this.root.el?.querySelectorAll("iframe[data-native-id]") || []) {
            const block = this.previewBlocks.find((item) => item.id === frame.dataset.nativeId);
            if (block) this.refreshNativePreview({ target: frame }, block);
        }
    }
    refreshRichText(element, value, formatting) {
        const fingerprint = JSON.stringify([value, formatting]);
        if (element.dataset.aeRichFingerprint !== fingerprint || element.textContent !== value) {
            renderRichText(element, value, formatting);
            element.dataset.aeRichFingerprint = fingerprint;
        }
    }
    nativePreviewUrl(block) {
        if (block.type === "product_section") return productSectionUrl(block, this.state.draft.website_id[0], this.state.language);
        if (HOME_BLOCKS.some((item) => item.type === block.type)) {
            const value = clone(block);
            delete value.sourceId;
            return `/editor/storefront-section/${this.state.draft.website_id[0]}?${new URLSearchParams({ block: JSON.stringify(value), lang: this.state.language })}`;
        }
        if (this.state.templateId) return `/editor/template-preview/${this.state.templateId}?section=${block.type}&block_id=${encodeURIComponent(block.id)}&lang=${this.state.language}&v=${encodeURIComponent(this.state.templates.find((item) => item.id === this.state.templateId)?.write_date || "")}`;
        return `/editor/preview/${this.state.currentId}?section=${block.type}&block_id=${encodeURIComponent(block.id)}&lang=${this.state.language}&v=${encodeURIComponent(this.state.draft.draft_token || "")}`;
    }
    get iconSection() {
        return this.layerBlocks.find((block) => block.id === this.state.selectedId && (block.type === "website_section" || block.type === "product_section" || this.isNativeBlock(block.type) && block.type !== "storefront_page"));
    }

    async addIconToSection() {
        const selected = this.iconSection;
        if (!selected || this.isLocked || this.addingIcon || this.sectionLibraryOpen || this.state.layoutMutation || this.state.layoutSaving || this.layoutFinish || this.state.layoutSession && !this.state.layoutReady) return;
        const id = selected.id;
        const scope = this.trashScope;
        const language = this.state.language;
        const inScope = () => !this.destroyed && scope === this.trashScope && language === this.state.language && !this.isLocked;
        this.addingIcon = true;
        let opened = false;
        try {
            this.inlineText.finish();
            const session = this.state.layoutSession;
            await loadBundle("ab_ecommerce_editor.assets_section_builder");
            const catalog = await loadIconCatalog();
            if (!inScope()) return;
            this.addIconClose = this.dialog.add(registry.category("lazy_components").get("ab_ecommerce_editor.AddSectionIcon"), {
                apply: async (key) => {
                    if (!inScope() || !catalog.some((icon) => icon.key === key)) throw new Error(_t("The draft could not be saved."));
                    if (session) {
                        if (this.state.layoutSession !== session || !this.layoutBuilder) throw new Error(_t("The draft could not be saved."));
                        await this.layoutBuilder.addSectionIcon(id, key);
                        this.state.selectedId = id;
                        return;
                    }
                    if (this.state.layoutSession) throw new Error(_t("The draft could not be saved."));
                    this.edit((draft) => {
                        const block = this.editableBlocks(draft).find((item) => item.id === id);
                        if (!block || Object.keys(block.style?.icons || {}).length >= 128) throw new Error(_t("This design style is not supported."));
                        const suffix = [...crypto.getRandomValues(new Uint8Array(12))].map((byte) => byte.toString(16).padStart(2, "0")).join("");
                        block.style = { ...block.style, icons: { ...block.style?.icons, [`added_icon_${suffix}`]: key } };
                        this.state.selectedId = id;
                    });
                },
            }, { onClose: () => { this.addIconClose = null; this.addingIcon = false; if (!this.destroyed) this.ensureNativeEditor(); } });
            opened = true;
        } catch (error) {
            if (inScope()) this.notification.add(error.message, { type: "danger" });
        } finally {
            if (!opened) this.addingIcon = false;
        }
    }

    async openStorefrontSection(type) {
        const block = this.layerBlocks.find((item) => this.matchesStorefrontType(item, type));
        const source = this.productSource(type);
        if (source) return this.openSectionLibrary(block?.id || null, null, source);
        if (block && ["home_best_sellers", "product_section"].includes(type)) return this.openSectionLibrary(block.id);
        if (block) {
            this.state.inspectorOpen = true;
            this.state.pageSettingsOpen = false;
            return this.selectBlock(block.id);
        }
        return this.openStorefrontLayout(null, type);
    }

    async openStorefrontLayout(blockId = null, type = null) {
        if (this.productSource(type)) return this.openStorefrontSection(type);
        const candidate = this.layerBlocks.find((item) => blockId ? item.id === blockId : this.matchesStorefrontType(item, type));
        if (["home_best_sellers", "product_section"].includes(candidate?.type || type)) return this.openSectionLibrary(candidate?.id || null);
        if (this.isLocked || this.sectionLibraryOpen || this.state.layoutMutation || this.layoutFinish || (this.state.layoutSession && !this.state.layoutReady)) return;
        const scope = this.trashScope;
        const language = this.state.language;
        const inScope = () => !this.destroyed && scope === this.trashScope && language === this.state.language && !this.isLocked;
        const session = this.state.layoutSession;
        this.sectionLibraryOpen = true;
        let opened = false;
        try {
            if (session && !await this.finishLayout(false)) return;
            if (!inScope()) return;
            const existing = this.blocks.find((item) => candidate && item.id === candidate.id);
            if (candidate && !existing) return;
            const part = this.partDefinition(type);
            const block = clone(existing || { id: `b_${Date.now().toString(36)}`, type, active: true, style: {}, ...(this.isPagePart(type) ? { source: part.source, group: part.group, label: part.label, components: part.components, content: {} } : {}) });
            if (!HOME_BLOCKS.some((item) => item.type === block.type) && !this.isPagePart(block.type)) return;
            let markup;
            if (this.isPagePart(block.type)) {
                const frame = [...this.root.el.querySelectorAll("iframe[data-native-id]")].find((item) => item.dataset.nativeId === block.id);
                markup = frame?.contentDocument?.documentElement.outerHTML || this.pagePartDocument(block);
            } else {
                const response = await fetch(this.nativePreviewUrl(block), { credentials: "same-origin", cache: "no-store" });
                if (!response.ok || new URL(response.url).origin !== window.location.origin) throw new Error(_t("Page sections could not be loaded."));
                markup = await response.text();
            }
            if (!inScope()) return;
            this.dialog.add(StorefrontSectionLayout, {
                block, markup, label: this.partDefinition(block.type)?.label || this.blockLabel(block.type), direction: this.interfaceDirection,
                apply: async (value) => {
                    if (!inScope()) throw new Error(_t("The draft could not be saved."));
                    await this.changeLayout(() => {
                        if (!inScope()) throw new Error(_t("The draft could not be saved."));
                        this.edit((draft) => {
                            const blocks = this.editableBlocks(draft);
                            const at = existing ? blocks.findIndex((item) => item.id === existing.id) : -1;
                            if (existing && at < 0) throw new Error(_t("The draft could not be saved."));
                            if (existing) blocks.splice(at, 1, clone(value));
                            else blocks.push(clone(value));
                            this.state.selectedId = value.id;
                        });
                    });
                },
            }, { onClose: () => { this.sectionLibraryOpen = false; if (!this.destroyed) this.ensureNativeEditor(); } });
            opened = true;
        } catch (error) {
            if (inScope()) this.notification.add(error.message, { type: "danger" });
        } finally {
            if (!opened) this.sectionLibraryOpen = false;
        }
    }

    async openSectionLibrary(blockId = null, index = null, source = "best_sellers") {
        const selected = this.layerBlocks.find((item) => item.id === blockId);
        if (selected && !["product_section", "home_best_sellers"].includes(selected.type)) return this.openStorefrontLayout(blockId);
        if (this.isLocked || this.sectionLibraryOpen || this.state.layoutMutation || this.layoutFinish || (this.state.layoutSession && !this.state.layoutReady)) return;
        const session = this.state.layoutSession;
        const scope = this.trashScope;
        const language = this.state.language;
        const inScope = () => !this.destroyed && scope === this.trashScope && language === this.state.language;
        this.sectionLibraryOpen = true;
        let opened = false;
        try {
            if (session && !await this.finishLayout(false)) return;
            if (!inScope() || this.isLocked || session !== this.state.layoutSession) return;
            const existing = this.blocks.find((item) => item.id === blockId);
            if (blockId && !existing) return;
            const conversion = existing?.type === "home_best_sellers";
            const block = conversion ? { ...(existing.layer_name ? { layer_name: existing.layer_name } : {}), id: existing.id, type: "product_section", active: existing.active !== false, style: clone(existing.style || {}), design: clone(existing.design || {}), config: { source: "best_sellers", layout: "grid", limit: 8, title: existing.content?.text_0 || "", label: existing.content?.text_1 || "", url: existing.content?.link_1 || "/shop" } } : existing;
            const cardOverrides = (item) => Object.fromEntries(Object.entries(item || {}).filter(([key]) => /^text_card_[a-f0-9]{64}$/.test(key)));
            if (conversion) {
                block.content = cardOverrides(existing.content);
                block.rich_text = cardOverrides(existing.rich_text);
            }
            this.dialog.add(SectionLibrary, {
                websiteId: this.state.draft.website_id[0], language: this.state.language, direction: this.interfaceDirection, kind: this.state.draft.kind, allowLinked: !this.state.templateId, source,
                ...(block ? { block: clone(block) } : {}), templates: this.state.templates.filter((template) => template.active !== false),
                apply: async (value) => {
                    if (this.isLocked || !inScope()) return;
                    let applied = false;
                    await this.changeLayout(() => {
                        if (this.isLocked || !inScope()) return;
                        this.edit((draft) => {
                            const blocks = this.editableBlocks(draft);
                            const id = existing?.id || `p_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
                            const item = { ...clone(value), id };
                            if (existing) blocks.splice(blocks.findIndex((entry) => entry.id === existing.id), 1, item);
                            else blocks.splice(index ?? blocks.length, 0, item);
                            if (conversion && !this.state.templateId) {
                                const translated = draft[this.state.language === "ar_001" ? "blocks_en" : "blocks_ar"];
                                const at = translated?.findIndex((entry) => entry.type === "home_best_sellers");
                                if (at >= 0) translated.splice(at, 1, { ...clone(item), content: cardOverrides(translated[at].content), rich_text: cardOverrides(translated[at].rich_text), config: { ...item.config, title: translated[at].content?.text_0 || "", label: translated[at].content?.text_1 || "" } });
                            }
                            this.state.selectedId = id;
                        });
                        applied = true;
                    });
                    if (!applied) throw new Error(_t("The draft could not be saved."));
                },
                save: async (name, value) => {
                    if (this.isLocked || !inScope()) return;
                    await this.orm.create("ab_ecommerce_editor_template", [{ name, website_id: this.state.draft.website_id[0], scope: "global", blocks: [value] }]);
                    await this.loadLibrary();
                    this.notification.add(_t("Reusable block saved."), { type: "success" });
                },
            }, { onClose: () => { this.sectionLibraryOpen = false; if (!this.destroyed) this.ensureNativeEditor(); } });
            opened = true;
        } finally {
            if (!opened) this.sectionLibraryOpen = false;
        }
    }

    async openThemeSettings() {
        if (this.isLocked || !this.isHomepage || this.sectionLibraryOpen || this.state.layoutMutation || this.layoutFinish || this.state.layoutSession && !this.state.layoutReady) return;
        this.sectionLibraryOpen = true;
        const id = this.state.currentId;
        try {
            if (this.state.layoutSession && !await this.finishLayout()) { this.sectionLibraryOpen = false; return; }
            if (this.destroyed || this.state.currentId !== id) { this.sectionLibraryOpen = false; return; }
            this.themeSettingsClose = this.dialog.add(ThemeSettingsDialog, {
                tokens: this.state.draft.design_tokens || {}, palettes: this.themes,
                apply: (tokens) => { if (!this.destroyed && this.state.currentId === id) this.edit((draft) => { draft.design_tokens = tokens; }); },
            }, { onClose: () => { this.themeSettingsClose = null; this.sectionLibraryOpen = false; if (!this.destroyed) this.ensureNativeEditor(); } });
        } catch (error) {
            this.sectionLibraryOpen = false;
            if (!this.destroyed) this.notification.add(error.message, { type: "danger" });
        }
    }

    async openThemes() {
        if (this.state.busy || this.state.navigating || this.state.layoutMutation || this.layoutFinish || this.themePickerClose || this.sectionLibraryOpen || !this.state.websiteId) return;
        const websiteId = this.state.websiteId;
        this.sectionLibraryOpen = true;
        let editRequested = false;
        try {
            const info = await this.orm.call("ab_ecommerce_editor_document", "homepage_theme_state", [websiteId]);
            if (this.destroyed || this.state.websiteId !== websiteId) return;
            this.state.workingTheme = info.working;
            this.themePickerClose = this.dialog.add(ThemePicker, {
                palettes: this.themes, websiteId,
                language: this.interfaceDirection === "rtl" ? "ar_001" : "en_US",
                info, canPublish: this.state.canPublish,
                choose: async (id) => {
                    if (this.destroyed || this.state.websiteId !== websiteId) return false;
                    if (this.layoutTimer) this.saveLayout(true);
                    await this.layoutSaving;
                    const selected = await this.orm.call("ab_ecommerce_editor_document", "select_homepage_theme", [websiteId, id || false]);
                    if (this.destroyed || this.state.websiteId !== websiteId) return false;
                    this.layoutId = selected.layout_id;
                    this.state.workingTheme = selected.working;
                    this.siteMapPreviewCache.clear();
                    if (this.state.view === "sitemap") {
                        const siteMap = await this.orm.call("ab_ecommerce_editor_document", "get_site_map", [websiteId]);
                        if (!this.destroyed && this.state.websiteId === websiteId && this.state.view === "sitemap") this.state.siteMap = siteMap;
                    }
                    return selected;
                },
                rename: (id, name) => id
                    ? this.orm.call("ab_ecommerce_editor_document", "rename_homepage_theme", [[id], name])
                    : this.orm.call("ab_ecommerce_editor_document", "rename_standard_homepage_theme", [websiteId, name]),
                copy: async (id, name) => {
                    if (this.destroyed || this.state.websiteId !== websiteId) return false;
                    if (id && this.state.currentId === id) { editRequested = true; await this.saveDraft(false); }
                    const result = await this.orm.call("ab_ecommerce_editor_document", "copy_homepage_theme", [websiteId, id || false, name]);
                    await this.loadLibrary();
                    return result;
                },
                setDefault: async (id) => {
                    if (this.destroyed || this.state.websiteId !== websiteId) return false;
                    const sharedId = this.isSharedRegion ? this.state.currentId : null;
                    if (sharedId) await this.saveDraft(false);
                    if (this.destroyed || this.state.websiteId !== websiteId) return false;
                    if (id && this.state.currentId === id) editRequested = true;
                    const result = id ? await this.activateHomepageTheme(id) : await this.orm.call("ab_ecommerce_editor_document", "set_standard_homepage_default", [websiteId]);
                    this.siteMapPreviewCache.clear();
                    if (sharedId && !this.destroyed && this.state.currentId === sharedId) {
                        const [metadata] = await this.orm.read("ab_ecommerce_editor_document", [sharedId], ["state", "version", "draft_token", "published_at", "published_revision_id"]);
                        if (!this.destroyed && this.state.currentId === sharedId) Object.assign(this.state.draft, metadata);
                    }
                    return result;
                },
            }, { onClose: () => { this.themePickerClose = null; this.sectionLibraryOpen = false; if (editRequested && !this.destroyed) this.ensureNativeEditor(); } });
        } catch (error) {
            this.sectionLibraryOpen = false;
            throw error;
        } finally {
            if (!this.themePickerClose) this.sectionLibraryOpen = false;
        }
    }

    async activateHomepageTheme(id = this.state.currentId) {
        if (!id || this.state.busy || this.activatingHomepage) return;
        this.activatingHomepage = true;
        try {
            if (this.state.currentId === id) await this.saveDraft(false);
            if (this.destroyed) return;
            this.state.busy = true;
            const info = await this.orm.call("ab_ecommerce_editor_document", "set_homepage_theme_default", [[id], "custom"]);
            this.siteMapPreviewCache.clear();
            if (!this.destroyed && this.state.currentId === id) {
                const [metadata] = await this.orm.read("ab_ecommerce_editor_document", [id], ["state", "version", "draft_token", "published_at"]);
                if (!this.destroyed && this.state.currentId === id) Object.assign(this.state.draft, metadata);
            }
            if (!this.destroyed) await this.loadLibrary();
            return info;
        } finally { this.activatingHomepage = false; if (!this.destroyed) this.state.busy = false; }
    }

    async openHomepage() {
        if (this.state.busy || !this.state.websiteId) return;
        if (this.state.dirty && !window.confirm(_t("Discard unsaved changes?"))) return;
        this.state.busy = true;
        try {
            const websiteId = this.state.websiteId;
            const id = await this.orm.call("ab_ecommerce_editor_document", "open_homepage", [websiteId]);
            if (this.destroyed || this.state.websiteId !== websiteId) return;
            if (!id) {
                this.standardThemeController?.abort();
                const controller = new AbortController();
                this.standardThemeController = controller;
                const timer = setTimeout(() => controller.abort(), 12000);
                try {
                    const html = await loadHomepageThemePreview(websiteId, "standard", this.interfaceDirection === "rtl" ? "ar_001" : "en_US", controller.signal);
                    if (!this.destroyed && this.state.websiteId === websiteId) this.dialog.add(HomepageThemeDialog, { html });
                } finally { clearTimeout(timer); if (this.standardThemeController === controller) this.standardThemeController = null; }
                return;
            }
            this.state.dirty = false;
            await this.loadLibrary();
            await this.openDocument(id);
        } finally { this.state.busy = false; }
    }
    selectBlock(id) {
        this.inlineText.finish();
        this.state.selectedId = id;
        if (this.state.layoutSession) return this.layoutBuilder?.selectBlock(id);
        if (!this.isLocked && ["website_section", "image"].includes(this.selectedBlock?.type)) return this.designSection(id, null, true);
        this.root.el?.querySelector(`.ab_editor__preview-block[data-source-id="${id}"]`)?.scrollIntoView({ block: "center", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
    }
    toggleBlock(id) {
        if (this.state.layoutSession) return this.layoutBuilder?.toggleBlock(id);
        if (this.blocks.find((block) => block.id === id)?.type === "storefront_page") return;
        this.edit((draft) => {
            const block = this.editableBlocks(draft).find((item) => item.id === id);
            if (block && block.type !== "template") block.active = block.active === false;
        });
    }
    updateNativeContent(key, event) {
        this.edit((draft) => {
            const block = this.editableBlocks(draft).find((item) => item.id === this.state.selectedId);
            if (block) block.content = { ...block.content, [key]: event.target.value };
        });
    }
    onPaletteDragStart(type, event) {
        if (this.isLocked || this.paletteContains(type)) { event.preventDefault(); return; }
        this.onDragEnd();
        this.state.paletteDragType = type;
        event.dataTransfer.effectAllowed = "copy";
        event.dataTransfer.setData("text/plain", type);
    }
    get fonts() { return FONTS; }
    fontLabel(font) { return { system: _t("System font"), arabic: _t("Arabic font"), georgia: _t("Georgia"), monospace: _t("Monospace") }[font]; }

    blockLabel(type) {
        if (type === "product_section") return _t("Product section");
        if (this.isPagePart(type)) return this.partDefinition(type)?.label || _t("Page section");
        if (type === "storefront_page") return _t("Original page");
        return [...BLOCKS, ...HOME_BLOCKS].find((block) => block.type === type)?.label || _t("Reusable block");
    }
    layerBlockLabel(block) {
        if (block.layer_name) return block.layer_name;
        if (block.type === "template") return this.state.templates.find((template) => template.id === block.template_id)?.name || this.blockLabel(block.type);
        return block.type === "product_section" ? this.productSectionLabel(block) : this.blockLabel(block.type);
    }

    renameBlock(id) {
        if (this.isLocked || this.state.layoutMutation || this.state.layoutSaving || (this.state.layoutSession && !this.state.layoutReady)) return;
        const block = this.layerBlocks.find((item) => item.id === id);
        if (!block) return;
        const value = window.prompt(_t("Section name"), this.layerBlockLabel(block));
        if (value === null) return;
        const name = value.trim();
        if (!name || name.length > 160) {
            this.notification.add(_t("Enter a section name from 1 to 160 characters."), { type: "warning" });
            return;
        }
        if (name === this.layerBlockLabel(block)) return;
        if (this.state.layoutSession) return this.layoutBuilder?.renameBlock(id, name);
        this.edit((draft) => {
            const target = this.editableBlocks(draft).find((item) => item.id === id);
            if (target) target.layer_name = name;
        });
    }

    productSectionLabel(block) {
        return block.config?.title || PRODUCT_PRESETS.find((item) => item.source === block.config?.source)?.label || this.blockLabel(block.type);
    }

    stateLabel(state) {
        return { draft: _t("Draft"), review: _t("In review"), scheduled: _t("Scheduled"), published: _t("Published") }[state];
    }

    kindLabel(kind) { return kind === "homepage" ? _t("Homepage") : kind === "blog" ? _t("Article") : _t("Page"); }
    get interfaceDirection() { return (user.context.lang || "").startsWith("ar") ? "rtl" : "ltr"; }
    documentTitle(document) { return this.interfaceDirection === "rtl" ? document.title_ar || document.title_en : document.title_en; }
    get inspectorTitle() { return this.selectedBlock ? this.blockLabel(this.selectedBlock.type) : _t("Page settings"); }
    get designHint() { return this.selectedBlock ? _t("Style the selected block.") : _t("Set the design tokens for this page."); }

    get isLocked() {
        return this.state.busy || this.state.navigating || ["review", "scheduled"].includes(this.state.draft?.state);
    }

    editableSnapshot(draft) {
        if (!draft) return null;
        const fields = this.state.templateId ? ["name", "blocks_en", "design_tokens"] : EDITABLE_FIELDS;
        return JSON.stringify(Object.fromEntries(fields.map((field) => [field, draft[field]])));
    }

    refreshDirty() {
        this.state.dirty = this.editableSnapshot(this.state.draft) !== this.savedDraftSnapshot;
    }

    get liveUrl() {
        const draft = this.state.draft;
        return draft?.published_revision_id?.[0] ? (draft.native_path || (draft.kind === "homepage" ? "/" : `/editor/${draft.kind}/${draft.slug}`)) : "";
    }

    get previewTitle() {
        const draft = this.state.draft;
        return this.state.language === "ar_001" ? draft.title_ar || draft.title_en : draft.title_en;
    }

    get previewSummary() {
        const draft = this.state.draft;
        return this.state.language === "ar_001" ? draft.summary_ar || draft.summary_en : draft.summary_en;
    }

    get tokenStyle() {
        return this.styleFor({ ...this.state.draft?.design_tokens, ...this.state.draft?.web_overrides });
    }

    styleFor(style = {}) {
        const theme = themeStyle(style.theme, this.themes, style.palette);
        const rules = theme ? [theme] : [];
        if (style.weight) rules.push(`font-weight:${style.weight};--ae-font-weight:${style.weight}`);
        if (style.italic) rules.push("font-style:italic");
        if (style.border_color) rules.push(`border-color:${style.border_color};border-style:solid`);
        if (Number.isInteger(style.border_width)) rules.push(`border-width:${style.border_width}px;border-style:solid`);
        if (Number.isInteger(style.mobile_size)) rules.push(`--ae-mobile-size:${style.mobile_size}px`);
        if (style.color) rules.push(`color:${style.color}`);
        if (style.background) rules.push(`background-color:${style.background}`);
        if (style.font) {
            const family = { system: "system-ui,sans-serif", arabic: "Abdin Editor Arabic,sans-serif", monospace: "monospace", georgia: "Georgia,serif" }[style.font];
            if (family) rules.push(`font-family:${family}`);
        }
        for (const [field, css] of [["size", "font-size"], ["padding", "padding"], ["radius", "border-radius"]]) {
            if (Number.isInteger(style[field])) rules.push(`${css}:${style[field]}px`);
        }
        if (["start", "center", "end"].includes(style.align)) rules.push(`text-align:${style.align}`);
        return rules.join(";");
    }

    async openDocument(id) {
        if ((this.state.dirty || this.state.layoutDirty) && !window.confirm(_t("Discard unsaved changes?"))) return;
        await this.navigate(async () => {
            const records = await this.orm.searchRead("ab_ecommerce_editor_document", [["id", "=", id]], DOCUMENT_FIELDS);
            if (!records.length) return;
            const nativeSources = {};
            if (records[0].native_path) {
                for (const language of ["en_US", "ar_001"]) nativeSources[language] = await loadNativePage(records[0], language);
                for (const [field, language] of [["blocks_en", "en_US"], ["blocks_ar", "ar_001"]]) {
                    const blocks = records[0][field] || [];
                    const original = blocks.find((block) => block.type === "storefront_page");
                    if (original) records[0][field] = blocks.flatMap((block) => block === original ? nativeSources[language].catalog.parts.map((part) => ({ id: part.type, type: part.type, source: part.source, group: part.group, label: part.label, components: part.components, active: true, content: clone(block.content || {}), style: clone(block.style || {}) })) : [block]);
                }
            }
            const homeFields = await this.orm.call("ab_ecommerce_editor_document", "homepage_palette", []);
            const versions = await this.orm.searchRead("ab_ecommerce_editor_revision", [["document_id", "=", id]], ["number", "author_id", "create_date"], { order: "number desc", limit: 30 });
            return () => {
                this.state.layoutSession = null;
                this.state.layoutDirty = false;
                this.state.layoutOutline = [];
                this.state.pageSettingsOpen = false;
                this.state.editorError = "";
                this.nativeSectionDocuments.clear();
                this.state.nativeSources = nativeSources;
                this.state.sectionThumbnails = {};
                this.state.nativeFields = {};
                this.state.homeFields = homeFields;
                this.state.currentId = id;
                this.state.templateId = null;
                this.state.draft = clone(records[0]);
                this.savedDraftSnapshot = this.editableSnapshot(this.state.draft);
                this.state.selectedId = null;
                this.state.armedDeleteId = null;
                this.state.actionMenuId = null;
                this.state.history = [];
                this.state.future = [];
                this.state.dirty = false;
                this.state.view = "editor";
                this.state.versions = versions;
            };
        });
    }

    async loadVersions() {
        this.state.versions = await this.orm.searchRead("ab_ecommerce_editor_revision", [["document_id", "=", this.state.currentId]], ["number", "author_id", "create_date"], { order: "number desc", limit: 30 });
    }

    async createDocument(kind) {
        if (this.state.dirty && !window.confirm(_t("Discard unsaved changes?"))) return;
        this.state.dirty = false;
        const website = this.state.websites.find((item) => item.id === this.state.websiteId);
        if (!website) {
            this.notification.add(_t("Set up a website before creating content."), { type: "warning" });
            return;
        }
        const slug = `new-${kind}-${Date.now().toString(36)}`;
        const [id] = await this.orm.create("ab_ecommerce_editor_document", [{
            name: kind === "blog" ? _t("New article") : _t("New page"),
            kind, website_id: website.id, slug,
            title_en: kind === "blog" ? _t("New article") : _t("New page"),
            blocks_en: [{ id: "hero_1", type: "hero", ...DEFAULT_BLOCK.hero, style: { padding: 48, align: "center" } }],
        }]);
        await this.loadLibrary();
        await this.openDocument(id);
    }

    edit(mutator) {
        if (this.isLocked) return;
        this.capturePositions();
        const next = clone(this.state.draft);
        mutator(next);
        if (!this.state.templateId) synchronizeDesign(this.state.draft, next, this.state.language, this.state.nativeSources, this.state.homeFields);
        reconcileRichText(next);
        this.normalizePageParts(next);
        this.state.history = [...this.state.history.slice(-29), clone(this.state.draft)];
        this.state.future = [];
        this.state.draft = next;
        this.refreshDirty();
    }

    normalizePageParts(draft) {
        if (!draft.native_path) return;
        for (const [field, language] of [["blocks_en", "en_US"], ["blocks_ar", "ar_001"]]) {
            const blocks = draft[field] || [];
            const regions = new Map((this.state.nativeSources[language]?.catalog.parts || []).map((part) => [part.type, part.regions]));
            const arrange = (items, depth = 0) => {
                const emitted = new Set();
                const group = (block) => regions.get(block.type)?.[depth];
                return items.flatMap((block) => {
                    const key = group(block);
                    if (!key) return [block];
                    if (emitted.has(key)) return [];
                    emitted.add(key);
                    return arrange(items.filter((item) => group(item) === key), depth + 1);
                });
            };
            draft[field] = arrange(blocks);
        }
    }

    updateField(field, event) {
        this.edit((draft) => { draft[field] = event.target.value; });
    }

    updateStyle(field, event, scope = "block") {
        if (scope === "block" && this.selectedBlock?.type === "template") return;
        const value = ["size", "padding", "radius", "border_width", "mobile_size"].includes(field) ? Number(event.target.value) : field === "italic" ? event.target.checked : event.target.value;
        this.edit((draft) => {
            if (scope === "global") {
                draft.design_tokens = { ...draft.design_tokens, [field]: value };
                return;
            }
            const block = this.editableBlocks(draft).find((item) => item.id === this.state.selectedId);
            if (block) block.style = { ...block.style, [field]: value };
        });
    }

    editableBlocks(draft) {
        if (this.state.language === "ar_001") {
            if (!draft.blocks_ar?.length && draft.kind !== "homepage") draft.blocks_ar = clone(draft.blocks_en || []);
            return draft.blocks_ar;
        }
        if (!draft.blocks_en) draft.blocks_en = [];
        return draft.blocks_en;
    }

    updateBlock(field, event) {
        this.edit((draft) => {
            const block = this.editableBlocks(draft).find((item) => item.id === this.state.selectedId);
            if (block) block[field] = event.target.value;
        });
    }

    sectionPreview(html) {
        const direction = this.state.language === "ar_001" ? "rtl" : "ltr";
        return `<!doctype html><html dir="${direction}"><head>${this.previewStyles}</head><body>${html}</body></html>`;
    }

    async designSection(id = null, index = null, wholePage = false) {
        if (this.isLocked || this.state.busy || this.state.layoutSession) return;
        const scope = this.trashScope;
        const language = this.state.language;
        this.inlineText.finish();
        this.state.busy = true;
        try {
            await loadBundle("ab_ecommerce_editor.assets_section_builder");
            if (this.destroyed || this.state.view !== "editor" || scope !== this.trashScope || language !== this.state.language) return;
            const block = this.blocks.find((item) => item.id === id);
            this.state.inspectorOpen = true;
            this.state.layoutDirty = false;
            this.state.layoutReady = false;
            this.state.layoutCanUndo = false;
            this.state.layoutCanRedo = false;
            this.state.layoutOutline = clone(this.blocks);
            const session = {
                embedded: true,
                focusId: id || undefined,
                device: this.state.device,
                changeDevice: (device) => { this.state.device = device; },
                html: block?.html || "",
                pageBlocks: wholePage ? clone(this.blocks) : undefined,
                blockLabel: (type) => this.blockLabel(type),
                fieldsFor: (item) => this.fieldsFor(item),
                thumbnail: (item) => this.isPagePart(item.type) ? this.pagePartDocument(item) : this.sectionThumbnail(item)?.html,
                deferThumbnails: () => !!this.panelTransition,
                updateThumbnail: (item, section, width, height) => {
                    if (this.state.layoutSession === session) this.updateSectionThumbnail(item, section, width, height);
                },
                previewUrl: (item) => item.type === "product_section" || this.isNativeBlock(item.type) && (!this.state.templateId || HOME_BLOCKS.some((entry) => entry.type === item.type)) ? this.nativePreviewUrl(item) : "",
                resolveTemplate: (templateId) => this.state.templates.find((item) => item.id === templateId),
                saveReusable: (selectedId) => this.saveReusable(selectedId),
                renderProductSection: (item) => loadProductSection(item, this.state.draft.website_id[0], this.state.language),
                externalDrag: () => this.canDropOnCanvas ? (this.state.templateDragId || this.state.paletteDragType ? "copy" : "move") : null,
                externalDrop: (id, after, event) => this.onDrop(id, event, after),
                currentBlock: (blockId) => this.blocks.find((item) => item.id === blockId),
                pageStyle: this.tokenStyle,
                styleFor: (style) => this.styleFor(style),
                websiteId: this.state.draft.website_id[0],
                documentId: this.state.currentId || 0,
                language: this.state.language,
                connect: (builder) => { if (this.state.layoutSession === session) this.layoutBuilder = builder; },
                changed: (status) => {
                    if (this.state.layoutSession !== session) return;
                    this.state.layoutDirty = status.dirty;
                    this.state.layoutReady = status.ready;
                    this.state.layoutCanUndo = status.canUndo;
                    this.state.layoutCanRedo = status.canRedo;
                },
                save: () => this.saveDraft(),
                deleteSelected: (selectedId) => this.deleteSelectedBlock(selectedId),
                outline: (blocks) => {
                    if (this.state.layoutSession !== session || JSON.stringify(blocks) === JSON.stringify(this.state.layoutOutline)) return;
                    this.capturePositions();
                    this.state.layoutOutline = blocks;
                },
                selected: (selectedId) => {
                    if (this.state.layoutSession !== session) return;
                    this.state.selectedId = selectedId;
                    if (selectedId) this.state.pageSettingsOpen = false;
                },
                changeLanguage: this.state.templateId ? undefined : (language) => this.switchLayoutLanguage(language),
                close: () => {
                    if (this.state.layoutSession !== session) return;
                    this.state.layoutSession = null;
                    this.state.layoutDirty = false;
                    this.state.layoutReady = false;
                    this.state.layoutCanUndo = false;
                    this.state.layoutCanRedo = false;
                    this.layoutBuilder = null;
                },
                apply: (value) => {
                    if (this.state.layoutSession !== session) return;
                    if (wholePage && JSON.stringify(value) === JSON.stringify(this.blocks)) return;
                    if (!wholePage && id && value === block.html) return;
                    this.edit((draft) => {
                        const blocks = this.editableBlocks(draft);
                        if (wholePage) {
                            blocks.splice(0, blocks.length, ...value);
                            if (!value.some((item) => item.id === this.state.selectedId)) this.state.selectedId = null;
                        } else if (id) {
                            blocks.find((item) => item.id === id).html = value;
                        } else {
                            const section = { id: `b_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`, type: "website_section", html: value };
                            blocks.splice(index ?? blocks.length, 0, section);
                            this.state.selectedId = section.id;
                        }
                    });
                },
            };
            this.state.layoutSession = markRaw(session);
            this.state.layoutKey++;
        } finally {
            this.state.busy = false;
        }
    }

    get LayoutBuilder() {
        return registry.category("lazy_components").get("ab_ecommerce_editor.SectionBuilder");
    }

    finishLayout(close = true) {
        if (!this.layoutFinish) {
            this.state.layoutSaving = true;
            this.layoutFinish = Promise.resolve(this.layoutBuilder?.apply(close)).finally(() => {
                this.layoutFinish = null;
                this.state.layoutSaving = false;
            });
        }
        return this.layoutFinish;
    }

    cancelLayout() {
        if (this.layoutBuilder) this.layoutBuilder.discard();
        else this.state.layoutSession?.close();
    }

    async switchLayoutLanguage(language) {
        if (language === this.state.language) return;
        await this.changeLayout(() => { this.state.language = language; });
    }

    addBlock(type, index = null) {
        if (this.state.layoutSession) return this.changeLayout(() => this.addBlock(type, index));
        if (type === "website_section") return this.designSection(null, index);
        if (this.paletteContains(type)) return;
        this.edit((draft) => {
            const block = { id: `b_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`, type, ...DEFAULT_BLOCK[type], ...(this.isPagePart(type) ? { source: this.partDefinition(type).source, group: this.partDefinition(type).group, label: this.partDefinition(type).label, components: this.partDefinition(type).components, content: {} } : {}), active: true, style: {} };
            this.editableBlocks(draft).splice(index ?? this.editableBlocks(draft).length, 0, block);
            this.state.selectedId = block.id;
        });
    }

    moveBlock(id, delta) {
        if (this.state.layoutSession) return this.layoutBuilder?.moveBlock(id, delta);
        this.edit((draft) => {
            const blocks = this.editableBlocks(draft);
            const index = blocks.findIndex((block) => block.id === id);
            const target = index + delta;
            if (index < 0 || target < 0 || target >= blocks.length) return;
            [blocks[index], blocks[target]] = [blocks[target], blocks[index]];
        });
    }

    async removeBlock(id) {
        if (this.blocks.find((block) => block.id === id)?.type === "storefront_page") return;
        if (this.isLocked || this.removingIds.has(id)) return;
        const index = this.blocks.findIndex((block) => block.id === id);
        if (index < 0) return;
        const entry = {
            id: `trash_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`,
            scope: this.trashScope,
            language: this.state.language,
            index,
            block: clone(this.blocks[index]),
            thumbnail: clone(this.sectionThumbnail(this.blocks[index]) || null),
            translation: clone((this.state.draft[this.state.language === "ar_001" ? "blocks_en" : "blocks_ar"] || []).find((block) => block.id === id) || null),
        };
        this.removingIds.add(id);
        let hiddenElements = [];
        try {
            const elements = Array.from(this.root.el?.querySelectorAll(".ab_editor__preview-block, .ab_editor__layer") || [])
                .filter((element) => element.dataset.sourceId === id);
            const animations = elements.map((element) => this.animateElement(element, [
                { opacity: 1, transform: window.getComputedStyle(element).transform },
                { opacity: 0, transform: "scale(.82) translateY(-12px)" },
            ], 220)).filter(Boolean);
            await Promise.all(animations.map((animation) => animation.finished.catch(() => {})));
            if (this.destroyed || this.isLocked || entry.scope !== this.trashScope || entry.language !== this.state.language) return;
            hiddenElements = elements;
            for (const element of hiddenElements) element.style.opacity = "0";
            this.edit((draft) => {
                const blocks = this.editableBlocks(draft);
                draft[this.state.language === "ar_001" ? "blocks_ar" : "blocks_en"] = blocks.filter((block) => block.id !== id);
            });
            this.state.deletedBlocks = [entry, ...this.state.deletedBlocks.filter((item) => item.scope !== entry.scope || item.language !== entry.language || item.block.id !== id)];
            if (this.state.selectedId === id) this.state.selectedId = null;
            this.state.armedDeleteId = null;
            this.state.actionMenuId = null;
        } finally {
            if (hiddenElements.length) requestAnimationFrame(() => {
                for (const element of hiddenElements) element.style.opacity = "";
            });
            this.removingIds.delete(id);
        }
    }

    async deleteSelectedBlock(id = this.state.selectedId) {
        if (!id || this.isLocked || this.layoutFinish || this.deletingSelection || this.blocks.find((block) => block.id === id)?.type === "storefront_page") return;
        const scope = this.trashScope;
        const language = this.state.language;
        this.deletingSelection = true;
        try {
            if (this.state.layoutSession) return await this.changeLayout(() => {
                if (!this.destroyed && scope === this.trashScope && language === this.state.language) return this.removeBlock(id);
            });
            if (this.destroyed || scope !== this.trashScope || language !== this.state.language) return;
            await this.removeBlock(id);
        } finally {
            this.deletingSelection = false;
        }
    }

    async restoreDeletedBlock(entryId, targetIndex = null) {
        if (this.state.layoutSession) return this.changeLayout(() => this.restoreDeletedBlock(entryId, targetIndex));
        if (this.isLocked) return;
        const entry = this.sessionTrash.find((item) => item.id === entryId);
        if (!entry || this.removingIds.has(entryId)) return;
        const card = Array.from(this.root.el?.querySelectorAll(".ab_editor__trash-item") || []).find((element) => element.dataset.trashId === entryId);
        const animation = this.animateElement(card, [
            { opacity: 1, transform: "translateY(0) scale(1)" },
            { opacity: 0, transform: "translateY(-8px) scale(.96)" },
        ], 160);
        if (animation) await animation.finished.catch(() => {});
        if (this.destroyed || this.isLocked || entry.scope !== this.trashScope || entry.language !== this.state.language) return;
        if (this.removingIds.has(entryId) || !this.sessionTrash.some((item) => item.id === entryId)) return;
        this.edit((draft) => {
            const blocks = this.editableBlocks(draft);
            const restored = clone(entry.block);
            if (blocks.some((block) => block.id === restored.id)) restored.id = `b_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
            blocks.splice(Math.min(targetIndex ?? entry.index, blocks.length), 0, restored);
            if (entry.translation && !this.state.templateId) {
                const field = this.state.language === "ar_001" ? "blocks_en" : "blocks_ar";
                draft[field] ||= [];
                draft[field].push({ ...clone(entry.translation), id: restored.id });
            }
            this.state.selectedId = restored.id;
        });
        this.state.armedDeleteId = null;
        this.state.actionMenuId = null;
    }

    async permanentlyDeleteBlock(entryId) {
        if (this.state.layoutSession) return this.changeLayout(() => this.permanentlyDeleteBlock(entryId));
        const entry = this.sessionTrash.find((item) => item.id === entryId);
        if (!entry || this.isLocked || this.state.layoutSaving || this.removingIds.has(entryId)) return;
        if (!window.confirm(_t("Permanently delete this section from recently deleted? It will also be removed from undo and redo history."))) return;
        this.removingIds.add(entryId);
        try {
            const card = Array.from(this.root.el?.querySelectorAll(".ab_editor__trash-item") || []).find((element) => element.dataset.trashId === entryId);
            const animation = this.animateElement(card, [{ opacity: 1, transform: "scale(1)" }, { opacity: 0, transform: "scale(.94)" }], 180);
            if (animation) await animation.finished.catch(() => {});
            if (this.destroyed || this.isLocked || entry.scope !== this.trashScope || entry.language !== this.state.language) return;
            if (!this.sessionTrash.some((item) => item.id === entryId)) return;
            for (const snapshot of [...this.state.history, ...this.state.future]) {
                for (const field of ["blocks_en", "blocks_ar"]) {
                    if (Array.isArray(snapshot[field])) snapshot[field] = snapshot[field].filter((block) => block.id !== entry.block.id);
                }
            }
            this.state.deletedBlocks = this.state.deletedBlocks.filter((item) => item.scope !== entry.scope || item.block.id !== entry.block.id);
            delete this.state.sectionThumbnails[this.sectionThumbnailKey(entry.block)];
        } finally {
            this.removingIds.delete(entryId);
        }
    }

    duplicateBlock(id) {
        if (this.isNativeBlock(this.blocks.find((block) => block.id === id)?.type)) return;
        if (this.isLocked) return;
        this.edit((draft) => {
            const blocks = this.editableBlocks(draft);
            const index = blocks.findIndex((block) => block.id === id);
            if (index < 0) return;
            const copy = clone(blocks[index]);
            copy.id = `b_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
            blocks.splice(index + 1, 0, copy);
            if (!this.state.templateId) {
                const translations = draft[this.state.language === "ar_001" ? "blocks_en" : "blocks_ar"] || [];
                const translation = translations.find((block) => block.id === id);
                if (translation) translations.push({ ...clone(translation), id: copy.id });
            }
            this.state.selectedId = copy.id;
        });
        this.state.actionMenuId = null;
        this.state.armedDeleteId = null;
    }

    cancelPreviewPress() {
        clearTimeout(this.pressTimer);
        this.pressTimer = null;
        this.pressStart = null;
    }

    onPreviewPointerDown(id, previewId, event) {
        if (this.isLocked || this.removingIds.has(id) || event.button !== 0) return;
        this.cancelPreviewPress();
        if (this.inlineTextTarget(event.currentTarget, event)) return;
        this.pressStart = { x: event.clientX, y: event.clientY };
        this.pressTimer = setTimeout(() => {
            this.pressTimer = null;
            this.pressStart = null;
            this.state.actionMenuId = null;
            this.state.armedDeleteId = previewId;
            this.state.selectedId = id;
            this.ignorePreviewClickId = previewId;
        }, 550);
    }

    onPreviewPointerMove(event) {
        event.currentTarget.style.cursor = this.inlineTextTarget(event.currentTarget, event) ? "text" : "";
        if (this.pressStart && Math.hypot(event.clientX - this.pressStart.x, event.clientY - this.pressStart.y) > 8) this.cancelPreviewPress();
    }

    onPreviewPointerUp() {
        this.cancelPreviewPress();
        setTimeout(() => { this.ignorePreviewClickId = null; }, 400);
    }

    onPreviewClick(id, previewId, event) {
        if (this.removingIds.has(id)) return;
        if (this.inlineText.session?.element.contains(event.target)) { event.preventDefault(); return; }
        const text = event.detail ? this.inlineTextTarget(event.currentTarget, event) : null;
        if (text) {
            event.preventDefault();
            this.inlineText.start(text.element, text.context, text.point);
            return;
        }
        if (this.ignorePreviewClickId === previewId) {
            this.ignorePreviewClickId = null;
            return;
        }
        if (this.state.armedDeleteId === previewId) {
            if (!this.isLocked) this.removeBlock(id);
            else this.state.armedDeleteId = null;
            return;
        }
        this.state.armedDeleteId = null;
        this.state.selectedId = id;
        if (event.detail < 2 && !this.isLocked && ["website_section", "image"].includes(this.selectedBlock?.type)) {
            this.designSection(id, null, true);
            return;
        }
        if (event.detail >= 2 && !this.isLocked) this.state.actionMenuId = previewId;
        else if (this.state.actionMenuId !== previewId) this.state.actionMenuId = null;
    }

    onPreviewKeydown(id, previewId, event) {
        if (event.key === " " && !event.target.closest("[contenteditable]")) {
            event.preventDefault();
            this.selectBlock(id);
            return;
        }
        if (!this.isLocked && (event.key === "F2" || event.key === "Enter") && !event.target.closest("[contenteditable]")) {
            const text = this.inlineTextTarget(event.currentTarget);
            if (text) { event.preventDefault(); this.inlineText.start(text.element, text.context); return; }
        }
        if (event.key === "Enter" && !event.target.closest("[contenteditable]")) {
            event.preventDefault();
            this.selectBlock(id);
            return;
        }
        if (this.isLocked || !((event.key === "F10" && event.shiftKey) || event.key === "ContextMenu")) return;
        event.preventDefault();
        this.state.armedDeleteId = null;
        this.state.selectedId = id;
        this.state.actionMenuId = previewId;
        requestAnimationFrame(() => this.root.el?.querySelector(".ab_editor__preview-item.has-actions .ab_editor__preview-actions button")?.focus());
    }

    get canDropOnCanvas() {
        return !this.isLocked && !this.state.layoutMutation && !this.state.layoutSaving &&
            (!this.state.layoutSession || this.state.layoutReady) &&
            !!(this.state.dragId || this.state.trashDragId || this.state.paletteDragType || this.state.templateDragId);
    }

    onDragStart(id, event) {
        if (event.target.closest("[contenteditable]") || this.state.inlineActiveId === id) { event.preventDefault(); return; }
        this.cancelPreviewPress();
        this.ignorePreviewClickId = null;
        this.state.armedDeleteId = null;
        this.state.actionMenuId = null;
        if (this.isLocked || this.state.layoutMutation || this.state.layoutSaving || (this.state.layoutSession && !this.state.layoutReady)) { event.preventDefault(); return; }
        this.onDragEnd();
        this.state.dragId = id;
        this.state.trashDragId = null;
        this.state.selectedId = id;
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", id);
    }

    onTrashDragStart(entryId, event) {
        if (this.isLocked) { event.preventDefault(); return; }
        this.state.trashDragId = entryId;
        this.state.dragId = null;
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", entryId);
    }

    onTrashDragOver(event) {
        if (!this.state.dragId || this.isLocked) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = "move";
        this.state.dropId = null;
        this.state.trashDropActive = true;
    }

    onTrashDragLeave(event) {
        if (!event.currentTarget.contains(event.relatedTarget)) this.state.trashDropActive = false;
    }

    onTrashDrop(event) {
        if (!this.state.dragId) return;
        event.preventDefault();
        const id = this.state.dragId;
        this.onDragEnd();
        if (!this.isLocked) this.deleteSelectedBlock(id);
    }

    onRestoreDragOver(event) {
        if (!this.canDropOnCanvas || (!this.state.templateDragId && !this.state.trashDragId && !this.state.paletteDragType)) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = this.state.templateDragId || this.state.paletteDragType ? "copy" : "move";
        this.state.dropId = null;
    }

    onRestoreDrop(event) {
        if (this.state.templateDragId) return this.onDrop(null, event, true);
        if (this.state.paletteDragType) {
            event.preventDefault();
            const type = this.state.paletteDragType;
            this.onDragEnd();
            this.addBlock(type);
            return;
        }
        if (!this.state.trashDragId) return;
        event.preventDefault();
        const entryId = this.state.trashDragId;
        this.onDragEnd();
        if (!this.isLocked) this.restoreDeletedBlock(entryId, this.blocks.length);
    }

    onDragOver(id, event) {
        if (!this.canDropOnCanvas || this.state.dragId === id) return;
        event.preventDefault();
        event.stopPropagation();
        event.dataTransfer.dropEffect = this.state.templateDragId || this.state.paletteDragType ? "copy" : "move";
        this.state.trashDropActive = false;
        this.state.dropId = id;
        this.state.dropAfter = this.state.dragId ? this.layerBlocks.findIndex((block) => block.id === this.state.dragId) < this.layerBlocks.findIndex((block) => block.id === id) : false;
    }

    onDragEnd() {
        this.layoutBuilder?.clearExternalDrop();
        this.state.templateDragId = null;
        this.state.paletteDragType = null;
        this.state.dragId = null;
        this.state.trashDragId = null;
        this.state.trashDropActive = false;
        this.state.dropId = null;
        this.state.dropAfter = false;
    }

    dragClass(id) {
        return `${this.state.dragId === id ? " is-dragging" : ""}${this.state.dropId === id ? (this.state.dropAfter ? " is-drop-after" : " is-drop-before") : ""}`;
    }

    onDrop(id, event, dropAfter = null) {
        if (!this.canDropOnCanvas) return;
        const targetIndex = id ? this.layerBlocks.findIndex((block) => block.id === id) : this.layerBlocks.length;
        if (targetIndex < 0) { this.onDragEnd(); return; }
        const insertionIndex = targetIndex + (id && dropAfter ? 1 : 0);
        if (this.state.templateDragId) {
            event.preventDefault();
            event.stopPropagation();
            const templateId = this.state.templateDragId;
            this.onDragEnd();
            return this.addTemplate(templateId, insertionIndex);
        }
        if (this.state.paletteDragType) {
            event.preventDefault();
            event.stopPropagation();
            const type = this.state.paletteDragType;
            this.onDragEnd();
            this.addBlock(type, insertionIndex);
            return;
        }
        if (!this.state.dragId && !this.state.trashDragId && !this.state.paletteDragType) return;
        event.preventDefault();
        event.stopPropagation();
        const source = this.state.dragId;
        const entryId = this.state.trashDragId;
        const after = dropAfter ?? (this.layerBlocks.findIndex((block) => block.id === source) < targetIndex);
        this.onDragEnd();
        if (entryId) {
            if (!this.isLocked && targetIndex >= 0) this.restoreDeletedBlock(entryId, insertionIndex);
            return;
        }
        if (this.isLocked || !source || source === id) return;
        if (this.state.layoutSession) return this.layoutBuilder?.moveTo(source, id, after);
        this.edit((draft) => {
            const blocks = this.editableBlocks(draft);
            const from = blocks.findIndex((block) => block.id === source);
            if (from < 0 || !blocks.some((block) => block.id === id)) return;
            const [moved] = blocks.splice(from, 1);
            const to = blocks.findIndex((block) => block.id === id);
            blocks.splice(to + (after ? 1 : 0), 0, moved);
        });
    }

    undo() {
        if (this.state.layoutSession) {
            if (this.state.layoutCanUndo) return this.layoutBuilder?.history();
            if (this.state.history.length) return this.changeLayout(() => this.undo());
            return;
        }
        if (this.isLocked || !this.state.history.length) return;
        this.capturePositions();
        this.state.future = [clone(this.state.draft), ...this.state.future];
        this.restoreHistory(this.state.history.at(-1));
        this.state.history = this.state.history.slice(0, -1);
        this.refreshDirty();
    }

    redo() {
        if (this.state.layoutSession) {
            if (this.state.layoutCanRedo) return this.layoutBuilder?.history(true);
            if (this.state.future.length) return this.changeLayout(() => this.redo());
            return;
        }
        if (this.isLocked || !this.state.future.length) return;
        this.capturePositions();
        this.state.history = [...this.state.history, clone(this.state.draft)];
        this.restoreHistory(this.state.future[0]);
        this.state.future = this.state.future.slice(1);
        this.refreshDirty();
    }

    restoreHistory(snapshot) {
        const metadata = Object.fromEntries(DOCUMENT_FIELDS.filter((field) => !EDITABLE_FIELDS.includes(field)).map((field) => [field, this.state.draft[field]]));
        this.state.draft = { ...snapshot, ...metadata };
    }

    onKeydown = (event) => {
        if (event.key === "Delete" && this.state.view === "editor" && !event.defaultPrevented &&
            !event.repeat && !event.ctrlKey && !event.metaKey && !event.altKey &&
            this.root.el?.contains(event.target) && !this.inlineText.session &&
            !event.target.closest("input,textarea,select,[contenteditable]:not([contenteditable='false']),[role='textbox'],[role='combobox'],[role='listbox'],[role='dialog'],.ab-editor-section-builder__tools,.o_popover,.o-dropdown--menu")) {
            event.preventDefault();
            this.deleteSelectedBlock();
            return;
        }
        if (this.state.layoutSession) {
            if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
                event.preventDefault();
                this.saveDraft();
            }
            return;
        }
        if (document.querySelector(".ab-editor-section-builder")) return;
        if (this.state.view === "editor" && event.key === "Escape") {
            this.cancelPreviewPress();
            this.state.armedDeleteId = null;
            this.state.actionMenuId = null;
            return;
        }
        if (this.state.view !== "editor" || !(event.ctrlKey || event.metaKey)) return;
        if (event.target.closest("input,textarea,[contenteditable]")) return;
        if (event.key.toLowerCase() === "z") {
            event.preventDefault();
            event.shiftKey ? this.redo() : this.undo();
        } else if (event.key.toLowerCase() === "y") {
            event.preventDefault();
            this.redo();
        }
    };

    beforeUnload = (event) => {
        this.inlineText.finish();
        if (this.state.dirty || this.state.layoutDirty) {
            event.preventDefault();
            event.returnValue = "";
        }
    };

    async saveDraft(showToast = true) {
        this.inlineText.finish();
        if (this.state.layoutSession && !await this.finishLayout(false)) throw new Error(_t("The draft could not be saved."));
        if (this.state.busy) return;
        if (!this.state.dirty) return;
        if (this.state.templateId) {
            if (this.isLocked) return;
            this.state.busy = true;
            const snapshot = this.editableSnapshot(this.state.draft);
            try {
                await this.orm.write("ab_ecommerce_editor_template", [this.state.templateId], {
                    name: this.state.draft.name, blocks: clone(this.state.draft.blocks_en || []), design_tokens: clone(this.state.draft.design_tokens || {}),
                });
                this.siteMapPreviewCache.clear();
                this.savedDraftSnapshot = snapshot;
                this.refreshDirty();
                await this.loadLibrary();
                this.notification.add(_t("Reusable template updated. Published versions stay fixed."), { type: "success" });
            } finally {
                this.state.busy = false;
            }
            return;
        }
        if (!this.state.currentId || this.isLocked) return;
        this.state.busy = true;
        try {
            const snapshot = this.editableSnapshot(this.state.draft);
            const values = Object.fromEntries(EDITABLE_FIELDS.map((field) => [field, this.state.draft[field]]));
            values.website_id = Array.isArray(values.website_id) ? values.website_id[0] : values.website_id;
            const saved = await this.orm.call("ab_ecommerce_editor_document", "save_draft", [[this.state.currentId], values, this.state.draft.draft_token]);
            this.siteMapPreviewCache.clear();
            this.state.draft.write_date = saved.write_date;
            this.state.draft.draft_token = saved.draft_token;
            this.state.draft.state = saved.state;
            this.savedDraftSnapshot = snapshot;
            this.refreshDirty();
            if (showToast) this.notification.add(_t("Draft saved. The live site is unchanged."), { type: "success" });
            await this.loadLibrary();
        } catch (error) {
            this.notification.add(error.data?.message || error.message || _t("The draft could not be saved."), { type: "danger" });
            throw error;
        } finally {
            this.state.busy = false;
        }
    }

    async saveVersion() {
        await this.saveDraft(false);
        await this.orm.call("ab_ecommerce_editor_document", "action_save_version", [[this.state.currentId]]);
        await this.reloadCurrent();
        this.notification.add(_t("A version was saved."), { type: "success" });
    }

    async submitReview() {
        await this.saveDraft(false);
        await this.orm.call("ab_ecommerce_editor_document", "action_submit_review", [[this.state.currentId]]);
        await this.reloadCurrent();
        this.notification.add(_t("Content sent for review."), { type: "success" });
    }

    async returnDraft() {
        await this.orm.call("ab_ecommerce_editor_document", "action_return_draft", [[this.state.currentId]]);
        await this.reloadCurrent();
    }

    async publish() {
        await this.orm.call("ab_ecommerce_editor_document", "action_publish", [[this.state.currentId]]);
        await this.reloadCurrent();
        this.notification.add(_t("Published version is live."), { type: "success" });
    }

    async schedule() {
        if (!this.state.scheduleAt) return;
        await this.orm.call("ab_ecommerce_editor_document", "action_schedule", [[this.state.currentId], new Date(this.state.scheduleAt).toISOString().slice(0, 19).replace("T", " ")]);
        await this.reloadCurrent();
        this.notification.add(_t("Publication scheduled."), { type: "success" });
    }

    async restoreVersion(id) {
        if (!window.confirm(_t("Restore this saved version into a new draft?"))) return;
        await this.orm.call("ab_ecommerce_editor_document", "action_restore_revision", [[this.state.currentId], id]);
        await this.reloadCurrent();
        this.notification.add(_t("Version restored as a draft."), { type: "success" });
    }

    async reloadCurrent() {
        this.siteMapPreviewCache.clear();
        const id = this.state.currentId;
        this.state.dirty = false;
        await this.loadLibrary();
        await this.openDocument(id);
    }

    async duplicateDocument() {
        if (this.state.layoutSession) return this.changeLayout(() => this.duplicateDocument());
        if (this.state.templateId) {
            const [id] = await this.orm.create("ab_ecommerce_editor_template", [{
                name: `${this.state.draft.name} ${_t("Copy")}`, website_id: this.state.draft.website_id[0],
                blocks: clone(this.blocks), design_tokens: clone(this.state.draft.design_tokens || {}),
            }]);
            this.state.dirty = false;
            await this.loadLibrary();
            this.openTemplate(id);
            return;
        }
        const draft = this.state.draft;
        const values = Object.fromEntries(EDITABLE_FIELDS.map((field) => [field, draft[field]]));
        values.name = `${draft.name} ${_t("Copy")}`;
        values.slug = `${draft.slug}-copy-${Date.now().toString(36)}`;
        values.website_id = Array.isArray(values.website_id) ? values.website_id[0] : values.website_id;
        const [id] = await this.orm.create("ab_ecommerce_editor_document", [values]);
        this.state.dirty = false;
        await this.loadLibrary();
        await this.openDocument(id);
    }

    async saveReusable(selectedId = null) {
        const id = typeof selectedId === "string" ? selectedId : this.state.selectedId;
        if (this.state.layoutSession) return this.changeLayout(() => this.saveReusable(id));
        const block = this.blocks.find((item) => item.id === id);
        if (!block || block.type === "template") return;
        const name = window.prompt(_t("Reusable block name"));
        if (!name) return;
        await this.orm.create("ab_ecommerce_editor_template", [{
            name, website_id: this.state.draft.website_id[0], scope: block.type === "product_section" ? "global" : this.state.draft.kind,
            blocks: [clone(block)],
            design_tokens: clone({ ...this.state.draft.design_tokens, ...this.state.draft.web_overrides }),
        }]);
        await this.loadLibrary();
        this.notification.add(_t("Reusable block saved."), { type: "success" });
    }

    async savePageTemplate() {
        if (this.state.layoutSession) return this.changeLayout(() => this.savePageTemplate());
        const name = window.prompt(_t("Template name"));
        if (!name) return;
        const blocks = this.previewBlocks.map(({ sourceId, ...block }, index) => ({ ...clone(block), id: `block_${index}` }));
        await this.orm.create("ab_ecommerce_editor_template", [{
            name, website_id: this.state.draft.website_id[0], blocks, scope: this.state.draft.kind,
            design_tokens: clone(this.state.draft.design_tokens || {}),
        }]);
        await this.loadLibrary();
        this.notification.add(_t("Page template saved."), { type: "success" });
    }

    async renameLibraryItem(id, collection = "templates") {
        if (this.state.busy || this.state.navigating) return;
        const template = this.state[collection].find((item) => item.id === id);
        if (!template) return;
        const isTemplate = collection === "templates";
        const title = isTemplate ? template.name : this.documentTitle(template);
        const value = window.prompt(isTemplate ? _t("Template name") : _t("Content name"), title);
        if (value === null) return;
        const name = value.trim();
        if (!name) {
            this.notification.add(isTemplate ? _t("Enter a template name.") : _t("Enter a content name."), { type: "warning" });
            return;
        }
        if (name === title) return;
        this.state.busy = true;
        try {
            let saved;
            const titleField = this.interfaceDirection === "rtl" ? "title_ar" : "title_en";
            if (isTemplate) await this.orm.write("ab_ecommerce_editor_template", [id], { name });
            else saved = await this.orm.call("ab_ecommerce_editor_document", "save_draft", [[id], { name, [titleField]: name }, template.draft_token]);
            if (!this.destroyed) {
                template.name = name;
                if (!isTemplate) Object.assign(template, { [titleField]: name, ...saved });
                this.notification.add(isTemplate ? _t("Template renamed.") : _t("Content renamed."), { type: "success" });
            }
        } catch (error) {
            if (!this.destroyed) this.notification.add(error.data?.message || error.message || (isTemplate ? _t("Could not rename the template.") : _t("Could not rename the content.")), { type: "danger" });
        } finally {
            if (!this.destroyed) this.state.busy = false;
        }
    }

    deleteLibraryItem(id, collection = "templates") {
        if (this.state.busy || this.state.navigating) return;
        const template = this.state[collection].find((item) => item.id === id);
        if (!template) return;
        const isTemplate = collection === "templates";
        const model = isTemplate ? "ab_ecommerce_editor_template" : "ab_ecommerce_editor_document";
        this.dialog.add(ConfirmationDialog, {
            title: isTemplate ? _t("Delete template") : _t("Delete content"),
            body: isTemplate ? _t('Delete "%s" from the content library? Existing uses and published content will stay unchanged.', template.name)
                : template.published_revision_id ? _t('Delete "%s"? This will also remove its published content from the website.', this.documentTitle(template))
                    : _t('Delete "%s" from the content library?', this.documentTitle(template)),
            confirmLabel: _t("Delete"),
            cancelLabel: _t("Cancel"),
            confirmClass: "btn-danger",
            confirm: async () => {
                if (this.destroyed || this.state.busy || this.state.navigating) return false;
                this.state.busy = true;
                try {
                    await this.orm.write(model, [id], { active: false });
                    if (!this.destroyed) {
                        const position = this.state[collection].findIndex((item) => item.id === id);
                        if (isTemplate) template.active = false;
                        else this.state[collection] = this.state[collection].filter((item) => item.id !== id);
                        let expired = false;
                        let restoring = false;
                        const close = this.notification.add(isTemplate ? _t("Template deleted.") : _t("Content deleted."), {
                            type: "danger",
                            autocloseDelay: 10000,
                            onClose: () => { expired = true; },
                            buttons: [{
                                name: _t("Restore"),
                                onClick: async () => {
                                    if (expired || restoring || this.destroyed) return;
                                    restoring = true;
                                    try {
                                        await this.orm.write(model, [id], { active: true });
                                        if (!isTemplate && !this.destroyed) {
                                            const [restored] = await this.orm.read(model, [id], ["draft_token", "write_date", "state", "name", "title_en", "title_ar"]);
                                            Object.assign(template, restored);
                                        }
                                        close();
                                        if (!this.destroyed) {
                                            if (isTemplate) {
                                                template.active = true;
                                                const existing = this.state.templates.find((item) => item.id === id);
                                                if (existing) existing.active = true;
                                            }
                                            if (!this.state[collection].some((item) => item.id === id)) {
                                                this.state[collection].splice(Math.max(0, position), 0, template);
                                            }
                                            this.notification.add(isTemplate ? _t("Template restored.") : _t("Content restored."), { type: "success" });
                                        }
                                    } catch (error) {
                                        if (!this.destroyed) this.notification.add(error.data?.message || error.message || (isTemplate ? _t("Could not restore the template.") : _t("Could not restore the content.")), { type: "danger" });
                                    } finally {
                                        restoring = false;
                                    }
                                },
                            }],
                        });
                    }
                } catch (error) {
                    if (!this.destroyed) this.notification.add(error.data?.message || error.message || (isTemplate ? _t("Could not delete the template.") : _t("Could not delete the content.")), { type: "danger" });
                    return false;
                } finally {
                    if (!this.destroyed) this.state.busy = false;
                }
            },
        });
    }

    openTemplate(id) {
        if (this.state.busy || this.state.navigating) return;
        if ((this.state.dirty || this.state.layoutDirty) && !window.confirm(_t("Discard unsaved changes?"))) return;
        const template = this.state.templates.find((item) => item.id === id);
        if (!template) return;
        return this.navigate(async () => {
            const homepage = template.blocks.some((block) => HOME_BLOCKS.some((item) => item.type === block.type));
            const homeFields = await this.orm.call("ab_ecommerce_editor_document", "homepage_palette", []);
            return () => {
                this.state.layoutSession = null;
                this.state.layoutDirty = false;
                this.state.layoutOutline = [];
                this.state.pageSettingsOpen = false;
                this.state.editorError = "";
                this.nativeSectionDocuments.clear();
                this.state.nativeSources = {};
                this.state.homeFields = homeFields;
                this.state.sectionThumbnails = {};
                this.state.templateId = id;
                this.state.currentId = null;
                this.state.draft = {
                    name: template.name, title_en: template.name, kind: homepage ? "homepage" : template.scope === "blog" ? "blog" : "page",
                    website_id: clone(template.website_id), slug: "template", state: "draft", version: 0,
                    blocks_en: clone(template.blocks || []), blocks_ar: [], design_tokens: clone(template.design_tokens || {}),
                };
                this.savedDraftSnapshot = this.editableSnapshot(this.state.draft);
                this.state.language = "en_US";
                this.state.inspector = "content";
                this.state.selectedId = null;
                this.state.armedDeleteId = null;
                this.state.actionMenuId = null;
                this.state.dirty = false;
                this.state.history = [];
                this.state.future = [];
                this.state.versions = [];
                this.state.view = "editor";
            };
        });
    }

    async useTemplate() {
        if (this.state.layoutSession) return this.changeLayout(() => this.useTemplate());
        if (this.blocks.some((block) => this.isNativeBlock(block.type))) {
            this.notification.add(_t("Add this section to a compatible storefront page."), { type: "info" });
            return;
        }
        const draft = this.state.draft;
        const [id] = await this.orm.create("ab_ecommerce_editor_document", [{
            name: draft.name, title_en: draft.name, kind: draft.kind, website_id: draft.website_id[0],
            slug: `page-${Date.now().toString(36)}`, blocks_en: clone(draft.blocks_en || []),
            design_tokens: clone(draft.design_tokens || {}),
        }]);
        this.state.dirty = false;
        await this.loadLibrary();
        await this.openDocument(id);
    }

    previewTemplate(id) {
        if (this.destroyed || this.state.navigating || this.state.busy || this.reusablePreviewClose) return;
        const template = this.state.templates.find((item) => item.id === id && item.website_id[0] === this.state.draft.website_id[0]);
        if (!template) return;
        this.reusablePreviewClose = this.dialog.add(ReusableTemplatePreview, {
            templateId: template.id, name: template.name, language: this.state.language,
        }, { onClose: () => { this.reusablePreviewClose = null; } });
    }

    addTemplate(id, index = null) {
        if (this.isLocked) return;
        if (this.state.layoutSession) return this.changeLayout(() => this.addTemplate(id, index));
        const template = this.state.templates.find((item) => item.id === id);
        if (!template || !this.templateCompatible(template)) return;
        this.edit((draft) => {
            const block = { id: `t_${Date.now().toString(36)}`, type: "template", template_id: id };
            this.editableBlocks(draft).splice(index ?? this.editableBlocks(draft).length, 0, block);
            this.state.selectedId = block.id;
        });
    }

    detachTemplate() {
        const selected = this.selectedBlock;
        const template = this.state.templates.find((item) => item.id === selected?.template_id);
        if (!template) return;
        this.edit((draft) => {
            const blocks = this.editableBlocks(draft);
            const index = blocks.findIndex((item) => item.id === selected.id);
            const detached = template.blocks.map((item, index) => ({ ...clone(item), ...(index === 0 && selected.layer_name ? { layer_name: selected.layer_name } : {}), style: { ...template.design_tokens, ...item.style }, id: `d_${Date.now().toString(36)}_${index}` }));
            blocks.splice(index, 1, ...detached);
            this.state.selectedId = detached[0]?.id || null;
        });
    }

    backToLibrary() {
        if ((this.state.dirty || this.state.layoutDirty) && !window.confirm(_t("Discard unsaved changes?"))) return;
        return this.navigate(async () => () => {
            this.state.layoutSession = null;
            this.state.layoutDirty = false;
            this.layoutBuilder = null;
            this.nativeSectionDocuments.clear();
            this.state.nativeSources = {};
            this.state.view = "library";
            this.state.currentId = null;
            this.state.templateId = null;
            this.state.draft = null;
            this.state.dirty = false;
            this.state.armedDeleteId = null;
            this.state.actionMenuId = null;
        });
    }

    onWorkspaceClick(event) {
        if (this.state.layoutSession) return;
        if (this.state.view !== "editor") return;
        if (event.target.closest(".ab_editor__draft-actions, .ab_editor__preview-block, .ab_editor__preview-actions, .ab_editor__layer, .ab_editor__inspector, .ab_editor__block-palette, .ab_editor__template-option, .ab_editor__trash, .ab_editor__brand, .ab_editor__layout-controls, .ab_editor__theme-toggle, .ab_editor__canvas-toolbar-toggle, .ab_editor__canvas-toolbar-reveal, .ab_editor__layers-panel, .ab_editor__resize-handle")) return;
        this.state.selectedId = null;
        this.state.armedDeleteId = null;
        this.state.actionMenuId = null;
    }

    openLive() {
        if (this.liveUrl) window.open(this.liveUrl, "_blank", "noopener,noreferrer");
    }

    async uploadImage(event) {
        const file = event.target.files[0];
        if (!file || !this.state.currentId) return;
        if (file.size > 5 * 1024 * 1024) {
            this.notification.add(_t("Choose an image smaller than 5 MB."), { type: "warning" });
            return;
        }
        const data = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result.split(",")[1]);
            reader.onerror = reject;
            reader.readAsDataURL(file);
        });
        const url = await this.orm.call("ab_ecommerce_editor_document", "upload_image", [[this.state.currentId], file.name, data]);
        this.updateBlock("url", { target: { value: url } });
        event.target.value = "";
    }

    previewStorefront() {
        if (this.state.currentId && !this.state.dirty) window.open(`/editor/preview/${this.state.currentId}`, "_blank", "noopener,noreferrer");
    }
}

registry.category("actions").add("ab_ecommerce_editor.workspace", EditorWorkspace);
