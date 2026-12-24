a2b26b67 | demo-erp19 | 2026-12-16 | ab_transfer: authorize Branch stock rejections on Central

- Allow authorized Branch receivers to reject pending receipts through Central.

Files changed:

- ab_transfer/README.md
- ab_transfer/__manifest__.py
- ab_transfer/changelog.d/2026-12-16-pending-stock-reject.md
- ab_transfer/models/reservation.py
- ab_transfer/models/workflow.py

Current changes before commit:

- Check reservation store and supplier eligibility only for notice lines that will post stock. Leave untouched rows from Get All Lines out of the check.

Files changed:

- ab_transfer/changelog.d/2026-12-23-partial-notice-reservations.md
- ab_transfer/models/reservation.py
