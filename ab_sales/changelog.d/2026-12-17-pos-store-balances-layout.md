0b4d19f8 | Hossam Elsheikh | 2026-12-16 | ab_sales: Show all-branch stock and localize the balance dialog

- Show Central balances for all branches and localize the searchable balance dialog.

Files changed:

- ab_sales/static/src/pos/store_totals_dialog.xml

Current changes before commit:

- Focus branch search when the balance dialog opens and return focus to it after clearing a search.
- Show balances and their units in a two-column card layout on wider screens, using the Callcenter colors. Show cached status in the summary and remove the source column.

Files changed:

- ab_sales/changelog.d/2026-12-17-pos-store-balances-layout.md
- ab_sales/static/src/pos/store_totals_dialog.js
- ab_sales/static/src/pos/store_totals_dialog.scss
- ab_sales/static/src/pos/store_totals_dialog.xml
