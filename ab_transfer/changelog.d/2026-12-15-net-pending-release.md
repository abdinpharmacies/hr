5b25b18d | demo-erp19 | 2026-12-15 | ab_transfer/ UPD accept reservation pending_main

- Enabled same-store stock reservations and preserved their request references.

Files changed:

- ab_transfer/README.md
- ab_transfer/changelog.d/2026-12-15-same-store-reservations.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/__init__.py
- ab_transfer/models/inventory.py
- ab_transfer/models/reservation.py
- ab_transfer/views/transfer.xml

Current changes before commit:

- Put To Store, To Main, Save, and To Store All on batch balances. Keep the
  Lines tab read-only. Move signed net quantities through both pending
  stages before making them sellable.
- Preserve the ordinary Branch purchase-receipt confirmation, with any
  returned quantity excluded from the receipt payload.
- Reuse the original batch header for reservations and purchase credits.
- Show net pending reservations by batch and release only the remaining
  quantity to the same store. Preserve the individual ledger rows, including
  the negative pending movements posted by purchase returns.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-15-net-pending-release.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/models/__init__.py
- ab_transfer/models/inventory.py
- ab_transfer/models/pending_reservation.py
- ab_transfer/models/reservation.py
- ab_transfer/static/src/reservation_balances.js
- ab_transfer/static/src/reservation_balances.xml
- ab_transfer/views/transfer.xml
