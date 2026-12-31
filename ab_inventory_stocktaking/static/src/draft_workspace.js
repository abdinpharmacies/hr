/** @odoo-module **/
import { _t } from "@web/core/l10n/translation";

const copy = value => JSON.parse(JSON.stringify(value));
const quantity = value => value === null || (Number.isFinite(value) && value >= 0 && value < 2 ** 31 && Number(value.toFixed(6)) === value);

export class StocktakingDraftWorkspace {
    constructor(data, uuid = () => crypto.randomUUID()) {
        this.data = data || { snapshot: null, sessions: [], sessionId: null, documentId: null, pending: null };
        this.uuid = uuid;
        for (const session of this.data.sessions) this.normalizeSlots(session);
    }

    merge(snapshot, mapping = [], submitted = null) {
        const data = this.data;
        if (data.snapshot && (data.snapshot.owner_uuid !== snapshot.owner_uuid
                || data.snapshot.store_code !== snapshot.store_code || data.snapshot.company_id !== snapshot.company_id)) {
            throw new Error(_t("The stocktaking owner changed. Keep the local drafts for review."));
        }
        const byKey = new Map(snapshot.groups.map(group => [group.key, group]));
        const ownPostedGroups = new Map((submitted?.post ? submitted.payload.sessions : [])
            .flatMap(session => session.documents).flatMap(document => document.lines)
            .map(line => [line.key, line.stock_revision]));
        for (const item of mapping) {
            const session = data.sessions.find(row => row.id === item.session_key);
            const document = session?.documents.find(row => row.name === item.identity);
            if (session && document) {
                session.server_id = item.session_id;
                document.server_id = item.document_id;
                document.modified = false;
            }
        }
        for (const packet of snapshot.sessions) {
            let session = data.sessions.find(row => row.server_id === packet.id);
            if (!session) {
                session = { id: `session-${packet.id}`, server_id: packet.id, documents: [] };
                data.sessions.push(session);
            }
            session.name = packet.name;
            session.revision = packet.revision;
            for (const incoming of packet.documents) {
                let document = session.documents.find(row => row.server_id === incoming.id);
                if (document?.modified || (data.pending && !mapping.length)) {
                    if (document && document.revision !== incoming.revision) document.conflict = true;
                    continue;
                }
                const localId = document?.id || `document-${incoming.id}`;
                const value = { ...copy(incoming), id: localId, server_id: incoming.id, modified: false, conflict: false,
                    slot_number: document?.slot_number || null,
                    prepared: incoming.state === "ready", correction_id: incoming.correction_id || false, lines: incoming.lines.map(line => ({
                        ...copy(line), id: `line-${line.key}`, server_id: line.id,
                        stock_revision: line.stock_revision || byKey.get(line.key)?.stock_revision || null, recount: false,
                    })) };
                if (document) Object.assign(document, value);
                else session.documents.push(value);
            }
        }
        for (const session of data.sessions) {
            session.documents.sort((a, b) => a.server_id && b.server_id ? a.server_id - b.server_id : a.server_id ? -1 : b.server_id ? 1 : 0);
            this.normalizeSlots(session);
        }
        if (snapshot.partial) {
            const previous = data.snapshot;
            this.mergeCatalog(snapshot);
            data.snapshot = { ...data.snapshot, ...copy(snapshot), groups: data.snapshot.groups,
                products: data.snapshot.products, barcode_products: data.snapshot.barcode_products,
                issues: data.snapshot.issues, product_fields: data.snapshot.product_fields,
                catalog_complete: previous?.catalog_complete ?? Boolean(previous && !previous.partial) };
        } else data.snapshot = { ...copy(snapshot), catalog_complete: true,
            groups: (snapshot.groups || []).map(row => ({ ...copy(row), loaded_at: snapshot.loaded_at })) };
        for (const session of data.sessions) {
            for (const document of session.documents) {
                if (document.state === "posted") continue;
                for (const line of document.lines) {
                    const group = byKey.get(line.key);
                    if (group) {
                        line.prices = copy(group.prices || []);
                        line.uom = group.uom || _t("Reference Units");
                        line.uom_factor = group.uom_factor || 1;
                    }
                    if (mapping.length && document.modified && group && ownPostedGroups.get(line.key) === line.stock_revision
                            && line.expected === this.expected(session, document, group)) {
                        line.stock_revision = group.stock_revision;
                    }
                }
            }
        }
        if (!data.sessions.some(row => row.id === data.sessionId)) data.sessionId = data.sessions.at(-1)?.id || null;
        const session = this.session;
        if (!session?.documents.some(row => row.id === data.documentId)) data.documentId = session?.documents.at(-1)?.id || null;
    }

