/** @odoo-module **/

const MAX_PIECES = 2 ** 31 - 1;

export function transferPieces(quantity, unit) {
    const pieces = Number(quantity) * unit.pieces_per_unit;
    const rounded = Math.round(pieces);
    const tolerance = Math.max(1e-7, Math.abs(pieces) * Number.EPSILON * 2);
    return Number.isFinite(pieces) && pieces >= 0 && rounded <= MAX_PIECES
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
