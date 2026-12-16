import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

let catalog;

export function loadIconCatalog() {
    if (!catalog) {
        catalog = fetch('/ab_ecommerce_editor/static/src/icon_catalog.json').then((response) => {
            if (!response.ok) throw new Error('Unable to load icons.');
            return response.json();
        }).catch((error) => { catalog = null; throw error; });
    }
    return catalog;
}

export function paintIcon(target, icon) {
    if (!icon) return;
    const path = target.ownerDocument.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', icon.path);
    path.setAttribute('fill', 'none');
    path.setAttribute('stroke', 'currentColor');
    target.replaceChildren(path);
    for (const [name, value] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'data-ae-icon-choice': icon.key })) target.setAttribute(name, value);
}

export function renderAddedIcons(root, values = {}, colors = {}, catalog = []) {
    if (!root) return;
    const entries = Object.entries(values).filter(([key]) => key.startsWith("added_icon_"));
    const existing = root.querySelector(":scope > [data-ae-added-icons]");
    const signature = JSON.stringify([entries, colors]);
    if (existing?.dataset.aeIconSignature === signature) return;
    existing?.remove();
    if (!entries.length) return;
    const row = root.ownerDocument.createElement("div");
    row.className = "ab-editor-added-icons";
    row.dataset.aeAddedIcons = "";
    row.dataset.aeIconSignature = signature;
    row.contentEditable = "false";
    for (const [key, choice] of entries) {
        const icon = catalog.find((item) => item.key === choice);
        if (!icon) continue;
        const node = root.ownerDocument.createElementNS("http://www.w3.org/2000/svg", "svg");
        paintIcon(node, icon);
        node.dataset.aeIcon = key;
        node.setAttribute("width", "32");
        node.setAttribute("height", "32");
        node.setAttribute("aria-hidden", "true");
        if (colors[key]) node.style.color = colors[key];
        row.append(node);
    }
    root.append(row);
}

export class AddSectionIcon extends Component {
    static template = "ab_ecommerce_editor.AddSectionIcon";
    static components = { Dialog };
    static props = { close: Function, apply: Function };
    setup() {
        this.title = _t("Choose an icon");
        this.labels = iconLabels();
        this.state = useState({ icons: [], busy: false, error: "" });
        onWillStart(async () => { this.state.icons = await loadIconCatalog(); });
    }
    async choose(key) {
        if (this.state.busy) return;
        this.state.busy = true;
        try { await this.props.apply(key); this.props.close(); }
        catch (error) { this.state.error = error.message; this.state.busy = false; }
    }
}

export function iconLabels() {
    return {
        shield: _t("Shield"),
        heart: _t("Heart"),
        star: _t("Star"),
        check: _t("Check"),
        plus: _t("Plus"),
        clock: _t("Clock"),
        truck: _t("Truck"),
        package: _t("Package"),
        gift: _t("Gift"),
        bag: _t("Bag"),
        cart: _t("Cart"),
        tag: _t("Tag"),
        wallet: _t("Wallet"),
        card: _t("Card"),
        phone: _t("Phone"),
        mail: _t("Mail"),
        message: _t("Message"),
        headphones: _t("Headphones"),
        location: _t("Location"),
        home: _t("Home"),
        user: _t("User"),
        users: _t("Users"),
        lock: _t("Lock"),
        award: _t("Award"),
        thumbs_up: _t("Thumbs up"),
        leaf: _t("Leaf"),
        sun: _t("Sun"),
        moon: _t("Moon"),
        globe: _t("Globe"),
        calendar: _t("Calendar"),
        search: _t("Search"),
        sparkles: _t("Sparkles"),
    };
}
