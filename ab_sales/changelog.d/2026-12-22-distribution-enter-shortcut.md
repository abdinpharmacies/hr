3da8c897 | hager yasser | 2026-12-22 | ab_sales/FEAT: add POS stock distribution and automatic return allocation

- Added the stock distribution workflow in the reference commit.

Current changes before commit:

- Register Enter through the Odoo hotkey service for the active distribution dialog, including editable quantity inputs and footer focus.
- Trigger the actual Distribute button so keyboard and mouse actions use the same validation and apply handler.
- Remove the body-only keydown handler to avoid duplicate handling; Escape and other dialogs retain their existing behavior.

Files changed:
- ab_sales/static/src/pos/stock_distribution.js
- ab_sales/static/src/pos/stock_distribution.xml
- ab_sales/changelog.d/2026-12-22-distribution-enter-shortcut.md

Validation:
- Passed JavaScript syntax, XML parsing and Distribute button-reference wiring checks, plus git diff --check.
- No new user-facing text; existing English, ar and ar_001 messages are unchanged.
- No database records, test data, production updates, deployment or commit performed.
