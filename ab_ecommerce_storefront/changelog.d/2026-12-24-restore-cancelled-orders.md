# Restore cancelled website orders

## Current changes before commit:

- Add Restore Order / استعادة الطلب to the website order followup form, under the existing Follow Up Orders operation and native administrator order access.
- Save the original native order state on cancellation and restore quotation, quotation sent or confirmed order while preserving the order and tracking references. Repeated cancellation preserves the original saved state.
- Recover older orders from the latest native status tracking entry in English or Arabic; refuse restoration when the previous state cannot be identified.
- Check role, header/line write access, website, company and warehouse before using existing scoped confirmation privileges. Protect the saved state with administrator field access.
- Restore confirmed orders through native confirmation and authoritative stock reservation; preserve cancelled/completed stock operations and roll back all restoration work if any order fails.
- Export the module POT from Odoo 19, merge task terms into both Arabic catalogs and verify the translated form button.

Files changed:

- `models/sale_order.py`
- `views/call_center_order_views.xml`
- `i18n/ab_ecommerce_storefront.pot`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/current.md`
- `changelog.d/2026-12-24-restore-cancelled-orders.md`

## Validation

- Targeted `ab_ecommerce_storefront` upgrade exited 0 on local scratch database `scratch_staff_offers_password_20261217`, using `/tmp/seo-operations-validation.conf`, this checkout before legacy addons, HTTP disabled, ports 5369/5372 and workers/cron disabled. Registry and changed views loaded. Existing legacy-import models have missing tables and produce registry errors during upgrades; this is not clean-install evidence and no unrelated schema repair was attempted.
- Sixteen rollback-only check groups passed in `outputs/validation/order-restore-20261224/check.py`: all three original states, repeated cancellation/restoration, native picking reservation, unauthorized staff/public callers, administrator access with native sales ACLs, historical tracking, missing history, stock shortage, non-website targets, company isolation, protected saved-state writes, mixed-state batches, atomic batch failure, bilingual form labels and Arabic historical tracking.
- Both Arabic catalogs pass `msgfmt --check-format`; Python AST, XML parsing and `git diff --check` pass. Runtime form labels differ between `en_US` and installed Arabic `ar_001`. The alternate `ar` catalog was checked statically; that language code is inactive in scratch.
- Final workflow log: `/tmp/restore-order-check-final.log`. Upgrade logs: `/tmp/restore-order-upgrade.log` and `/tmp/restore-order-translations.log`. One intermediate run hit a scratch serialization conflict while upgrade and workflow checks overlapped; the final workflow run was sequential and passed.
- No deployment, live database change, service restart, external database call or outbound message. Test fixtures roll back. Browser interaction and full module suite were not run.

## Recent relevant commit

Commit: `695f551d43603841aab54994b8a009aff1436358`
Author: Mohamed Fawzy
Date: 2026-12-23
Original subject: `ab_ecommerce_storefront/IMP: restore scoped staff operation permissions`

- Allow order followup staff to confirm/cancel website orders through checked native stock operations and mark dispatched orders delivered.

Files changed:

- `models/staff_permissions.py`
- `models/sale_order.py`
- `views/call_center_order_views.xml`
