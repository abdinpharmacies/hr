/** @odoo-module **/
import { _t } from "@web/core/l10n/translation";

export class StocktakingDraftStorage {
    constructor(database, userId, storeId, factory) {
        this.scope = JSON.stringify([database, userId, storeId]);
        try { this.factory = arguments.length >= 4 ? factory : globalThis.indexedDB; }
        catch { this.factory = null; }
    }

    async open() {
        if (this.db) return this.db;
        if (this.opening) return this.opening;
        if (!this.factory) throw new Error(_t("IndexedDB is unavailable. Stocktaking changes cannot be saved in this browser."));
        this.opening = new Promise((resolve, reject) => {
            let failed = false;
            const request = this.factory.open("ab_inventory_stocktaking_drafts", 1);
            request.onupgradeneeded = () => {
                const store = request.result.createObjectStore("drafts", { keyPath: ["scope", "key"] });
                store.createIndex("scope", "scope");
            };
            request.onsuccess = () => {
                const db = request.result;
                if (failed) { db.close(); return; }
                this.db = db;
                db.onversionchange = () => this.close();
                resolve(db);
            };
            request.onerror = () => {
                failed = true;
                reject(new Error(_t("The stocktaking draft database could not be opened.")));
            };
            request.onblocked = () => {
                failed = true;
                reject(new Error(_t("Close other stocktaking windows and retry opening local drafts.")));
            };
        });
        try {
            return await this.opening;
        } catch (error) {
            this.opening = null;
            throw error;
        }
    }

    async get(key) {
        return this.transaction("readonly", (store, complete) => {
            const request = store.get([this.scope, key]);
            request.onsuccess = () => complete(request.result || { scope: this.scope, key, version: 0, data: null });
        });
    }

    async list() {
        return this.transaction("readonly", (store, complete) => {
            const request = store.index("scope").getAll(this.scope);
            request.onsuccess = () => complete(request.result.filter(row => row.data !== null));
        });
    }

    async put(key, data, expectedVersion) {
        if (typeof key !== "string" || !key || key.length > 200
                || !Number.isSafeInteger(expectedVersion) || expectedVersion < 0) {
            throw new Error(_t("Invalid local stocktaking draft."));
        }
        const snapshot = data === null ? null : JSON.parse(JSON.stringify(data));
        return this.transaction("readwrite", (store, complete, fail) => {
            const request = store.get([this.scope, key]);
            request.onsuccess = () => {
                if ((request.result?.version || 0) !== expectedVersion) {
                    const error = new Error(_t("This stocktaking draft changed in another tab. Reopen it before editing."));
                    error.code = "conflict";
                    fail(error);
                    return;
                }
                const row = { scope: this.scope, key, version: expectedVersion + 1, data: snapshot };
                store.put(row);
                complete(row);
            };
        });
    }

    async transaction(mode, operation) {
        const db = await this.open();
        return new Promise((resolve, reject) => {
            const transaction = db.transaction("drafts", mode);
            let value, failure;
            transaction.oncomplete = () => resolve(value);
            transaction.onabort = () => {
                const error = failure || new Error(_t("The local stocktaking draft could not be saved. Keep this window open and retry."));
                error.code ||= transaction.error?.name || "storage";
                reject(error);
            };
            transaction.onerror = () => {};
            const fail = error => { failure = error; transaction.abort(); };
            try {
                operation(transaction.objectStore("drafts"), result => { value = result; }, fail);
            } catch (error) {
                fail(error);
            }
        });
    }

    close() {
        this.db?.close();
        this.db = null;
        this.opening = null;
    }
}
