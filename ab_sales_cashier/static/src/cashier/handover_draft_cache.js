/** @odoo-module **/

export class HandoverDraftCache {
    constructor(storage, {database, user, employee, store}) {
        this.storage = storage;
        this.key = `ab_sales_cashier_handover_v1:${JSON.stringify([database, user, employee, store])}`;
    }

    read() {
        try {
            const draft = JSON.parse(this.storage.getItem(this.key));
            if (typeof draft?.reference === "string" && typeof draft.cutoff === "string"
                && typeof draft.notes === "string" && typeof draft.submitting === "boolean"
                && draft.declarations && typeof draft.declarations === "object" && !Array.isArray(draft.declarations)) {
                return draft;
            }
        } catch {
            // Storage can be disabled, full, or contain an obsolete value.
        }
        return null;
    }

    save(prepared, declarations, notes, submitting) {
        const draft = {reference: prepared.reference, cutoff: prepared.cutoff, declarations, notes, submitting};
        this.storage.setItem(this.key, JSON.stringify(draft));
        return draft;
    }

    remove(draft) {
        try {
            if (draft && this.storage.getItem(this.key) === JSON.stringify(draft)) {
                this.storage.removeItem(this.key);
            }
        } catch {
            // Do not hide a committed receipt because browser cleanup failed.
        }
    }

    restore(prepared, draft) {
        if (!draft || prepared.state !== "prepared" || draft.reference !== prepared.reference
            || draft.cutoff !== prepared.cutoff) {
            return prepared;
        }
        return {
            ...prepared,
            notes: draft.notes,
            lines: prepared.lines.map(line => {
                const cached = draft.declarations[line.wallet];
                return {
                    ...line,
                    amount: typeof cached?.amount === "string" ? cached.amount : "",
                    transfers: (Array.isArray(cached?.transfers) ? cached.transfers : []).filter(transfer =>
                        typeof transfer?.wallet === "string" && typeof transfer.amount === "string"
                        && typeof transfer.purpose === "string"),
                };
            }),
        };
    }
}