    get session() { return this.data.sessions.find(row => row.id === this.data.sessionId); }
    get document() { return this.session?.documents.find(row => row.id === this.data.documentId); }

    normalizeSlots(session) {
        const occupied = new Set();
        for (const document of session.documents) {
            const slot = document.slot_number;
            if (Number.isSafeInteger(slot) && slot > 0 && slot <= 1000000 && !occupied.has(slot)) occupied.add(slot);
            else document.slot_number = null;
        }
        let next = 1;
        for (const document of session.documents) {
            if (document.slot_number) continue;
            while (occupied.has(next)) next++;
            document.slot_number = next;
            occupied.add(next);
        }
    }

    mergeCatalog(packet) {
        const previous = this.data.snapshot;
        if (previous && (previous.owner_uuid !== packet.owner_uuid || previous.store_code !== packet.store_code
                || previous.company_id !== packet.company_id || previous.store_id !== packet.store_id)) {
            throw new Error(_t("The stocktaking owner changed. Keep the local drafts for review."));
        }
        const ids = new Set(packet.product_ids || []);
        const keys = Array.isArray(packet.group_keys) ? new Set(packet.group_keys) : null;
        const products = new Map((previous?.products || []).map(row => [row.id, row]));
        for (const row of packet.products || []) {
            const old = products.get(row.id);
            products.set(row.id, { ...old, ...copy(row),
                cached_reference_balance: row.cached_reference_balance ?? old?.cached_reference_balance ?? null });
        }
        const metadata = { ...previous?.product_fields };
        for (const [name, field] of Object.entries(packet.product_fields || {})) {
            const values = new Map((metadata[name]?.values || []).map(row => [row[0], row]));
            for (const row of field.values || []) values.set(row[0], row);
            metadata[name] = { ...field, values: [...values.values()] };
        }
        this.data.snapshot = { ...previous, ...copy(packet),
            groups: [...(previous?.groups || []).filter(row => keys ? !keys.has(row.key) : !ids.has(row.product_id))
                .map(row => row.loaded_at ? row : { ...row, loaded_at: previous.loaded_at }),
                ...(packet.groups || []).map(row => ({ ...copy(row), loaded_at: packet.loaded_at }))],
            issues: [...(previous?.issues || []).filter(row => keys && row.key ? !keys.has(row.key) : !ids.has(row.product_id)), ...copy(packet.issues || [])],
            products: [...products.values()], product_fields: metadata,
            barcode_products: [...(previous?.barcode_products || []).filter(row => !ids.has(row.id)),
                ...copy(packet.barcode_products || [])], catalog_complete: previous?.catalog_complete || false };
    }

    assertEditable() {
        if (this.data.pending || this.data.legacy || this.data.legacyBrowser) throw new Error(_t("Retry the original submission before editing this store."));
    }

    selectSession(id) {
        if (!this.data.sessions.some(row => row.id === id)) throw new Error(_t("Invalid local counting session."));
        this.data.sessionId = id;
        this.data.documentId = this.session.documents.at(-1)?.id || null;
    }

    selectDocument(id) {
        if (!this.session?.documents.some(row => row.id === id)) throw new Error(_t("Invalid local counting document."));
        this.data.documentId = id;
    }

