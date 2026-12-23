7d4ac2e0 | Hossam Elsheikh | 2026-12-22 | ab_purchase/Automatically fill selling and purchase prices using valid purchase history, without interrupting purchase entry when an older record has missing conversion information.

- Fill purchase and selling prices from usable purchase history and skip records with incomplete conversion data.

Files changed:

- ab_purchase/changelog.d/2026-12-21-purchase-price-autofill.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py

Current changes before commit:

- Move up and down within the same quantity or price column in draft purchase invoices.
- Validate the current line before moving. Keep focus at the edge of the list and when the destination is read-only.
- Keep the standard keyboard handling for scan confirmation, dropdowns and Tab navigation. Scope the renderer to draft invoice lines.

Files changed:

- ab_purchase/__manifest__.py
- ab_purchase/changelog.d/2026-12-23-purchase-line-keyboard-navigation.md
- ab_purchase/static/src/draft_line_navigation.js
- ab_purchase/views/ab_purchase_header.xml

Verification:

- Tested keyboard focus and event handling in Chrome using a draft table fixture. Verified adjacent row movement, invalid input, read-only targets, first and last rows, repeated key presses, and passthrough of Enter, Tab and dropdown arrow keys.
