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
        if (element.textContent !== initial) element.textContent = initial;
        this.session = { element, context, initial, changed: false, composing: false };
        const session = this.session;
        const removers = [];
        const listen = (target, name, callback, capture = false) => {
            target.addEventListener(name, callback, capture);
            removers.push(() => target.removeEventListener(name, callback, capture));
        };
        session.cleanup = () => removers.forEach((remove) => remove());
        element.setAttribute("contenteditable", "plaintext-only");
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
        listen(element, "blur", () => this.finish());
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
            if (!element.contains(event.target)) this.finish();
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
        const value = session.element.textContent.replace(/[\r\n]+/g, " ").slice(0, 4000);
        if (session.element.textContent !== value) session.element.textContent = value;
        const first = !session.changed;
        if (first && value === session.initial) return;
        session.changed = true;
        this.callbacks.change(session, value, first);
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
        if (cancel) session.element.textContent = session.initial;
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
