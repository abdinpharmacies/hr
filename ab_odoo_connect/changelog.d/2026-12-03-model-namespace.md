169480cf8933ddf10563b127ef9189f614d3189f | Emadedeen | 2026-09-14 | ab_odoo_connect/ UPD recognize odoo 15 or 19

- Preserve the existing connection baseline.

Files changed:

- ab_odoo_connect/ab_odoo_connect.py

Current changes before commit:

- Route model traffic through the separate HTTP namespace using the same URL, database, encrypted key and branch identity.
- Preserve ordinary JSON-2 connections and existing request payloads.

Files changed:

- ab_odoo_connect/json2.py
- ab_odoo_connect/__manifest__.py
