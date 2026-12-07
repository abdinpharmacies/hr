Current changes before commit:

- Install the cashier with `ab_sales`, without the deleted inventory addon.
- Collect only Central-confirmed stock sales and refund only confirmed returns against settled invoices.
- Keep payment and refund records in the existing cashier journal.
- Use the scoped sales stock credential for drawer handover where one is configured.
- Remove external wallet lookup, settlement, and closing. Use the Odoo wallet allocation dialog and journal for every payment and refund.
- Send new POS payments to Central immediately when connected. For stores enabled for offline selling, collect locally only when the stock sale is awaiting delivery due to a Central outage.
- Let a validated cashier journal entry settle a read-only invoice without granting direct invoice edits.

Files changed:

- `ab_sales_cashier/__manifest__.py`
- `ab_sales_cashier/models/ab_sales_cashier_api.py`
- `ab_sales_cashier/models/ab_sales_cashier_close_wizard.py`
- `ab_sales_cashier/models/handover.py`
- `ab_sales_cashier/models/journal_workflow.py`
- `ab_sales_cashier/models/native_inventory.py`
- `ab_sales_cashier/models/split_payment.py`
- `ab_sales_cashier/i18n/ar.po`
- `ab_sales_cashier/i18n/ar_001.po`
- `ab_sales_cashier/security/ir.model.access.csv`
- `ab_sales_cashier/security/record_rules.xml`
- `ab_sales_cashier/static/src/cashier/cashier_action.js`
- `ab_sales_cashier/static/src/cashier/cashier_action.xml`
- `ab_sales_cashier/changelog.d/2026-12-06-stock-ledger-cashier.md`

9d0591427 | emadco88 | 2026-12-06 | ab_sales_cashier: exclude historical and unposted returns from the refund queue

- Restricted refund eligibility to posted returns against settled originals.

Files changed: `ab_sales_cashier/models/native_inventory.py`, `ab_sales_cashier/models/journal_workflow.py`, translations and changelog.
