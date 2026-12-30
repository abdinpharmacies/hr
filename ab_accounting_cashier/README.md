# Cashier Accounting reports

Open Cashier Accounting → Drawer Handover Reports. The screen reads existing posted handovers directly; it does not create reports or require Generate Report. Use Filters → Custom Period to open a Closing Date range directly, set its beginning and end, and Apply. Existing branch/cashier filters remain in place. Filters → Period still provides date presets. There is no separate period button. Select the desired rows (or all matching rows) and Print → Export Shift Excel; an individual closing also has an Export Shift Excel button. Refresh to see newly synchronized closings.

Visa/فيزا and Wallet/محفظة/محفظه account names are recognized when no explicit reporting category is configured. An explicit category takes precedence. Cash accounts map automatically. Other noncash accounts show a classification warning, without blocking browsing or export of the period.

Expected and declared amounts come only from saved closing reconciliation. Variances come from posted handover payment-account variance lines, excluding the short/over counterpart. Incoming Sales includes payment lines linked to the complete shift, excluding openings, refunds and transfers. Missing expected/declared figures are shown as blank and warnings appear on the row and in exported notes; missing data is not invented. Mixed received/pending periods can be viewed and exported together.

Excel retains the supplied 21-column layout. Close-batch number, adjustments and closing error remain manual. Only the total difference formula includes manually entered adjustments. Existing saved period reports and their data are retained for compatibility, but the main menu no longer routes to their creation screen.

The report reads existing permanent cashier journal records directly; changing search filters never creates or deletes closing records. Existing account-guide links, treasury-transfer review and company/store access remain unchanged.

Deploy by upgrading ab_accounting_cashier to 19.0.2.2.0. No Branch changes or journal reposting required.

The export reproduces the supplied drawer-handover workbook formatting: Calibri fonts/sizes, template-coloured header, grey rows, thick/double borders, centered cells, exact column widths, 26.25pt rows, template date/number formats, RTL and shortage/overage colours. The packaged sheet_layout.json contains style metadata only, with no workbook transaction data. All 21 workbook columns appear in the Odoo list in the same order; manual Excel-only inputs remain readonly blank placeholders.
