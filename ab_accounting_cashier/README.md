# Cashier Accounting reports

Open Cashier Accounting → Drawer Handover Reports. Create a report, select company and From/To dates, then Generate Report. Each generated report and its shift rows are permanent, read-only snapshots. Create a new report to extract updated figures; previous reports are retained. Dates select shift closings in the current user timezone, while incoming sales include the complete linked shift.

Configure Close Report Category as Visa or Wallet for noncash payment accounts. Expected and declared amounts retain the saved closing reconciliation figures. Shortage/overage comes from posted handover variance lines on payment accounts, excluding the short/over counterpart. Incoming Sales shows posted payment lines linked to the close, excluding openings, refunds and transfers.

Export Shift Excel downloads the supplied 21-column layout. Close-batch number, adjustments and closing error are completed manually in Excel. Total difference includes adjustments entered there. Source notes are included. Cashier identity and current HR job title are captured at generation. Pending/unclassified closing data blocks generation with a specific warning.

Existing treasury-transfer review, account-guide links and role restrictions remain available. POS Accountant and Treasury Finance can generate reports in their permitted scope. Company/store restrictions apply to saved reports and individual result rows. Accounting Head Cashier retains treasury-transfer review.

Deployment: install/upgrade ab_accounting_cashier 19.0.2.0.0 after applying the companion restoration of ab_sales_cashier. The report addon explicitly depends on ab_hr and report_xlsx. No branch deployment or posting changes are required.

Verification: isolated Central database codex_accounting_shift_20261230; install and targeted upgrades on 5069/5072. Automated tests cover persistent snapshots, full-shift sales, handover variances, 21-column Excel, Arabic headers, user timezone, readonly results, and company/store access. No live database upgrade or browser test performed.
