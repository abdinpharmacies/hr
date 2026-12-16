import { Component, onMounted, onWillStart, onWillDestroy, useEffect, useRef, useState } from "@odoo/owl";
import { CustomColorPicker } from "@web/core/color_picker/custom_color_picker/custom_color_picker";
import { iconLabels, loadIconCatalog } from "./section_icon";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { FONT_FAMILIES, isSafeTextLink } from "./rich_text";

export class SectionFocus extends Component {
    static template = "ab_ecommerce_editor.SectionFocus";
    static components = { Dialog, CustomColorPicker };
    static props = { selectImage: { type: Function, optional: true }, design: { type: Object, optional: true }, previewDesign: { type: Function, optional: true }, applyDesign: { type: Function, optional: true }, pickImage: { type: Function, optional: true }, layoutBounds: { type: Function, optional: true }, icon: { type: Boolean, optional: true }, color: String, label: String, dark: Boolean, bounds: Function, sources: Array, preview: Function, restore: Function, apply: Function, close: Function, text: { type: Boolean, optional: true }, href: { type: String, optional: true }, font: { type: String, optional: true }, card: { type: Boolean, optional: true }, background: { type: Boolean, optional: true }, value: { type: String, optional: true }, save: { type: Function, optional: true } };

    setup() {
        this.title = this.props.icon ? _t("Choose an icon") : this.props.text ? _t("Text style") : this.props.background ? _t("Background color") : this.props.card ? _t("Card color") : _t("Section color");
        this.fonts = [["", _t("Original font")], ["system", _t("System font")], ["arabic", _t("Arabic font")], ["georgia", _t("Georgia")], ["monospace", _t("Monospace")]];
        this.menu = useRef("menu");
        this.action = useRef("action");
        this.text = useRef("text");
        this.state = useState({ backgroundImage: this.props.design?.backgroundImage || "", backgroundImageChanged: false, backgroundImageOpen: false, sizeInputs: { sectionWidth: String(this.props.design?.size.width ?? 100), sectionHeight: String(this.props.design?.size.height ?? 0) }, sizeOpen: false, imagesOpen: false, activeImage: null, geometryChanged: false, imagesChanged: false, imageBusy: false, sizeRect: "", sectionWidth: this.props.design?.size.width || 100, sectionHeight: this.props.design?.size.height || 0, images: (this.props.design?.images || []).map((image) => ({ ...image })), icon: this.props.value || "", color: this.props.color, font: this.props.font || "", text: this.props.value || "", href: this.props.href || "", hrefChanged: false, textChanged: false, colorChanged: false, fontChanged: false, changed: false, saving: false, picker: this.props.design ? false : !!this.props.background, rect: null, menuStyle: "", maskStyle: "", overflowStyle: "", overflowFrameStyle: "", overflowContent: "" });
        this.icons = [];
        this.imageAnimations = new Set();
        this.imageLabel = _t("Image");
        this.iconLabels = iconLabels();
        onWillStart(async () => {
            if (!this.props.icon) return;
            this.icons = await loadIconCatalog();
        });
        this.snapshotDirty = true;
        this.update = () => this.position();
        this.windows = [...new Set([window, ...this.props.sources.map((element) => element.ownerDocument.defaultView)])];
        onMounted(() => {
            this.position();
            if (this.props.text) {
                this.text.el.focus();
                this.text.el.setSelectionRange(this.state.text.length, this.state.text.length);
            } else if (this.props.icon) this.menu.el.querySelector("button")?.focus();
            else this.action.el?.focus();
            for (const source of this.windows) {
                source.addEventListener("resize", this.update);
                source.addEventListener("scroll", this.update, true);
            }
            this.observer = new ResizeObserver(this.update);
            this.observer.observe(this.menu.el);
            for (const source of this.props.sources) this.observer.observe(source);
            this.mutations = new MutationObserver(() => {
                this.snapshotDirty = true;
                if (!this.snapshotFrame) this.snapshotFrame = requestAnimationFrame(() => {
                    this.snapshotFrame = null;
                    this.position();
                });
            });
            this.mutations.observe(this.props.sources[0], { subtree: true, attributes: true, characterData: true, childList: true });
        });
        useEffect(() => this.position(), () => [this.state.picker]);
        onWillDestroy(() => {
            this.destroyed = true;
            this.cancelResize();
            for (const animation of this.imageAnimations) animation.cancel();
            this.observer?.disconnect();
            this.mutations?.disconnect();
            if (this.snapshotFrame) cancelAnimationFrame(this.snapshotFrame);
            for (const source of this.windows) {
                source.removeEventListener("resize", this.update);
                source.removeEventListener("scroll", this.update, true);
            }
            if (!this.committed) this.props.restore();
        });
    }

