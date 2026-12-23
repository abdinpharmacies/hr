7d4ac2e0 | Hossam Elsheikh | 2026-12-22 | ab_purchase/Automatically fill selling and purchase prices using valid purchase history, without interrupting purchase entry when an older record has missing conversion information.

- Fill purchase and selling prices from usable purchase history and skip records with incomplete conversion data.

Files changed:

- ab_purchase/changelog.d/2026-12-21-purchase-price-autofill.md
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/models/ab_purchase_line.py

Current changes before commit:

- Duplicate a purchase invoice into PrePending with a distinct document code, copied product lines and a new unposted journal.
- Clear external identifiers, sync timestamps, receipt and posting data from the copy. Duplication makes no stock movements or journal postings.

Files changed:

- ab_purchase/changelog.d/2026-12-23-duplicate-purchase-invoice.md
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_line.py

Verification:

- Upgraded ab_purchase on Central's erp19 database. Called the invoice form's Duplicate method under Administrator permissions with the form action context.
- Purchase 363297 produced draft 363301 with unposted journal 515137. Imported purchase 363236 produced draft 363302 with unposted journal 515138 and cleared external identifiers.
- Both drafts have independent product lines. The original invoices, original journals and inventory movements were preserved. No stock movements or journal lines were created for either draft.
- A user without purchase access was denied and the request left no new invoice or journal. No read-only purchase account was available for the separate read-only scenario.
