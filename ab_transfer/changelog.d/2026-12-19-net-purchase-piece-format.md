Current changes before commit:

- Keep whole-piece purchase receipts compatible with Branch validation after subtracting pending supplier returns. Do not change the quantity.

Files changed:

- ab_transfer/changelog.d/2026-12-19-net-purchase-piece-format.md
- ab_transfer/models/pending_reservation.py
