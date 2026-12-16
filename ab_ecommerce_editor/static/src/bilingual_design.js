const clone = (value) => JSON.parse(JSON.stringify(value));
const equal = (left, right) => JSON.stringify(left) === JSON.stringify(right);
const opposite = (value) => value.replace(/\bleft\b|\bright\b/g, (side) => side === "left" ? "right" : "left");

function mirrorStyle(style) {
    const node = document.createElement("div");
    node.setAttribute("style", style || "");
    const result = document.createElement("div");
    for (const property of node.style) {
        let value = node.style.getPropertyValue(property);
        if (["margin", "padding", "border-width", "border-color", "border-style"].includes(property)) {
            const parts = value.trim().split(/\s+/);
            if (parts.length === 4) value = [parts[0], parts[3], parts[2], parts[1]].join(" ");
        }
        if (property === "border-radius") value = value.split("/").map((radius) => {
            const corners = radius.trim().split(/\s+/);
            if (corners.length === 1) return corners[0];
            if (corners.length === 2) return [corners[1], corners[0]].join(" ");
            if (corners.length === 3) return [corners[1], corners[0], corners[1], corners[2]].join(" ");
            return [corners[1], corners[0], corners[3], corners[2]].join(" ");
        }).join(" / ");
        result.style.setProperty(opposite(property), opposite(value), node.style.getPropertyPriority(property));
    }
    return result.getAttribute("style") || "";
}

function fragment(html) {
    const template = document.createElement("template");
    template.innerHTML = html || "";
    return template;
}

function syncHtml(previous, current, translated, textTranslations = new Map()) {
    const before = fragment(previous);
    const after = fragment(current);
    const target = fragment(translated);
    const collectTranslations = (source, destination) => {
        if (source.nodeType === 3 && destination?.nodeType === 3 && source.textContent.trim()) textTranslations.set(source.textContent.trim(), destination.textContent);
        for (let index = 0; index < source.childNodes.length; index++) {
            const child = source.childNodes[index];
            const translation = destination?.childNodes[index];
            if (translation?.nodeName === child.nodeName) collectTranslations(child, translation);
        }
    };
    collectTranslations(before.content, target.content);
    const merge = (oldParent, newParent, targetParent) => {
        if (oldParent.childNodes.length && targetParent.childNodes.length && [...(newParent.children || [])].some((node) => /^(SPAN|STRONG|B|EM|I|U|S|FONT|MARK)$/.test(node.tagName) && !textTranslations.has(node.textContent.trim()))) return;
        const oldNodes = [...oldParent.childNodes];
        const targetNodes = [...targetParent.childNodes];
        const used = new Set();
        const children = [...newParent.childNodes].map((node, index) => {
            let oldIndex = oldNodes.findIndex((old, i) => !used.has(i) && old.isEqualNode(node));
            if (oldIndex < 0 && !used.has(index) && oldNodes[index]?.nodeType === node.nodeType && oldNodes[index]?.nodeName === node.nodeName) oldIndex = index;
            const old = oldNodes[oldIndex];
            const translation = targetNodes[oldIndex];
            used.add(oldIndex);
            if (node.nodeType === 3) {
                const result = translation?.nodeType === 3 ? translation.cloneNode(true) : node.cloneNode(true);
                if (!translation && textTranslations.has(node.textContent.trim())) result.textContent = textTranslations.get(node.textContent.trim());
                return result;
            }
            if (node.nodeType !== 1) return node.cloneNode(true);
            const result = translation?.nodeName === node.nodeName ? translation.cloneNode(true) : node.cloneNode(false);
            const names = new Set([...(old?.getAttributeNames?.() || []), ...node.getAttributeNames()]);
            for (const name of names) {
                if (["alt", "title", "dir", "lang", "data-name"].includes(name)) continue;
                let value = node.getAttribute(name);
                if (old?.getAttribute(name) === value) continue;
                if (value === null) result.removeAttribute(name);
                else {
                    if (name === "style") value = mirrorStyle(value);
                    if (name === "class") value = opposite(value);
                    result.setAttribute(name, value);
                }
            }
            merge(old || document.createElement("div"), node, result);
            return result;
        });
        targetParent.replaceChildren(...children);
    };
    merge(before.content, after.content, target.content);
    return target.innerHTML;
}

