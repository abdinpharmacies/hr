Reference commit: `7d499f8b06406949d9c6aae79ae869c81fde2167` — Alhassan Hossny — 2026-12-21
Subject: ab_sales/Perf: prioritize invoice store employees in POS salesperson search

Current changes before commit:

- Interpret UTC invoice and return timestamps correctly in Bill Wizard cards and details, then format them with the Odoo user's timezone and language.
- Preserve native Date values and explicit ISO timezone offsets; apply daylight-saving rules without adding a fixed offset.
- Convert sales and return date-filter boundaries from the selected local calendar day to UTC. Use an exclusive next-day boundary so early-morning and last-second records are handled correctly across daylight-saving changes.
- Preserve invoice creation time through cashier settlement. No changes to the cashier screen, stored timestamps, Central code, access rules, dependencies, or database schema.

Files changed:
- `models/ab_sales_ui_api_bill_wizard_inherit.py`
- `static/src/bill_wizard/bill_wizard_action.js`
- `changelog.d/2026-12-22-bill-wizard-timezone.md`

Validation:
- Reproduced the original Bill Wizard display offset and exclusion of early-morning invoices using the unchanged source.
- Passed 56 JavaScript regression checks using Odoo 19's bundled Luxon/date utilities, including Cairo/UTC browser zones, multiple user zones, winter/summer dates, midnight, Arabic formatting, ISO offsets and invalid input.
- Passed six isolated Odoo tests covering actual date queries, sales/return day boundaries, Cairo and New York daylight-saving transitions, reversed/open/invalid ranges, cashier settlement preserving creation time, receipt timestamps, and denied public-user access.
- Upgraded only `ab_sales` successfully in an isolated database.
- Verified the actual Bill Wizard list and detail UI in Chrome in English and Arabic with a UTC browser and Cairo user. The saved invoice shows noon for 10:00 UTC and agrees with text/A4 HTML receipts. Date filtering includes the early-morning sale and return while excluding the next local day. No JavaScript modules failed to load.
- Test-only fixtures use mocked import/session/drawer boundaries in the isolated database; no production transactions were created or modified.
- No new user-facing strings were introduced; existing English/Arabic catalogs remain unchanged.
- Validation artifacts: `/tmp/bill-wizard-timezone-fix/`. No commit or production deployment was performed.
