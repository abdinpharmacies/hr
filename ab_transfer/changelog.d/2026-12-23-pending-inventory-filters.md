Current changes before commit:

- Add exact list filters for No stock pending, Stock pending and Review needed across all matching documents.
- Use a non-stored status field and PostgreSQL aggregation for historical movements. Retain the existing reservation projection for reservation headers and reuse Odoo's access rules.
- Verify that searches use one aggregation for paging and counting and preserve the Arabic labels.

Files changed:

- ab_transfer/changelog.d/2026-12-23-pending-inventory-filters.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/pending_reservation.py
- ab_transfer/views/transfer.xml

Verification:

- Compared native filter results with list badges on a sample of live headers, including historical notice movements.
- Verified all three filters across the full history and confirmed that Review needed returns distinct rows on consecutive pages. On Central, the Stock pending filter returned in under one second and the two historical filters took about eleven seconds during validation.
