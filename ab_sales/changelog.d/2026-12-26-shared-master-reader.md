## Recent relevant commit

- Commit: `7f715c6a`
- Author: demo-erp19
- Date: 2026-12-26
- Original subject: ab_sales: grant Sales Managers read-only browsing
- Give Sales Managers read-only access to the Sales Configuration browsing menus.

Files changed: `__manifest__.py`, `changelog.d/2026-12-26-sales-manager-read-access.md`, `i18n/ar.po`, `i18n/ar_001.po`, `security/ir.model.access.csv`, `security/record_rules.xml`, `views/ab_sales_configuration.xml`, `views/sales_receiver.xml`.

## Current changes before commit:

- Add the Shared Master Models Reader role for Central and inherit Sales Stock API Reader without granting stock posting.
- Allow read-only replication of shared master data and limit external ID access to groups for user membership mapping.
- Translate the role name for both Arabic language codes.

Files changed: `changelog.d/2026-12-26-shared-master-reader.md`, `i18n/ar.po`, `i18n/ar_001.po`, `security/groups_sales.xml`, `security/ir.model.access.csv`, `security/record_rules.xml`.