function patchObject(previous = {}, current = {}, translated = {}) {
    const result = clone(translated);
    for (const key of new Set([...Object.keys(previous), ...Object.keys(current)])) {
        if (equal(previous[key], current[key])) continue;
        if (!(key in current)) delete result[key];
        else result[key] = clone(current[key]);
    }
    return result;
}

function nativeFields(source, target) {
    const mappings = new Map();
    if (!source || !target) return mappings;
    const left = fragment(source.html);
    const right = fragment(target.html);
    const identity = (node) => {
        const card = node.closest(".ab-storefront-product-card, .ab-storefront-category-card");
        if (card) {
            const id = card.querySelector('input[name="product_template_id"]')?.value || card.getAttribute("href")?.match(/(?:-|\/)(\d+)\/?(?:[?#].*)?$/)?.[1];
            if (!id) return null;
            return `${id}:${node.dataset.aeCardText}`;
        }
        const path = [];
        for (let element = node; element; element = element.parentElement) path.unshift(`${element.tagName}:${[...(element.parentNode?.children || [])].indexOf(element)}`);
        return path.join("/");
    };
    const destinations = new Map([...right.content.querySelectorAll("[data-ae-field], [data-ae-background]")].map((node) => [identity(node), node]));
    for (const node of left.content.querySelectorAll("[data-ae-field], [data-ae-background]")) {
        const key = identity(node);
        const destination = key && destinations.get(key);
        if (destination?.dataset.aeField && node.dataset.aeField) mappings.set(node.dataset.aeField, { key: destination.dataset.aeField, text: destination.textContent });
        if (destination?.dataset.aeBackground && node.dataset.aeBackground) mappings.set(node.dataset.aeBackground, { key: destination.dataset.aeBackground });
    }
    return mappings;
}

function syncFormatting(previous = {}, current = {}, target, fields) {
    for (const key of new Set([...Object.keys(previous), ...Object.keys(current)])) {
        if (equal(previous[key], current[key])) continue;
        const destination = fields.get(key);
        const targetKey = destination?.key || key;
        const text = target.content?.[targetKey] ?? target[targetKey] ?? destination?.text;
        if (typeof text !== "string") continue;
        target.rich_text ||= {};
        const formatting = target.rich_text[targetKey] || { runs: [{ text }] };
        const original = clone(formatting);
        for (const property of ["align", "font", "href"]) {
            if (previous[key]?.[property] === current[key]?.[property]) continue;
            if (current[key]?.[property] === undefined) delete formatting[property];
            else formatting[property] = property === "align" ? opposite(current[key][property]) : current[key][property];
        }
        for (const property of ["bold", "italic", "underline", "color", "background"]) {
            const uniform = (value) => new Set((value?.runs || [{}]).map((run) => run[property]));
            const oldValues = uniform(previous[key]);
            const values = uniform(current[key]);
            if (values.size !== 1 || oldValues.size === 1 && [...oldValues][0] === [...values][0]) continue;
            for (const run of formatting.runs) {
                if ([...values][0] === undefined) delete run[property];
                else run[property] = [...values][0];
            }
        }
        if (equal(original, formatting)) continue;
        target.rich_text[targetKey] = formatting;
        if (destination) {
            target.content ||= {};
            target.content[targetKey] = text;
        }
    }
}

export function synchronizeDesign(previous, draft, language, sources = {}, homeFields = []) {
    const sourceKey = language === "ar_001" ? "blocks_ar" : "blocks_en";
    const targetKey = language === "ar_001" ? "blocks_en" : "blocks_ar";
    const otherLanguage = language === "ar_001" ? "en_US" : "ar_001";
    if (equal(previous[sourceKey], draft[sourceKey])) return;
    const before = previous[sourceKey]?.length ? previous[sourceKey] : previous.kind !== "homepage" ? previous[targetKey] || [] : [];
    const current = draft[sourceKey] || [];
    if (equal(before, current)) return;
    const translations = draft[targetKey]?.length ? draft[targetKey] : draft.kind !== "homepage" ? clone(before) : [];
    const match = (items, block) => items.find((item) => item.id === block.id) || (items.filter((item) => item.type === block.type).length === 1 && before.filter((item) => item.type === block.type).length === 1 ? items.find((item) => item.type === block.type) : undefined);
    const paired = new Set();
    const synchronized = current.map((block) => {
        const old = before.find((item) => item.id === block.id);
        const target = old ? match(translations, old) : translations.find((item) => item.id === block.id);
        if (target) paired.add(target.id);
        const result = clone(target || block);
        result.id = block.id;
        if (!old && target) return result;
        if (old && target && equal(old, block)) return result;
        const source = sources[language]?.catalog.parts.find((part) => part.type === block.type);
        const destination = sources[otherLanguage]?.catalog.parts.find((part) => part.type === block.type);
        const fields = nativeFields(source, destination);
        for (const field of homeFields.find((section) => section.type === block.type)?.fields || []) {
            if (field.kind === "text" && typeof field.defaults?.[otherLanguage] === "string") fields.set(field.key, { key: field.key, text: field.defaults[otherLanguage] });
        }
        for (const property of ["style", "design"]) {
            if (equal(old?.[property], block[property])) continue;
            result[property] = patchObject(old?.[property], block[property], target?.[property]);
        }
        if (!equal(old?.style?.backgrounds, block.style?.backgrounds)) {
            const backgrounds = { ...target?.style?.backgrounds };
            for (const key of new Set([...Object.keys(old?.style?.backgrounds || {}), ...Object.keys(block.style?.backgrounds || {})])) {
                if (old?.style?.backgrounds?.[key] === block.style?.backgrounds?.[key]) continue;
                const targetKey = fields.get(key)?.key || key;
                if (block.style?.backgrounds?.[key] === undefined) delete backgrounds[targetKey];
                else backgrounds[targetKey] = block.style.backgrounds[key];
            }
            result.style.backgrounds = backgrounds;
        }
        for (const property of ["active", "template_id"]) {
            if (old?.[property] === block[property]) continue;
            if (block[property] === undefined) delete result[property];
            else result[property] = block[property];
        }
        if (block.type === "product_section") {
            result.type = block.type;
            const editorial = new Set(["title", "label", "banner_title"]);
            const structural = (config = {}) => Object.fromEntries(Object.entries(config).filter(([key]) => !editorial.has(key)));
            result.config = { ...result.config, ...patchObject(structural(old?.config), structural(block.config), structural(target?.config)) };
            for (const key of ["source", "components", "group", "label"]) delete result[key];
        }
        if (block.html !== old?.html) {
            result.type = block.type;
            const textTranslations = new Map(["title", "body", "label"].filter((key) => old?.[key] && target?.[key]).map((key) => [old[key], target[key]]));
            result.html = syncHtml(old?.html, block.html, target?.html, textTranslations);
            for (const key of Object.keys(result)) if (!["id", "type", "html", "style", "active"].includes(key)) delete result[key];
        }
        if (!equal(old?.rich_text, block.rich_text)) syncFormatting(old?.rich_text, block.rich_text, result, fields);
        return result;
    });
    const removed = before.filter((block) => !current.some((item) => item.id === block.id));
    const deleted = new Set(removed.map((block) => match(translations, block)?.id));
    draft[targetKey] = [...synchronized, ...translations.filter((block) => !paired.has(block.id) && !deleted.has(block.id))];
}
