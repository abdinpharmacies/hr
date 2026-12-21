aef1cb8cd | Hossam Elsheikh | 2026-12-21 | ab_sales/- Service products can be sold without stock or selecting a reason.

- Allow service sales without stock or a shortage reason; physical items still use the stock workflow.

Files changed:

- ab_sales/changelog.d/2026-12-21-pos-service-sales.md
- ab_sales/i18n/ar.po
- ab_sales/i18n/ar_001.po
- ab_sales/models/ab_sales_header.py
- ab_sales/models/ab_sales_pos_api.py
- ab_sales/models/stock_ledger.py
- ab_sales/views/ab_sales_unavailable_reason_required_views.xml

Current changes before commit:

- Sales Stock Operators can post sales stock without a separate Inventory Stores assignment. Existing branch store and company checks still apply.
- Call Center now implies Sales Stock Operator on the branch, so the integration user does not need both roles assigned manually.

Files changed:

- ab_sales/changelog.d/2026-12-21-call-center-stock-posting.md
- ab_sales/models/stock_ledger.py
- ab_sales/security/groups_sales.xml

Verification:

- Odoo 19 install and targeted upgrade passed in an isolated local database.
- Direct and inherited operators passed the posting check without an Inventory Stores assignment. A user without the role and stores outside the permitted scope were denied.
