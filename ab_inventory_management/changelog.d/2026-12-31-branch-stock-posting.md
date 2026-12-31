5cad51186 | erp19 | 2026-12-31 | ab_inventory_management/ FIX central stock validator

- Validate return stock against the recorded batch history.

Files changed:
- `ab_inventory_management/models/quarantine.py`

Current changes before commit:

- Continue to require correction or quarantine evidence for protected return batches when Central has not received the return document. Allow previously acknowledged returns whose stock receipt predates a price-only correction.

Files changed:
- `ab_inventory_management/models/quarantine.py`
- `ab_inventory_management/changelog.d/2026-12-31-branch-stock-posting.md`
