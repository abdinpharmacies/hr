8c91cb7306c4c8d7fb3bb42308a3289366361e04 | emadco88 | 2026-12-19 | ab_sales_cashier UPD send to central

- Added Central cashier accounts and treasury transfers while keeping them outside drawer openings and shift closure.

Files changed:
- `__manifest__.py`
- `models/journal.py`
- `models/journal_workflow.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-12-19-treasury-to-central.md`

Current changes before commit:

- Round the committed sale or refund total using the store company currency, with the existing environment company fallback, before validating payment allocations. This matches the amount displayed by the payment dialog and allows four-decimal document totals to settle at the displayed currency amount.
- Preserve strict two-decimal validation of entered allocations, exact payment totals, wallet and document access checks, drawer ownership, and duplicate payment protection.
- No user-facing strings were added or changed; both Arabic translation catalogs remain unchanged.

Files changed:
- `models/journal_workflow.py`
- `changelog.d/2026-12-20-settlement-currency-rounding.md`

Validation:
- Clean installation and targeted `ab_sales_cashier` upgrade passed in disposable database `codex_cashier_rounding_20261220`, using HTTP/gevent ports 5069/5072 with HTTP and cron disabled. No Odoo ERROR or CRITICAL log entries occurred.
- Twelve regression tests passed against the loaded Odoo registry: four-decimal sale totals, split payments, rounding boundaries, store currency rounding, company currency fallback, refunds, underpayment/overpayment rejection, invalid entered precision, unavailable wallets, document read access, drawer ownership, and duplicate payment protection. Posting and session dependencies were isolated; no live invoice was settled.
- Development tests were kept outside the production addon at `/tmp/test_cashier_rounding.py`.
