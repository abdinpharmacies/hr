/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onMounted, onWillStart, useExternalListener, useRef, useState } from "@odoo/owl";

class AbSalesAddProductsAction extends Component {
    static template = "ab_sales.AddProductsAction";
    static target = "new";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        const headerId =
            this.props?.action?.context?.active_id ||
            (this.props?.action?.context?.active_ids || [])[0] ||
            null;

        this._productSearchTimer = null;

        this.searchInputRef = useRef("searchInput");
        this.cardsContainerRef = useRef("cardsContainer");

        this.state = useState({
            headerId,
            loading: true,
            query: "",
            products: [],
            selected: new Map(), // product_id -> {product, qty}
            selectionIndex: -1,
            qtyBuffer: "",
            qtyBufferProductId: null,
            applying: false,
        });

        this.addProduct = this.addProduct.bind(this);
        this.inc = this.inc.bind(this);
        this.dec = this.dec.bind(this);
        this.apply = this.apply.bind(this);
        this.back = this.back.bind(this);
        this.onSearchKeydown = this.onSearchKeydown.bind(this);

        useExternalListener(window, "keydown", (ev) => this.onKeydown(ev));

        onWillStart(async () => {
            await this.loadProducts("");
        });

        onMounted(() => {
            // Let the dialog mount/render first.
            setTimeout(() => this.searchInputRef.el?.focus(), 0);
        });
    }

    _focusSearchSelectAll() {
        const el = this.searchInputRef.el;
        if (!el) {
            return;
        }
        // In dialogs, focusing/selecting is sometimes ignored unless deferred.
        setTimeout(() => {
            el.focus();
            if (typeof el.select === "function") {
                el.select();
            }
        }, 0);
        this.state.selectionIndex = -1;
        this.state.qtyBuffer = "";
        this.state.qtyBufferProductId = null;
    }

    onSearchKeydown(ev) {
        const key = ev.key;
        if (this.state.loading || this.state.applying) {
            return;
        }

        // Enter in search behaves like Apply
        if (key === "Enter") {
            ev.preventDefault();
            ev.stopPropagation();
            if (this.selectedItems.length) {
                this.apply();
            }
            return;
        }

        // ArrowDown from search selects first card
        if (key === "ArrowDown") {
            const products = this.state.products || [];
            if (products.length) {
                ev.preventDefault();
                ev.stopPropagation();
                this._setSelectionIndex(0);
            }
            return;
        }

        // Prevent global hotkeys from eating digits while typing in the search input.
        // Allow browser/editor shortcuts (ctrl/cmd/alt combos).
        if (ev.ctrlKey || ev.metaKey || ev.altKey) {
            return;
        }
        if ((key && key.length === 1) || key === "Backspace" || key === "Delete") {
            ev.stopPropagation();
        }
    }

    onKeydown(ev) {
        const key = ev.key;

        const activeEl = document.activeElement;
        const isSearchFocused = activeEl === this.searchInputRef.el;

        // F2:
        // - if a product card is selected -> go back to search (select all)
        // - otherwise -> Apply (like the Apply button)
        if (key === "F2") {
            ev.preventDefault();
            if (this.state.loading || this.state.applying) {
                return;
            }
            if (this.state.selectionIndex >= 0 && !isSearchFocused) {
                this._focusSearchSelectAll();
                return;
            }
            if (this.selectedItems.length) {
                this.apply();
            }
            return;
        }

        // Arrow navigation + Enter + qty typing within the popup
        const isDigit = key.length === 1 && key >= "0" && key <= "9";
        const isDot = key === ".";
        const isBackspace = key === "Backspace";
        const isEscape = key === "Escape";
        if (
            key !== "ArrowDown" &&
            key !== "ArrowUp" &&
            key !== "Enter" &&
            !isDigit &&
            !isDot &&
            !isBackspace &&
            !isEscape
        ) {
            return;
        }

        // Search input handles its own keydown.
        if (isSearchFocused) {
            return;
        }

        if (this.state.loading || this.state.applying) {
            return;
        }
        const products = this.state.products || [];
        if (!products.length) {
            return;
        }

        // Quantity typing for currently selected card (when search is NOT focused)
        if (!isSearchFocused && this.state.selectionIndex >= 0 && (isDigit || isDot || isBackspace || isEscape)) {
            ev.preventDefault();
            const product = products[this.state.selectionIndex];
            if (!product) {
                return;
            }
            if (isEscape) {
                this.state.qtyBuffer = "";
                this.state.qtyBufferProductId = null;
                return;
            }
            if (isBackspace) {
                if (this.state.qtyBufferProductId === product.id) {
                    this.state.qtyBuffer = (this.state.qtyBuffer || "").slice(0, -1);
                    if (!this.state.qtyBuffer) {
                        this.state.qtyBufferProductId = null;
                    }
                }
                return;
            }
            // digit/dot
            if (isDot) {
                if ((this.state.qtyBufferProductId === product.id ? this.state.qtyBuffer : "").includes(".")) {
                    return;
                }
            }
            if (this.state.qtyBufferProductId !== product.id) {
                this.state.qtyBuffer = "";
                this.state.qtyBufferProductId = product.id;
            }
            this.state.qtyBuffer = `${this.state.qtyBuffer || ""}${key}`;
            return;
        }

        if (key === "Enter") {
            if (this.state.selectionIndex >= 0) {
                ev.preventDefault();
                const product = products[this.state.selectionIndex];
                if (product) {
                    let qty = 1;
                    if (this.state.qtyBufferProductId === product.id && this.state.qtyBuffer) {
                        const parsed = parseFloat(this.state.qtyBuffer);
                        if (Number.isFinite(parsed) && parsed > 0) {
                            qty = parsed;
                        }
                    }
                    this.addProduct(product, qty);
                    this.state.qtyBuffer = "";
                    this.state.qtyBufferProductId = null;
                    // Keep the selection on the product card; go back to search only on ArrowUp.
                    const container = this.cardsContainerRef.el;
                    const card = container?.querySelector?.(`[data-product-id="${product.id}"]`);
                    card?.focus?.();
                }
            } else if (!isSearchFocused) {
                ev.preventDefault();
            }
            return;
        }

        // ArrowDown / ArrowUp
        ev.preventDefault();

        if (key === "ArrowDown") {
            if (this.state.selectionIndex < 0) {
                this._setSelectionIndex(0);
            } else {
                this._setSelectionIndex(Math.min(this.state.selectionIndex + 1, products.length - 1));
            }
            return;
        }

        // ArrowUp: normal navigation; if already on first card -> go back to search
        if (this.state.selectionIndex <= 0) {
            this._focusSearchSelectAll();
            return;
        }
        this._setSelectionIndex(this.state.selectionIndex - 1);
    }

    _setSelectionIndex(index) {
        const products = this.state.products || [];
        if (!products.length) {
            this.state.selectionIndex = -1;
            this.state.qtyBuffer = "";
            this.state.qtyBufferProductId = null;
            return;
        }
        const next = Math.max(-1, Math.min(index, products.length - 1));
        this.state.selectionIndex = next;
        this.state.qtyBuffer = "";
        this.state.qtyBufferProductId = null;
        if (next >= 0) {
            const product = products[next];
            const container = this.cardsContainerRef.el;
            if (container && product) {
                const card = container.querySelector(`[data-product-id="${product.id}"]`);
                card?.scrollIntoView?.({ block: "nearest" });
                card?.focus?.();
            }
        }
    }

    formatPrice(value) {
        const numberValue = typeof value === "number" ? value : parseFloat(value || 0);
        if (Number.isFinite(numberValue)) {
            return numberValue.toFixed(2);
        }
        return "0.00";
    }

    productLabel(p) {
        return p.name || p.product_card_name || `${p.code || ""}`.trim() || `#${p.id}`;
    }

    async loadProducts(query) {
        this.state.loading = true;
        try {
            this.state.products = await this.orm.call("ab_sales_ui_api", "search_products", [], {
                query: query || "",
                limit: 60,
            });
            this.state.selectionIndex = -1;
            this.state.qtyBuffer = "";
            this.state.qtyBufferProductId = null;
        } catch (e) {
            this.notification.add(e?.message || "Failed to load products.", { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    onSearch(ev) {
        this.state.query = ev.target.value || "";
        if (this._productSearchTimer) {
            clearTimeout(this._productSearchTimer);
        }
        this._productSearchTimer = setTimeout(async () => {
            await this.loadProducts(this.state.query);
        }, 150);
    }

    addProduct(product, qty = 1) {
        const key = product.id;
        const existing = this.state.selected.get(key);
        if (existing) {
            existing.qty += qty;
            return;
        }
        this.state.selected.set(key, { product, qty });
    }

    inc(item) {
        item.qty += 1;
    }

    dec(item) {
        item.qty -= 1;
        if (item.qty <= 0) {
            this.state.selected.delete(item.product.id);
        }
    }

    get selectedItems() {
        return Array.from(this.state.selected.values());
    }

    get selectedCount() {
        let count = 0;
        for (const item of this.state.selected.values()) {
            count += item.qty;
        }
        return count;
    }

    async apply() {
        if (!this.state.headerId) {
            this.notification.add("No active sales header.", { type: "danger" });
            return;
        }
        const items = this.selectedItems.map((i) => ({ product_id: i.product.id, qty: i.qty }));
        if (!items.length) {
            this.notification.add("Select at least one product.", { type: "warning" });
            return;
        }

        this.state.applying = true;
        try {
            const res = await this.orm.call("ab_sales_ui_api", "apply_products", [], {
                header_id: this.state.headerId,
                items,
            });
            this.notification.add(`Added lines: ${res.created}, updated: ${res.updated}`, { type: "success" });
            this.state.selected.clear();
            if (this.env.dialogData?.close) {
                await this.env.dialogData.close({ ab_sales_refresh: true });
            } else {
                await this.action.doAction({ type: "ir.actions.act_window_close" });
            }
        } catch (e) {
            this.notification.add(e?.message || "Failed to apply products.", { type: "danger" });
        } finally {
            this.state.applying = false;
        }
    }

    async back() {
        await this.action.doAction({ type: "ir.actions.act_window_close" });
    }
}

registry.category("actions").add("ab_sales.add_products", AbSalesAddProductsAction);
