/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";

class ReturnDraftError extends Error {
    constructor(message) { super(message); this.name = "ReturnDraftError"; }
}

export function validateReturnDraft(draft) {
    if (!draft || typeof draft !== "object" || !/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(draft.token)
        || typeof draft.notes !== "string" || draft.notes.length > 4000 || typeof draft.checking !== "boolean"
        || !draft.lines || typeof draft.lines !== "object" || Array.isArray(draft.lines)
        || Object.keys(draft.lines).length > 2000) throw new ReturnDraftError(_t("Invalid return draft."));
    const lines = {};
    for (const [id, line] of Object.entries(draft.lines)) {
        if (!/^\d+(?::(?:\d+|financial))?$/.test(id) || !line || typeof line !== "object"
            || typeof line.qty_str !== "string" || line.qty_str.length > 48
            || !Number.isSafeInteger(line.uom_id) || line.uom_id <= 0) {
            throw new ReturnDraftError(_t("Invalid return draft."));
        }
        lines[id] = {qty_str: line.qty_str, uom_id: line.uom_id};
    }
    return {token: draft.token, notes: draft.notes, checking: draft.checking, lines};
}

export class ReturnDraftStorage {
    constructor(scope) {
        this.scope = scope;
        this.revision = 0;
        this.ready = false;
    }

    async open() {
        if (this.db) return this.db;
        this.db = await new Promise((resolve, reject) => {
            const request = indexedDB.open("ab_sales_return_drafts", 1);
            request.onupgradeneeded = () => request.result.createObjectStore("drafts", {keyPath: "scope"});
            request.onsuccess = () => {
                const db = request.result;
                db.onversionchange = () => { db.close(); this.db = null; };
                resolve(db);
            };
            request.onerror = () => reject(request.error);
            request.onblocked = () => reject(new ReturnDraftError(_t("Close other return windows and retry saving.")));
        });
        return this.db;
    }

    async transaction(update) {
        const db = await this.open();
        return new Promise((resolve, reject) => {
            const tx = db.transaction("drafts", "readwrite");
            const store = tx.objectStore("drafts");
            let result, failure;
            tx.oncomplete = () => resolve(result);
            tx.onabort = () => reject(failure || tx.error || new Error(_t("The return draft could not be saved in this browser.")));
            tx.onerror = () => {};
            const request = store.get(this.scope);
            request.onsuccess = () => {
                try { result = update(store, request.result); }
                catch (error) { failure = error; tx.abort(); }
            };
        });
    }

    async load() {
        const legacyKey = "ab_sales_return_draft_v1:" + this.scope;
        const raw = localStorage.getItem(legacyKey);
        const row = await this.transaction((store, current) => {
            if (current) return current;
            if (!raw) return {revision: 0, draft: null};
            let draft;
            try { draft = validateReturnDraft(JSON.parse(raw)); }
            catch { throw new ReturnDraftError(_t("The old return draft could not be read. The stored data has been kept unchanged.")); }
            const migrated = {scope: this.scope, revision: 1, draft};
            store.put(migrated);
            return migrated;
        });
        this.revision = row.revision;
        this.ready = true;
        let migrated = false;
        try { migrated = raw && row.draft && JSON.stringify(validateReturnDraft(JSON.parse(raw))) === JSON.stringify(row.draft); }
        catch {}
        if (migrated && localStorage.getItem(legacyKey) === raw) {
            try { localStorage.removeItem(legacyKey); } catch {}
        }
        return row.draft;
    }

    async save(draft) {
        if (!this.ready) throw new ReturnDraftError(_t("Retry saving before submitting this return."));
        const value = draft ? validateReturnDraft(draft) : null;
        const revision = this.revision;
        await this.transaction((store, current) => {
            if ((current?.revision || 0) !== revision) {
                throw new ReturnDraftError(_t("This draft changed in another tab. Reopen the return."));
            }
            store.put({scope: this.scope, revision: revision + 1, draft: value});
        });
        this.revision = revision + 1;
    }

    close() {
        this.db?.close();
        this.db = null;
    }
}