    position() {
        if (this.destroyed) return;
        const rect = this.props.bounds();
        if (!rect) { this.props.close(); return; }
        const sizeBounds = this.props.layoutBounds?.();
        if (sizeBounds) this.state.sizeRect = `left:${sizeBounds.left}px;top:${sizeBounds.top}px;width:${sizeBounds.width}px;height:${sizeBounds.height}px`;
        const width = window.innerWidth;
        const height = window.innerHeight;
        if (rect.right <= 0 || rect.bottom <= 0 || rect.left >= width || rect.top >= height) { this.props.close(); return; }
        const left = Math.max(0, rect.left);
        const top = Math.max(0, rect.top);
        const right = Math.min(width, rect.right);
        const bottom = Math.min(height, rect.bottom);
        this.positionOverflow(rect);
        const radius = Math.min((right - left) / 2, (bottom - top) / 2, parseFloat(rect.radius) || 0);
        const outline = `left:${left}px;top:${top}px;width:${right - left}px;height:${bottom - top}px;border-radius:${radius}px`;
        const path = `M0 0H${width}V${height}H0Z M${left + radius} ${top}H${right - radius}Q${right} ${top} ${right} ${top + radius}V${bottom - radius}Q${right} ${bottom} ${right - radius} ${bottom}H${left + radius}Q${left} ${bottom} ${left} ${bottom - radius}V${top + radius}Q${left} ${top} ${left + radius} ${top}Z`;
        const mask = `clip-path:path(evenodd,"${path}")`;
        const menuWidth = this.menu.el?.offsetWidth || 272;
        let x = Math.min(Math.max(16, left), Math.max(16, width - menuWidth - 16));
        let y = Math.max(16, top);
        let anchor = "top";
        let available = Math.max(0, height - y - 16);
        if (right + menuWidth + 28 <= width) x = right + 12;
        else if (left - menuWidth - 28 >= 0) x = left - menuWidth - 12;
        else {
            const below = Math.max(0, height - bottom - 28);
            const above = Math.max(0, top - 28);
            if (below >= Math.min(180, height - 32) || below >= above) {
                y = bottom + 12;
                available = below;
            } else {
                anchor = "bottom";
                y = height - top + 12;
                available = above;
            }
        }
        if (available < Math.min(120, height - 32)) {
            anchor = "top";
            y = 16;
            available = Math.max(0, height - 32);
        }
        const menuStyle = `left:${x}px;${anchor}:${y}px;max-height:${available}px`;
        if (this.state.rect !== outline) this.state.rect = outline;
        if (this.state.maskStyle !== mask) this.state.maskStyle = mask;
        if (this.state.menuStyle !== menuStyle) this.state.menuStyle = menuStyle;
    }