    newSession(slot = null) {
        this.assertEditable();
        if (slot !== null && (!Number.isSafeInteger(slot) || slot <= 0 || slot > 1000000)) {
            throw new Error(_t("This slot is no longer empty. Choose another slot."));
        }
        const session = { id: this.uuid(), server_id: false, revision: false,
            name: new Date().toLocaleString(), documents: [] };
        this.data.sessions.push(session);
        this.data.sessionId = session.id;
        this.data.documentId = null;
        return this.newDocument(false, slot);
    }

    newDocument(correction = false, slot = null) {
        this.assertEditable();
        if (!this.session) return this.newSession(slot);
        if (slot !== null && (!Number.isSafeInteger(slot) || slot <= 0 || slot > 1000000
                || this.session.documents.some(row => row.slot_number === slot))) {
            throw new Error(_t("This slot is no longer empty. Choose another slot."));
        }
        const id = this.uuid();
        const document = { id, name: id, server_id: false, revision: false, state: "draft", modified: true,
            conflict: false, prepared: false, correction_id: correction || false, sync_state: false, lines: [], slot_number: slot };
        this.session.documents.push(document);
        this.normalizeSlots(this.session);
        this.data.documentId = id;
        return document;
    }

    localDraft(document) {
        return document && !document.server_id && !document.conflict && ["draft", "ready"].includes(document.state);
    }

    canRemoveDocument(id) {
        if (this.data.pending || this.data.legacy || this.data.legacyBrowser) return false;
        const documents = this.session?.documents || [];
        const index = documents.findIndex(row => row.id === id);
        const document = documents[index];
        const keys = new Set(document?.lines.map(row => row.key) || []);
        return Boolean(this.localDraft(document) && (document.state !== "ready"
            || !documents.slice(index + 1).some(row => row.lines.some(line => keys.has(line.key)))));
    }

    removableDocumentIds() {
        if (this.data.pending || this.data.legacy || this.data.legacyBrowser) return [];
        const ids = [];
        const retainedGroups = new Set();
        for (const document of [...(this.session?.documents || [])].reverse()) {
            if (this.localDraft(document) && (document.state !== "ready"
                    || !document.lines.some(row => retainedGroups.has(row.key)))) ids.push(document.id);
            else for (const line of document.lines) retainedGroups.add(line.key);
        }
        return ids;
    }

    removeDocuments(ids) {
        this.assertEditable();
        if (!Array.isArray(ids) || !ids.length || new Set(ids).size !== ids.length) {
            throw new Error(_t("No eligible local drafts can be removed."));
        }
        const documents = this.session?.documents || [];
        const removing = new Set(ids);
        const selected = documents.filter(row => removing.has(row.id));
        if (selected.length !== ids.length || selected.some(row => !this.localDraft(row))) {
            throw new Error(_t("Only local drafts can be removed."));
        }
        for (const document of selected) {
            const keys = new Set(document.lines.map(row => row.key));
            if (document.state === "ready" && documents.slice(documents.indexOf(document) + 1)
                .some(row => !removing.has(row.id) && row.lines.some(line => keys.has(line.key)))) {
                throw new Error(_t("Later documents depend on this prepared count."));
            }
        }
        const active = documents.findIndex(row => row.id === this.data.documentId);
        this.session.documents = documents.filter(row => !removing.has(row.id));
        if (removing.has(this.data.documentId)) {
            this.data.documentId = this.session.documents[Math.min(active, this.session.documents.length - 1)]?.id || null;
        }
    }

    expected(session, document, group) {
        let expected = group.expected;
        for (const previous of session.documents) {
            if (previous.id === document.id) break;
            if (previous.state !== "ready") continue;
            const line = previous.lines.find(row => row.key === group.key);
            if (line && line.counted !== null) expected = line.counted;
        }
        return expected;
    }

