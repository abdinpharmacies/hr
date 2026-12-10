Current changes before commit:

- Validate equal and opposite variance pairs against the declared wallet difference and the active Short/Over account, and validate treasury pairs against the declared transfers.
- Keep the monetary lines out of the Central journal until the handover matches the complete cutoff and confirmed counts. Retrying the original reference does not duplicate the lines.
- Verified the earlier cash shortage, Visa overage and treasury transfer against the live account catalog using read-only checks; missing, unbalanced or mismatched lines are rejected.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/README.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-10-balanced-handover.md
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_mirror.py

Central deployment: 19.0.4.0.1 is installed on `erp19`. Odoo restarted successfully; the Arabic close reports action is available and replica 112 remains paused. No new journal entry was created during validation.

0495acf4 | demo-erp19 | 2026-12-10 | ab_sales_cashier/ UPD Consolidate Central cashier handovers into the journal.

- Retained three permanent cashier models and moved close reports to the journal header.

Files changed (journal implementation):

- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_mirror.py
