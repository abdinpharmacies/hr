/** @odoo-module **/

const PAGE_SIZE = 50;

export function pendingInventoryPage(lines, requested = 1) {
    const total = lines.length;
    const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    const page = Math.max(1, Math.min(pages, requested));
    const offset = (page - 1) * PAGE_SIZE;
    const last = Math.min(offset + PAGE_SIZE, total);
    return {page, pages, total, first: total ? offset + 1 : 0, last, lines: lines.slice(offset, last)};
}

export function writePendingInventoryPrint(doc, {title, caption, headings, lines, cells, lang, dir}) {
    const element = (name, text) => {
        const value = doc.createElement(name);
        if (text != null) {
            value.textContent = text;
        }
        return value;
    };
    const row = (tag, values) => {
        const tr = element("tr");
        for (const value of values) {
            const cell = element(tag, value);
            if (tag === "th") {
                cell.scope = "col";
            }
            tr.append(cell);
        }
        return tr;
    };
    doc.title = title;
    doc.documentElement.lang = lang;
    doc.documentElement.dir = dir;
    doc.head.append(element("style", `
        @page { size: A4 landscape; margin: 10mm; }
        body { font: 10pt sans-serif; }
        table { border-collapse: collapse; width: 100%; }
        thead { display: table-header-group; }
        tr { break-inside: avoid; }
        th, td { border: 1px solid #ccc; padding: 3px; text-align: start; white-space: pre-line; }
    `));
    const table = element("table");
    table.createTHead().append(row("th", headings));
    const body = doc.createDocumentFragment();
    for (const line of lines) {
        body.append(row("td", cells(line)));
    }
    table.createTBody().append(body);
    doc.body.replaceChildren(element("h1", title), element("p", caption), table);
}
