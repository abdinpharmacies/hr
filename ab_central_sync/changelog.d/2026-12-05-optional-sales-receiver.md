Current changes before commit:
- Provide the stock API without accepting or acknowledging sales when only Central Sync is installed.
- Delegate the sales receipt action to the optional Branch Sales Receiver; retain the existing inventory dependency and branch stock API.

Files changed:
- API_SETUP.md
- __manifest__.py
- changelog.d/2026-12-05-optional-sales-receiver.md
- models/branch_sales.py
- workflow.md

Recent commit: 48dd266f4 | emadco88 | 2026-12-05 | ab_central_sync/ FIX deps
