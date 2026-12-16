import { formatRuns, renderRichText, restoreSelection, selectionOffsets, textRuns } from "./rich_text";

export function hitsText(element, x, y) {
    const page = element.ownerDocument;
    const walker = page.createTreeWalker(element, 4);
    const range = page.createRange();
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        if (!node.textContent.trim()) continue;
        range.selectNodeContents(node);
        if ([...range.getClientRects()].some((rect) => x >= rect.left && x <= rect.right && y >= rect.top && y <= rect.bottom)) return true;
    }
    return false;
}

export class InlineTextEditor {
    constructor(callbacks) {
        this.callbacks = callbacks;
        this.session = null;
        this.destroyed = false;
    }

    start(element, context, point) {
        this.pendingHistory = null;
        if (this.destroyed || !element.isConnected || !this.callbacks.canEdit(context)) return;
        if (this.session?.element === element) return;
        this.finish();
        const page = element.ownerDocument;
        const initial = this.callbacks.value(element, context) ?? element.textContent;
        const initialFormat = this.callbacks.formatting?.(element, context) || null;
        renderRichText(element, initial, initialFormat);
        this.session = { element, context, initial, initialFormat, align: initialFormat?.align, font: initialFormat?.font, openedAt: performance.now(), changed: false, composing: false };
        const session = this.session;
        const removers = [];
        const listen = (target, name, callback, capture = false) => {
            target.addEventListener(name, callback, capture);
            removers.push(() => target.removeEventListener(name, callback, capture));
        };
        session.cleanup = () => removers.forEach((remove) => remove());
        element.setAttribute("contenteditable", "true");
        element.setAttribute("spellcheck", "true");
        element.classList.add("ab-editor-inline-active");
        if (!page.getElementById("ae-inline-text-style")) {
            const style = page.createElement("style");
            style.id = "ae-inline-text-style";
            style.textContent = ".ab-editor-inline-active{outline:2px solid #6b63f6!important;outline-offset:3px;cursor:text!important;user-select:text!important}.ab-editor-inline-active:empty{display:inline-block;min-width:1ch;min-height:1em}";
            page.head.append(style);
        }
        listen(element, "input", () => this.input());
        listen(element, "compositionstart", () => { session.composing = true; });
        listen(element, "compositionend", () => { session.composing = false; this.input(); });
        listen(element, "blur", () => queueMicrotask(() => {
            if (this.session === session && !this.callbacks.toolbarContains?.(document.activeElement) && page.activeElement !== element) this.finish();
        }));
        listen(element, "dblclick", () => { session.toolbarVisible = true; this.selectionChanged(); });
        listen(element, "click", (event) => {
            if (!context.frame || !point || performance.now() - session.openedAt > 500 || Math.hypot(event.clientX - point.x, event.clientY - point.y) > 8) return;
            const caret = page.caretRangeFromPoint?.(event.clientX, event.clientY);
            if (caret && element.contains(caret.startContainer)) {
                const before = caret.cloneRange();
                before.selectNodeContents(element);
                before.setEnd(caret.startContainer, caret.startOffset);
                const offset = before.toString().length;
                const segments = typeof Intl.Segmenter === "function"
                    ? [...new Intl.Segmenter(undefined, { granularity: "word" }).segment(element.textContent)].filter((segment) => segment.isWordLike)
                    : [...element.textContent.matchAll(/\S+/gu)].map((match) => ({ index: match.index, segment: match[0] }));
                const word = segments.find((segment) => segment.index <= offset && offset < segment.index + segment.segment.length)
                    || segments.find((segment) => segment.index < offset && offset <= segment.index + segment.segment.length);
                if (word) restoreSelection(element, { start: word.index, end: word.index + word.segment.length });
            }
            session.toolbarVisible = true;
            this.selectionChanged();
        });
        listen(page, "selectionchange", () => this.selectionChanged());
        listen(window, "scroll", () => this.callbacks.toolbar?.(session), true);
        listen(window, "resize", () => this.callbacks.toolbar?.(session));
        listen(element, "beforeinput", (event) => {
            if (event.inputType.startsWith("format") || ["insertParagraph", "insertLineBreak", "insertFromDrop"].includes(event.inputType)) event.preventDefault();
        });
        listen(element, "paste", (event) => {
            event.preventDefault();
            page.execCommand("insertText", false, (event.clipboardData?.getData("text/plain") || "").replace(/[\r\n]+/g, " ").slice(0, 4000));
            this.input();
        });
        listen(element, "drop", (event) => event.preventDefault());
        listen(element, "keyup", (event) => {
            if ([" ", "Enter"].includes(event.key)) { event.preventDefault(); event.stopPropagation(); }
        });
        listen(element, "keydown", (event) => {
            if (event.isComposing || session.composing) return;
            if (event.key === " " && element.closest("button")) {
                event.preventDefault();
                event.stopPropagation();
                page.execCommand("insertText", false, " ");
                this.input();
            } else if ((event.ctrlKey || event.metaKey) && ["b", "i", "u"].includes(event.key.toLowerCase())) {
                event.preventDefault();
                event.stopPropagation();
                this.format({ b: "bold", i: "italic", u: "underline" }[event.key.toLowerCase()]);
            } else if (event.key === "Escape" || event.key === "Enter") {
                event.preventDefault();
                event.stopPropagation();
                this.finish(event.key === "Escape");
                context.focusTarget?.focus({ preventScroll: true });
            } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
                event.preventDefault();
                event.stopPropagation();
                this.finish();
                Promise.resolve(this.callbacks.save()).catch(() => {});
            } else if ((event.ctrlKey || event.metaKey) && ["z", "y"].includes(event.key.toLowerCase())) {
                event.preventDefault();
                event.stopPropagation();
                this.finish();
                this.pendingHistory = { element, context };
                if (this.callbacks.history(event.shiftKey || event.key.toLowerCase() === "y") === false) this.resumeHistory();
            }
        });
        listen(window, "pointerdown", (event) => {
            if (!element.contains(event.target) && !this.callbacks.toolbarContains?.(event.target)) this.finish();
        }, true);
        if (context.frame) {
            listen(page, "click", (event) => {
                event.preventDefault();
                if (element.contains(event.target)) return;
                const next = event.target.closest("[data-ae-field]");
                if (next) this.start(next, { ...context, key: next.dataset.aeField }, { x: event.clientX, y: event.clientY });
                else this.finish();
            }, true);
            listen(page, "submit", (event) => event.preventDefault(), true);
            listen(page, "pointerdown", (event) => {
                if (element.contains(event.target)) return;
                event.preventDefault();
            }, true);
        }
        this.callbacks.start(session);
        element.focus({ preventScroll: true });
        const range = point && (page.caretRangeFromPoint?.(point.x, point.y));
        const selection = page.getSelection();
        if (range && element.contains(range.startContainer)) {
            selection.removeAllRanges();
            selection.addRange(range);
        } else {
            const end = page.createRange();
            end.selectNodeContents(element);
            end.collapse(false);
            selection.removeAllRanges();
            selection.addRange(end);
        }
    }

    input() {
        const session = this.session;
        if (!session || session.composing) return;
        const runs = textRuns(session.element);
        const value = runs.map((run) => run.text).join("");
        const formatting = runs.some((run) => Object.keys(run).length > 1) || session.align || session.font ? { runs, ...(session.align ? { align: session.align } : {}), ...(session.font ? { font: session.font } : {}) } : null;
        if (session.element.textContent !== value) renderRichText(session.element, value, formatting);
        const first = !session.changed;
        const keys = ["runs", "align", "font", "text", "bold", "italic", "underline", "color", "background"];
        if (first && value === session.initial && JSON.stringify(formatting, keys) === JSON.stringify(session.initialFormat, keys)) return;
        session.changed = true;
        this.callbacks.change(session, value, first, formatting);
        this.selectionChanged();
    }

    selectionChanged() {
        const session = this.session;
        if (!session) return;
        const offsets = this.callbacks.toolbarContains?.(document.activeElement) ? null : selectionOffsets(session.element);
        if (offsets) session.selection = offsets;
        if (offsets && offsets.start !== offsets.end) session.toolbarVisible = true;
        this.callbacks.toolbar?.(session);
    }

    focus() {
        const session = this.session;
        if (!session) return;
        session.element.focus({ preventScroll: true });
        if (session.selection) restoreSelection(session.element, session.selection);
    }

    format(key, value, preserveFocus = false) {
        const session = this.session;
        if (!session || !this.callbacks.canEdit(session.context) || session.composing) return;
        const toolbarActive = this.callbacks.toolbarContains?.(document.activeElement);
        const selection = (!toolbarActive && selectionOffsets(session.element)) || session.selection;
        if (key === "align") session.align = value;
        else if (!selection || selection.start === selection.end) return;
        let runs = textRuns(session.element);
        if (key !== "align") {
            if (!["bold", "italic", "underline", "color", "background"].includes(key)) return;
            if (["color", "background"].includes(key) && !/^#[\da-f]{6}$/i.test(value)) return;
            let offset = 0;
            const selected = runs.filter((run) => {
                const start = offset;
                offset += run.text.length;
                return start < selection.end && offset > selection.start;
            });
            const computed = session.element.ownerDocument.defaultView.getComputedStyle(session.element);
            const inherited = { bold: Number(computed.fontWeight) >= 600, italic: computed.fontStyle === "italic", underline: computed.textDecorationLine.includes("underline") };
            if (value === undefined) value = !selected.every((run) => run[key] ?? inherited[key]);
            runs = formatRuns(runs, selection, key, value);
        }
        renderRichText(session.element, runs.map((run) => run.text).join(""), { runs, ...(session.align ? { align: session.align } : {}), ...(session.font ? { font: session.font } : {}) });
        session.selection = selection;
        if (!preserveFocus || !toolbarActive) this.focus();
        this.input();
    }

    finish(cancel = false, notify = true) {
        this.pendingHistory = null;
        const session = this.session;
        if (!session) return;
        if (!cancel && notify) { session.composing = false; this.input(); }
        this.session = null;
        session.cleanup();
        session.element.removeAttribute("contenteditable");
        session.element.removeAttribute("spellcheck");
        session.element.classList.remove("ab-editor-inline-active");
        if (cancel) renderRichText(session.element, session.initial, session.initialFormat);
        if (notify) this.callbacks.finish(session, cancel);
    }

    isEditing(element) {
        return this.session?.element === element;
    }

    resumeHistory() {
        const pending = this.pendingHistory;
        this.pendingHistory = null;
        if (pending && this.callbacks.canResume(pending.context)) this.start(pending.element, pending.context);
    }

    destroy() {
        this.destroyed = true;
        this.finish(false, false);
    }
}
