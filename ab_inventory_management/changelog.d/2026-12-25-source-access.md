# 3edb47025a14622a3485f2d1e3262f04197f27cf

Author: Hossam Elsheikh
Date: 2026-12-25
Original subject: ab_inventory_management/add central barch hold and stock correction

## Current changes before commit:

- Limit the correction batch rule to reads so existing purchase and opening-balance permissions govern batch creation and changes.
- Let Settings administrators reopen their own new batches before the first inventory movement and retain the assigned-store and company scope for other correction users.

Files changed:

- `security/record_rules.xml`
- `changelog.d/2026-12-25-source-access.md`

Verified after a targeted upgrade on a disposable Odoo 19 database. Administrator created and reopened purchase and opening-balance drafts, and correction-only managers retained scoped reads without direct batch creation.
