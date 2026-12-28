Reference commit: `72ad26359` — emadco88 — 2026-12-05
Subject: ab_sales_contract: use the original sale for contract return pricing

Current changes before commit:

- Reprice the items still on the bill before and after a return, using the original line discounts, contract, and applied promotion. Refund the difference in the customer's liability.
- Verify the original pricing and retain the contract rules for fixed copays, bill caps, and invoice discounts.

Files changed:

- ab_sales_contract/changelog.d/2026-12-28-contract-return-repricing.md
- ab_sales_contract/i18n/ar.po
- ab_sales_contract/i18n/ar_001.po
- ab_sales_contract/models/ab_sales_header_inherit.py
- ab_sales_contract/models/ab_sales_return_header_inherit.py
