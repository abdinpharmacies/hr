a0d9b9d6 | demo-erp19 | 2026-12-24 | ab_transfer/FIX: return validated purchase notice lines

- Keep the validated lines when submitting a notice against reserved stock.

Files changed:

- ab_transfer/changelog.d/2026-12-23-partial-notice-reservations.md
- ab_transfer/models/reservation.py

Current changes before commit:

- Keep supplier notice debits and net receipts tied to the original stock count when a pending purchase used a fractional quantity, including quantities with a whole-unit part.

Files changed:

- ab_transfer/changelog.d/2026-12-24-fractional-package-net-receipt.md
- ab_transfer/models/pending_reservation.py
