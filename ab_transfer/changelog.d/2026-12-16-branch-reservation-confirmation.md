fcea4443 | demo-erp19 | 2026-12-15 | ab_transfer: manage pending inventory by net batch balance

- Added the Central batch staging workflow.

Files changed:

- ab_transfer/models/pending_reservation.py
- ab_transfer/models/reservation.py

Current changes before commit:

- Block manual Central Save for enrolled Branch stores while retaining To Store and To Main.
- Let the original Branch request confirm a counted reservation release exactly once.
- Preserve the previously deployed read-only pending inventory header overview.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-branch-reservation-confirmation.md
- ab_transfer/changelog.d/2026-12-16-pending-store-headers.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/pending_reservation.py
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py
