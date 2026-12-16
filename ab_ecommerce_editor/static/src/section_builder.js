import { Component, onMounted, onWillDestroy, onWillStart, useExternalListener, useRef, useState, useSubEnv } from "@odoo/owl";
import { Builder } from "@html_builder/builder";
import { CORE_PLUGINS } from "@html_builder/core/core_plugins";
import { LocalOverlayContainer } from "@html_editor/local_overlay_container";
import { MediaPlugin } from "@html_editor/main/media/media_plugin";
import { loadBundle } from "@web/core/assets";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { uniqueId } from "@web/core/utils/functions";
import { useChildRef, useService } from "@web/core/utils/hooks";
import { useEditorNotification } from "./notifications";
import { FONT_FAMILIES, applyTextLink, isSafeTextLink, renderRichText, replaceFormattedText, textRuns } from "./rich_text";
import { hitsText, InlineTextEditor } from "./inline_text";
import { nativeFieldValue } from "./native_page_parts";
import { rgbToHex } from "@web/core/utils/colors";
import { AddSectionIcon, loadIconCatalog, paintIcon, renderAddedIcons } from "./section_icon";
import { SectionFocus } from "./section_focus";

class DraftMediaPlugin extends MediaPlugin {
    async openMediaDialog(params = {}) {
        const image = await this.config.pickDraftImage(params.node);
        if (image && this.editable.isConnected) {
            await (params.save || ((element) => this.onSaveMediaDialog(element, params)))(image);
        }
    }
}

class DraftDialog extends Dialog {
    static props = { ...Dialog.props, discard: Function };
    dismiss() {
        this.props.discard();
    }
}

class StudioBuilder extends Builder {
    setup() {
        super.setup();
        onMounted(() => this.props.config.onStudioMounted());
    }
}

export class SectionBuilder extends Component {
    static template = "ab_ecommerce_editor.SectionBuilder";
    static components = { Builder: StudioBuilder, DraftDialog, LocalOverlayContainer };
    static props = { pageBlocks: { type: Array, optional: true }, blockLabel: Function, fieldsFor: Function, thumbnail: Function, styleFor: Function, html: String, websiteId: Number, language: String, documentId: Number, apply: Function, close: Function,
        canvasToolbarOpen: { type: Boolean, optional: true }, toolbarToggleLabel: { type: String, optional: true }, toggleCanvasToolbar: { type: Function, optional: true },
        externalDrag: { type: Function, optional: true }, externalDrop: { type: Function, optional: true },
        deferThumbnails: { type: Function, optional: true },
        updateThumbnail: { type: Function, optional: true },
        saveReusable: { type: Function, optional: true },
        renderProductSection: { type: Function, optional: true },
        embedded: { type: Boolean, optional: true }, focusId: { type: String, optional: true }, device: { type: String, optional: true }, changeDevice: { type: Function, optional: true }, inspectorOpen: { type: Boolean, optional: true }, connect: { type: Function, optional: true }, changed: { type: Function, optional: true }, selected: { type: Function, optional: true }, changeLanguage: { type: Function, optional: true }, save: { type: Function, optional: true }, deleteSelected: { type: Function, optional: true }, outline: { type: Function, optional: true }, pageStyle: { type: String, optional: true }, previewUrl: { type: Function, optional: true }, resolveTemplate: { type: Function, optional: true }, disabled: { type: Boolean, optional: true }, currentBlock: { type: Function, optional: true } };

    setup() {
        onWillStart(async () => { this.iconCatalog = await loadIconCatalog(); });
        this.pageTitle = _t("Page editor");
        this.sectionTitle = _t("Website section");
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useEditorNotification();
        this.overlayRef = useChildRef();
        this.fileRef = useRef("upload");
        this.frameRef = useRef("frame");
        onMounted(() => this.loadFrame());
        this.linkedText = new InlineTextEditor({
            canEdit: (context) => !this.destroyed && this.state.ready && !this.state.saving && !this.props.disabled &&
                this.fieldsFor(this.props.pageBlocks?.find((block) => block.id === context.id) || {}).some((field) => field.key === context.key && field.kind !== "url"),
            value: (element, context) => this.linkedState(context.id).content[context.key] ?? element.textContent.replace(/\s+/g, " ").trim(),
            formatting: (element, context) => this.linkedState(context.id).rich_text[context.key],
            start: () => {
                this.editor.shared.history.addStep();
            },
            change: (session, value, _first, formatting) => {
                if (this.destroyed || this.props.disabled || this.state.saving || !this.state.ready) return;
                this.sectionClicks = null;
                const state = session.pending || this.linkedState(session.context.id);
                state.content[session.context.key] = value;
                if (formatting) state.rich_text[session.context.key] = formatting;
                else delete state.rich_text[session.context.key];
                session.pending = state;
                this.reportChanges(session.context.id);
            },
            finish: (session, cancel) => {
                if (!cancel && session.pending && !this.props.disabled) this.setLinkedState(session.context.id, session.pending);
                this.editor.shared.history.addStep();
                this.reportChanges();
            },
            history: (redo) => { this.history(redo); return true; },
            save: () => this.props.save ? this.props.save() : this.apply(),
        });
        this.state = useState({ activeSectionId: null, selectedLink: null, linkTarget: null, linkedContent: null, textTarget: null, selectionKind: null, backgroundKind: null, frame: false, device: this.props.device || "desktop", ready: false, saving: false, error: "" });
        this.destroyed = false;
        this.stagedImages = new Map();
        this.animations = new Set();
        this.previewCarouselAnimations = new WeakMap();
        this.previewFrames = new Map();
        this.props.connect?.(this);
        useSubEnv({ localOverlayContainerKey: uniqueId("ab-section"), builderRef: useRef("builder") });
        this.plugins = [...new Set([...CORE_PLUGINS, ...registry.category("builder-plugins").getAll()])]
            .filter((plugin) => !["saveSnippet", "file", "many2OneOption", "monetaryField", "imageField"].includes(plugin.id))
            .map((plugin) => plugin === MediaPlugin ? DraftMediaPlugin : plugin);
        useExternalListener(window, "beforeunload", (event) => {
            if (this.hasChanges()) {
                event.preventDefault();
                event.returnValue = "";
            }
        });
        this.config = {
            onEditorReady: () => {
                this.originalLayout = new Map(Array.from(this.cleanWrap().children, (el) => [el.dataset.abBlock, el.outerHTML]));
                this.markClean();
            },
            onStudioMounted: () => {
                this.state.ready = true;
                this.thumbnailObserver = new ResizeObserver(() => this.scheduleThumbnails());
                this.thumbnailObserver.observe(this.frameDocument.getElementById("wrap"));
                this.selectBlock(this.props.focusId);
                this.reportChanges();
            },
            onChange: () => this.reportChanges(),
            getRecordInfo: () => ({ resModel: "ab_ecommerce_editor_document", resId: this.props.documentId }),
            pickDraftImage: (previous) => this.pickImage(previous),
        };
        onWillDestroy(() => {
            this.destroyed = true;
            this.clearExternalDrop();
            this.externalDropCleanup?.();
            this.focusClose?.();
            this.linkedText.destroy();
            for (const animation of this.animations) animation.cancel();
            for (const preview of this.previewFrames.values()) preview.disconnect();
            this.previewFrames.clear();
            this.thumbnailObserver?.disconnect();
            cancelAnimationFrame(this.thumbnailFrame);
            this.thumbnailInputCleanup?.();
            this.finishPick?.(null);
            const components = registry.category("main_components");
            for (const name of ["ImageCropping", "ImageTransformation"]) {
                const entry = components.get(name, null);
                const image = entry?.props?.media || entry?.props?.image;
                if (image?.ownerDocument === this.frameDocument) components.remove(name);
            }
            this.props.connect?.(null);
        });
    }

    clearExternalDrop() {
        this.externalDropAnimation?.cancel();
        this.externalDropAnimation = null;
        this.externalDropMarker?.remove();
        this.externalDropMarker = null;
    }

