Current changes before commit:

- Keep only the account catalog, journal header and journal line models on Central. Remove the previous wallet and treasury transaction models and their views and access grants.
- Store the close declaration and reconciliation on the matching posted handover. Preserve immutable journal amounts, the original receipt on retry, and the complete cutoff check.
- Keep current Branch journal delivery and account replication, apply company scope to the journal, and replace the dedicated cashier lock revision with the shared sales revision.
- Keep replica 112 (store 187) paused until it is ready to use the current close protocol.

Files changed:

- ab_sales_cashier/HANDOVER.md
- ab_sales_cashier/README.md
- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-10-central-journal-only.md
- ab_sales_cashier/controllers/handover.py
- ab_sales_cashier/i18n/ar.po
- ab_sales_cashier/i18n/ar_001.po
- ab_sales_cashier/models/__init__.py
- ab_sales_cashier/models/ab_sales_cashier_api.py (removed)
- ab_sales_cashier/models/ab_sales_cashier_close_wizard.py (removed)
- ab_sales_cashier/models/handover.py (removed)
- ab_sales_cashier/models/journal.py
- ab_sales_cashier/models/journal_mirror.py
- ab_sales_cashier/models/journal_receiver.py (removed)
- ab_sales_cashier/models/native_inventory.py (removed)
- ab_sales_cashier/models/wallet.py (removed)
- ab_sales_cashier/security/ir.model.access.csv
- ab_sales_cashier/security/record_rules.xml
- ab_sales_cashier/views/cashier_action.xml (removed)
- ab_sales_cashier/views/cashier_close_wizard.xml (removed)
- ab_sales_cashier/views/journal.xml
- ab_sales_cashier/views/native_inventory.xml (removed)
- ab_sales_cashier/views/wallet_handover.xml

Central deployment: upgraded `ab_sales_cashier` to 19.0.4.0.0 in `erp19` with replicas 75 and 78 stopped and replica 112 paused. Odoo restarted successfully. The cleanup removed ten obsolete tables, including the two approved stale reports; the three account definitions remain intact and the journal is empty.

Validation: live read-only checks verified the Arabic Close Reports action, company rules, replica 78's store and account scope, and rejection of paused replica 112. No live payment, refund, or handover was posted while the Branch senders were stopped.

05fd6f34 | demo-erp19 | 2026-12-10 | Receive Branch sales, stock, and cashier records independently

- Received Branch journal settlements independently from sales documents and stock movements.

Files changed:

- ab_sales_cashier/__manifest__.py
- ab_sales_cashier/changelog.d/2026-12-09-separate-document-sync.md
- ab_sales_cashier/models/journal_mirror.py
