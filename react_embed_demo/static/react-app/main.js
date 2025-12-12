(function () {
    const ReactLib = window.React;
    const ReactDOMLib = window.ReactDOM;
    const rootEl = document.getElementById("react-root");

    // Basic heartbeat so we know the bundle ran even before React mounts.
    if (rootEl && !rootEl.innerHTML.trim()) {
        rootEl.innerHTML = "<div class='react-card'>Loading POS bundle…</div>";
    }

    if (!ReactLib || !ReactDOMLib) {
        if (rootEl) {
            rootEl.innerHTML = "<div class='react-card error'>React libraries not loaded. Check assets for static/lib/react*.js.</div>";
        }
        return;
    }

    // Expose a tiny debug flag to confirm load from the browser console.
    window.ReactPosLoaded = true;

    const { useEffect, useMemo, useState } = ReactLib;
    const { createRoot } = ReactDOMLib;
    const h = ReactLib.createElement;

    const api = async (endpoint, payload = {}) => {
        const res = await fetch(endpoint, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        if (!res.ok) {
            const txt = await res.text();
            throw new Error(txt || `Request failed: ${res.status}`);
        }
        return res.json();
    };

    const formatMoney = (v) => (v || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

    const Selector = ({ label, value, onChange, options, placeholder }) =>
        h(
            "label",
            { className: "react-field" },
            h("div", { className: "react-label" }, label),
            h(
                "select",
                { value: value || "", onChange: (e) => onChange(e.target.value ? Number(e.target.value) : null) },
                h("option", { value: "" }, placeholder || "Select"),
                options.map((opt) =>
                    h("option", { key: opt.id, value: opt.id }, `${opt.name}${opt.code ? ` (${opt.code})` : ""}`)
                )
            )
        );

    const ProductList = ({ products, term, onTerm, onAdd }) =>
        h(
            "div",
            { className: "react-card" },
            h("div", { className: "react-space" }, [
                h("div", { className: "react-title" }, "Products"),
                h("input", {
                    className: "react-input",
                    placeholder: "Search name or code",
                    value: term,
                    onChange: (e) => onTerm(e.target.value),
                }),
            ]),
            h(
                "div",
                { className: "react-product-list" },
                products.length
                    ? products.map((p) =>
                          h(
                              "button",
                              {
                                  key: p.id,
                                  className: "react-product",
                                  type: "button",
                                  onClick: () => onAdd(p),
                                  title: `Price: ${formatMoney(p.price)}${p.uom ? " / " + p.uom : ""}`,
                              },
                              h("div", { className: "react-product__name" }, p.name),
                              h("div", { className: "react-product__meta" }, [
                                  h("span", null, p.code || "—"),
                                  h("span", null, formatMoney(p.price)),
                              ])
                          )
                      )
                    : h("div", { className: "react-muted" }, "No products found")
            )
        );

    const CartRow = ({ line, onChange, onRemove }) =>
        h("tr", null, [
            h("td", null, h("div", { className: "react-strong" }, line.name), h("div", { className: "react-muted small" }, line.code || "—")),
            h("td", null, h("input", { className: "react-input", type: "number", min: "0", step: "0.01", value: line.qty, onChange: (e) => onChange({ ...line, qty: Number(e.target.value) }) })),
            h("td", null, h("input", { className: "react-input", type: "number", min: "0", step: "0.01", value: line.price, onChange: (e) => onChange({ ...line, price: Number(e.target.value) }) })),
            h("td", null, h("input", { className: "react-input", type: "number", min: "0", max: "100", step: "0.1", value: line.discount, onChange: (e) => onChange({ ...line, discount: Number(e.target.value) }) })),
            h("td", { className: "react-right" }, formatMoney(line.total)),
            h("td", null, h("button", { className: "react-link", type: "button", onClick: () => onRemove(line.product_id) }, "Remove")),
        ]);

    const Cart = ({ lines, onChangeLine, onRemove, onSubmit, submitting, note, onNote }) =>
        h(
            "div",
            { className: "react-card" },
            h("div", { className: "react-space" }, [
                h("div", { className: "react-title" }, "Cart"),
                h("span", { className: "react-muted" }, `${lines.length} items`),
            ]),
            lines.length
                ? h(
                      React.Fragment,
                      null,
                      h(
                          "table",
                          { className: "react-table" },
                          h(
                              "thead",
                              null,
                              h("tr", null, [
                                  h("th", null, "Product"),
                                  h("th", null, "Qty"),
                                  h("th", null, "Price"),
                                  h("th", null, "Disc %"),
                                  h("th", { className: "react-right" }, "Total"),
                                  h("th", null, ""),
                              ])
                          ),
                          h(
                              "tbody",
                              null,
                              lines.map((l) =>
                                  h(CartRow, {
                                      key: l.product_id,
                                      line: l,
                                      onChange: onChangeLine,
                                      onRemove,
                                  })
                              )
                          )
                      ),
                      h("div", { className: "react-field" }, [
                          h("div", { className: "react-label" }, "Note"),
                          h("textarea", {
                              className: "react-input",
                              placeholder: "Optional note",
                              value: note,
                              onChange: (e) => onNote(e.target.value),
                              rows: 2,
                          }),
                      ]),
                      h(
                          "div",
                          { className: "react-totals" },
                          h("div", null, [
                              h("div", { className: "react-muted" }, "Subtotal"),
                              h("div", { className: "react-strong" }, formatMoney(lines.reduce((a, l) => a + l.price * l.qty, 0))),
                          ]),
                          h("div", null, [
                              h("div", { className: "react-muted" }, "Discount"),
                              h(
                                  "div",
                                  { className: "react-strong" },
                                  formatMoney(lines.reduce((a, l) => a + (l.price * l.qty * (l.discount || 0)) / 100, 0))
                              ),
                          ]),
                          h("div", null, [
                              h("div", { className: "react-muted" }, "Total"),
                              h(
                                  "div",
                                  { className: "react-total" },
                                  formatMoney(lines.reduce((a, l) => a + l.total, 0))
                              ),
                          ])
                      ),
                      h(
                          "button",
                          { className: "react-primary", type: "button", onClick: onSubmit, disabled: submitting },
                          submitting ? "Saving..." : "Save Invoice"
                      )
                  )
                : h("div", { className: "react-muted" }, "Add products to start a cart")
        );

    const App = () => {
        const [loading, setLoading] = useState(true);
        const [error, setError] = useState("");
        const [products, setProducts] = useState([]);
        const [customers, setCustomers] = useState([]);
        const [stores, setStores] = useState([]);
        const [storeId, setStoreId] = useState(null);
        const [customerId, setCustomerId] = useState(null);
        const [cart, setCart] = useState([]);
        const [search, setSearch] = useState("");
        const [submitting, setSubmitting] = useState(false);
        const [note, setNote] = useState("");
        const [info, setInfo] = useState("");

        const loadData = async (term = "") => {
            setError("");
            const payload = term ? { term } : {};
            const data = await api("/react/pos/data", payload);
            setProducts(data.products || []);
            setCustomers(data.customers || []);
            setStores(data.stores || []);
            if (!storeId && data.stores && data.stores.length) {
                setStoreId(data.stores[0].id);
            }
        };

        useEffect(() => {
            loadData().catch((err) => setError(err.message || "Failed to load data")).finally(() => setLoading(false));
        }, []);

        const visibleProducts = useMemo(() => {
            if (!search) return products;
            const term = search.toLowerCase();
            return products.filter((p) => (p.name || "").toLowerCase().includes(term) || (p.code || "").toLowerCase().includes(term));
        }, [products, search]);

        const addToCart = (product) => {
            setCart((prev) => {
                const exists = prev.find((p) => p.product_id === product.id);
                if (exists) {
                    return prev.map((p) => (p.product_id === product.id ? { ...p, qty: p.qty + 1, total: (p.qty + 1) * p.price * (100 - (p.discount || 0)) / 100 } : p));
                }
                return [
                    ...prev,
                    {
                        product_id: product.id,
                        name: product.name,
                        code: product.code,
                        price: product.price || 0,
                        qty: 1,
                        discount: 0,
                        total: (product.price || 0) * 1,
                    },
                ];
            });
        };

        const updateLine = (line) => {
            const total = (line.price || 0) * (line.qty || 0) * (100 - (line.discount || 0)) / 100;
            setCart((prev) => prev.map((p) => (p.product_id === line.product_id ? { ...line, total } : p)));
        };

        const removeLine = (productId) => setCart((prev) => prev.filter((p) => p.product_id !== productId));

        const submit = async () => {
            if (!storeId) {
                setError("Select a store first.");
                return;
            }
            if (!cart.length) {
                setError("Add at least one product.");
                return;
            }
            setSubmitting(true);
            setError("");
            setInfo("");
            try {
                const payload = {
                    store_id: storeId,
                    customer_id: customerId,
                    note,
                    lines: cart.map((l) => ({
                        product_id: l.product_id,
                        qty: l.qty,
                        price: l.price,
                        discount: l.discount,
                    })),
                };
                const res = await api("/react/pos/submit", payload);
                if (res.error) {
                    setError(res.error);
                } else {
                    setInfo(`Invoice #${res.header_id} saved. Total ${formatMoney(res.total || 0)}.`);
                    setCart([]);
                    setNote("");
                }
            } catch (err) {
                setError(err.message || "Failed to submit.");
            } finally {
                setSubmitting(false);
            }
        };

        if (loading) {
            return h("div", { className: "react-card" }, "Loading data…");
        }

        if (error && !products.length && !stores.length) {
            return h("div", { className: "react-card error" }, error);
        }

        return h(
            "div",
            { className: "react-shell" },
            info && h("div", { className: "react-banner success" }, info),
            error && h("div", { className: "react-banner error" }, error),
            h(
                "div",
                { className: "react-grid-2" },
                h("div", { className: "react-card" }, [
                    h("div", { className: "react-title mb" }, "Session"),
                    h(Selector, {
                        label: "Store",
                        value: storeId,
                        onChange: setStoreId,
                        options: stores,
                        placeholder: "Pick a store",
                    }),
                    h(Selector, {
                        label: "Customer (optional)",
                        value: customerId,
                        onChange: setCustomerId,
                        options: customers,
                        placeholder: "Walk-in",
                    }),
                    h(
                        "div",
                        { className: "react-actions" },
                        h(
                            "button",
                            { className: "react-secondary", type: "button", onClick: () => loadData(search).catch((err) => setError(err.message)) },
                            "Refresh lists"
                        )
                    ),
                ]),
                h(ProductList, { products: visibleProducts, term: search, onTerm: setSearch, onAdd: addToCart })
            ),
            h(Cart, {
                lines: cart,
                onChangeLine: updateLine,
                onRemove: removeLine,
                onSubmit: submit,
                submitting,
                note,
                onNote: setNote,
            })
        );
    };

    if (rootEl) {
        createRoot(rootEl).render(h(App));
    }
})();