    positionOverflow(rect) {
        const visible = rect.visible || rect;
        const clipped = visible.top > Math.max(0, rect.top) + 1 || visible.left > Math.max(0, rect.left) + 1 || visible.right < Math.min(window.innerWidth, rect.right) - 1 || visible.bottom < Math.min(window.innerHeight, rect.bottom) - 1;
        if (!clipped) {
            this.state.overflowStyle = "";
            return;
        }
        const width = rect.right - rect.left;
        const height = rect.bottom - rect.top;
        const target = this.props.sources[0];
        const box = target.getBoundingClientRect();
        if (width <= 0 || height <= 0 || box.width <= 0 || box.height <= 0) return;
        const left = Math.max(0, visible.left - rect.left);
        const top = Math.max(0, visible.top - rect.top);
        const right = Math.min(width, visible.right - rect.left);
        const bottom = Math.min(height, visible.bottom - rect.top);
        const hole = right > left && bottom > top ? ` M${left} ${top}H${right}V${bottom}H${left}Z` : "";
        this.state.overflowStyle = `left:${rect.left}px;top:${rect.top}px;width:${width}px;height:${height}px;clip-path:path(evenodd,"M0 0H${width}V${height}H0Z${hole}")`;
        this.state.overflowFrameStyle = `width:${box.width}px;height:${box.height}px;transform:scale(${width / box.width},${height / box.height})`;
        if (!this.snapshotDirty) return;
        const copy = target.cloneNode(true);
        const view = target.ownerDocument.defaultView;
        const properties = /^(background|border|padding|margin|font|text|line-height|letter-spacing|word|white-space|color|display|position|top|right|bottom|left|inset|width|height|min-|max-|box-sizing|box-shadow|opacity|overflow|flex|grid|gap|align|justify|object|vertical-align|transform|aspect-ratio|direction|writing-mode|visibility|z-index)/;
        const originals = [target, ...target.querySelectorAll("*")];
        const copies = [copy, ...copy.querySelectorAll("*")];
        for (let index = 0; index < originals.length; index++) {
            const style = view.getComputedStyle(originals[index]);
            copies[index].style.cssText = [...style].filter((name) => properties.test(name)).map((name) => `${name}:${style.getPropertyValue(name)}`).join(";");
            for (const attribute of [...copies[index].attributes]) {
                if (/^on/i.test(attribute.name)) copies[index].removeAttribute(attribute.name);
            }
        }
        for (const node of copy.querySelectorAll("script,iframe,object,embed,video,audio")) node.remove();
        copy.style.setProperty("position", "relative", "important");
        copy.style.setProperty("inset", "auto", "important");
        copy.style.setProperty("margin", "0", "important");
        copy.style.setProperty("transform", "none", "important");
        copy.style.setProperty("box-sizing", "border-box", "important");
        copy.style.setProperty("width", `${box.width}px`, "important");
        copy.style.setProperty("height", `${box.height}px`, "important");
        const doc = target.ownerDocument;
        const page = doc.implementation.createHTMLDocument("");
        const base = page.createElement("base");
        base.href = doc.baseURI;
        page.head.append(base);
        for (const sheet of doc.head.querySelectorAll('link[rel="stylesheet"],style')) page.head.append(sheet.cloneNode(true));
        const reset = page.createElement("style");
        reset.textContent = "html,body{margin:0!important;padding:0!important;overflow:hidden!important;background:transparent!important}*,*::before,*::after{animation:none!important;transition:none!important;pointer-events:none!important}";
        page.head.append(reset);
        page.documentElement.dir = view.getComputedStyle(target).direction;
        page.body.append(copy);
        this.state.overflowContent = "<!DOCTYPE html>" + page.documentElement.outerHTML;
        this.snapshotDirty = false;
    }

    selectIcon(key) {
        if (this.state.saving || !this.icons.some((icon) => icon.key === key)) return;
        this.state.icon = key;
        this.state.changed = key !== this.props.value || this.state.colorChanged;
        this.props.preview(this.value);
    }

