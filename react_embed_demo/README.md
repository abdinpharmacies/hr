# React POS Embed (Odoo 19)

This add-on hosts an offline React POS page inside Odoo 19. React + ReactDOM are vendored under `static/lib/`, the POS UI lives in `static/react-app/`, and JSON routes talk to your Odoo models (`ab_product`, `ab_customer`, `ab_sales`, `ab_store`).

## How to install / try
1. Ensure `replica_addons` is in your `addons_path` (e.g., `config/replica19.conf` already points there).
2. Update the app list and install **React POS Embed** (`react_embed_demo`).
3. Open **Custom → React POS → Open POS** or browse to `/react/demo`.
4. Pick a store, optionally pick a customer, add products, adjust qty/price/discount, then hit **Save Invoice**. It creates an `ab_sales_header` with `ab_sales_line` lines and status `saved`.

## Endpoints
- `/react/pos/data` (JSON, auth=user, CSRF off): returns products/customers/stores; accepts optional `term` to filter.
- `/react/pos/submit` (JSON, auth=user, CSRF off): creates `ab_sales_header` + `ab_sales_line` values.

## Swap in your own React build (offline)
- Build your React app with your favorite tool, outputting to `static/react-app/` with entry `main.js` (and optional `style.css`).
- Keep the vendored React libraries under `static/lib/` or replace them with your own bundle and update `__manifest__.py` assets accordingly.
- Example Vite config (no hashed filenames):
  ```js
  import { defineConfig } from "vite";
  import react from "@vitejs/plugin-react";

  export default defineConfig({
      plugins: [react()],
      base: "",
      build: {
          outDir: "static/react-app",
          assetsDir: "assets",
          rollupOptions: {
              output: {
                  entryFileNames: "main.js",
                  chunkFileNames: "assets/[name].js",
                  assetFileNames: "assets/[name][extname]",
              },
          },
      },
  });
  ```
- If you change filenames, also update `assets` in `__manifest__.py`.
