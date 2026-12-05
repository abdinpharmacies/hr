488b6e33e | emadco88 | 2026-12-05 | ab_central_sync/ FIX remove extra user branch rule

Current changes before commit:
- Add online purchase receipt review/approval and shortage review/issue/status for the existing branch v3 contract. Verify replica, origin, designated API user, store and reviewed data before posting. Keep confirmations and movements atomic and replay-safe.
- Reconcile branch-owned shortage lines without receiving invoices. Return per-line snapshot credits for deductions already reflected in inventory.

Files changed:
- ab_central_sync/__manifest__.py
- ab_central_sync/controllers/gateway.py
- ab_central_sync/models/__init__.py
- ab_central_sync/models/online_stock.py
- ab_central_sync/models/branch_sales.py
- ab_central_sync/i18n/ar.po
- ab_central_sync/i18n/ar_001.po
- ab_central_sync/API_SETUP.md
- ab_central_sync/workflow.md
- ab_central_sync/changelog.d/2026-12-05-online-confirmations.md
