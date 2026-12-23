/** @odoo-module **/

import {registry} from "@web/core/registry";

export class IndexedBrowserStorage {
    constructor(prefixes, database = "ab_browser_storage_v1") {
        this.prefixes = prefixes;
        this.database = database;
        this.values = new Map();
        this.pending = new Map();
        this.tail = Promise.resolve();
        try { this.channel = globalThis.BroadcastChannel ? new BroadcastChannel(database) : null; }
        catch { this.channel = null; }
        if (this.channel) this.channel.onmessage = () => this.reload().catch(() => {});
        window.addEventListener("focus", () => this.reload().catch(() => {}));
    }

    async open() {
        if (this.db) return this.db;
        if (this.opening) return this.opening;
        this.opening = new Promise((resolve, reject) => {
            const request = indexedDB.open(this.database, 1);
            let blocked = false;
            request.onupgradeneeded = () => request.result.createObjectStore("values", {keyPath: "key"});
            request.onsuccess = () => {
                const db = request.result;
                if (blocked) { db.close(); return; }
                db.onversionchange = () => { db.close(); this.db = null; };
                this.db = db;
                resolve(db);
            };
            request.onerror = () => reject(request.error);
            request.onblocked = () => { blocked = true; reject(new DOMException("", "InvalidStateError")); };
        }).finally(() => { this.opening = null; });
        return this.opening;
    }

    async transaction(work) {
        const db = await this.open();
        return new Promise((resolve, reject) => {
            const tx = db.transaction("values", "readwrite");
            let result, failure;
            tx.oncomplete = () => resolve(result);
            tx.onabort = () => reject(failure || tx.error || new DOMException("", "AbortError"));
            tx.onerror = () => {};
            try { work(tx.objectStore("values"), value => { result = value; }); }
            catch (error) { failure = error; tx.abort(); }
        });
    }

    async initialize() {
        if (this.loaded) return;
        if (this.initializing) return this.initializing;
        this.initializing = (async () => {
            const legacy = [];
            for (let i = 0; i < localStorage.length; i++) {
                const key = localStorage.key(i);
                if (this.prefixes.some(prefix => key?.startsWith(prefix)) && !key.startsWith("ab_sales_return_draft_v1:")) {
                    legacy.push([key, localStorage.getItem(key)]);
                }
            }
            await this.transaction((store) => {
                for (const [key, value] of legacy) {
                    const request = store.get(key);
                    request.onsuccess = () => {
                        try { if (!request.result) store.put({key, value}); }
                        catch { store.transaction.abort(); }
                    };
                }
            });
            await this.reload();
            for (const [key, value] of legacy) {
                if (this.values.get(key) === value && localStorage.getItem(key) === value) {
                    try { localStorage.removeItem(key); } catch {}
                }
            }
            this.loaded = true;
        })().finally(() => { this.initializing = null; });
        return this.initializing;
    }

    async reload() {
        const rows = await this.transaction((store, done) => {
            const request = store.getAll();
            request.onsuccess = () => done(request.result);
        });
        for (const {key, value} of rows) {
            if (this.pending.has(key)) continue;
            const before = this.values.get(key) ?? null;
            this.values.set(key, value);
            if (before !== value) {
                window.dispatchEvent(Object.assign(new Event("ab-browser-storage"), {key, newValue: value}));
            }
        }
    }

    getItem(key) {
        if (!this.loaded) throw new DOMException("", "InvalidStateError");
        return this.values.get(String(key)) ?? null;
    }

    update(key, change) {
        key = String(key);
        const task = this.tail.then(async () => {
            await this.initialize();
            const value = await this.transaction((store, done) => {
                const request = store.get(key);
                request.onsuccess = () => {
                    try {
                        const next = change(request.result?.value ?? null);
                        store.put({key, value: next});
                        done(next);
                    } catch (error) { store.transaction.abort(); }
                };
            });
            if (!this.pending.has(key)) this.values.set(key, value);
            try { this.channel?.postMessage({key}); } catch {}
            return value;
        });
        this.tail = task.catch(() => {});
        return task;
    }

    setItem(key, value) {
        return this.write(key, String(value));
    }

    removeItem(key) {
        return this.write(key, null);
    }

    write(key, value) {
        key = String(key);
        const marker = {};
        this.pending.set(key, marker);
        this.values.set(key, value);
        const task = this.update(key, () => value).finally(() => {
            if (this.pending.get(key) === marker) this.pending.delete(key);
        });
        task.catch(() => {});
        return task;
    }

    getOrCreate(key, create) {
        return this.update(key, current => current || String(create()));
    }
}

export const browserStorage = new IndexedBrowserStorage(["ab_sales_dashboard."], 'ab_browser_storage_v1');
registry.category("services").add('ab_dashboard_storage', {
    async start() {
        await browserStorage.initialize().catch(() => {});
        return browserStorage;
    },
});
