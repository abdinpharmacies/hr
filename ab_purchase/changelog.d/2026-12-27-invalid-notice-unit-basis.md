0005ec27 | hager yasser | 2026-12-27 | refactor(ab_purchase): replace return batch dialog with inline search

- Restored the standard inline source selector while preserving availability filtering and return workflow boundaries.

Current changes before commit:

- Validate each selected source's existing product, unit and recorded stock conversion before calculating return availability. Return zero availability for invalid historical sources without dividing by zero or changing their recorded values.
- Preserve readable existing lines, keep valid sources working in mixed recordsets, and leave the existing source-specific submission validation in place. Invalid data is not made returnable or automatically recalculated from current product units.
- No schema, dependency, security, shared source-model, translation-string or stock-posting changes.

Files changed:

- ab_purchase/models/notice_batches.py
- ab_purchase/CHANGES_SUMMARY_AR.md
- ab_purchase/changelog.d/2026-12-27-invalid-notice-unit-basis.md

Verification:

- Reproduced the exact ZeroDivisionError through ab_purchase_notice_line.onchange before the fix using an isolated local legacy fixture with a zero recorded unit factor.
- Passed 39 new local regression checks covering zero, negative, infinite and NaN values in all three recorded conversion factors, real onchange, mixed valid/invalid records, dropdown exclusion, existing-line reads and submit-time rejection. Evidence: /tmp/notice-invalid-basis-before.txt and /tmp/notice-invalid-basis-after.txt; driver: /tmp/notice_invalid_basis_regression.py.
- Re-ran all 55 inline-search, first-save, stale-stock, invoice, access, company and archive checks successfully. Evidence: /tmp/notice-inline-after-unit-fix.txt. All fixture changes were rolled back.
- Targeted ab_purchase upgrade on local isolated database codex_opening_clean_20261224 succeeded on ports 5069/5072, workers=0, max-cron-threads=0. Existing English/Arabic validation messages are reused; no new translations are required.
- Demo diagnosis on erp19 tested 18 real sources: 10 eligible products passed onchange and draft save; seven historical sources reproduced the division error and a current-unit membership validation; another invalid historical source had no division error when no physical stock required conversion. All eight historical samples had zero recorded factors. All diagnostic documents were rolled back; no new return was submitted.
- Tested this guard against the same 18 real sources using a temporary alternate ab_purchase copy in a separate no-HTTP Odoo process, without editing deployed source. All onchange cases passed, the 10 eligible products saved, invalid existing lines read with zero availability and all invalid-source submissions were rejected by the original validation. The test transaction was rolled back.
- The fix remains local and uncommitted. It has not been installed in the running demo service or production. The already deployed inline-selector commit required a separate normal demo module upgrade and asset refresh to update stale database views.

- After the demo view upgrade, the running standard selector was checked against all 18 real source IDs: the 10 eligible sources were returned and all eight invalid historical sources were excluded. The runtime view now includes its domain and no-create option. No browser click-through or Native posting was exercised.
