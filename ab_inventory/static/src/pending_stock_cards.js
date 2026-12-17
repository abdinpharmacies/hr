/** @odoo-module **/

function residualLine(line, pieces) {
    return {
        ...line,
        pieces,
        quantity: line.quantity == null || !line.pieces ? null
            : Math.round(line.quantity * pieces / line.pieces * 1e8) / 1e8,
    };
}

function quantize(pieces) {
    return Math.round(pieces * 1e6) / 1e6;
}

/** Keep document actions intact while grouping display rows by inventory header. */
export function pendingStockCards(overview, receipts) {
    const cards = new Map();
    const byRef = new Map();
    const quantities = new Map();
    const add = (key, reference) => {
        if (!cards.has(key)) {
            cards.set(key, {key, reference, receipts: [], lines: []});
        }
        return cards.get(key);
    };
    const forHeader = (headerId, reference) => add(`inventory:${headerId || 0}`, reference);

    for (const row of overview) {
        const card = forHeader(row.header_id, row.reference);
        quantities.set(card.key, new Map(row.lines.map((line) => [line.batch_id, {
            line, remaining: line.pieces,
        }])));
        if (row.header_id && row.reference) {
            // A reference shared by different headers cannot identify a document.
            byRef.set(row.reference, byRef.has(row.reference) ? false : card);
        }
    }
    for (const receipt of receipts) {
        const identified = [...new Set(receipt.references.map((ref) => byRef.get(ref)).filter(Boolean))];
        const card = receipt.headerId ? forHeader(receipt.headerId, receipt.reference)
            : identified.length === 1 ? identified[0]
                : add(`${receipt.kind}:${receipt.key}`, receipt.reference);
        const batches = quantities.get(card.key);
        card.receipts.push(receipt);
        for (const [index, line] of receipt.lines.entries()) {
            const pending = batches?.get(line.batch_id);
            const fallback = pending ? residualLine(pending.line, line.pieces) : {};
            if (pending && receipt.kind !== "standalone") {
                pending.remaining = Math.max(0, quantize(pending.remaining - line.pieces));
            }
            card.lines.push({
                ...fallback, ...line, key: `${receipt.kind}:${receipt.key}:${index}`, kind: receipt.kind,
                product_code: line.product_code || fallback.product_code,
                expiry: line.expiry || fallback.expiry,
                unit: line.unit || fallback.unit,
                quantity: line.quantity ?? fallback.quantity,
                prices: Object.keys(line.prices || {}).length ? line.prices : fallback.prices,
            });
        }
    }
    for (const card of cards.values()) {
        for (const pending of quantities.get(card.key)?.values() || []) {
            if (pending.remaining > 0) {
                card.lines.push({
                    ...residualLine(pending.line, pending.remaining), key: `inventory:${pending.line.batch_id || 0}`,
                });
            }
        }
        card.kinds = [...new Set(card.receipts.map((receipt) => receipt.kind))];
        card.mixed = card.receipts.length > 1 || (card.receipts.length && card.lines.some((line) => !line.kind));
        card.details = card.receipts.filter((receipt) => receipt.from || receipt.supplier || receipt.date || receipt.document);
    }
    return [...cards.values()];
}
