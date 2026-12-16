export const FONT_FAMILIES = {
    system: "system-ui, sans-serif",
    arabic: "Abdin Editor Arabic, sans-serif",
    monospace: "monospace",
    georgia: "Georgia, serif",
};

const properties = {
    bold: ["fontWeight", "bold", "normal"],
    italic: ["fontStyle", "italic", "normal"],
    underline: ["textDecoration", "underline", "none"],
    color: ["color"],
    background: ["backgroundColor"],
};

const originalLinks = new WeakMap();

export function isSafeTextLink(value) {
    if (typeof value !== "string" || value.length > 2048 || /[\\\x00-\x1f]/.test(value)) return false;
    if (!value || /^#[\w-]*$/.test(value)) return true;
    if (value.startsWith("/") && !value.startsWith("//")) return true;
    try {
        const url = new URL(value);
        return url.protocol === "https:" && !!url.hostname && !url.username && !url.password;
    } catch { return false; }
}

export function applyTextLink(element, href) {
    if (href !== undefined && !isSafeTextLink(href)) return;
    const anchor = element.closest("a");
    if (anchor) {
        if (href === undefined) {
            if (!originalLinks.has(anchor)) return;
            const previous = originalLinks.get(anchor);
            if (previous === null) anchor.removeAttribute("href");
            else anchor.setAttribute("href", previous);
            originalLinks.delete(anchor);
        } else {
            if (!originalLinks.has(anchor)) originalLinks.set(anchor, anchor.getAttribute("href"));
            if (href) anchor.setAttribute("href", href);
            else anchor.removeAttribute("href");
        }
    } else if (href) {
        for (const previous of element.querySelectorAll("a")) previous.replaceWith(...previous.childNodes);
        const link = element.ownerDocument.createElement("a");
        link.setAttribute("href", href);
        link.style.color = "inherit";
        link.append(...element.childNodes);
        element.append(link);
    } else if (href === "") {
        for (const link of element.querySelectorAll("a")) link.replaceWith(...link.childNodes);
    }
}

export function renderRichText(element, text, formatting) {
    if (!formatting || formatting.runs.map((run) => run.text).join("") !== text) {
        element.textContent = text;
        applyTextLink(element, undefined);
        return;
    }
    const fragment = element.ownerDocument.createDocumentFragment();
    for (const run of formatting.runs) {
        const span = element.ownerDocument.createElement("span");
        span.textContent = run.text;
        for (const [key, [property, enabled, disabled]] of Object.entries(properties)) {
            if (key in run) span.style[property] = enabled ? run[key] ? enabled : disabled : /^#[\da-f]{6}$/i.test(run[key]) ? run[key] : "";
        }
        if (typeof run.fontFamily === "string") span.style.fontFamily = run.fontFamily;
        fragment.append(span);
    }
    const font = Object.hasOwn(FONT_FAMILIES, formatting.font) ? FONT_FAMILIES[formatting.font] : null;
    if (formatting.align || font) {
        const wrapper = element.ownerDocument.createElement("span");
        if (formatting.align) {
            wrapper.style.display = "block";
            wrapper.style.textAlign = formatting.align;
        }
        if (font) wrapper.style.fontFamily = font;
        wrapper.append(fragment);
        element.replaceChildren(wrapper);
    } else element.replaceChildren(fragment);
    applyTextLink(element, formatting.href);
}

function hexColor(value) {
    if (/^#[\da-f]{6}$/i.test(value)) return value;
    const rgb = value.match(/^rgb\((\d+),\s*(\d+),\s*(\d+)\)$/);
    return rgb ? "#" + rgb.slice(1).map((part) => Number(part).toString(16).padStart(2, "0")).join("") : null;
}

export function textRuns(element, captureFonts = false) {
    const runs = [];
    let remaining = 4000;
    const visit = (node, inherited) => {
        if (node.nodeType === 3) {
            const text = node.textContent.replace(/[\r\n]+/g, " ").slice(0, remaining);
            remaining -= text.length;
            if (!text) return;
            const previous = runs.at(-1);
            if (previous && JSON.stringify({ ...previous, text: "" }) === JSON.stringify({ ...inherited, text: "" })) previous.text += text;
            else runs.push({ ...inherited, text });
            return;
        }
        const style = { ...inherited };
        if (node !== element && node.nodeType === 1) {
            if (captureFonts && node.style.fontFamily) style.fontFamily = node.style.fontFamily;
            if (["B", "STRONG"].includes(node.tagName)) style.bold = true;
            if (["I", "EM"].includes(node.tagName)) style.italic = true;
            if (node.tagName === "U") style.underline = true;
            for (const [key, [property, enabled]] of Object.entries(properties)) {
                const value = node.style[property];
                if (!value) continue;
                if (enabled) style[key] = value.includes(enabled) || key === "bold" && Number(value) >= 600;
                else if (hexColor(value)) style[key] = hexColor(value);
            }
        }
        for (const child of node.childNodes) visit(child, style);
    };
    visit(element, {});
    return runs;
}

export function selectionOffsets(element) {
    const selection = element.ownerDocument.getSelection();
    if (!selection.rangeCount) return null;
    const range = selection.getRangeAt(0);
    if (!element.contains(range.startContainer) || !element.contains(range.endContainer)) return null;
    const before = range.cloneRange();
    before.selectNodeContents(element);
    before.setEnd(range.startContainer, range.startOffset);
    return { start: before.toString().length, end: before.toString().length + range.toString().length };
}

export function restoreSelection(element, offsets) {
    const page = element.ownerDocument;
    const walker = page.createTreeWalker(element, 4);
    const range = page.createRange();
    let offset = 0;
    let started = false;
    while (walker.nextNode()) {
        const node = walker.currentNode;
        const end = offset + node.textContent.length;
        if (!started && offsets.start <= end) {
            range.setStart(node, Math.max(0, offsets.start - offset));
            started = true;
        }
        if (started && offsets.end <= end) {
            range.setEnd(node, Math.max(0, offsets.end - offset));
            page.getSelection().removeAllRanges();
            page.getSelection().addRange(range);
            return;
        }
        offset = end;
    }
}

export function formatRuns(runs, offsets, key, value) {
    let offset = 0;
    return runs.flatMap((run) => {
        const start = offset;
        offset += run.text.length;
        const from = Math.max(0, offsets.start - start);
        const to = Math.min(run.text.length, offsets.end - start);
        if (from >= to) return [run];
        return [
            { ...run, text: run.text.slice(0, from) },
            { ...run, [key]: value, text: run.text.slice(from, to) },
            { ...run, text: run.text.slice(to) },
        ].filter((part) => part.text);
    });
}

export function replaceFormattedText(formatting, text) {
    const previousText = formatting.runs.map((run) => run.text).join("");
    if (previousText === text) return formatting;
    const previous = Array.from(previousText), next = Array.from(text);
    let start = 0, suffix = 0;
    while (start < Math.min(previous.length, next.length) && previous[start] === next[start]) start++;
    while (suffix < Math.min(previous.length, next.length) - start && previous[previous.length - suffix - 1] === next[next.length - suffix - 1]) suffix++;
    const slice = (from, to) => {
        let offset = 0;
        return formatting.runs.flatMap((run) => {
            const begin = offset;
            const characters = Array.from(run.text);
            offset += characters.length;
            const value = characters.slice(Math.max(0, from - begin), Math.max(0, Math.min(characters.length, to - begin))).join("");
            return value ? [{ ...run, text: value }] : [];
        });
    };
    const before = slice(0, start), after = slice(previous.length - suffix, previous.length);
    let offset = 0;
    const replaced = previous.length - suffix > start && formatting.runs.find((run) => { offset += Array.from(run.text).length; return offset > start; });
    const inserted = { ...(replaced || before.at(-1) || after[0] || formatting.runs[0] || {}), text: next.slice(start, next.length - suffix).join("") };
    const runs = [...before, ...(inserted.text || !text ? [inserted] : []), ...after].reduce((result, run) => {
        const last = result.at(-1);
        if (last && JSON.stringify({ ...last, text: "" }) === JSON.stringify({ ...run, text: "" })) last.text += run.text;
        else result.push({ ...run });
        return result;
    }, []);
    return { ...formatting, runs };
}

export function reconcileRichText(draft) {
    for (const block of [...(draft.blocks_en || []), ...(draft.blocks_ar || [])]) {
        for (const [key, formatting] of Object.entries(block.rich_text || {})) {
            const text = block.content?.[key] ?? block[key];
            if (text === undefined) delete block.rich_text[key];
            else block.rich_text[key] = replaceFormattedText(formatting, text);
        }
        if (block.rich_text && !Object.keys(block.rich_text).length) delete block.rich_text;
    }
}
