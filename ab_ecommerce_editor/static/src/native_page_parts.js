import { _t } from "@web/core/l10n/translation";

export function nativeFieldValue(field, content, root, language) {
    if (content?.[field.key] != null) return content[field.key];
    const key = CSS.escape(field.key);
    if (field.kind === "url") return root?.querySelector(`[data-ae-url="${key}"]`)?.getAttribute("href") ?? field.placeholder ?? "";
    return root?.querySelector(`[data-ae-field="${key}"]`)?.textContent.replace(/\s+/g, " ").trim() ?? field.defaults?.[language] ?? field.label ?? "";
}

export async function loadNativePage(record, language) {
    const url = `/editor/preview/${record.id}?lang=${language}&ae_source=1&v=${encodeURIComponent(record.draft_token || "")}`;
    const response = await fetch(url, { credentials: "same-origin", cache: "no-store" });
    if (!response.ok || new URL(response.url).origin !== window.location.origin) throw new Error(_t("Page sections could not be loaded."));
    const doc = new DOMParser().parseFromString(await response.text(), "text/html");
    const catalog = JSON.parse(doc.getElementById("ae-native-catalog")?.textContent || "null");
    if (catalog?.document_id !== record.id || !Array.isArray(catalog.parts)) throw new Error(_t("Page sections could not be loaded."));
    return { catalog, head: [...doc.head.querySelectorAll('link[rel="stylesheet"], style')].map((node) => node.outerHTML).join(""), bodyClass: doc.body.className, base: response.url };
}

export function nativeSectionDocument(source, type, documentId, language, width) {
    const part = source.catalog.parts.find((item) => item.type === type);
    if (!part) return "";
    const doc = document.implementation.createHTMLDocument("");
    doc.documentElement.dir = language === "ar_001" ? "rtl" : "ltr";
    doc.documentElement.lang = language.replace("_", "-");
    const base = doc.createElement("base");
    base.href = source.base;
    doc.head.append(base);
    doc.head.insertAdjacentHTML("beforeend", source.head);
    const reset = doc.createElement("style");
    reset.textContent = `html,body{margin:0!important;padding:0!important;min-height:0!important;overflow:hidden!important}body{width:${width}px!important;position:absolute!important;left:0!important;top:0!important}[data-ae-preview-shell]{display:block!important;position:static!important;margin:0!important;padding:0!important;width:100%!important;max-width:none!important;min-height:0!important}[data-ae-native-type]{display:block!important;position:static!important;width:100%!important;max-width:none!important;min-height:0!important}*,*::before,*::after{animation:none!important;transition:none!important}`;
    doc.head.append(reset);
    doc.body.className = source.bodyClass;
    const root = doc.createElement(source.catalog.root_tag);
    for (const [key, value] of Object.entries(source.catalog.root_attributes)) root.setAttribute(key, value);
    root.dataset.aePreviewShell = "";
    root.dataset.aeDocument = String(documentId);
    root.dataset.aeType = type;
    root.dataset.aeNativePage = "1";
    doc.body.append(root);
    let parent = root;
    for (const ancestor of part.ancestors) {
        const element = doc.createElement(ancestor.tag);
        for (const [key, value] of Object.entries(ancestor.attributes)) element.setAttribute(key, value);
        element.dataset.aePreviewShell = "";
        parent.append(element);
        parent = element;
    }
    parent.insertAdjacentHTML("beforeend", part.html);
    doc.querySelectorAll("script, iframe, object, embed, #ab-speed-launcher").forEach((element) => element.remove());
    for (const image of doc.querySelectorAll("img")) image.loading = "eager";
    return "<!doctype html>" + doc.documentElement.outerHTML;
}