    bindExternalDrop(doc, frame = null) {
        const handle = (event) => {
            const effect = this.props.externalDrag?.();
            if (!effect || !this.state.ready || this.state.saving || this.props.disabled || this.destroyed) return;
            const wrap = this.frameDocument.getElementById("wrap");
            const y = event.clientY + (frame ? frame.getBoundingClientRect().top : 0);
            const sections = [...wrap.children];
            const section = frame?.closest("[data-ab-block]") || sections.find((element) => y < element.getBoundingClientRect().bottom) || sections.at(-1);
            const rect = (section || wrap).getBoundingClientRect();
            const after = !!section && y >= rect.top + rect.height / 2;
            event.preventDefault();
            event.stopImmediatePropagation();
            event.dataTransfer.dropEffect = effect;
            if (event.type === "drop") {
                this.clearExternalDrop();
                this.props.externalDrop?.(section?.dataset.abBlock || null, after, event);
                return;
            }
            if (!this.externalDropMarker) {
                this.externalDropMarker = this.frameDocument.createElement("div");
                this.externalDropMarker.className = "ab-editor-external-drop";
                this.externalDropMarker.style.cssText = "position:fixed;height:4px;border-radius:4px;background:#7867f4;box-shadow:0 0 0 3px #7867f433;pointer-events:none;z-index:2147483647";
                this.frameDocument.body.append(this.externalDropMarker);
                if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
                    this.externalDropAnimation = this.externalDropMarker.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, easing: "cubic-bezier(.22,1,.36,1)" });
                }
            }
            Object.assign(this.externalDropMarker.style, { left: `${rect.left}px`, width: `${rect.width}px`, top: `${Math.max(2, Math.min(this.frameDocument.documentElement.clientHeight - 6, after ? rect.bottom - 2 : rect.top))}px` });
            const height = this.frameDocument.documentElement.clientHeight;
            if (y < 48 || y > height - 48) this.frameDocument.defaultView.scrollBy(0, y < 48 ? -18 : 18);
        };
        const leave = (event) => { if (!event.relatedTarget) this.clearExternalDrop(); };
        doc.addEventListener("dragover", handle, true);
        doc.addEventListener("drop", handle, true);
        doc.addEventListener("dragleave", leave, true);
        return () => {
            doc.removeEventListener("dragover", handle, true);
            doc.removeEventListener("drop", handle, true);
            doc.removeEventListener("dragleave", leave, true);
        };
    }

    setDevice(device) {
        this.state.device = device;
        this.props.changeDevice?.(device);
    }

    reportChanges(thumbnailId = null) {
        if (this.destroyed || !this.state.ready) return;
        this.syncPreviewFrames();
        this.refreshSelectedLink();
        const session = this.linkedText.session;
        const linkedContent = this.state.selectedLink ? (session?.context.id === this.state.selectedLink && session.pending) || this.linkedState(this.state.selectedLink) : null;
        if (JSON.stringify(linkedContent) !== JSON.stringify(this.state.linkedContent)) this.state.linkedContent = JSON.parse(JSON.stringify(linkedContent));
        const originals = new Map((this.props.pageBlocks || []).map((block) => [block.id, block]));
        const blocks = [];
        const seen = new Set();
        this.editor.shared.history.ignoreDOMMutations(() => {
            for (const element of this.frameDocument.getElementById("wrap").children) {
                let id = element.dataset.abBlock;
                if (!id || seen.has(id)) element.dataset.abBlock = id = uniqueId("layout_") + "_" + Date.now().toString(36);
                seen.add(id);
                const original = originals.get(id);
                if (original?.type === "website_section") {
                    const style = element.dataset.abLinkedState ? this.linkedState(id).style : original.style;
                    renderAddedIcons(element, style?.icons, style?.icon_colors, this.iconCatalog);
                }
                blocks.push({ id, type: original?.type || "website_section", ...(element.dataset.abLayerName ? { layer_name: element.dataset.abLayerName } : {}), label: original?.label, ...(original?.type === "product_section" ? { config: original.config } : {}), ...(original?.type === "template" ? { template_id: original.template_id } : {}), active: element.dataset.abActive !== "false" });
            }
        });
        this.props.outline?.(blocks);
        this.scheduleThumbnails(thumbnailId);
        this.props.changed?.({ ready: this.state.ready, dirty: this.hasChanges(),
            canUndo: !!this.editor?.shared.history?.canUndo(), canRedo: !!this.editor?.shared.history?.canRedo() });
    }

    bindThumbnailInputs(doc, frame = null) {
        const update = (event) => this.scheduleThumbnails((frame || event.target).closest?.("[data-ab-block]")?.dataset.abBlock);
        doc.addEventListener("input", update, true);
        doc.addEventListener("compositionend", update, true);
        return () => {
            doc.removeEventListener("input", update, true);
            doc.removeEventListener("compositionend", update, true);
        };
    }

    scheduleThumbnails(id = null) {
        if (this.destroyed || !this.state.ready || !this.props.updateThumbnail) return;
        this.thumbnailIds ||= new Set();
        if (id) this.thumbnailIds = new Set([id, ...this.thumbnailIds]);
        else this.thumbnailAll = true;
        if (this.props.deferThumbnails?.() || this.thumbnailFrame != null) return;
        this.thumbnailFrame = requestAnimationFrame(() => {
            this.thumbnailFrame = null;
            if (this.props.deferThumbnails?.() || this.destroyed || !this.state.ready) return;
            const wrap = this.frameDocument.getElementById("wrap");
            if (!wrap) return;
            const elements = new Map([...wrap.children].filter((element) => element.dataset.abBlock).map((element) => [element.dataset.abBlock, element]));
            const ids = [...new Set([...this.thumbnailIds, ...(this.thumbnailAll ? elements.keys() : [])])];
            this.thumbnailIds.clear();
            this.thumbnailAll = false;
            if (this.destroyed || !this.state.ready) return;
            const originals = new Map((this.props.pageBlocks || []).map((block) => [block.id, block]));
            const started = performance.now();
            for (let index = 0; index < ids.length; index++) {
                const id = ids[index];
                const element = elements.get(id);
                if (!element || originals.get(id)?.type === "template") continue;
                let section = element;
                if (element.classList.contains("ab-editor-linked-preview")) {
                    const frame = element.querySelector("iframe");
                    section = frame?.contentDocument?.querySelector("[data-ae-native-page], .ab-editor-homepage, #wrap.ab-storefront-home");
                    if (!section) continue;
                }
                const bounds = section.getBoundingClientRect();
                this.props.updateThumbnail({ id, type: originals.get(id)?.type || "website_section" }, section, bounds.width, Math.max(1, bounds.height, section.scrollHeight));
                if (performance.now() - started >= 6 && index + 1 < ids.length) {
                    this.thumbnailIds = new Set([...this.thumbnailIds, ...ids.slice(index + 1)]);
                    this.scheduleThumbnails(ids[index + 1]);
                    break;
                }
            }
        });
    }

    selectBlock(id) {
        const section = id && this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(id)}"]`);
        if (!section || !this.state.ready) return;
        const target = section.querySelector("img") || section.querySelector("p, h1, h2, h3") || section;
        this.editor.shared.selection.setSelection({ anchorNode: target.parentNode, anchorOffset: [...target.parentNode.childNodes].indexOf(target) });
        this.editor.shared.builderOptions.updateContainers(target);
        section.scrollIntoView({ block: "center", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
        this.selectLinkedBlock(target);
    }

    history(redo = false) {
        if (!this.state.ready || this.state.saving) return;
        this.linkedText.finish();
        return this.changeBlocks(() => redo ? this.editor.shared.history.redo() : this.editor.shared.history.undo());
    }

    hasChanges() {
        if (!this.state.ready) return false;
        const history = this.editor?.shared.history;
        return !!history && (history.getHistorySteps().at(-1)?.id !== this.savedStep ||
            !!history.getIsCurrentStepModified() || !!this.linkedText.session?.changed);
    }

    markClean() {
        this.savedStep = this.editor.shared.history.getHistorySteps().at(-1)?.id;
    }

    async changeBlocks(change) {
        if (!this.state.ready || this.state.saving || this.props.disabled) return;
        this.linkedText.finish();
        const wrap = this.frameDocument.getElementById("wrap");
        const positions = new Map([...wrap.children].map((element) => [element, element.getBoundingClientRect()]));
        await this.editor.shared.operation.next(() => {
            change();
            this.editor.shared.history.addStep();
        });
        this.reportChanges();
        if (this.destroyed || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        for (const element of wrap.children) {
            const previous = positions.get(element);
            const next = element.getBoundingClientRect();
            if (!previous || Math.abs(previous.top - next.top) < 1) continue;
            const y = previous.top - next.top;
            const animation = element.animate([
                { transform: `translateY(${y}px)` },
                { transform: `translate(${y > 0 ? 12 : -12}px,${y / 2 - 8}px)`, offset: .45 },
                { transform: "none" },
            ], { duration: 480, easing: "cubic-bezier(.22,1,.36,1)" });
            this.animations.add(animation);
            animation.finished.then(() => this.animations.delete(animation), () => this.animations.delete(animation));
        }
    }

    renameBlock(id, name) {
        if (typeof name !== "string" || !name.trim() || name.length > 160) return;
        return this.changeBlocks(() => {
            const element = [...this.frameDocument.getElementById("wrap").children].find((item) => item.dataset.abBlock === id);
            if (element) element.dataset.abLayerName = name.trim();
        });
    }

    moveBlock(id, delta) {
        return this.changeBlocks(() => {
            const block = this.frameDocument.querySelector(`[data-ab-block="${CSS.escape(id)}"]`);
            const target = delta < 0 ? block?.previousElementSibling : block?.nextElementSibling;
            if (target) block.parentElement.insertBefore(delta < 0 ? block : target, delta < 0 ? target : block);
        });
    }

    moveTo(id, targetId, after) {
        return this.changeBlocks(() => {
            const block = this.frameDocument.querySelector(`[data-ab-block="${CSS.escape(id)}"]`);
            const target = this.frameDocument.querySelector(`[data-ab-block="${CSS.escape(targetId)}"]`);
            if (block && target && block !== target) target.parentElement.insertBefore(block, after ? target.nextElementSibling : target);
        });
    }

    toggleBlock(id) {
        if (this.props.pageBlocks?.find((block) => block.id === id)?.type === "storefront_page") return;
        return this.changeBlocks(() => {
            const block = this.frameDocument.querySelector(`[data-ab-block="${CSS.escape(id)}"]`);
            if (block) block.dataset.abActive = block.dataset.abActive === "false" ? "true" : "false";
        });
    }

    discard() {
        if (!this.state.saving && (!this.hasChanges() || window.confirm(_t("Discard unsaved changes?")))) {
            this.props.close();
        }
    }

    async loadFrame() {
        const frame = this.frameRef.el;
        if (!frame?.contentDocument?.body || this.frameDocument === frame.contentDocument) return;
        this.frameDocument = frame.contentDocument;
        try {
            const doc = frame.contentDocument;
            doc.documentElement.dir = this.props.language === "ar_001" ? "rtl" : "ltr";
            doc.documentElement.lang = this.props.language.replace("_", "-");
            doc.body.innerHTML = '<div id="wrapwrap"><div id="wrap" class="oe_structure oe_empty o_editable"></div></div>';
            const wrap = doc.getElementById("wrap");
            wrap.setAttribute("style", this.props.pageStyle || "");
            doc.getElementById("wrapwrap").classList.toggle("o_rtl", this.props.language === "ar_001");
            if (this.props.pageBlocks) {
                const styles = doc.createElement("style");
                styles.textContent = this.props.pageBlocks.map((block) =>
                    `[data-ab-block="${CSS.escape(block.id)}"] {${this.props.styleFor(block.style || {})}}`
                ).join("\n") + '\n[data-ab-active="false"]{opacity:.45}';
                styles.textContent += '\n.ab-editor-linked-preview{padding:0!important;margin:0!important;border:0!important}.ab-editor-linked-preview>div{padding:0;margin:0;max-width:none}.ab-editor-linked-preview iframe{display:block;width:100%;border:0}';
                doc.head.append(styles);
                for (const block of this.props.pageBlocks) wrap.append(this.renderBlock(doc, block));
            } else {
                wrap.innerHTML = this.props.html;
            }
            doc.addEventListener("click", (event) => {
                if (event.target.closest("a")) event.preventDefault();
                if (this.sectionClick(event.target.closest("[data-ab-block], #wrap section"), event)) {
                    event.preventDefault();
                    event.stopImmediatePropagation();
                    return;
                }
                this.selectLinkedBlock(event.target);
            }, true);
            doc.addEventListener("focusin", (event) => this.selectLinkedBlock(event.target));
            doc.addEventListener("keydown", (event) => {
                this.sectionClicks = null;
                if ((event.shiftKey && event.key === "F10") || event.key === "ContextMenu") {
                    const section = event.target.closest("[data-ab-block], #wrap section");
                    if (section) {
                        event.preventDefault();
                        const text = this.textTarget(section, event.target);
                        if (this.iconTarget(section, event.target)) this.focusIcon(section, event.target);
                        else if (text) this.focusText(section, text);
                        else this.focusSection(section, event.target);
                        return;
                    }
                }
                const selection = doc.getSelection();
                if (event.key === "Delete" && this.props.deleteSelected && this.selectedBlockId && this.state.ready && !this.state.saving &&
                    !event.repeat && !event.ctrlKey && !event.metaKey && !event.altKey &&
                    !event.target.closest("input,textarea,select,[role='textbox']") &&
                    selection?.anchorNode?.nodeType !== 3 && selection?.focusNode?.nodeType !== 3 && !selection?.toString()) {
                    event.preventDefault();
                    event.stopImmediatePropagation();
                    this.props.deleteSelected(this.selectedBlockId);
                    return;
                }
                if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s" && this.props.save) {
                    event.preventDefault();
                    event.stopImmediatePropagation();
                    this.props.save();
                }
            }, true);
            const options = { targetDoc: doc, js: false };
            await Promise.all([
                loadBundle("web.assets_frontend", options),
                loadBundle("html_builder.assets_inside_builder_iframe", options),
                this.env.services["html_builder.snippets"].getSnippetModel("ab_ecommerce_editor.section_snippets")
                    .reload({ website_id: this.props.websiteId, lang: this.props.language }),
            ]);
            if (this.destroyed || this.frameDocument !== doc || frame.contentDocument !== doc) return;
            this.externalDropCleanup = this.bindExternalDrop(doc);
            this.thumbnailInputCleanup?.();
            this.thumbnailInputCleanup = this.bindThumbnailInputs(doc);
            this.iframeLoaded = Promise.resolve(frame);
            this.state.frame = true;
        } catch (error) {
            this.state.error = error.message;
        }
    }

    rememberEditor(editor) {
        editor.config.publicAttachments = false;
        this.editor = editor;
    }

    cleanWrap() {
        return this.editor.getElContent().querySelector("#wrap");
    }

    renderBlock(doc, block) {
        const section = doc.createElement("section");
        section.className = "s_text_block";
        section.dataset.snippet = "s_text_block";
        section.dataset.abBlock = block.id;
        if (block.layer_name) section.dataset.abLayerName = block.layer_name;
        section.dataset.abActive = String(block.active !== false);
        section.dataset.name = this.props.blockLabel(block.type);
        const container = doc.createElement("div");
        container.className = "container";
        section.append(container);
        const add = (tag, text) => {
            const element = doc.createElement(tag);
            element.textContent = text || "";
            container.append(element);
            return element;
        };
        const text = (tag, key) => {
            const element = add(tag);
            renderRichText(element, block[key] || "", block.rich_text?.[key]);
            return element;
        };
        switch (block.type) {
            case "website_section":
                container.className = "oe_structure";
                container.innerHTML = block.html;
                break;
            case "hero":
                text("h2", "title");
                text("p", "body");
                if (block.label) text("a", "label").setAttribute("href", block.rich_text?.label?.href ?? block.url ?? "/");
                break;
            case "heading": text("h2", "title"); break;
            case "text": text("p", "body"); break;
            case "button": {
                const button = text("a", "label");
                button.className = "btn btn-primary";
                button.setAttribute("href", block.rich_text?.label?.href ?? block.url ?? "/");
                break;
            }
            case "image": {
                const image = add("img");
                image.setAttribute("src", block.url || "");
                image.alt = block.alt || "";
                break;
            }
            case "divider": add("hr"); break;
            case "template": {
                container.className = "o_not_editable";
                const template = this.props.resolveTemplate?.(block.template_id);
                for (const child of template?.blocks || []) {
                    const content = this.renderBlock(doc, { ...child, style: { ...template.design_tokens, ...child.style } });
                    content.removeAttribute("data-ab-block");
                    content.setAttribute("style", this.props.styleFor({ ...template.design_tokens, ...child.style }));
                    container.append(content);
                }
                break;
            }
            default:
                section.classList.add("ab-editor-linked-preview");
                section.dataset.abLinkedState = JSON.stringify({ content: block.content || {}, rich_text: block.rich_text || {}, style: block.style || {} });
                container.className = "o_not_editable";
                if (this.fieldsFor(block).length) section.tabIndex = 0;
                if (this.props.thumbnail(block) || this.props.previewUrl?.(block)) {
                    const frame = doc.createElement("iframe");
                    frame.setAttribute("sandbox", "allow-same-origin");
                    frame.tabIndex = -1;
                    frame.title = section.dataset.name;
                    frame.style.height = "1px";
                    if (block.type === 'product_section' && this.props.renderProductSection) {
                        this.props.renderProductSection(block).then((markup) => {
                            if (!this.destroyed && frame.isConnected) frame.srcdoc = markup;
                        }).catch((error) => { if (!this.destroyed) this.state.error = error.message; });
                    } else if (this.props.thumbnail(block)) frame.srcdoc = this.props.thumbnail(block);
                    else frame.src = this.props.previewUrl(block);
                    container.append(frame);
                }
        }
        if (block.type === "website_section") renderAddedIcons(section, block.style?.icons, block.style?.icon_colors, this.iconCatalog);
        return section;
    }

    fieldsFor(block) {
        const fields = this.props.fieldsFor(block);
        const frame = block?.id && this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(block.id)}"] iframe`);
        const cardFields = [...(frame?.contentDocument?.querySelectorAll("[data-ae-card-text]") || [])].map((node) => ({ key: node.dataset.aeField, label: node.dataset.aeOriginal || node.textContent, kind: "text" }));
        return [...fields, ...cardFields.filter((field, index) => !fields.some((existing) => existing.key === field.key) && cardFields.findIndex((item) => item.key === field.key) === index)];
    }

    previewInteraction(event) {
        const target = event.target;
        if (target.closest("details > summary") && !target.closest("a,input,button,select,textarea")) return true;
        const control = target.closest("[data-bs-slide], [data-bs-slide-to]");
        if (!control) return false;
        const selector = control.getAttribute("data-bs-target") || control.getAttribute("href") || "";
        const carousel = selector.startsWith("#") ? target.ownerDocument.getElementById(selector.slice(1)) : control.closest(".carousel");
        if (!carousel?.matches(".carousel")) return false;
        const slides = [...carousel.querySelectorAll(":scope > .carousel-inner > .carousel-item")];
        if (!slides.length) return false;
        const current = Math.max(0, slides.findIndex((slide) => slide.classList.contains("active")));
        const position = control.getAttribute("data-bs-slide-to");
        const next = position !== null ? Number(position) : (current + (control.dataset.bsSlide === "prev" ? -1 : 1) + slides.length) % slides.length;
        if (!Number.isInteger(next) || next < 0 || next >= slides.length) return false;
        event.preventDefault();
        this.previewCarouselAnimations.get(carousel)?.cancel();
        slides.forEach((slide, index) => slide.classList.toggle("active", index === next));
        for (const indicator of carousel.querySelectorAll("[data-bs-slide-to]")) {
            indicator.classList.toggle("active", Number(indicator.dataset.bsSlideTo) === next);
            indicator.setAttribute("aria-current", Number(indicator.dataset.bsSlideTo) === next ? "true" : "false");
        }
        if (next !== current && !target.ownerDocument.defaultView.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            const animation = slides[next].animate([{ opacity: .35 }, { opacity: 1 }], { duration: 220, easing: "cubic-bezier(.22, 1, .36, 1)" });
            this.previewCarouselAnimations.set(carousel, animation);
            this.animations.add(animation);
            animation.finished.then(() => this.animations.delete(animation), () => this.animations.delete(animation));
        }
        return true;
    }

    syncPreviewFrames() {
        for (const [frame, preview] of this.previewFrames) {
            if (!frame.isConnected) {
                preview.disconnect();
                this.previewFrames.delete(frame);
            }
        }
        for (const frame of this.frameDocument.querySelectorAll(".ab-editor-linked-preview iframe")) {
            if (this.previewFrames.has(frame)) {
                this.previewFrames.get(frame).refresh();
                continue;
            }
            let observer;
            let previewDoc;
            let originals = new Map();
            let originalLinks = new Map();
            let externalDropCleanup;
            let thumbnailInputCleanup;
            let originalBackground;
            let backgroundStyles = new Map();
            let originalIcons = new Map();
            const pointerdown = (event) => {
                const section = frame.closest("[data-ab-block]");
                const element = event.target.closest("[data-ae-field]");
                if (!section || !this.state.ready || this.state.saving || this.props.disabled) return;
                this.selectLinkedBlock(section, event.target);
                if (event.target.closest("summary, [data-bs-slide], [data-bs-slide-to]")) {
                    this.linkedText.finish();
                    return;
                }
                if (element && !event.target.closest("svg,i,[aria-hidden='true']") && hitsText(element, event.clientX, event.clientY)) this.linkedText.start(element, { id: section.dataset.abBlock, key: element.dataset.aeField, frame, focusTarget: section }, { x: event.clientX, y: event.clientY });
                else {
                    this.linkedText.finish();
                    this.editor.shared.builderOptions.updateContainers(section);
                }
            };
            const preventNavigation = (event) => {
                if (event.type === "click") this.selectLinkedBlock(frame.closest("[data-ab-block]"), event.target);
                if (event.type === "click" && this.iconTarget(frame.closest("[data-ab-block]"), event.target)) {
                    event.preventDefault();
                    event.stopImmediatePropagation();
                    this.focusIcon(frame.closest("[data-ab-block]"), event.target);
                    return;
                }
                if (event.type === "click" && this.previewInteraction(event)) {
                    this.sectionClicks = null;
                    return;
                }
                event.preventDefault();
                if (event.type === "click" && this.sectionClick(frame.closest("[data-ab-block]"), event)) {
                    event.stopImmediatePropagation();
                }
            };
            const focusin = (event) => this.selectLinkedBlock(frame.closest("[data-ab-block]"), event.target);
            const keydown = (event) => {
                this.sectionClicks = null;
                const iconSection = frame.closest("[data-ab-block]");
                if (["Enter", " "].includes(event.key) && this.iconTarget(iconSection, event.target)) {
                    event.preventDefault();
                    event.stopImmediatePropagation();
                    this.focusIcon(iconSection, event.target);
                    return;
                }
                if ((event.shiftKey && event.key === "F10") || event.key === "ContextMenu") {
                    event.preventDefault();
                    const section = frame.closest("[data-ab-block]");
                    const text = this.textTarget(section, event.target);
                    if (this.iconTarget(section, event.target)) this.focusIcon(section, event.target);
                    else if (text) this.focusText(section, text);
                    else this.focusSection(section, event.target);
                }
            };
            const load = () => {
                observer?.disconnect();
                if (this.destroyed || !frame.isConnected) return;
                const doc = frame.contentDocument;
                const content = doc?.querySelector("[data-ae-native-page], .ab-editor-homepage, #wrap.ab-storefront-home");
                if (!content) return;
                if (previewDoc !== doc) {
                    externalDropCleanup?.();
                    externalDropCleanup = this.bindExternalDrop(doc, frame);
                    thumbnailInputCleanup?.();
                    thumbnailInputCleanup = this.bindThumbnailInputs(doc, frame);
                    previewDoc?.removeEventListener("pointerdown", pointerdown);
                    previewDoc?.removeEventListener("click", preventNavigation, true);
                    previewDoc?.removeEventListener("submit", preventNavigation);
                    previewDoc?.removeEventListener("keydown", keydown, true);
                    previewDoc?.removeEventListener("focusin", focusin);
                    previewDoc = doc;
                    originals = new Map();
                    originalLinks = new Map();
                    originalBackground = undefined;
                    backgroundStyles = new Map();
                    originalIcons = new Map();
                    doc.addEventListener("pointerdown", pointerdown);
                    doc.addEventListener("click", preventNavigation, true);
                    doc.addEventListener("submit", preventNavigation);
                    doc.addEventListener("keydown", keydown, true);
                    doc.addEventListener("focusin", focusin);
                }
                const id = frame.closest("[data-ab-block]")?.dataset.abBlock;
                const block = this.props.pageBlocks?.find((item) => item.id === id);
                const fields = this.fieldsFor(block || {});
                const state = this.linkedState(id);
                if (block && block.type !== "template" && block.type !== "storefront_page") {
                    const iconRoot = block.type.startsWith("native_") ? content.querySelector(`[data-ae-native-type="${block.type}"]`) || content : content.querySelector(":scope > [data-ae-section-layout]") || content;
                    renderAddedIcons(iconRoot, state.style?.icons, state.style?.icon_colors, this.iconCatalog);
                }
                const layoutTarget = content.querySelector(":scope > [data-ae-section-layout]") || content;
                layoutTarget.dataset.aeSectionLayout = state.style?.section_layout || "standard";
                const backgroundTarget = this.sectionBackgroundTarget(content, block);
                if (originalBackground === undefined) originalBackground = backgroundTarget.getAttribute("style");
                if (state.style?.background && block?.type !== "home_slider") backgroundTarget.style.setProperty("background", state.style.background, "important");
                else if (originalBackground === null) backgroundTarget.removeAttribute("style");
                else backgroundTarget.setAttribute("style", originalBackground);
                if (!backgroundTarget.style.getPropertyValue("--ae-section-background")) backgroundTarget.classList.remove("ae-section-full-background");
                const pageStyle = doc.createElement("div").style;
                pageStyle.cssText = this.props.pageStyle || "";
                for (const key of pageStyle) {
                    if (key.startsWith("--ae-theme-") && content.style.getPropertyValue(key) !== pageStyle.getPropertyValue(key)) content.style.setProperty(key, pageStyle.getPropertyValue(key));
                }
                for (const element of [content, ...content.querySelectorAll("[data-ae-background]")].filter((node) => node.dataset.aeBackground)) {
                    if (!backgroundStyles.has(element)) backgroundStyles.set(element, element.getAttribute("style"));
                    const color = state.style?.backgrounds?.[element.dataset.aeBackground];
                    if (color) {
                        this.paintBackground(element, color);
                    } else if (backgroundStyles.get(element) === null) element.removeAttribute("style");
                    else element.setAttribute("style", backgroundStyles.get(element));
                    if (!element.style.getPropertyValue("--ae-carousel-background")) element.classList.remove("ae-carousel-background");
                }
                for (const element of content.querySelectorAll("svg[data-ae-icon]")) {
                    if (!originalIcons.has(element)) originalIcons.set(element, element.cloneNode(true));
                    if (this.activeIconPreview === element) continue;
                    const choice = state.style?.icons?.[element.dataset.aeIcon];
                    const icon = this.iconCatalog?.find((item) => item.key === choice);
                    if (icon) {
                        if (element.dataset.aeIconChoice !== choice) paintIcon(element, icon);
                    } else {
                        const original = originalIcons.get(element);
                        if (element.outerHTML !== original.outerHTML) {
                            for (const attr of [...element.attributes]) element.removeAttribute(attr.name);
                            for (const attr of original.attributes) element.setAttribute(attr.name, attr.value);
                            element.replaceChildren(...[...original.childNodes].map((node) => node.cloneNode(true)));
                        }
                    }
                }
                for (const element of content.querySelectorAll("svg[data-ae-icon]")) {
                    if (this.activeIconPreview !== element) {
                        const color = state.style?.icon_colors?.[element.dataset.aeIcon];
                        const original = originalIcons.get(element);
                        if (color) element.style.setProperty("color", color, "important");
                        else if (original.style.getPropertyValue("color")) element.style.setProperty("color", original.style.getPropertyValue("color"), original.style.getPropertyPriority("color"));
                        else element.style.removeProperty("color");
                    }
                    element.setAttribute("tabindex", "0");
                    element.setAttribute("role", "button");
                    element.setAttribute("aria-label", _t("Choose an icon"));
                    element.removeAttribute("aria-hidden");
                }
                for (const element of content.querySelectorAll("[data-ae-field]")) {
                    const key = element.dataset.aeField;
                    if (!fields.some((field) => field.key === key && field.kind !== "url")) continue;
                    if (!originals.has(element)) originals.set(element, { text: element.textContent, html: element.innerHTML });
                    if (this.linkedText.isEditing(element) || this.activeTextPreview === element) continue;
                    if (Object.hasOwn(state.content, key) || state.rich_text[key]) renderRichText(element, state.content[key] ?? originals.get(element).text, state.rich_text[key]);
                    else {
                        if (element.innerHTML !== originals.get(element).html) element.innerHTML = originals.get(element).html;
                        applyTextLink(element, undefined);
                    }
                }
                for (const anchor of content.querySelectorAll("a[data-ae-url]")) {
                    if (this.activeTextPreview?.closest("a") === anchor) continue;
                    const key = anchor.dataset.aeUrl;
                    if (!fields.some((field) => field.key === key && field.kind === "url")) continue;
                    if (!originalLinks.has(anchor)) originalLinks.set(anchor, anchor.getAttribute("href"));
                    const text = [anchor, ...anchor.querySelectorAll("[data-ae-field]")].find((node) => Object.hasOwn(state.rich_text[node.dataset.aeField] || {}, "href"));
                    const href = text ? state.rich_text[text.dataset.aeField].href : state.content[key] ?? originalLinks.get(anchor);
                    if (href === null || href === "") anchor.removeAttribute("href");
                    else if (anchor.getAttribute("href") !== href) anchor.setAttribute("href", href);
                }
                doc.getElementById("ab-speed-launcher")?.remove();
                for (const element of [content, ...content.querySelectorAll("[data-ae-background]")]) {
                    if (element.dataset.aeBackground) this.paintSectionSize(element, state.style?.section_sizes?.[element.dataset.aeBackground]);
                }
                for (const element of [content, ...content.querySelectorAll("[data-ae-background]")]) {
                    const key = element.dataset.aeBackground;
                    if (Object.hasOwn(state.style?.background_images || {}, key)) this.paintBackgroundImage(element, state.style.background_images[key]);
                }
                for (const image of content.querySelectorAll("img[data-ae-image]")) this.paintSectionImage(image, state.style?.section_images?.[image.dataset.aeImage] || image.dataset.aeOriginalSrc);
                for (const gallery of content.querySelectorAll("[data-ae-gallery]")) {
                    const entries = state.style?.section_galleries?.[gallery.dataset.aeGallery];
                    this.paintSectionGallery(gallery, entries === undefined && gallery.classList.contains("ae-carousel-empty") ? [] : entries);
                }
                if (block?.type === "home_slider" && state.style?.background) this.paintSectionBackground(backgroundTarget, state.style.background);
                for (const image of doc.images) image.loading = "eager";
                if (!doc.getElementById("ab-editor-linked-preview-reset")) {
                    const style = doc.createElement("style");
                    style.id = "ab-editor-linked-preview-reset";
                    style.textContent = "html,body{margin:0!important;padding:0!important;min-height:0!important;overflow:hidden!important}body{width:100%!important}#wrapwrap,main,#wrap{min-height:0!important;height:auto!important}#wrapwrap{display:block!important}svg[data-ae-icon][role=button]{cursor:pointer}svg[data-ae-icon]:focus-visible{outline:3px solid #7867f4;outline-offset:3px;border-radius:4px}*,*::before,*::after{animation:none!important;transition:none!important}";
                    doc.head.append(style);
                }
                const resize = () => {
                    if (this.destroyed || !frame.isConnected || frame.contentDocument !== doc) return;
                    const height = `${Math.max(1, Math.ceil(content.getBoundingClientRect().height))}px`;
                    if (frame.style.height !== height) {
                        this.editor.shared.history.ignoreDOMMutations(() => { frame.style.height = height; });
                    }
                    this.scheduleThumbnails();
                };
                observer = new ResizeObserver(resize);
                observer.observe(content);
                resize();
            };
            frame.addEventListener("load", load);
            this.previewFrames.set(frame, { refresh: load, disconnect: () => {
                if (this.linkedText.session?.context.frame === frame) this.linkedText.finish();
                frame.removeEventListener("load", load);
                externalDropCleanup?.();
                thumbnailInputCleanup?.();
                observer?.disconnect();
                previewDoc?.removeEventListener("pointerdown", pointerdown);
                previewDoc?.removeEventListener("click", preventNavigation, true);
                previewDoc?.removeEventListener("submit", preventNavigation);
                previewDoc?.removeEventListener("keydown", keydown, true);
                previewDoc?.removeEventListener("focusin", focusin);
            } });
            load();
        }
    }

    selectLinkedBlock(target, linkTarget = target) {
        if (!target) return;
        if (linkTarget.tagName !== "IFRAME" || this.activeColorTarget?.ownerDocument !== linkTarget.contentDocument) this.activeColorTarget = linkTarget;
        let section = target.closest("[data-ab-block]");
        if (!section && this.props.pageBlocks) {
            section = target.closest("#wrap > *");
            if (section) section.dataset.abBlock = uniqueId("layout_") + "_" + Date.now().toString(36);
        }
        if (section && this.frameDocument.querySelector(`[data-ab-block="${CSS.escape(section.dataset.abBlock)}"]`) !== section) {
            section.dataset.abBlock = uniqueId("layout_") + "_" + Date.now().toString(36);
        }
        this.selectedBlockId = section?.dataset.abBlock;
        this.state.activeSectionId = this.selectedBlockId || null;
        this.updateSelectionAction(section, this.activeColorTarget);
        const textTarget = this.textTarget(section, linkTarget);
        if (textTarget || linkTarget.tagName !== "IFRAME" || this.state.textTarget?.ownerDocument !== linkTarget.contentDocument) this.state.textTarget = textTarget;
        const block = this.props.pageBlocks?.find((item) => item.id === section?.dataset.abBlock);
        this.props.selected?.(this.selectedBlockId || null);
        this.selectedAnchor = linkTarget.closest("a[href]");
        this.state.selectedLink = block && (this.fieldsFor(block).length || this.selectedAnchor) ? block.id : null;
        this.state.linkedContent = this.state.selectedLink ? this.linkedState(this.state.selectedLink) : null;
        this.refreshSelectedLink();
    }

    refreshSelectedLink() {
        const anchor = this.selectedAnchor;
        const block = this.linkedBlock;
        const key = anchor?.dataset.aeUrl;
        const target = anchor?.isConnected && block ? {
            key: this.fieldsFor(block).some((field) => field.kind === "url" && field.key === key) ? key : null,
            href: anchor.getAttribute("href") || "",
        } : null;
        if (JSON.stringify(target) !== JSON.stringify(this.state.linkTarget)) this.state.linkTarget = target;
    }

    get linkedFields() {
        return this.fieldsFor(this.linkedBlock).filter((field) => field.kind !== "url" || !this.state.linkTarget || field.key === this.state.linkTarget.key);
    }

    get linkedBlock() {
        return this.props.pageBlocks?.find((block) => block.id === this.state.selectedLink);
    }

    nativeBackgroundTarget(content) {
        return content.querySelector("[data-ae-native-type]") || content.querySelector(".ab-editor-section-background > section") || content.querySelector(":scope > [class*='ae-visibility-'] > section") || content.querySelector(":scope > section") || content;
    }

    sectionBackgroundTarget(content, block) {
        const root = this.nativeBackgroundTarget(content);
        if (block?.type !== "home_slider") return root;
        return root.closest("[class*='ae-visibility-']") || root.closest(".ab-editor-section-background") || content;
    }

    paintSectionBackground(target, color) {
        target.classList.add("ae-section-full-background");
        target.style.setProperty("background-color", color, "important");
        target.style.setProperty("background-image", "none", "important");
        target.style.setProperty("--ae-section-background", color);
        for (const surface of target.querySelectorAll(".ab-storefront-hero-slider, .carousel, .carousel-inner, .carousel-item")) {
            surface.style.setProperty("background-color", color, "important");
            surface.style.setProperty("background-image", "none", "important");
            surface.style.setProperty("--ae-carousel-background", color, "important");
            surface.style.setProperty("--ae-section-background", color, "important");
        }
    }

    colorTarget(element, root) {
        const surface = element.closest("a,button,[data-ae-card-text]");
        if (surface && root.contains(surface) && (root.ownerDocument === this.frameDocument || surface.dataset.aeBackground)) return surface;
        const card = element.closest("[data-ae-background-kind='product_card']");
        if (card && root.contains(card)) return card;
        const native = root.ownerDocument !== this.frameDocument;
        for (let node = element; node && root.contains(node); node = node.parentElement) {
            if (!node.matches("section,article,div,a") || (native && !node.dataset.aeBackground)) continue;
            const style = node.ownerDocument.defaultView.getComputedStyle(node);
            if (style.backgroundImage !== "none" || !["transparent", "rgba(0, 0, 0, 0)"].includes(style.backgroundColor)) return node;
        }
        return native ? this.nativeBackgroundTarget(root) : root;
    }

    sectionClick(section, event) {
        if (!section || !event.detail) return false;
        const target = event.target;
        if (this.iconTarget(section, target)) {
            this.sectionClicks = null;
            this.focusIcon(section, target);
            return true;
        }
        const onText = !target.closest("svg,i,[aria-hidden='true']") && hitsText(target, event.clientX, event.clientY);
        const text = onText && this.textTarget(section, target);
        const surface = target.closest("a,button,[data-ae-card-text]");
        const background = !onText && surface && this.colorTarget(target, section.querySelector("iframe")?.contentDocument?.querySelector("[data-ae-native-page], .ab-editor-homepage, #wrap.ab-storefront-home") || section) === surface ? surface : null;
        const card = target.closest("[data-ae-background-kind='product_card']");
        if (target.closest("input,textarea,select,[role='textbox']") || onText && !text && !card) {
            this.sectionClicks = null;
            return false;
        }
        const previous = this.sectionClicks;
        const time = performance.now();
        const clickTarget = text || background || card || section;
        const kind = text ? "text" : "background";
        const count = previous?.target === clickTarget && previous.kind === kind && time - previous.time < 650 && Math.hypot(event.clientX - previous.x, event.clientY - previous.y) < 20 ? previous.count + 1 : 1;
        this.sectionClicks = { target: clickTarget, kind, time, x: event.clientX, y: event.clientY, count };
        if (count !== 3) return false;
        this.sectionClicks = null;
        if (text) this.focusText(section, text);
        else this.focusSection(section, event.target);
        return true;
    }

    iconTarget(section, clicked) {
        if (!section?.dataset.abLinkedState || !clicked?.closest) return null;
        const block = this.props.pageBlocks?.find((item) => item.id === section.dataset.abBlock);
        if (block?.type === "template") return null;
        const target = clicked.closest("svg[data-ae-icon]");
        return target && section.querySelector("iframe")?.contentDocument === target.ownerDocument ? target : null;
    }

    async focusIcon(section, clicked) {
        if (this.destroyed || !this.state.ready || this.state.saving || this.props.disabled || this.focusClose) return;
        const target = this.iconTarget(section, clicked);
        if (!target) return;
        try {
            this.iconCatalog = await loadIconCatalog();
        } catch {
            if (!this.destroyed) this.notification.add(_t("Unable to load icons."), { type: "danger" });
            return;
        }
        if (this.destroyed || !target.isConnected || !section.isConnected || this.props.disabled || this.state.saving || this.focusClose) return;
        this.linkedText.finish();
        this.selectLinkedBlock(section, target);
        const original = target.cloneNode(true);
        const restore = () => {
            if (this.destroyed || !target.isConnected || !this.editor) return;
            this.editor.shared.history.ignoreDOMMutations(() => {
                for (const attr of [...target.attributes]) target.removeAttribute(attr.name);
                for (const attr of original.attributes) target.setAttribute(attr.name, attr.value);
                target.replaceChildren(...[...original.childNodes].map((node) => node.cloneNode(true)));
            });
        };
        this.activeIconPreview = target;
        this.focusClose = this.dialog.add(SectionFocus, {
            icon: true, value: target.dataset.aeIconChoice || "", color: rgbToHex(target.ownerDocument.defaultView.getComputedStyle(target).color),
            save: () => this.props.save ? this.props.save() : this.apply(),
            label: _t("Choose an icon"), dark: !!this.frameRef.el?.closest(".ab_editor--dark"),
            bounds: () => this.targetBounds(target), sources: this.focusSources(target), restore,
            preview: (value) => {
                if (this.destroyed || this.props.disabled || this.state.saving || !target.isConnected) return;
                restore();
                this.editor.shared.history.ignoreDOMMutations(() => {
                    paintIcon(target, this.iconCatalog.find((item) => item.key === value.icon));
                    if (value.color) target.style.setProperty("color", value.color, "important");
                });
            },
            apply: (value) => this.changeBlocks(() => {
                if (this.destroyed || this.props.disabled || this.state.saving || !target.isConnected || !section.isConnected || section.ownerDocument !== this.frameDocument || value.icon && !this.iconCatalog.some((item) => item.key === value.icon) || value.color && !/^#[\da-f]{6}$/i.test(value.color)) return;
                const state = this.linkedState(section.dataset.abBlock);
                state.style = {
                    ...state.style,
                    ...(value.icon ? { icons: { ...state.style?.icons, [target.dataset.aeIcon]: value.icon } } : {}),
                    ...(value.color ? { icon_colors: { ...state.style?.icon_colors, [target.dataset.aeIcon]: value.color } } : {}),
                };
                this.activeIconPreview = null;
                this.setLinkedState(section.dataset.abBlock, state);
            }),
        }, { onClose: () => { this.focusClose = null; this.activeIconPreview = null; } });
    }

    focusSelectedSection() {
        const section = this.state.activeSectionId && this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(this.state.activeSectionId)}"]`);
        if (section) this.focusSection(section, this.activeColorTarget);
    }

    updateSelectionAction(section, clicked) {
        this.state.selectionKind = null;
        this.state.backgroundKind = null;
        if (!section || !clicked?.isConnected) return;
        const frame = section.querySelector("iframe");
        const content = frame ? frame.contentDocument?.querySelector("[data-ae-native-page], .ab-editor-homepage, #wrap.ab-storefront-home") : section;
        if (!content || !content.contains(clicked)) return;
        if (this.iconTarget(section, clicked)) this.state.selectionKind = "icon";
        else if (clicked.closest("img") && clicked.ownerDocument === this.frameDocument) this.state.selectionKind = "image";
        else if (clicked.closest("img[data-ae-image]")) this.state.selectionKind = "images";
        else if (this.textTarget(section, clicked)) this.state.selectionKind = "text";
        const background = this.colorTarget(clicked, content);
        this.state.backgroundKind = background.dataset.aeBackgroundKind === "product_card" ? "product_card" : background.matches("a,button,[data-ae-card-text]") ? "element" : null;
    }

    get selectionActionLabel() {
        if (this.state.selectionKind === "text") return _t("Text style");
        if (this.state.selectionKind === "icon") return _t("Choose an icon");
        if (this.state.selectionKind === "image") return _t("Image");
        if (this.state.selectionKind === "images") return _t("Edit images");
        return this.backgroundActionLabel;
    }

    focusSelectedElement() {
        if (this.destroyed || !this.state.ready || this.state.saving || this.props.disabled || !this.canFocusSelection || this.focusClose) return;
        const section = this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(this.state.activeSectionId)}"]`);
        const clicked = this.activeColorTarget;
        if (!section?.isConnected || !clicked?.isConnected) return;
        this.updateSelectionAction(section, clicked);
        if (this.state.selectionKind === "text") this.focusText(section, clicked);
        else if (this.state.selectionKind === "icon") this.focusIcon(section, clicked);
        else if (this.state.selectionKind === "image") this.editor.shared.media.openMediaDialog({ node: clicked.closest("img") });
        else this.focusSection(section, clicked);
    }

    get canFocusSelection() {
        return !!this.state.activeSectionId && this.props.pageBlocks?.find((block) => block.id === this.state.activeSectionId)?.type !== "template";
    }

    get backgroundActionLabel() {
        return this.state.backgroundKind === "element" ? _t("Background color") : this.state.backgroundKind === "product_card" ? _t("Card color") : _t("Section color");
    }

    paintBackgroundImage(target, source) {
        target.style.setProperty("background-image", source ? `url(${JSON.stringify(source)})` : "none", "important");
        target.style.setProperty("background-size", "cover", "important");
        target.style.setProperty("background-position", "center", "important");
        target.style.setProperty("background-repeat", "no-repeat", "important");
    }

    paintBackground(target, color) {
        target.style.setProperty("background-color", color, "important");
        target.style.setProperty("background-image", "none", "important");
        if (target.matches(".carousel, .ab-storefront-hero-slider") || target.querySelector(".carousel")) {
            target.classList.add("ae-carousel-background");
            target.style.setProperty("--ae-carousel-background", color);
        }
        if (target.dataset.aeBackgroundKind === "product_card") target.style.setProperty("--ae-card-background", color);
    }

    textTarget(section, target) {
        if (!section || !target?.closest || target.closest("input,textarea,select,[role='textbox']")) return null;
        if (this.props.pageBlocks?.find((item) => item.id === section.closest("[data-ab-block]")?.dataset.abBlock)?.type === "template") return null;
        if (section.dataset.abLinkedState) {
            const field = target.closest("[data-ae-field]");
            const block = this.props.pageBlocks?.find((item) => item.id === section.dataset.abBlock);
            return field && section.querySelector("iframe")?.contentDocument === field.ownerDocument && this.fieldsFor(block).some((item) => item.key === field.dataset.aeField && item.kind !== "url") ? field : null;
        }
        const text = target.closest("h1,h2,h3,h4,h5,h6,p,a,li,label,blockquote,figcaption,button");
        return text && section.contains(text) && text.textContent.trim() ? text : null;
    }

    get canStyleText() {
        return this.canFocusSelection && !!this.state.textTarget?.isConnected;
    }

    focusSelectedText() {
        const section = this.state.activeSectionId && this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(this.state.activeSectionId)}"]`);
        if (section) this.focusText(section, this.state.textTarget);
    }

    focusSources(target) {
        const sources = [target, target.ownerDocument.body];
        for (let source = target.ownerDocument; source !== document;) {
            const owner = source.defaultView.frameElement;
            if (!owner) break;
            sources.push(owner, owner.ownerDocument.body);
            source = owner.ownerDocument;
        }
        return sources;
    }

    focusText(section, clicked) {
        if (this.destroyed || !this.state.ready || this.state.saving || this.props.disabled || this.focusClose || section?.ownerDocument !== this.frameDocument) return;
        const target = this.textTarget(section, clicked);
        const block = this.props.pageBlocks?.find((item) => item.id === section.closest("[data-ab-block]")?.dataset.abBlock);
        if (!target?.isConnected || block?.type === "template") return;
        this.linkedText.finish();
        this.selectLinkedBlock(section, target);
        const originalHTML = target.innerHTML;
        const originalStyle = target.getAttribute("style");
        const anchor = target.closest("a");
        const originalHref = anchor?.getAttribute("href");
        const restoreHref = () => {
            if (!anchor) return;
            if (originalHref === null) anchor.removeAttribute("href");
            else anchor.setAttribute("href", originalHref);
        };
        const key = target.dataset.aeField;
        const linked = !!section.dataset.abLinkedState;
        const saved = linked ? this.linkedState(section.dataset.abBlock) : null;
        const value = saved?.content[key] ?? target.textContent.replace(/\s+/g, " ").trim();
        const runs = textRuns(target, !linked);
        const original = saved?.rich_text[key] || { runs: runs.map((run) => run.text).join("") === value ? runs : [{ text: value }] };
        const textValue = (patch) => Object.hasOwn(patch, "text") ? patch.text : value;
        const formatting = (patch) => {
            const replaced = replaceFormattedText(original, textValue(patch));
            const result = { ...replaced, runs: replaced.runs.map((run) => ({ ...run, ...(patch.color ? { color: patch.color } : {}) })) };
            if (Object.hasOwn(patch, "font")) {
                for (const run of result.runs) delete run.fontFamily;
                if (patch.font) result.font = patch.font;
                else delete result.font;
            }
            if (Object.hasOwn(patch, "href")) result.href = patch.href;
            return result;
        };
        let ordinaryPreview;
        const restore = () => {
            if (this.destroyed || !target.isConnected || !this.editor) return;
            if (!linked) { ordinaryPreview?.revert(); return; }
            this.editor.shared.history.ignoreDOMMutations(() => {
                target.innerHTML = originalHTML;
                if (originalStyle === null) target.removeAttribute("style");
                else target.setAttribute("style", originalStyle);
                restoreHref();
            });
        };
        const update = (patch) => {
            if (!Object.keys(patch).length) {
                if (linked) {
                    target.innerHTML = originalHTML;
                    if (originalStyle === null) target.removeAttribute("style");
                    else target.setAttribute("style", originalStyle);
                    restoreHref();
                }
                return;
            }
            if (linked) renderRichText(target, textValue(patch), formatting(patch));
            else {
                if (Object.hasOwn(patch, "text")) renderRichText(target, textValue(patch), formatting(patch));
                for (const child of target.querySelectorAll("span,font,b,strong,em,i,u,s,small,a")) {
                    if (patch.color) { child.style.removeProperty("color"); child.removeAttribute("color"); }
                    if (Object.hasOwn(patch, "font")) { child.style.removeProperty("font-family"); child.removeAttribute("face"); }
                }
                if (patch.color) target.style.color = patch.color;
                if (Object.hasOwn(patch, "font")) {
                    if (patch.font) target.style.fontFamily = FONT_FAMILIES[patch.font];
                    else target.style.removeProperty("font-family");
                }
                if (Object.hasOwn(patch, "href")) applyTextLink(target, patch.href);
            }
        };
        if (!linked) ordinaryPreview = this.editor.shared.history.makePreviewableOperation(update);
        const color = original.runs[0]?.color || rgbToHex(target.ownerDocument.defaultView.getComputedStyle(target).color);
        this.activeTextPreview = target;
        this.focusClose = this.dialog.add(SectionFocus, {
            text: true, value, color: /^#[\da-f]{6}$/i.test(color) ? color : "#172554",
            href: original.href ?? originalHref ?? target.querySelector("a")?.getAttribute("href") ?? "",
            save: () => { if (!this.destroyed && !this.props.disabled && !this.state.saving) return this.props.save ? this.props.save() : this.apply(); },
            font: original.font || Object.keys(FONT_FAMILIES).find((font) => FONT_FAMILIES[font].replace(/[\s"']/g, "").toLowerCase() === target.style.fontFamily.replace(/[\s"']/g, "").toLowerCase()) || "",
            bounds: () => this.targetBounds(target), sources: this.focusSources(target),
            dark: !!this.frameRef.el?.closest(".ab_editor--dark"), label: value.slice(0, 160), restore,
            preview: (patch) => {
                if (this.destroyed || this.props.disabled || this.state.saving || !target.isConnected) return;
                if (linked) this.editor.shared.history.ignoreDOMMutations(() => update(patch));
                else ordinaryPreview.preview(patch);
            },
            apply: (patch) => this.changeBlocks(() => {
                if (this.destroyed || this.props.disabled || this.state.saving || !section.isConnected || !target.isConnected || section.ownerDocument !== this.frameDocument || this.textTarget(section, target) !== target || (Object.hasOwn(patch, "text") && (typeof patch.text !== "string" || patch.text.length > 4000)) || (Object.hasOwn(patch, "href") && !isSafeTextLink(patch.href)) || (patch.color && !/^#[\da-f]{6}$/i.test(patch.color)) || (patch.font && !Object.hasOwn(FONT_FAMILIES, patch.font))) return;
                if (linked) {
                    const state = this.linkedState(section.dataset.abBlock);
                    state.content[key] = textValue(patch);
                    const styled = formatting(patch);
                    if (styled.font || styled.align || Object.hasOwn(styled, "href") || styled.runs.some((run) => Object.keys(run).length > 1)) state.rich_text[key] = styled;
                    else delete state.rich_text[key];
                    this.setLinkedState(section.dataset.abBlock, state);
                } else update(patch);
            }),
        }, { onClose: () => { this.focusClose = null; this.activeTextPreview = null; if (!this.destroyed) this.reportChanges(); } });
    }

    targetBounds(target) {
        if (!target.isConnected) return null;
        const box = target.getBoundingClientRect();
        let left = box.left, top = box.top, width = box.width, height = box.height;
        let visible = { left, top, right: box.right, bottom: box.bottom };
        let doc = target.ownerDocument;
        let element = target;
        while (true) {
            const view = doc.defaultView;
            visible.left = Math.max(0, visible.left);
            visible.top = Math.max(0, visible.top);
            visible.right = Math.min(view.innerWidth, visible.right);
            visible.bottom = Math.min(view.innerHeight, visible.bottom);
            for (let parent = element.parentElement; parent; parent = parent.parentElement) {
                const style = view.getComputedStyle(parent);
                const bounds = parent.getBoundingClientRect();
                if (/(auto|scroll|hidden|clip)/.test(style.overflowX)) {
                    visible.left = Math.max(visible.left, bounds.left + parent.clientLeft);
                    visible.right = Math.min(visible.right, bounds.left + parent.clientLeft + parent.clientWidth);
                }
                if (/(auto|scroll|hidden|clip)/.test(style.overflowY)) {
                    visible.top = Math.max(visible.top, bounds.top + parent.clientTop);
                    visible.bottom = Math.min(visible.bottom, bounds.top + parent.clientTop + parent.clientHeight);
                }
            }
            if (doc === document) break;
            const frame = doc.defaultView.frameElement;
            if (!frame?.isConnected) return null;
            if (!frame.offsetWidth || !frame.offsetHeight) return null;
            const bounds = frame.getBoundingClientRect();
            const scaleX = bounds.width / frame.offsetWidth;
            const scaleY = bounds.height / frame.offsetHeight;
            visible = {
                left: bounds.left + (frame.clientLeft + visible.left) * scaleX,
                top: bounds.top + (frame.clientTop + visible.top) * scaleY,
                right: bounds.left + (frame.clientLeft + visible.right) * scaleX,
                bottom: bounds.top + (frame.clientTop + visible.bottom) * scaleY,
            };
            left = bounds.left + (frame.clientLeft + left) * scaleX;
            top = bounds.top + (frame.clientTop + top) * scaleY;
            width *= scaleX;
            height *= scaleY;
            doc = frame.ownerDocument;
            element = frame;
        }
        return { left, top, right: left + width, bottom: top + height, visible, radius: target.ownerDocument.defaultView.getComputedStyle(target).borderTopLeftRadius };
    }

    sectionGalleryImages(carousel) {
        return [...carousel.querySelectorAll(":scope > .carousel-inner > .carousel-item")].map((slide) => {
            const image = slide.querySelector("img.ab-storefront-banner-art[data-ae-image], img[data-ae-image]");
            return image ? { key: image.dataset.aeImage, src: image.getAttribute("src"), alt: (image.alt || "").slice(0, 512) } : null;
        }).filter(Boolean);
    }

    paintSectionGallery(carousel, entries) {
        const inner = carousel.querySelector(":scope > .carousel-inner");
        if (!inner) return;
        this.galleryTemplates ||= new WeakMap();
        this.galleryApplied ||= new WeakMap();
        if (!this.galleryTemplates.has(carousel)) {
            this.galleryTemplates.set(carousel, {
                nodes: [...inner.childNodes].map((node) => node.cloneNode(true)),
                slides: new Map([...inner.querySelectorAll(":scope > .carousel-item")].map((slide) => [slide.querySelector("img.ab-storefront-banner-art[data-ae-image], img[data-ae-image]")?.dataset.aeImage, slide.cloneNode(true)])),
                indicators: carousel.querySelector(":scope > .carousel-indicators")?.cloneNode(true),
            });
        }
        const signature = entries === undefined ? null : JSON.stringify(entries);
        if (this.galleryApplied.get(carousel) === signature) return;
        const original = this.galleryTemplates.get(carousel);
        if (entries === undefined && !this.galleryApplied.has(carousel)) return;
        this.galleryApplied.set(carousel, signature);
        this.previewCarouselAnimations?.get(carousel)?.cancel();
        if (entries === undefined) inner.replaceChildren(...original.nodes.map((node) => node.cloneNode(true)));
        else {
            const slides = entries.map((entry, index) => {
                const slide = original.slides.get(entry.key)?.cloneNode(true) || carousel.ownerDocument.createElement("div");
                if (!slide.classList.contains("carousel-item")) slide.className = "carousel-item ab-storefront-banner";
                let image = slide.querySelector(`img[data-ae-image="${CSS.escape(entry.key)}"]`);
                if (!image) {
                    image = carousel.ownerDocument.createElement("img");
                    image.className = "ab-storefront-banner-art";
                    slide.append(image);
                }
                image.dataset.aeImage = entry.key;
                image.dataset.aeGalleryImage = entry.key;
                this.paintSectionImage(image, entry.src);
                image.alt = entry.alt;
                image.dataset.aeOriginalSrc = entry.src;
                slide.classList.remove("active", "carousel-item-next", "carousel-item-prev", "carousel-item-start", "carousel-item-end");
                slide.classList.toggle("active", index === 0);
                return slide;
            });
            inner.replaceChildren(...slides);
        }
        const images = this.sectionGalleryImages(carousel);
        const empty = images.length === 0;
        carousel.classList.toggle("ae-carousel-empty", empty);
        carousel.classList.toggle("ae-carousel-preview-empty", empty);
        if (empty) {
            const placeholder = carousel.ownerDocument.createElement("div");
            placeholder.className = "ae-carousel-empty-message";
            placeholder.textContent = _t("No images. Add an image to this carousel.");
            inner.append(placeholder);
        }
        let indicators = carousel.querySelector(":scope > .carousel-indicators");
        if (!indicators && images.length > 1) {
            indicators = original.indicators?.cloneNode(true) || carousel.ownerDocument.createElement("div");
            indicators.className = "carousel-indicators";
            indicators.dataset.aeGalleryGenerated = "1";
            carousel.prepend(indicators);
        }
        if (indicators) {
            indicators.replaceChildren(...images.map((entry, index) => {
                const button = carousel.ownerDocument.createElement("button");
                button.type = "button";
                button.dataset.bsTarget = `#${carousel.id}`;
                button.dataset.bsSlideTo = String(index);
                button.classList.toggle("active", index === 0);
                button.setAttribute("aria-label", entry.alt || String(index + 1));
                if (index === 0) button.setAttribute("aria-current", "true");
                return button;
            }));
            indicators.hidden = images.length < 2;
        }
        for (const control of carousel.querySelectorAll(":scope > [data-bs-slide]")) control.hidden = images.length < 2;
    }

    paintSectionSize(target, size) {
        target.classList.toggle("ae-section-resized", !!size);
        target.classList.toggle("ae-section-resized-height", !!size?.height);
        if (size) target.style.setProperty("--ae-section-width", `${size.width}%`);
        else target.style.removeProperty("--ae-section-width");
        if (size?.height) target.style.setProperty("--ae-section-height", `${size.height}px`);
        else target.style.removeProperty("--ae-section-height");
    }

    paintSectionImage(image, source) {
        if (!source) return;
        image.setAttribute("src", source);
        for (const name of ["srcset", "sizes", "data-src", "data-srcset"]) {
            const original = image.getAttribute(`data-ae-original-${name}`);
            if (source === image.dataset.aeOriginalSrc && original !== null) image.setAttribute(name, original);
            else image.removeAttribute(name);
        }
        for (const node of image.parentElement?.matches("picture") ? image.parentElement.querySelectorAll("source") : []) {
            const original = node.getAttribute("data-ae-original-srcset");
            if (source === image.dataset.aeOriginalSrc && original !== null) node.setAttribute("srcset", original);
            else node.removeAttribute("srcset");
        }
    }

    focusSection(section, clicked = null) {
        if (!section?.isConnected || this.destroyed || !this.state.ready || this.state.saving || this.props.disabled || this.focusClose) return;
        const blockId = section.closest("[data-ab-block]")?.dataset.abBlock;
        if (this.props.pageBlocks?.find((block) => block.id === blockId)?.type === "template") return;
        this.linkedText.finish();
        const frame = section.querySelector("iframe");
        const doc = frame?.contentDocument || section.ownerDocument;
        const content = frame ? doc.querySelector("[data-ae-native-page], .ab-editor-homepage, #wrap.ab-storefront-home") : section;
        if (!content) return;
        const sectionRoot = frame ? this.nativeBackgroundTarget(content) : section;
        const gallery = frame && (sectionRoot.matches("[data-ae-gallery]") ? sectionRoot : sectionRoot.querySelector("[data-ae-gallery]"));
        const selectedBlock = this.props.pageBlocks?.find((block) => block.id === blockId);
        const wholeSectionBackground = !!gallery && selectedBlock?.type === "home_slider";
        const target = wholeSectionBackground ? this.sectionBackgroundTarget(content, selectedBlock) : gallery ? sectionRoot : this.colorTarget(clicked?.isConnected && clicked.ownerDocument === doc ? clicked : content, content);
        if (frame && !wholeSectionBackground && !target.dataset.aeBackground) return;
        this.selectLinkedBlock(section, target);
        this.activeColorTarget = target;
        const originalStyle = target.getAttribute("style");
        const originalTargetClass = target.getAttribute("class");
        const carouselBackgroundStyles = wholeSectionBackground ? new Map([...target.querySelectorAll(".ab-storefront-hero-slider, .carousel, .carousel-inner, .carousel-item")].map((surface) => [surface, surface.getAttribute("style")])) : null;
        const layoutTarget = frame ? this.nativeBackgroundTarget(content) : section;
        const originalLayoutStyle = layoutTarget.getAttribute("style");
        const originalLayoutClass = layoutTarget.getAttribute("class");
        const galleryItems = gallery ? this.sectionGalleryImages(gallery) : null;
        const images = gallery ? galleryItems.map((entry) => gallery.querySelector(`img[data-ae-image="${CSS.escape(entry.key)}"]`)) : [...layoutTarget.querySelectorAll(frame ? "img[data-ae-image]" : "img")].slice(0, 64);
        const gallerySnapshot = gallery ? {
            inner: gallery.querySelector(":scope > .carousel-inner"), nodes: [...gallery.querySelector(":scope > .carousel-inner").childNodes],
            className: gallery.className,
            indicators: [...gallery.querySelectorAll(":scope > .carousel-indicators")].map((node) => ({ node, children: [...node.childNodes], hidden: node.hidden })),
            controls: [...gallery.querySelectorAll(":scope > [data-bs-slide]")].map((node) => [node, node.hidden]),
        } : null;
        const imageKeys = new Map(images.map((image, index) => [image.dataset.aeImage || `image_${index}`, image]));
        const imageSnapshots = new Map(images.map((image) => [image, [...image.attributes].map((attr) => [attr.name, attr.value])]));
        const slideSnapshots = new Map([...layoutTarget.querySelectorAll(".carousel-item")].map((slide) => [slide, slide.className]));
        const sourceSnapshots = new Map([...layoutTarget.querySelectorAll("picture > source")].map((source) => [source, source.getAttribute("srcset")]));
        const current = section.dataset.abLinkedState ? this.linkedState(blockId) : null;
        const sizeKey = layoutTarget.dataset.aeBackground;
        const inlineWidth = parseFloat(layoutTarget.style.getPropertyValue("--ae-section-width"));
        const inlineHeight = parseFloat(layoutTarget.style.getPropertyValue("--ae-section-height"));
        const initialSize = current?.style?.section_sizes?.[sizeKey] || {
            width: Number.isFinite(inlineWidth) ? Math.max(1, Math.min(100, Math.round(inlineWidth))) : 100,
            height: Number.isFinite(inlineHeight) ? Math.max(0, Math.min(1600, Math.round(inlineHeight))) : 0,
        };
        const restoreDesign = () => {
            if (!layoutTarget.isConnected) return;
            if (target !== layoutTarget) {
                if (originalStyle === null) target.removeAttribute("style");
                else target.setAttribute("style", originalStyle);
                if (originalTargetClass === null) target.removeAttribute("class");
                else target.setAttribute("class", originalTargetClass);
            }
            if (originalLayoutStyle === null) layoutTarget.removeAttribute("style");
            else layoutTarget.setAttribute("style", originalLayoutStyle);
            if (originalLayoutClass === null) layoutTarget.removeAttribute("class");
            else layoutTarget.setAttribute("class", originalLayoutClass);
            if (gallerySnapshot) {
                gallery.className = gallerySnapshot.className;
                gallerySnapshot.inner.replaceChildren(...gallerySnapshot.nodes);
                for (const node of gallery.querySelectorAll(":scope > [data-ae-gallery-generated]")) {
                    if (!gallerySnapshot.indicators.some((entry) => entry.node === node)) node.remove();
                }
                for (const entry of gallerySnapshot.indicators) { entry.node.replaceChildren(...entry.children); entry.node.hidden = entry.hidden; }
                for (const [node, hidden] of gallerySnapshot.controls) node.hidden = hidden;
                this.galleryApplied?.delete(gallery);
            }
            for (const [image, attributes] of imageSnapshots) {
                if (!image.isConnected) continue;
                for (const attr of [...image.attributes]) image.removeAttribute(attr.name);
                for (const [name, value] of attributes) image.setAttribute(name, value);
            }
            for (const [slide, className] of slideSnapshots) if (slide.isConnected) slide.className = className;
            for (const [surface, style] of carouselBackgroundStyles || []) {
                if (!surface.isConnected) continue;
                if (style === null) surface.removeAttribute("style");
                else surface.setAttribute("style", style);
            }
            for (const [source, value] of sourceSnapshots) {
                if (value === null) source.removeAttribute("srcset");
                else source.setAttribute("srcset", value);
            }
        };
        const paintDesign = (patch) => {
            restoreDesign();
            if (patch.color && !wholeSectionBackground) this.paintBackground(target, patch.color);
            if (canSetBackgroundImage && (patch.backgroundImage !== null || initialBackgroundImage)) this.paintBackgroundImage(target, patch.backgroundImage ?? initialBackgroundImage);
            if (patch.size) this.paintSectionSize(layoutTarget, patch.size);
            if (patch.gallery && gallery && patch.gallery.key === gallery.dataset.aeGallery) this.paintSectionGallery(gallery, patch.gallery.images);
            for (const [key, source] of Object.entries(patch.images || {})) {
                const image = imageKeys.get(key);
                if (image?.isConnected && image.getAttribute("src") !== source) this.paintSectionImage(image, source);
            }
            if (wholeSectionBackground) {
                const color = patch.color || current?.style?.background;
                if (color) this.paintSectionBackground(target, color);
            }
        };
        const restore = () => {
            if (this.destroyed || !target.isConnected || !this.editor) return;
            this.editor.shared.history.ignoreDOMMutations(() => {
                restoreDesign();
                if (originalStyle === null) target.removeAttribute("style");
                else target.setAttribute("style", originalStyle);
            });
        };
        const appearance = doc.defaultView.getComputedStyle(target);
        const background = ["transparent", "rgba(0, 0, 0, 0)"].includes(appearance.backgroundColor) ? appearance.backgroundImage.match(/rgba?\([^)]+\)/)?.[0] : appearance.backgroundColor;
        const color = rgbToHex(background || "#ffffff");
        const canSetBackgroundImage = !!frame && !!target.dataset.aeBackground && target.dataset.aeBackgroundKind !== "product_card" && !gallery && !wholeSectionBackground;
        const initialBackgroundImage = current?.style?.background_images?.[target.dataset.aeBackground] ?? appearance.backgroundImage.match(/^url\(["']?(.*?)["']?\)$/)?.[1] ?? "";
        this.focusClose = this.dialog.add(SectionFocus, {
            design: !frame || sizeKey ? {
                size: initialSize, renderHeight: layoutTarget.offsetHeight,
                ...(canSetBackgroundImage ? { backgroundImage: initialBackgroundImage } : {}),
                gallery: gallery ? { key: gallery.dataset.aeGallery, limit: Number(gallery.dataset.aeGalleryLimit) || 24 } : null,
                images: galleryItems || [...imageKeys].map(([key, image]) => ({ key, src: image.getAttribute("src"), alt: image.alt || _t("Image") })),
            } : undefined,
            layoutBounds: () => ({ ...this.targetBounds(layoutTarget), cssHeight: layoutTarget.offsetHeight }),
            selectImage: (key) => {
                if (this.destroyed || this.props.disabled || this.state.saving) return;
                const image = gallery?.querySelector(`img[data-ae-image="${CSS.escape(key)}"]`) || imageKeys.get(key);
                const slide = image?.closest(".carousel-item");
                if (!slide?.isConnected) return;
                this.editor.shared.history.ignoreDOMMutations(() => {
                    for (const sibling of slide.parentElement.querySelectorAll(":scope > .carousel-item")) sibling.classList.toggle("active", sibling === slide);
                });
            },
            pickImage: async (key) => {
                if (key === "background") {
                    if (!canSetBackgroundImage || this.destroyed || this.props.disabled || this.state.saving) return null;
                    const image = await this.pickImage(null);
                    return !this.destroyed && !this.props.disabled && !this.state.saving && section.isConnected ? image?.getAttribute("src") : null;
                }
                const previous = key ? gallery?.querySelector(`img[data-ae-image="${CSS.escape(key)}"]`) || imageKeys.get(key) : null;
                if (key && !previous?.isConnected || !key && !gallery || this.destroyed || this.props.disabled || this.state.saving) return null;
                const image = await this.pickImage(previous);
                return !this.destroyed && !this.props.disabled && !this.state.saving && section.isConnected ? image?.getAttribute("src") : null;
            },
            previewDesign: (patch) => {
                if (this.destroyed || this.props.disabled || this.state.saving || !section.isConnected) return;
                this.editor.shared.history.ignoreDOMMutations(() => paintDesign(patch));
            },
            applyDesign: (patch) => this.changeBlocks(() => {
                if (this.destroyed || this.props.disabled || this.state.saving || !section.isConnected || !layoutTarget.isConnected || section.ownerDocument !== this.frameDocument) return;
                if (patch.color && !/^#[\da-f]{6}$/i.test(patch.color)) return;
                if (patch.backgroundImage !== null && patch.backgroundImage !== undefined && (!canSetBackgroundImage || typeof patch.backgroundImage !== "string" || patch.backgroundImage.length > 2048 || (patch.backgroundImage && (!isSafeTextLink(patch.backgroundImage) || !(patch.backgroundImage.startsWith("/web/image/") || patch.backgroundImage.startsWith("https://")))))) return;
                if (patch.size && (!Number.isInteger(patch.size.width) || patch.size.width < 1 || patch.size.width > 100 || !Number.isInteger(patch.size.height) || patch.size.height < 0 || patch.size.height > 1600)) return;
                if (patch.gallery && (!gallery || patch.gallery.key !== gallery.dataset.aeGallery || !Array.isArray(patch.gallery.images) || patch.gallery.images.length > 24 || new Set(patch.gallery.images.map((image) => image.key)).size !== patch.gallery.images.length || patch.gallery.images.some((image) => !/^image_[a-f0-9]{24}$/.test(image.key) || typeof image.alt !== "string" || image.alt.length > 512 || typeof image.src !== "string" || !isSafeTextLink(image.src) || !(image.src.startsWith("/web/image/") || image.src.startsWith("https://"))))) return;
                if (patch.images && Object.entries(patch.images).some(([key, value]) => !imageKeys.has(key) || !isSafeTextLink(value) || !(value.startsWith("/web/image/") || value.startsWith("https://")))) return;
                if (section.dataset.abLinkedState) {
                    const state = this.linkedState(blockId);
                    if (patch.color) state.style = wholeSectionBackground
                        ? { ...state.style, background: patch.color }
                        : { ...state.style, backgrounds: { ...state.style?.backgrounds, [target.dataset.aeBackground]: patch.color } };
                    if (patch.backgroundImage !== null && patch.backgroundImage !== undefined) state.style = { ...state.style, background_images: { ...state.style?.background_images, [target.dataset.aeBackground]: patch.backgroundImage } };
                    if (patch.size) state.style = { ...state.style, section_sizes: { ...state.style?.section_sizes, [sizeKey]: patch.size } };
                    if (patch.gallery) state.style = { ...state.style, section_galleries: { ...state.style?.section_galleries, [patch.gallery.key]: patch.gallery.images } };
                    if (patch.images) state.style = { ...state.style, section_images: { ...state.style?.section_images, ...patch.images } };
                    this.setLinkedState(blockId, state);
                } else paintDesign(patch);
            }),
            card: target.dataset.aeBackgroundKind === "product_card",
            background: target.matches("a,button,[data-ae-card-text]"),
            bounds: () => this.targetBounds(target), sources: this.focusSources(target),
            dark: !!this.frameRef.el?.closest(".ab_editor--dark"),
            color: /^#[\da-f]{6}$/i.test(color) ? color : "#ffffff",
            label: target.dataset.aeBackgroundKind === "product_card" ? target.getAttribute("aria-label") || section.dataset.name || this.sectionTitle : section.dataset.name || this.sectionTitle,
            restore,
            preview: (value) => {
                if (this.destroyed || this.props.disabled || this.state.saving || !target.isConnected) return;
                this.editor.shared.history.ignoreDOMMutations(() => {
                    if (wholeSectionBackground) this.paintSectionBackground(target, value);
                    else this.paintBackground(target, value);
                });
            },
            apply: (value) => this.changeBlocks(() => {
                if (this.destroyed || this.props.disabled || this.state.saving || !section.isConnected || !target.isConnected || section.ownerDocument !== this.frameDocument || !/^#[\da-f]{6}$/i.test(value)) return;
                if (section.dataset.abLinkedState) {
                    const state = this.linkedState(section.dataset.abBlock);
                    state.style = wholeSectionBackground
                        ? { ...state.style, background: value }
                        : { ...state.style, backgrounds: { ...state.style?.backgrounds, [target.dataset.aeBackground]: value } };
                    this.setLinkedState(section.dataset.abBlock, state);
                } else {
                    this.paintBackground(target, value);
                }
            }),
        }, { onClose: () => { this.focusClose = null; } });
    }

    linkedValue(field) {
        if (this.state.linkTarget?.key === field.key) return this.state.linkTarget.href;
        const section = this.state.selectedLink && this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(this.state.selectedLink)}"]`);
        return nativeFieldValue(field, this.state.linkedContent?.content, section?.querySelector("iframe")?.contentDocument, this.props.language);
    }

    linkedAnchor(key) {
        const section = this.state.selectedLink && this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(this.state.selectedLink)}"]`);
        return section?.querySelector("iframe")?.contentDocument?.querySelector(`a[data-ae-url="${CSS.escape(key)}"]`);
    }

    async addSectionIcon(id, choice) {
        const section = this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(id)}"]`);
        const block = this.props.pageBlocks?.find((item) => item.id === id);
        const supported = block && (block.type === "website_section" || block.type === "product_section" || block.type.startsWith("home_") || /^native_[a-f0-9]{24}$/.test(block.type));
        if (this.destroyed || !this.state.ready || this.state.saving || this.props.disabled || !section || !supported || !this.iconCatalog?.some((icon) => icon.key === choice)) throw new Error(_t("The draft could not be saved."));
        await this.changeBlocks(() => {
            const state = section.dataset.abLinkedState ? this.linkedState(id) : { content: {}, rich_text: {}, style: { ...block.style } };
            if (Object.keys(state.style?.icons || {}).length >= 128) throw new Error(_t("This design style is not supported."));
            const suffix = [...crypto.getRandomValues(new Uint8Array(12))].map((byte) => byte.toString(16).padStart(2, "0")).join("");
            state.style = { ...state.style, icons: { ...state.style?.icons, [`added_icon_${suffix}`]: choice } };
            this.setLinkedState(id, state);
        });
    }

    linkedState(id) {
        const section = id && this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(id)}"]`);
        return JSON.parse(section?.dataset.abLinkedState || '{"content":{},"rich_text":{},"style":{}}');
    }

    setLinkedState(id, state) {
        const section = this.frameDocument?.querySelector(`[data-ab-block="${CSS.escape(id)}"]`);
        if (section) section.dataset.abLinkedState = JSON.stringify(state);
    }

    editLinkedValue(field, event) {
        if (this.props.disabled || this.state.saving || !this.state.ready) return;
        this.linkedText.finish();
        const state = this.linkedState(this.linkedBlock.id);
        state.content[field.key] = event.target.value;
        if (state.rich_text[field.key]) state.rich_text[field.key] = replaceFormattedText(state.rich_text[field.key], event.target.value);
        this.setLinkedState(this.linkedBlock.id, state);
        if (field.kind === "url") this.selectedAnchor = this.linkedAnchor(field.key);
        this.editor.shared.history.addStep();
        this.reportChanges();
    }

    async readPage(wrap) {
        const originals = new Map(this.props.pageBlocks.map((block) => [block.id, block]));
        const seen = new Set();
        const result = [];
        const changed = [];
        for (const element of wrap.children) {
            const id = element.dataset.abBlock;
            const block = originals.get(id);
            const linkedState = element.dataset.abLinkedState && JSON.parse(element.dataset.abLinkedState);
            const protectedBlock = block && !["website_section", "hero", "heading", "text", "image", "button", "divider"].includes(block.type);
            if (protectedBlock && block.type !== "template" && seen.has(id)) throw new Error(_t("Keep a single copy of each linked section."));
            let same = block && (protectedBlock || element.outerHTML === this.originalLayout.get(id));
            if (block && !same) {
                const original = wrap.ownerDocument.createElement("template");
                original.innerHTML = this.originalLayout.get(id);
                const current = element.cloneNode(true);
                current.removeAttribute("data-ab-layer-name");
                original.content.firstElementChild?.removeAttribute("data-ab-layer-name");
                same = current.outerHTML === original.content.firstElementChild?.outerHTML;
            }
            const copyId = id && !seen.has(id) ? id : uniqueId("layout_") + "_" + Date.now().toString(36);
            seen.add(id);
            if (same) {
                const active = element.dataset.abActive !== "false";
                const current = protectedBlock ? this.props.currentBlock?.(id) || block : block;
                const values = linkedState ? { ...current, id: copyId, content: linkedState.content, rich_text: linkedState.rich_text, style: linkedState.style || current.style || {} } : { ...current, id: copyId };
                if (linkedState && !Object.keys(linkedState.content).length && !current.content) delete values.content;
                if (linkedState && !Object.keys(linkedState.rich_text).length) delete values.rich_text;
                if (linkedState && !Object.keys(values.style).length && !current.style) delete values.style;
                if (block.type !== "template" && active !== (block.active !== false)) values.active = active;
                if (element.dataset.abLayerName) values.layer_name = element.dataset.abLayerName;
                else delete values.layer_name;
                result.push(values);
            } else {
                const content = element.cloneNode(true);
                content.removeAttribute("data-ab-linked-state");
                content.querySelectorAll("[data-ae-added-icons]").forEach((row) => row.remove());
                let richContent = content.outerHTML;
                if (block?.type === "website_section" && content.children.length === 1 && content.firstElementChild.className === "oe_structure") {
                    const original = wrap.ownerDocument.createElement("template");
                    original.innerHTML = this.originalLayout.get(id);
                    const shell = original.content.firstElementChild;
                    shell?.removeAttribute("data-ab-linked-state");
                    if (shell && shell.cloneNode().isEqualNode(content.cloneNode()) &&
                        shell.firstElementChild?.cloneNode().isEqualNode(content.firstElementChild.cloneNode())) {
                        richContent = content.firstElementChild.innerHTML;
                    }
                }
                const section = { id: copyId, type: "website_section", ...(element.dataset.abLayerName ? { layer_name: element.dataset.abLayerName } : {}), html: richContent, active: element.dataset.abActive !== "false", style: linkedState?.style || block?.style || {} };
                changed.push(section);
                result.push(section);
            }
        }
        if (this.props.pageBlocks.some((block) => block.type === "storefront_page" && !seen.has(block.id))) {
            throw new Error(_t("Keep the original storefront section in this page."));
        }
        if (result.length > 80) throw new Error(_t("A page can contain up to 80 blocks."));
        if (changed.length) {
            const cleaned = await this.prepareSections(changed.map((section) => section.html));
            changed.forEach((section, index) => { section.html = cleaned[index]; });
        }
        return result;
    }

    prepareSections(sources) {
        return this.orm.call("ab_ecommerce_editor_document", "prepare_website_sections", [sources]);
    }

    pickImage(previous) {
        if (!this.props.documentId) {
            this.notification.add(_t("Upload images from a saved document."), { type: "info" });
            return Promise.resolve(null);
        }
        this.previousImage = previous;
        return new Promise((resolve) => {
            this.finishPick?.(null);
            this.finishPick = resolve;
            this.fileRef.el.click();
        });
    }

    async uploadImage(event) {
        const file = event.target.files[0];
        event.target.value = "";
        const resolve = this.finishPick;
        const previous = this.previousImage;
        this.finishPick = null;
        if (!resolve || !file) return resolve?.(null);
        try {
            if (file.size > 5 * 1024 * 1024) throw new Error(_t("Choose an image smaller than 5 MB."));
            const data = await new Promise((done, fail) => {
                const reader = new FileReader();
                reader.onload = () => done(reader.result.split(",")[1]);
                reader.onerror = () => fail(reader.error);
                reader.readAsDataURL(file);
            });
            const url = await this.orm.call("ab_ecommerce_editor_document", "upload_image", [[this.props.documentId], file.name, data]);
            if (this.destroyed) return resolve(null);
            const img = this.editor.document.createElement("img");
            img.src = url;
            img.alt = previous?.alt || "";
            resolve(img);
        } catch (error) {
            resolve(null);
            this.notification.add(error.message, { type: "danger" });
        }
    }

    async stageEmbeddedImages(wrap) {
        for (const image of wrap.querySelectorAll('img[src^="data:"]')) {
            const match = /^data:image\/(png|jpeg|webp|svg\+xml);base64,([a-zA-Z0-9+/=]+)$/.exec(image.getAttribute("src"));
            if (!match || !this.props.documentId) throw new Error(_t("Upload images from a saved document."));
            const source = image.getAttribute("src");
            if (!this.stagedImages.has(source)) {
                this.stagedImages.set(source, await this.orm.call("ab_ecommerce_editor_document", "upload_image", [
                    [this.props.documentId], `image.${match[1]}`, match[2],
                ]));
            }
            image.src = this.stagedImages.get(source);
        }
    }

    async apply(close = true) {
        if (this.state.saving || !this.state.ready) return false;
        this.linkedText.finish();
        this.state.saving = true;
        try {
            await this.editor.shared.operation.next(async () => {
                this.editor.shared.history.addStep();
                const wrap = this.cleanWrap();
                await this.stageEmbeddedImages(wrap);
                const source = this.props.pageBlocks ? await this.readPage(wrap) : (await this.prepareSections([wrap.innerHTML]))[0];
                if (this.destroyed) return;
                this.props.apply(source);
                if (close) this.props.close();
            }, { withLoadingEffect: false, canTimeout: false });
            if (!close && !this.destroyed) {
                this.markClean();
                this.reportChanges();
            }
            return true;
        } catch (error) {
            this.state.error = error.message;
            return false;
        } finally {
            this.state.saving = false;
        }
    }
}

registry.category("lazy_components").add("ab_ecommerce_editor.SectionBuilder", SectionBuilder);

registry.category("lazy_components").add("ab_ecommerce_editor.AddSectionIcon", AddSectionIcon);
