Reference commit: `642041683` — emad-abdin-78 — 2026-12-25
Subject: ab_sales_historical_return/ FIX partial return

Current changes before commit:

- Use the same contract refund calculation for eligible historical bills in the draft and when posting.
- A verified historical contract return with a stock movement can have no cash refund even if the customer originally paid something. It still waits for Central confirmation before being marked saved.

Files changed:

- ab_sales_historical_return/changelog.d/2026-12-28-contract-return-repricing.md
- ab_sales_historical_return/models/historical_return.py