    groups(query = "", filters = {}, productIds = null) {
        const session = this.session, document = this.document;
        const term = query.trim().toLocaleLowerCase();
        const stockGroups = this.data.snapshot?.groups || [];
        const stockProducts = new Set(stockGroups.map(group => group.product_id));
        const catalogMatches = term ? (this.data.snapshot?.barcode_products || [])
            .filter(product => !stockProducts.has(product.id) && product.barcodes.some(code => String(code).toLocaleLowerCase() === term))
            .map(product => ({ key: `catalog-${product.id}`, product_id: product.id, product: product.name,
                code: product.code, barcodes: product.barcodes, cached_reference_balance: product.cached_reference_balance,
                uom_factor: product.uom_factor || 1, expected: 0, price: null, expiry: false, catalog_only: true })) : [];
        return [...stockGroups, ...catalogMatches].filter(group => {
            const matches = !term || group.product.toLocaleLowerCase().includes(term)
                || String(group.code || "").toLocaleLowerCase().includes(term)
                || (group.barcodes || []).some(code => String(code).toLocaleLowerCase() === term);
            return matches && (group.catalog_only || !productIds || productIds.has(group.product_id));
        }).map(group => ({ ...group, expected: session && document ? this.expected(session, document, group) : group.expected }))
            .filter(group => group.catalog_only || !filters.in_stock || group.expected > 0);
    }

    addGroup(group) {
        this.assertEditable();
        const document = this.document;
        if (document?.state !== "draft") throw new Error(_t("Only local drafts can be edited."));
        const existing = document.lines.find(line => line.key === group.key);
        if (existing) return existing;
        if (group.catalog_only) {
            const product = (this.data.snapshot.barcode_products || []).find(row => row.id === group.product_id);
            if (!product) throw new Error(_t("This stock group is not in the opening snapshot."));
            const line = { key: `catalog-${product.id}`, id: `line-catalog-${product.id}`, server_id: false,
                product_id: product.id, product: product.name, code: product.code, catalog_only: true,
                price: null, expiry: false, uom: "—", expected: 0, counted: null, difference: 0,
                stock_revision: null, prices: [], recount: false };
            document.lines.push(line);
            document.modified = true;
            return line;
        }
        const original = this.data.snapshot.groups.find(row => row.key === group.key && row.product_id === group.product_id);
        if (!original) throw new Error(_t("This stock group is not in the opening snapshot."));
        document.lines = document.lines.filter(line => !line.catalog_only || line.product_id !== original.product_id);
        const line = { ...copy(original), id: `line-${original.key}`, server_id: false,
            expected: this.expected(this.session, document, original), counted: null, difference: 0,
            uom: original.uom || _t("Reference Units"), uom_factor: original.uom_factor || 1, recount: false };
        document.lines.push(line);
        document.modified = true;
        return line;
    }

    changeCount(key, value) {
        this.assertEditable();
        if (this.document?.state !== "draft" || !quantity(value)) throw new Error(_t("Enter a nonnegative quantity with at most six decimals."));
        const line = this.document.lines.find(row => row.key === key);
        if (!line) throw new Error(_t("Invalid local count line."));
        line.counted = value;
        line.difference = value === null ? 0 : value - line.expected;
        this.document.modified = true;
    }

    removeLine(key) {
        this.assertEditable();
        if (this.document?.state !== "draft") throw new Error(_t("Only local drafts can be edited."));
        const index = this.document.lines.findIndex(row => row.key === key);
        if (index < 0) throw new Error(_t("Invalid local count line."));
        this.document.lines.splice(index, 1);
        this.document.modified = true;
    }

    ready() {
        this.assertEditable();
        const document = this.document;
        if (document?.state !== "draft" || !document.lines.length
                || document.lines.some(line => line.counted === null || !quantity(line.counted))) {
            throw new Error(_t("Count every selected group, including explicit zero counts."));
        }
        if (document.lines.some(line => !this.data.snapshot.groups.some(group => group.key === line.key))) {
            throw new Error(_t("Some stock groups require review before preparation."));
        }
        const index = this.session.documents.indexOf(document);
        if (this.session.documents.slice(index + 1).some(row => row.state === "ready")) {
            throw new Error(_t("Reopen dependent ready documents first."));
        }
        document.state = "ready";
        document.prepared = true;
        document.modified = true;
    }

