79dbcc0f | erp19 | 2026-11-27 | ab_purchase/ FIX translation

- Updated Arabic purchase translations.

Current changes before commit:

- Record the branch receiver and approval revision on the central invoice when the POS confirms delivery.

- Keep the supplier journal on submission and post stock upon branch approval for enrolled stores. Scope notice availability to the received batch and preserve paid and bonus quantities on returns. Lock submitted invoice lines and their cost inputs after the journal posts.

Files changed:

- ab_purchase/models/ab_purchase_line.py
- ab_purchase/models/ab_purchase_header.py
- ab_purchase/models/ab_purchase_notice_header.py
- ab_purchase/models/ab_purchase_notice_line.py
- ab_purchase/i18n/ar.po
- ab_purchase/i18n/ar_001.po
- ab_purchase/changelog.d/2026-11-29-store-ledger.md
