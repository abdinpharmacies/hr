34485194 | hager yasser | 2026-10-15 | ab_sales_contract/FEAT(#21055): Enforce Allowed Customers for Promotions(part2)

- Kept customer eligibility in contract and promotion calculations.

Files changed:
- ab_sales_contract/changelog.d/2026-10-15-promotion-customer-context.md
- ab_sales_contract/models/ab_sales_pos_api_contract.py
- ab_sales_contract/models/ab_sales_ui_api_contract.py
- ab_sales_contract/static/src/pos/pos_action_contract_patch.js

Current changes before commit:

- Delegate stored-invoice receipt preparation to the shared sales renderer instead of maintaining a separate contract-specific lookup.
- Keep unsaved contract and promotion pricing behavior unchanged.

Files changed:
- ab_sales_contract/models/ab_sales_ui_api_contract.py
- ab_sales_contract/changelog.d/2026-12-24-shared-receipt-rendering.md

Validation:
- Passed 71 local rendering, direct-print capture, saved-invoice scope, draft metadata and side-effect checks across ordinary, promotion, zero-pay contract and partial-pay contract receipts in A4 and POS 80mm formats.
- Cashier already used the Bill Wizard renderer before this change; parity and payment-method details were verified without changing cashier code.
- Targeted upgrades passed on the isolated local codex_receipt_parity_20261224 database; Arabic catalogs passed format checks. No new user-facing source strings were added.
- No changes to local dev-migrate19 or any server. Physical printers were not used.
