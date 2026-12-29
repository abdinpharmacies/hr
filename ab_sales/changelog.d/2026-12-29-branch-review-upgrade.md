1875684c338f9ae35ece818daf26befb54c68951 | erp19 | 2026-12-28 | ab_sales_cashier/ FIX queue job receive

- Added the Central Branch Sync Review action and its list and form bindings.

Files changed:
- `ab_sales/views/sales_receiver.xml`

214c387b879a9c81dbd2243171e32265b4f3eee9 | hager yasser | 2026-12-29 | feat(ab_sales): add returns tab and return totals to central branch invoices

- Added invoice Returns and return totals; the committed Arabic catalogs contain unresolved merge markers.

Files changed:
- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`

Current changes before commit:

- Clear the Branch Sync Review action's existing view bindings before recreating its list and form bindings, preventing duplicate view modes during repeated module upgrades.
- Preserve the view definitions and business records; only this action's view bindings are recreated.
- Resolve merge conflict markers in both Arabic catalogs while retaining all translation entries from both sides.
- Increment the module version to 19.0.5.0.27.

Verification:
- Reproduce the original duplicate list binding failure on a repeated upgrade before the fix in the isolated codex_invoice_returns_20261228 database.
- Complete two consecutive module upgrades after the fix, with 17 checks passing after each upgrade.
- Verify exactly one list and one form binding, unchanged view definitions and invoice action bindings, unchanged invoice/return/inventory data, normal Administrator access to read-only review views, and the invoice Returns tab and totals. Verify Arabic translations for the Returns tab, total field, and review action.
- Parse the XML and validate the manifest version; validate both Arabic catalogs and pass git diff --check.

Files changed:
- `ab_sales/__manifest__.py`
- `ab_sales/i18n/ar.po`
- `ab_sales/i18n/ar_001.po`
- `ab_sales/views/sales_receiver.xml`
- `ab_sales/changelog.d/2026-12-29-branch-review-upgrade.md`
