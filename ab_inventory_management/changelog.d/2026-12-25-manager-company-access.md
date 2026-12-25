# b07b245a

Author: Hossam Elsheikh
Date: 2026-12-25
Original subject: ab_inventory_management/fix security group scope

## Current changes before commit:

- Let Inventory Management Managers complete corrections for any store in their allowed companies without HR assignments.
- Scope the store picker and server checks to the correction company. Require an eligible Branch replica before placing a hold.
- Remove the direct HR dependency and translate the updated store labels and validation text.

Files changed:

- `__manifest__.py`
- `changelog.d/2026-12-25-manager-company-access.md`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/correction.py`
- `models/stock.py`
- `security/record_rules.xml`
- `views/correction.xml`

Verified on a disposable Central database after a targeted upgrade. A manager with no HR assignments or other business roles completed corrections across two stores. Tests also covered company boundaries, missing or ambiguous enrollment, Administrator purchase and opening-balance access, and the Arabic store label.
