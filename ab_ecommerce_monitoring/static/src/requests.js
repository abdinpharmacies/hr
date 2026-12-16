/** @odoo-module **/

export function requestResult(row) {
    if (!row.upstream && row.status === 403) return "blocked";
    if (!row.upstream && row.status === 429) return "limited";
    return row.upstream ? "upstream" : "nginx";
}

export function filterRequests(rows, { query = "", result = "all", period = "all" } = {}, capturedAt) {
    const needle = query.trim().toLocaleLowerCase().slice(0, 120);
    const seconds = { "900": 900, "3600": 3600, "86400": 86400 }[period];
    const oldest = seconds ? Date.parse(capturedAt) - seconds * 1000 : -Infinity;
    return rows.filter((row) => {
        const matchingResult = result === "all" || (result === "errors" ? row.status >= 500 : requestResult(row) === result);
        return matchingResult && Date.parse(row.time) >= oldest && row.uri.toLocaleLowerCase().includes(needle);
    });
}

export function requestCounts(rows) {
    return rows.reduce((counts, row) => {
        counts.requests++;
        if (requestResult(row) === "blocked") counts.blocked++;
        if (requestResult(row) === "limited") counts.limited++;
        if (row.status >= 500) counts.errors++;
        return counts;
    }, { requests: 0, blocked: 0, limited: 0, errors: 0 });
}

export class RequestLogView {
    constructor(root, transport = (...args) => fetch(...args)) {
        this.root = root;
        this.doc = root.ownerDocument;
        this.transport = transport;
        this.snapshot = null;
        this.page = 1;
        this.pageSize = 50;
        this.busy = false;
        this.labels = Object.fromEntries(Array.from(root.querySelectorAll("[data-label]")).map((node) => [node.dataset.label, node.textContent]));
        this.number = new Intl.NumberFormat(root.dataset.locale, { maximumFractionDigits: 3 });
        this.date = new Intl.DateTimeFormat(root.dataset.locale, { dateStyle: "short", timeStyle: "medium", timeZone: root.dataset.timezone });
        this.readButton = root.querySelector("[data-read-snapshot]");
        this.status = root.querySelector("[data-request-status]");
        this.content = root.querySelector("[data-request-content]");
        this.query = root.querySelector("#ab-request-query");
        this.result = root.querySelector("#ab-request-result");
        this.period = root.querySelector("#ab-request-period");
        this.previous = root.querySelector("[data-previous-page]");
        this.next = root.querySelector("[data-next-page]");
        this.readButton.addEventListener("click", () => { this.ready = this.read(); });
        const apply = () => { this.page = 1; this.render(); };
        this.query.addEventListener("input", apply);
        this.result.addEventListener("change", apply);
        this.period.addEventListener("change", apply);
        root.querySelector("[data-request-filters]").addEventListener("submit", (event) => event.preventDefault());
        root.querySelector("[data-clear-filters]").addEventListener("click", () => {
            this.query.value = "";
            this.result.value = "all";
            this.period.value = "all";
            apply();
        });
        this.previous.addEventListener("click", () => { this.page--; this.render(); });
        this.next.addEventListener("click", () => { this.page++; this.render(); });
        this.doc.addEventListener("visibilitychange", () => { if (this.doc.hidden) this.abortController?.abort(); });
        this.doc.defaultView.addEventListener("pagehide", () => this.abortController?.abort(), { once: true });
        this.ready = this.doc.hidden ? Promise.resolve(this.message(this.labels.idle)) : this.read();
    }

    message(text) {
        this.status.textContent = text;
    }

