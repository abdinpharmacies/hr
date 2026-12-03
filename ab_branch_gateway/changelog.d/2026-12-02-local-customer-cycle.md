Initial implementation | hagerYasser | 2026-12-01 | Branch model gateway

Current changes before commit:

- Fix native POS Customer creation when the customer module grants internal users read access only.
- Validate the caller store and shared Customer write policy before the service creates and queues the record; retain backend ACLs.
- Populate the required Central work phone from the validated POS contact number.
- Verify the actual local cycle, automatic scheduler and row isolation; document required permissions and manual retest evidence.
- Retain the normal customer workflow outside native gateway mode.

Files changed:

- ab_branch_gateway/__manifest__.py
- ab_branch_gateway/models/__init__.py
- ab_branch_gateway/models/customer.py
- ab_branch_gateway/README.md
