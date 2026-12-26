/** @odoo-module **/

export const MAX_PASTE_SIZE = 64000;
export const MAX_PASTE_ROWS = 100;
export const MAX_TRANSFER_PIECES = 2 ** 31 - 1;
const EPSILON = 1e-8;

export function parseTransferPaste(text) {
    if (text.length > MAX_PASTE_SIZE) return {error: "large"};
    text = text.replace(/^\uFEFF/, "");
    let quoted = false;
    let delimiter = ",";
    for (const char of text.replace(/^(?:[ \t]*(?:\r\n|\n|\r))+/, "")) {
        if (char === '"') quoted = !quoted;
        if (!quoted && char === "\t") {
            delimiter = "\t";
            break;
        }
        if (!quoted && (char === "\r" || char === "\n")) break;
    }
    const records = [];
    let cells = [], field = "", state = "start";
    const endCell = () => {
        cells.push(field.trim());
        field = "";
        state = "start";
    };
    for (let i = 0; i <= text.length; i++) {
        const char = text[i];
        if (state === "quoted") {
            if (char === undefined) return {error: "format"};
            if (char === '"') {
                if (text[i + 1] === '"') {
                    field += '"';
                    i++;
                } else {
                    state = "closed";
                }
            } else {
                field += char;
            }
        } else if (char === delimiter || char === undefined || char === "\n" || char === "\r") {
            endCell();
            if (char !== delimiter) {
                if (cells.some(Boolean)) records.push(cells);
                cells = [];
                if (char === "\r" && text[i + 1] === "\n") i++;
                if (records.length > MAX_PASTE_ROWS + 1) return {error: "rows"};
            }
        } else if (char === '"') {
            if (state !== "start") return {error: "format"};
            field = "";
            state = "quoted";
        } else if (state !== "closed") {
            field += char;
            if (char !== " ") state = "plain";
        } else if (char !== " ") {
            return {error: "format"};
        }
    }
    if (!records.length) return {rows: []};
    const headers = records[0].map(cell => cell.toLowerCase());
    const codes = headers.flatMap((cell, i) => cell === "code" ? [i] : []);
    const quantities = headers.flatMap((cell, i) => ["qty", "quantity"].includes(cell) ? [i] : []);
    let [codeIndex, qtyIndex] = [0, 1];
    if (codes.length && quantities.length) {
        if (codes.length !== 1 || quantities.length !== 1) return {error: "headers"};
        [codeIndex] = codes;
        [qtyIndex] = quantities;
        records.shift();
    } else if (records.some(row => row.length > 2)) {
        return {error: "headers"};
    }
    if (records.length > MAX_PASTE_ROWS) return {error: "rows"};
    return {rows: records.map((record, index) => {
        const code = record[codeIndex] || "";
        const qty = record[qtyIndex] || "";
        const numeric = qty.replace(/[٠-٩۰-۹]/g, char => String(char.charCodeAt(0) & 15)).replaceAll("٫", ".");
        const requested = /^(?:\d+(?:\.\d*)?|\.\d+)$/.test(numeric) ? Number(numeric) : 0;
        return {index, code, qty, requested, issue: !code || code.length > 120 ? "code"
            : !(requested > 0 && requested <= MAX_TRANSFER_PIECES) ? "quantity" : ""};
    })};
}

// Find the smallest whole-piece increment expressible as a whole number of the return unit.
export function returnPieceStep(factor) {
    if (!Number.isFinite(factor) || factor <= 0 || factor > MAX_TRANSFER_PIECES) return 0;
    let value = factor, last = 0, pieces = 1, lastUnits = 1, units = 0;
    for (let i = 0; i < 20; i++) {
        const digit = Math.floor(value);
        [last, pieces] = [pieces, digit * pieces + last];
        [lastUnits, units] = [units, digit * units + lastUnits];
        if (!Number.isSafeInteger(pieces) || !Number.isSafeInteger(units) || units > MAX_TRANSFER_PIECES
            || pieces > MAX_TRANSFER_PIECES) break;
        if (pieces > 0 && units > 0 && Math.abs(units * factor - pieces) <= 1e-10) return pieces;
        if (digit === value) break;
        value = 1 / (value - digit);
    }
    return 0;
}

export function expiryOrder(a, b) {
    const left = a.expiry || "9999-12-31", right = b.expiry || "9999-12-31";
    return left.localeCompare(right) || a.batch - b.batch || a.id - b.id;
}

// Each workflow supplies eligible candidates and stock limits. Track shared stock and new-line
// slots across every row, including repeated codes and distinct receipt lines for one batch.
export function planTransferPaste(rows, products, maxNewLines = Infinity) {
    const amounts = new Map(), batchUse = new Map(), productUse = new Map(), additions = new Map();
    const result = rows.map(row => {
        const product = !row.issue && products.get(row.code);
        const unit = product?.unit || "";
        let remaining = row.requested, limit = false;
        let issue = row.issue || (!product ? "missing" : product.issue);
        if (!issue) {
            for (const data of product.candidates) {
                const {id, batch, factor, capacity, step = 1, createsLine, fits} = data;
                if (!(factor > 0) || !step) continue;
                const added = amounts.get(id) || 0;
                const room = Math.min(capacity - added, (data.batchRoom ?? Infinity) - (batchUse.get(batch) || 0),
                    (product.room ?? Infinity) - (productUse.get(row.code) || 0));
                let take = Math.floor(Math.min(room, remaining * factor + EPSILON) / step) * step;
                if (take > 0 && fits && !fits(added + take)) {
                    // Return forms only accept whole quantities in the selected unit.
                    take -= step;
                    if (!fits(added + take)) continue;
                }
                if (!(take > 0)) continue;
                if (createsLine && !added && maxNewLines <= 0) {
                    limit = true;
                    continue;
                }
                if (createsLine && !added) maxNewLines--;
                amounts.set(id, added + take);
                batchUse.set(batch, (batchUse.get(batch) || 0) + take);
                productUse.set(row.code, (productUse.get(row.code) || 0) + take);
                additions.set(id, {data, pieces: added + take});
                remaining -= take / factor;
                if (remaining <= EPSILON / Math.max(1, factor)) {
                    remaining = 0;
                    break;
                }
            }
            if (remaining > 0) issue = limit ? "limit" : "short";
        }
        return {...row, unit, allocated: row.requested - remaining, remaining, issue};
    });
    const lines = [...additions.values()];
    const signature = JSON.stringify([result.map(row => [row.issue, row.unit, row.allocated]),
        lines.map(({data, pieces}) => [data.id, data.revision, pieces])]);
    return {rows: result, lines, signature};
}