    async read() {
        if (this.busy || this.doc.hidden || !this.root.isConnected) return;
        this.busy = true;
        this.readButton.disabled = true;
        this.root.setAttribute("aria-busy", "true");
        this.abortController = new AbortController();
        this.message(this.labels.loading);
        try {
            const response = await this.transport(this.root.dataset.endpoint, {
                method: "GET", credentials: "same-origin", cache: "no-store",
                headers: { Accept: "application/json" }, signal: this.abortController.signal,
            });
            if (response.redirected || response.status === 401 || response.status === 403) throw Object.assign(new Error(), { reason: "denied" });
            if (!response.ok) throw new Error();
            const snapshot = await response.json();
            if (snapshot.state !== "ok" || !Array.isArray(snapshot.rows)) throw new Error();
            if (this.abortController.signal.aborted || this.doc.hidden || !this.root.isConnected) return;
            this.snapshot = snapshot;
            this.page = 1;
            this.content.hidden = false;
            this.root.querySelector("[data-captured-at]").textContent = this.formatDate(snapshot.captured_at);
            const oldest = snapshot.rows[snapshot.rows.length - 1];
            const newest = snapshot.rows[0];
            this.root.querySelector("[data-covered-period]").textContent = oldest ? `${this.formatDate(oldest.time)} — ${this.formatDate(newest.time)}` : this.labels.empty;
            this.root.querySelector("[data-read-duration]").textContent = `${this.labels.read_time}: ${this.number.format(snapshot.read_milliseconds)} ${this.labels.milliseconds}`;
            this.root.querySelector("[data-partial-notice]").hidden = !snapshot.partial;
            this.render();
            this.message(this.labels.loaded);
        } catch (error) {
            this.message(error.name === "AbortError" ? this.labels.cancelled : error.reason === "denied" ? this.labels.denied : this.labels.unavailable);
        } finally {
            this.busy = false;
            this.readButton.disabled = false;
            this.root.setAttribute("aria-busy", "false");
        }
    }

    formatDate(value) {
        return this.date.format(new Date(value));
    }

    render() {
        if (!this.snapshot) return;
        const rows = filterRequests(this.snapshot.rows, { query: this.query.value, result: this.result.value, period: this.period.value }, this.snapshot.captured_at);
        const counts = requestCounts(rows);
        for (const node of this.root.querySelectorAll("[data-stat]")) node.textContent = this.number.format(counts[node.dataset.stat]);
        const pages = Math.max(1, Math.ceil(rows.length / this.pageSize));
        this.page = Math.min(pages, Math.max(1, this.page));
        this.previous.disabled = this.page === 1;
        this.next.disabled = this.page === pages;
        this.root.querySelector("[data-page-label]").textContent = `${this.labels.page} ${this.number.format(this.page)} ${this.labels.of} ${this.number.format(pages)}`;
        this.root.querySelector("[data-no-requests]").hidden = rows.length !== 0;
        const fragment = this.doc.createDocumentFragment();
        for (const row of rows.slice((this.page - 1) * this.pageSize, this.page * this.pageSize)) {
            const tr = this.doc.createElement("tr");
            const values = [this.formatDate(row.time), row.method, row.uri, String(row.status), `${this.number.format(row.seconds)} ${this.labels.seconds}`, this.labels[requestResult(row)], this.labels[row.crawler === "blocked" ? "crawler_blocked" : row.crawler] || this.labels.unknown];
            values.forEach((value, index) => {
                const cell = this.doc.createElement("td");
                cell.textContent = value;
                if (index === 2) { cell.dir = "ltr"; cell.className = "ab-monitor-request-path"; }
                if (index === 3) cell.className = row.status >= 500 ? "ab-monitor-http-error" : row.status >= 400 ? "ab-monitor-http-warning" : "ab-monitor-http-ok";
                tr.append(cell);
            });
            fragment.append(tr);
        }
        this.root.querySelector("[data-request-rows]").replaceChildren(fragment);
    }
}

export function mountRequestLog(doc) {
    const root = doc.getElementById("ab-monitor-requests");
    if (!root || root.dataset.initialized) return null;
    root.dataset.initialized = "true";
    return new RequestLogView(root);
}

if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => mountRequestLog(document), { once: true });
    else mountRequestLog(document);
}
