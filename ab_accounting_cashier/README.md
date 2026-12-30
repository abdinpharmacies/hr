# Cashier Accounting reports

Open Cashier Accounting → Drawer Handover Reports. The screen reads existing posted handovers directly; it does not create reports or require Generate Report. Select Period opens From/To date inputs. Show Shifts applies the inclusive local-date range to the list. Select the desired rows (or all matching rows) and Print → Export Shift Excel; an individual closing also has an Export Shift Excel button. Refresh to see newly synchronized closings.

Visa/فيزا and Wallet/محفظة/محفظه account names are recognized when no explicit reporting category is configured. An explicit category takes precedence. Cash accounts map automatically. Other noncash accounts show a classification warning, without blocking browsing or export of the period.

Expected and declared amounts come only from saved closing reconciliation. Variances come from posted handover payment-account variance lines, excluding the short/over counterpart. Incoming Sales includes payment lines linked to the complete shift, excluding openings, refunds and transfers. Missing expected/declared figures are shown as blank and warnings appear on the row and in exported notes; missing data is not invented. Mixed received/pending periods can be viewed and exported together.

Excel retains the supplied 21-column layout. Close-batch number, adjustments and closing error remain manual. Only the total difference formula includes manually entered adjustments. Existing saved period reports and their data are retained for compatibility, but the main menu no longer routes to their creation screen.

The date-input dialog is temporary UI state only. The report itself reads the existing permanent cashier journal records; dialog cleanup cannot delete any closing records. Existing account-guide links, treasury-transfer review and company/store access remain unchanged.

Deploy by upgrading ab_accounting_cashier to 19.0.2.1.0. No Branch changes or journal reposting required.
