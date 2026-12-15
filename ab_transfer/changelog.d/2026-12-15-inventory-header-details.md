9c024fe2 | Hossam Elsheikh | 2026-12-15 | ab_transfer/FEAT: Add read-only Inventory Headers report for transfers and purchase receipts

- List inventory headers under Sales → Reports for internal users.

Files changed:

- ab_transfer/changelog.d/2026-12-15-inventory-headers.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/views/transfer.xml

Current changes before commit:

- Open a read-only detail form from each visible inventory header. Show the store, transfer or receipt information, pending counts, references and audit history.
- Let users with inventory read access inspect permitted stock movements and open each line in a read-only dialog. Restrict the cost and tax columns to Settings and transfer managers with movement access.
- Keep the existing Pending Inventory action and all security settings unchanged. Include Arabic labels for the new views and the movement values they display.

Verified the module upgrade, store visibility, read-only navigation, cost visibility and English and Arabic labels in an isolated Odoo 19 database.

Files changed:

- ab_transfer/changelog.d/2026-12-15-inventory-header-details.md
- ab_transfer/i18n/ar.po
- ab_transfer/i18n/ar_001.po
- ab_transfer/views/transfer.xml