    selectColor(color) {
        if (this.state.saving) return;
        const hex = color.hex?.slice(0, 7);
        if (!/^#[\da-f]{6}$/i.test(hex || "")) return;
        this.state.color = hex;
        this.state.colorChanged = !this.props.icon || hex.toLowerCase() !== this.props.color.toLowerCase();
        this.state.changed = !this.props.icon || this.state.colorChanged || this.state.icon !== this.props.value;
        if (this.props.design) this.previewDesign();
        else if (!this.linkError) this.props.preview(this.value);
    }

    get value() {
        return this.props.icon ? { icon: this.state.icon, ...(this.state.colorChanged ? { color: this.state.color } : {}) } : this.props.text ? { ...(this.state.textChanged ? { text: this.state.text } : {}), ...(this.state.colorChanged ? { color: this.state.color } : {}), ...(this.state.fontChanged ? { font: this.state.font } : {}), ...(this.state.hrefChanged ? { href: this.state.href.trim() } : {}) } : this.state.color;
    }

    get linkError() {
        return this.props.text && !isSafeTextLink((this.state.href || "").trim()) ? _t("Use an HTTPS link or an allowed site path.") : "";
    }

    editLink(event) {
        if (this.state.saving || event.isComposing) return;
        this.state.href = event.target.value;
        this.state.hrefChanged = this.state.href.trim() !== (this.props.href || "");
        this.state.changed = this.state.textChanged || this.state.colorChanged || this.state.fontChanged || this.state.hrefChanged;
        if (!this.linkError) this.props.preview(this.value);
    }

    editText(event) {
        if (this.state.saving || event.isComposing) return;
        this.state.text = event.target.value;
        this.state.textChanged = this.state.text !== this.props.value;
        this.state.changed = this.state.textChanged || this.state.colorChanged || this.state.fontChanged || this.state.hrefChanged;
        if (!this.linkError) this.props.preview(this.value);
    }

    async onKeydown(event) {
        if (!(this.props.text || this.props.icon) || event.isComposing || !(event.ctrlKey || event.metaKey)) return;
        if (["z", "y"].includes(event.key.toLowerCase())) event.stopPropagation();
        if (event.key.toLowerCase() !== "s") return;
        event.preventDefault();
        event.stopPropagation();
        if (this.state.saving || this.linkError) return;
        if (this.state.changed) await this.apply();
        else this.props.close();
        await this.props.save?.();
    }

    selectFont(event) {
        if (this.state.saving) return;
        const font = event.target.value;
        if (font && !Object.hasOwn(FONT_FAMILIES, font)) return;
        this.state.font = font;
        this.state.fontChanged = true;
        this.state.changed = true;
        if (!this.linkError) this.props.preview(this.value);
    }

    get designPatch() {
        return {
            backgroundImage: this.state.backgroundImageChanged ? this.state.backgroundImage : null,
            color: this.state.colorChanged ? this.state.color : null,
            size: this.state.geometryChanged ? { width: this.state.sectionWidth, height: this.state.sectionHeight } : null,
            gallery: this.props.design.gallery && this.state.imagesChanged ? { key: this.props.design.gallery.key, images: this.state.images.map(({ key, src, alt }) => ({ key, src, alt })) } : null,
            images: !this.props.design.gallery && this.state.imagesChanged ? Object.fromEntries(this.state.images.filter((image, index) => image.src !== this.props.design.images[index].src).map((image) => [image.key, image.src])) : null,
        };
    }

    previewDesign() {
        this.state.geometryChanged = this.state.sectionWidth !== this.props.design.size.width || this.state.sectionHeight !== this.props.design.size.height;
        this.state.imagesChanged = this.props.design.gallery
            ? JSON.stringify(this.state.images.map(({ key, src, alt }) => ({ key, src, alt }))) !== JSON.stringify(this.props.design.images.map(({ key, src, alt }) => ({ key, src, alt })))
            : this.state.images.some((image, index) => image.src !== this.props.design.images[index].src);
        this.state.backgroundImageChanged = this.state.backgroundImage !== (this.props.design.backgroundImage || "");
        this.state.changed = this.state.geometryChanged || this.state.imagesChanged || this.state.colorChanged || this.state.backgroundImageChanged;
        this.props.previewDesign(this.designPatch);
        if (this.state.activeImage) this.props.selectImage?.(this.state.activeImage);
        this.position();
    }

    sizeInputInvalid(field) {
        const value = this.state.sizeInputs[field];
        const number = Number(value);
        return !/^\d+$/.test(value) || !Number.isSafeInteger(number) || number < (field === "sectionWidth" ? 1 : 0) || number > (field === "sectionWidth" ? 100 : 1600);
    }

    get invalidSizeInputs() {
        return !!this.props.design && (this.sizeInputInvalid("sectionWidth") || this.sizeInputInvalid("sectionHeight"));
    }

    editSizeInput(field, event) {
        if (this.state.saving || this.state.imageBusy) return;
        this.state.sizeInputs[field] = event.target.value;
        if (event.isComposing || this.sizeInputInvalid(field)) return;
        this.editSize(field, Number(event.target.value), true);
    }

    editSize(field, value, preserveInput = false) {
        if (this.state.saving || this.state.imageBusy || !Number.isFinite(Number(value))) return;
        const number = Math.round(Number(value));
        this.state[field] = field === "sectionWidth" ? Math.max(1, Math.min(100, number)) : Math.max(0, Math.min(1600, number));
        if (!preserveInput) this.state.sizeInputs[field] = String(this.state[field]);
        this.previewDesign();
    }

    resetSize() {
        if (this.state.saving || this.state.imageBusy) return;
        this.state.sectionWidth = 100;
        this.state.sectionHeight = 0;
        this.state.sizeInputs = { sectionWidth: "100", sectionHeight: "0" };
        this.previewDesign();
    }

    startResize(axis, event) {
        if (this.state.saving || this.state.imageBusy || event.button !== 0) return;
        event.preventDefault();
        event.stopPropagation();
        this.cancelResize();
        const bounds = this.props.layoutBounds();
        if (!bounds?.width || !bounds?.height) return;
        const start = axis === "height" ? event.clientY : event.clientX;
        const initial = axis === "height" ? bounds.cssHeight || this.props.design.renderHeight : this.state.sectionWidth;
        const ratio = axis === "height" ? initial / bounds.height : 2 * initial / bounds.width;
        const node = event.currentTarget;
        const move = (ev) => {
            if (ev.pointerId !== event.pointerId) return;
            const delta = (axis === "height" ? ev.clientY : ev.clientX) - start;
            const value = initial + delta * ratio;
            this.editSize(axis === "height" ? "sectionHeight" : "sectionWidth", axis === "height" ? Math.max(1, value) : value);
        };
        const finish = (ev) => { if (ev.pointerId === event.pointerId) this.cancelResize(); };
        node.setPointerCapture(event.pointerId);
        node.addEventListener("pointermove", move);
        node.addEventListener("pointerup", finish);
        node.addEventListener("pointercancel", finish);
        node.addEventListener("lostpointercapture", finish);
        this.resizeCleanup = () => {
            node.removeEventListener("pointermove", move);
            node.removeEventListener("pointerup", finish);
            node.removeEventListener("pointercancel", finish);
            node.removeEventListener("lostpointercapture", finish);
            if (node.hasPointerCapture(event.pointerId)) node.releasePointerCapture(event.pointerId);
        };
    }

    cancelResize() {
        const cleanup = this.resizeCleanup;
        this.resizeCleanup = null;
        cleanup?.();
    }

    resizeKeydown(axis, event) {
        const direction = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
        if (!direction) return;
        event.preventDefault();
        event.stopPropagation();
        const value = (axis === "height" ? this.state.sectionHeight || this.props.layoutBounds().cssHeight || this.props.design.renderHeight : this.state.sectionWidth) + direction * (event.shiftKey ? 10 : 1);
        this.editSize(axis === "height" ? "sectionHeight" : "sectionWidth", axis === "height" ? Math.max(1, value) : value);
    }

    selectImage(key) {
        if (this.state.saving || this.state.imageBusy) return;
        this.state.activeImage = key;
        this.props.selectImage?.(key);
    }

    renameImage(key, event) {
        if (!this.props.design.gallery || this.state.saving || this.state.imageBusy || event.isComposing) return;
        const image = this.state.images.find((item) => item.key === key);
        if (!image) return;
        image.alt = event.target.value.slice(0, 512);
        this.previewDesign();
    }

    async addImage() {
        if (!this.props.design.gallery || this.state.saving || this.state.imageBusy || this.state.images.length >= this.props.design.gallery.limit) return;
        this.state.imageBusy = true;
        try {
            const source = await this.props.pickImage(null);
            if (this.destroyed || !source) return;
            const bytes = crypto.getRandomValues(new Uint8Array(12));
            const key = "image_" + [...bytes].map((value) => value.toString(16).padStart(2, "0")).join("");
            this.state.images.push({ key, src: source, alt: "", added: true });
            this.state.activeImage = key;
            this.state.imagesOpen = true;
            this.previewDesign();
        } finally {
            if (!this.destroyed) this.state.imageBusy = false;
        }
    }

    async removeImage(key) {
        if (!this.props.design.gallery || this.state.saving || this.state.imageBusy) return;
        this.state.imageBusy = true;
        try {
            const node = this.menu.el?.querySelector(`[data-image-key="${CSS.escape(key)}"]`);
            if (node?.animate && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
                const animation = node.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-6px)" }], { duration: 150, easing: "ease-out" });
                this.imageAnimations.add(animation);
                await animation.finished.catch(() => {});
                this.imageAnimations.delete(animation);
            }
            if (this.destroyed) return;
            this.state.images = this.state.images.filter((image) => image.key !== key);
            if (this.state.activeImage === key) this.state.activeImage = this.state.images[0]?.key || null;
            this.previewDesign();
        } finally {
            if (!this.destroyed) this.state.imageBusy = false;
        }
    }

