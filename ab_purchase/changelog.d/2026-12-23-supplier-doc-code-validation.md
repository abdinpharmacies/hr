7d4ac2e0 | Hossam Elsheikh | 2026-12-22 | ab_purchase/Automatically fill selling and purchase prices using valid purchase history, without interrupting purchase entry when an older record has missing conversion information.

- Fill purchase and selling prices from usable purchase history and skip records with incomplete conversion data.

Files changed:

- ab_purchase/changelog.d/2026-12-21-purchase-price-autofill.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py

Current changes before commit:

- Warn immediately when a supplier already has the entered purchase invoice Doc Code. Use the same case-insensitive, space-trimmed check during creation and when changing an invoice's supplier or code.
- Serialize competing saves for the same supplier. The first valid save keeps the code, and a competing duplicate receives the same warning as manual entry. Existing invoices and their accounting and inventory records are preserved.
- Translate the duplicate warning in both Arabic catalogs.

Files changed:

- ab_purchase/changelog.d/2026-12-23-supplier-doc-code-validation.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_header.py

Verification:

- Exported the Odoo 19 POT and checked both PO files with msgfmt. Verified the invoice onchange message in English and ar_001.
- Verified the same code is accepted for another supplier and on the original invoice. Duplicate write, batch creation and Duplicate with an existing code were all rejected.
- Two independent Central transactions attempted the same code. The first committed PrePending draft 363308 with unposted journal 515144 and no stock movement. The second was rejected with the duplicate message.
