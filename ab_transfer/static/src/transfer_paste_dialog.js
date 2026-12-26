/** @odoo-module **/

import {browserStorage} from "@ab_widgets/browser_storage";
import {Component, onMounted, onWillDestroy, useState} from "@odoo/owl";
import {Dialog} from "@web/core/dialog/dialog";
import {_t} from "@web/core/l10n/translation";
import {formatFloat} from "@web/core/utils/numbers";
import {useDebounced} from "@web/core/utils/timing";
import {MAX_PASTE_ROWS, MAX_PASTE_SIZE, parseTransferPaste} from "./transfer_paste_tools";

// Use the existing IndexedDB store directly. Paste data never uses the legacy
// localStorage migration path and only contains the input text, not stock data.
function readPaste(key) {
    return browserStorage.transaction((store, done) => {
        const request = store.get(key);
        request.onsuccess = () => done(request.result?.value || "");
    });
}

export function savePaste(key, value = "") {
    return browserStorage.transaction(store => {
        if (value) store.put({key, value});
        else store.delete(key);
    });
}

export class TransferPasteDialog extends Component {
    static template = "ab_transfer.TransferPasteDialog";
    static components = {Dialog};
    static props = {cacheKey: String, returning: Boolean, preview: Function, apply: Function, close: Function};

    setup() {
        this.s = useState({text: "", rows: [], busy: false, applied: false, error: "", cacheError: ""});
        this.revision = 0;
        this.cacheWrite = Promise.resolve();
        this.previewLater = useDebounced((revision, text) => this.preview(revision, text), 220);
        onWillDestroy(() => { this.revision++; });
        onMounted(async () => {
            const revision = this.revision;
            try {
                const text = await readPaste(this.props.cacheKey);
                if (text && revision === this.revision) this.setText(text, false);
            } catch {
                if (revision === this.revision) this.storageWarning();
            }
        });
    }

    get title() { return _t("Add from Excel / CSV"); }
    get applyLabel() { return this.props.returning ? _t("Fill Return Quantities") : _t("Add Available Lines"); }
    get canApply() { return !this.s.busy && !this.s.applied && Boolean(this.plan?.lines.length); }

    number(quantity) {
        return formatFloat(quantity, {digits: [16, 6], trailingZeros: false});
    }

    storageWarning() {
        this.s.cacheError = _t("Could not update the paste cache in this browser.");
    }

    remember(text) {
        this.cacheWrite = this.cacheWrite.then(() => savePaste(this.props.cacheKey, text)).catch(() => this.storageWarning());
        return this.cacheWrite;
    }

    onInput(event) { this.setText(event.target.value); }

    onPaste(event) {
        if (!event.clipboardData) return;
        event.preventDefault();
        this.setText(event.clipboardData.getData("text/plain"));
    }

    clear() { this.setText(""); }

    setText(text, persist = true) {
        const revision = ++this.revision;
        this.plan = null;
        Object.assign(this.s, {text, rows: [], busy: Boolean(text.trim()), applied: false, error: ""});
        if (persist) this.remember(text.length <= MAX_PASTE_SIZE ? text : "");
        if (this.s.busy) this.previewLater(revision, text);
    }

    status(issue) {
        switch (issue) {
            case "code": return _t("Enter a valid product code.");
            case "quantity": return _t("Enter a positive quantity.");
            case "missing": return this.props.returning ? _t("Code not found on this receipt.") : _t("Product code not found.");
            case "unit": return _t("No valid sales-unit conversion for an eligible batch.");
            case "limit": return _t("A transfer can contain at most 100 lines.");
            case "short": return this.props.returning
                ? _t("Insufficient returnable stock or quantity cannot be expressed in whole return units.")
                : _t("Insufficient stock or quantity cannot be expressed in whole stock pieces.");
            default: return _t("Ready");
        }
    }

    async preview(revision, text, apply = false) {
        if (revision !== this.revision) return;
        this.s.busy = true;
        this.s.error = "";
        try {
            const {rows, error} = parseTransferPaste(text);
            if (error || !rows.length) {
                this.s.error = error === "headers" ? _t("Use one Code column and one Qty column when pasting extra columns.")
                    : error === "large" || error === "rows" ? _t("Paste at most %s rows at a time.", MAX_PASTE_ROWS)
                        : error ? _t("The pasted text is not valid comma- or tab-separated data.") : _t("No product rows found.");
                return;
            }
            const plan = await this.props.preview(rows);
            if (revision !== this.revision) return;
            const unchanged = this.plan?.signature === plan.signature;
            this.plan = plan;
            this.s.rows = plan.rows;
            if (apply && unchanged && plan.lines.length) {
                this.props.apply(plan.lines);
                this.s.applied = true;
                this.s.text = "";
                await this.remember("");
                if (revision === this.revision && !plan.rows.some(row => row.issue)) this.props.close();
            } else if (apply) {
                this.s.error = _t("Availability changed. Review the table before applying.");
            }
        } catch (error) {
            if (revision !== this.revision) return;
            this.plan = null;
            this.s.rows = [];
            this.s.error = error.data?.message || error.message || _t("Could not check pasted quantities.");
        } finally {
            if (revision === this.revision) this.s.busy = false;
        }
    }

    apply() {
        if (this.canApply) return this.preview(this.revision, this.s.text, true);
    }
}
