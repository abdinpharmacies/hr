/** @odoo-module **/

const MAX_PIECES = 2 ** 31 - 1;
const DECIMAL = /^(?:\d+(?:\.\d*)?|\.\d+)$/;

function quantityText(value) {
    return value.trim().replace(/[٠-٩۰-۹]/g, digit => String(digit.charCodeAt(0) & 15)).replaceAll("٫", ".");
}

function roundTransferDecimal(value) {
    // Round from the typed digits, not from an imprecise binary midpoint.
    const [whole, fraction = ""] = value.split(".");
    const hundredths = Number(fraction.padEnd(2, "0").slice(0, 2));
    return Number(whole) + (hundredths + (fraction[2] >= "5" ? 1 : 0)) / 100;
}

export function normalizeTransferQuantity(value) {
    if (typeof value !== "string") return value;
    const text = quantityText(value);
    if (!DECIMAL.test(text) || !/\.\d{3}/.test(text)) return value;
    const quantity = roundTransferDecimal(text);
    return Number.isFinite(quantity) ? quantity.toFixed(2) : value;
}

export function parseTransferQuantity(value) {
    if (typeof value === "number") {
        return Number.isFinite(value) && value >= 0 ? value : null;
    }
    if (typeof value !== "string") return null;
    const expression = quantityText(value);
    if (!expression) return 0;
    const parts = expression.split("/").map(part => part.trim());
    if (parts.length > 2 || !parts.every(part => DECIMAL.test(part))) return null;
    let quantity;
    if (parts.length === 1) {
        quantity = roundTransferDecimal(parts[0]);
    } else {
        const divisor = Number(parts[1]);
        if (!Number.isFinite(divisor) || divisor <= 0) return null;
        // Keep explicit divisions precise, e.g. 1/3 of a 12-piece box is 4 pieces.
        quantity = Number(parts[0]) / divisor;
    }
    return Number.isFinite(quantity) ? quantity : null;
}

export function transferPieces(quantity, unit) {
    const amount = parseTransferQuantity(quantity);
    if (amount === null) return null;
    const pieces = amount * unit.pieces_per_unit;
    const rounded = Math.round(pieces);
    const tolerance = Math.max(1e-7, Math.abs(pieces) * Number.EPSILON * 2);
    return Number.isFinite(pieces) && (amount === 0 || rounded > 0) && rounded <= MAX_PIECES
        && Math.abs(rounded - pieces) <= tolerance ? rounded : null;
}

export function quantityInUnit(pieces, unit) {
    return pieces / unit.pieces_per_unit;
}

export function batchPlan(batches, lines, piecesFor) {
    const rows = batches.map(batch => ({...batch, capacity: batch.pieces, allocated: 0}));
    const byBatch = new Map(rows.map(row => [row.batch, row]));
    const total = lines.reduce((sum, line) => sum + piecesFor(line), 0);
    let unallocated = total;
    // Retain existing choices where possible before filling other batches in expiry order.
    for (const line of lines) {
        const row = byBatch.get(line.batch);
        if (!row) continue;
        const take = Math.min(piecesFor(line), row.capacity - row.allocated);
        row.allocated += take;
        unallocated -= take;
    }
    for (const row of rows) {
        const take = Math.min(unallocated, row.capacity - row.allocated);
        row.allocated += take;
        unallocated -= take;
    }
    return {rows, total};
}
