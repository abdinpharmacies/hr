export function restoreSharedDrafts(storage, employeeId) {
    const key = `employee:${employeeId}`;
    const current = storage.get(key) || {messages: new Map(), streams: new Map(), mediaUrls: new Set()};
    for (const [legacyKey, legacy] of storage) {
        if (!new RegExp(`^\\d+:${employeeId}$`).test(String(legacyKey))) continue;
        for (const [target, draft] of legacy.messages || []) {
            const previous = current.messages.get(target);
            if (!previous) current.messages.set(target, draft);
            else if (previous !== draft) {
                const variants = [...(previous.recoveredVariants || [previous]), draft];
                current.messages.set(target, {
                    ...previous,
                    reply: [...new Set(variants.map(item => item.reply).filter(Boolean))].join("\n\n"),
                    reason: [...new Set(variants.map(item => item.reason).filter(Boolean))].join("\n\n"),
                    attachments: [...new Set(variants.flatMap(item => item.attachments || []))],
                    recoveredVariants: variants,
                });
            }
        }
        for (const [target, stream] of legacy.streams || []) {
            if (!current.streams.has(target)) current.streams.set(target, stream);
        }
        for (const url of legacy.mediaUrls || []) current.mediaUrls.add(url);
        current.selection ||= legacy.selection;
        storage.delete(legacyKey);
    }
    storage.set(key, current);
    return current;
}

export async function openDraftStorage(userId, browserStorage = sessionStorage, database = indexedDB) {
    const tabKey = `ab_chatter_draft_tab_${userId}`;
    let tabId = browserStorage.getItem(tabKey);
    if (!tabId) {
        tabId = `tab_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
        browserStorage.setItem(tabKey, tabId);
    }
    const db = await new Promise((resolve, reject) => {
        const request = database.open(`ab_chatter_drafts_${userId}`, 1);
        request.onupgradeneeded = () => request.result.createObjectStore('tabs');
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
    });
    return {
        async load() {
            return new Promise((resolve, reject) => {
                const request = db.transaction('tabs').objectStore('tabs').get(tabId);
                request.onsuccess = () => resolve(request.result || new Map());
                request.onerror = () => reject(request.error);
            });
        },
        async save(drafts) {
            const snapshot = JSON.parse(JSON.stringify([...drafts].map(([key, value]) => [key, {
                ...value, messages: [...value.messages || []], streams: [...value.streams || []], mediaUrls: [],
            }])));
            const values = new Map(snapshot.map(([key, value]) => [key, {
                ...value, messages: new Map(value.messages), streams: new Map(value.streams), mediaUrls: new Set(),
            }]));
            return new Promise((resolve, reject) => {
                const transaction = db.transaction('tabs', 'readwrite');
                transaction.objectStore('tabs').put(values, tabId);
                transaction.oncomplete = resolve;
                transaction.onerror = () => reject(transaction.error);
                transaction.onabort = () => reject(transaction.error);
            });
        },
    };
}

export function restoreDraftMedia(drafts) {
    for (const draft of drafts.messages.values()) {
        for (const attachment of draft.attachments || []) {
            if (attachment.data) attachment.url = `data:${attachment.mimetype};base64,${attachment.data}`;
        }
    }
    return drafts;
}
