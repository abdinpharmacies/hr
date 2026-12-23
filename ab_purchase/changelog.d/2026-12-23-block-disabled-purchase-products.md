7d4ac2e0 | Hossam Elsheikh | 2026-12-22 | ab_purchase/Automatically fill selling and purchase prices using valid purchase history, without interrupting purchase entry when an older record has missing conversion information.

- Fill purchase and selling prices from usable purchase history and skip records with incomplete conversion data.

Files changed:

- ab_purchase/changelog.d/2026-12-21-purchase-price-autofill.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py

Current changes before commit:

- Warn immediately and clear the product selection when purchasing is disabled on the product or its product card.
- Reject restricted products on new invoice lines and when replacing a line's product, including selection through the inventory source. Preserve existing lines and trusted EPlus historical imports.
- Provide the warning in both Arabic catalogs.

Files changed:

- ab_purchase/changelog.d/2026-12-23-block-disabled-purchase-products.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/purchase_unit.py
- ab_purchase/models/submitted_edit.py

Verification:

- Ran the purchase line onchange as a real Data Entry user and verified English and Arabic warnings, the cleared selection, and normal selection of an allowed product.
- Verified rejection of direct, batched, delegated and defaulted creation, product replacement and source changes. Verified the master-card rule and the historical EPlus exception.
- Checked both Arabic catalogs with msgfmt. Live invoice and product records were not changed during verification.
