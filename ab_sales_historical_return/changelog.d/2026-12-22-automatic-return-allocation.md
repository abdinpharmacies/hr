14d97d39 | emadco88 | 2026-12-19 | ab_sales FIX code=0 and always use large UoM

- Preserved zero product codes and converted historical return quantities through the largest configured sale unit in the preceding commit.

Files changed in reference commit:
- ab_sales_historical_return/models/historical_return.py
- ab_sales_historical_return/changelog.d/2026-12-19-largest-return-unit.md

Current changes before commit:

- Select the newest eligible registered batch automatically within the original product and store, falling back to the newest registered batch if all are expired. Net current stock is not a cap on a return credit.
- Freeze the selected source on submitted return lines. Reject a physical return without a mapped source and never create a fictitious source.
- Split proved unfulfilled quantities into financial-only return lines before stock quantities. Reject a shortage marker without verified quantity, rather than guessing its stock effect.
- Count prior confirmed unpaid returns toward quantity and amount limits and retain financial-return quantities separately.
- Allow financial-only historical refunds after Central confirms the document without manufacturing stock acknowledgements or movements. Physical credits still require Central's exact batch acknowledgement before credit or payout.
- Preserve the operation token and selected source through outages, retries and rejection; do not substitute another batch after an uncertain response.
- Remove historical manual batch-selector extensions and update the instructions and both Arabic catalogs.

Files changed:
- ab_sales_historical_return/README.md
- ab_sales_historical_return/models/historical_return.py
- ab_sales_historical_return/static/src/historical_return.xml
- ab_sales_historical_return/i18n/ar.po
- ab_sales_historical_return/i18n/ar_001.po
- ab_sales_historical_return/changelog.d/2026-12-22-automatic-return-allocation.md

Validation record and deployment gate:
- Before the instruction to stop test-data creation, actual isolated ORM checks covered zero-stock targets, eligible/expired ordering, missing-source rejection, unknown shortage quantities, financial-only/mixed splits, Central outages, acknowledgement-before-credit, payout gating, unpaid prior returns and retry idempotency.
- Final cleanup and translation changes were checked structurally only after that instruction. No further fixture or business data was created.
- The inspected existing Central acknowledgement handler rejects expired targets and expects every return line in its stock acknowledgement. Those incompatibilities block deployment of expired-fallback and mixed financial/stock historical cases. The existing reference response also does not supply an unfulfilled_qty value; flagged legacy lines without that evidence fail closed.
- Branch document and inventory wire formats are unchanged. Central modifications and live endpoint validation are outside this implementation; no Central files or live records were changed.
- No new fields, tables, groups, ACLs, dependencies or hooks. No commit or deployment performed.