    reopen() {
        this.assertEditable();
        const document = this.document;
        if (document?.state !== "ready") throw new Error(_t("Only prepared local drafts can be reopened."));
        const index = this.session.documents.indexOf(document);
        if (this.session.documents.slice(index + 1).some(row => row.state === "ready")) {
            throw new Error(_t("Reopen dependent ready documents first."));
        }
        const groups = new Map(this.data.snapshot.groups.map(row => [row.key, row]));
        if (document.lines.some(line => !groups.has(line.key))) throw new Error(_t("This stock group is not in the opening snapshot."));
        for (const line of document.lines) {
            const group = groups.get(line.key);
            Object.assign(line, { expected: this.expected(this.session, document, group), counted: null,
                difference: 0, stock_revision: group.stock_revision, recount: true });
        }
        document.state = "draft";
        document.prepared = false;
        document.modified = true;
    }

    recount(key) {
        this.assertEditable();
        if (this.document?.state !== "draft") throw new Error(_t("Only local drafts can be edited."));
        const line = this.document.lines.find(row => row.key === key);
        if (line?.catalog_only) {
            Object.assign(line, { counted: null, difference: 0, recount: true });
            this.document.modified = true;
            return;
        }
        const group = this.data.snapshot.groups.find(row => row.key === key);
        if (!line || !group) throw new Error(_t("This stock group is not in the opening snapshot."));
        Object.assign(line, { expected: this.expected(this.session, this.document, group), counted: null,
            difference: 0, stock_revision: group.stock_revision, recount: true,
            uom: group.uom || _t("Reference Units"), uom_factor: group.uom_factor || 1, prices: copy(group.prices || []) });
        this.document.modified = true;
    }

    packet(post, documents) {
        if (!documents.length) throw new Error(_t("Select a local counting document first."));
        const snapshot = this.data.snapshot;
        const payload = { owner_uuid: snapshot.owner_uuid, store_code: snapshot.store_code, company_id: snapshot.company_id, post,
            sessions: this.data.sessions.map(session => ({ key: session.id, server_id: session.server_id || false,
                revision: session.revision || false, documents: session.documents.filter(row => documents.includes(row.id)).map(document => {
                    if (document.conflict) throw new Error(_t("The server document changed. Keep the local draft and review the conflict."));
                    if (!["draft", "ready"].includes(document.state)) throw new Error(_t("Only local drafts can be edited."));
                    if (document.state === "ready" && (!document.lines.length || document.lines.some(line => line.counted === null))) {
                        throw new Error(_t("Count every selected group, including explicit zero counts."));
                    }
                    if (post && document.state !== "ready") throw new Error(_t("Save Draft locally before saving to store."));
                    const preceding = session.documents.slice(0, session.documents.indexOf(document));
                    if (preceding.some(row => row.state !== "posted" && !row.server_id && !documents.includes(row.id))) {
                        throw new Error(_t("Upload or save the earlier local documents first."));
                    }
                    return { identity: document.name, server_id: document.server_id || false, revision: document.revision || false,
                        correction_id: document.correction_id || false, state: document.state,
                        lines: document.lines.map(line => {
                            if (!quantity(line.expected) || line.expected === null || !quantity(line.counted)
                                    || typeof line.stock_revision !== "string" || line.stock_revision.length !== 64) {
                                throw new Error(_t("Some stock groups require review before preparation."));
                            }
                            return { key: line.key, product_id: line.product_id, counted: line.counted, expected: line.expected,
                                stock_revision: line.stock_revision, recount: Boolean(line.recount) };
                        }) };
                }) })).filter(session => session.documents.length) };
        const lines = payload.sessions.flatMap(session => session.documents).flatMap(document => document.lines);
        if (payload.sessions.length > 100 || payload.sessions.some(session => session.documents.length > 1000)
                || lines.length > 20000 || JSON.stringify(payload).length > 3000000) {
            throw new Error(_t("This submission is too large. Upload or save fewer documents at a time."));
        }
        return payload;
    }
}
