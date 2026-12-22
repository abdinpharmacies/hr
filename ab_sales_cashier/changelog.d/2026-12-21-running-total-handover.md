5a94ffee7 | demo-erp19 | 2026-12-10 | Verify balanced cashier handovers before Central posting

- Reconcile declared cash, variances, and treasury transfers before posting the handover on Central.

Files changed (journal verification):

- ab_sales_cashier/models/journal_mirror.py

Current changes before commit:

- Allow Central to reconcile against posted wallet totals at a verified cutoff even when older journal serials have gaps. Keep incomplete cutoffs waiting and mismatches under review.

Files changed:

- ab_sales_cashier/README.md
- ab_sales_cashier/changelog.d/2026-12-21-running-total-handover.md