    async replaceBackgroundImage() {
        if (this.state.saving || this.state.imageBusy || this.props.design?.backgroundImage === undefined) return;
        this.state.imageBusy = true;
        try {
            const source = await this.props.pickImage("background");
            if (this.destroyed || !source) return;
            this.state.backgroundImage = source;
            this.previewDesign();
        } finally {
            if (!this.destroyed) this.state.imageBusy = false;
        }
    }

    removeBackgroundImage() {
        if (this.state.saving || this.state.imageBusy) return;
        this.state.backgroundImage = "";
        this.previewDesign();
    }

    async replaceImage(key) {
        if (this.state.saving || this.state.imageBusy) return;
        this.state.imageBusy = true;
        try {
            const source = await this.props.pickImage(key);
            if (this.destroyed || !source) return;
            const image = this.state.images.find((item) => item.key === key);
            if (image) { image.src = source; this.state.activeImage = key; this.previewDesign(); }
        } finally {
            if (!this.destroyed) this.state.imageBusy = false;
        }
    }

    async apply() {
        if (!this.state.changed || this.state.saving || this.state.imageBusy || this.linkError || this.invalidSizeInputs) return;
        this.state.saving = true;
        try {
            this.props.restore();
            if (!this.props.design) await this.props.apply(this.value);
            if (this.props.design && (this.state.geometryChanged || this.state.imagesChanged || this.state.colorChanged || this.state.backgroundImageChanged)) await this.props.applyDesign(this.designPatch);
            this.committed = true;
            if (!this.destroyed) this.props.close();
        } finally {
            if (!this.destroyed) this.state.saving = false;
        }
    }
}
