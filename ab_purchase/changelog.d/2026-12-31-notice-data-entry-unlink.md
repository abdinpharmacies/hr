# Data Entry removal of pending purchase notice lines

## Reference commit

- Commit: `34826292cb8c3e340434629dd95a167f65d79d5e`
- Author: demo-erp19 <demo-erp19@abdinpharmacies.com>
- Date: 2026-12-31 13:50:06 +0000
- Original subject: `feat(ab_purchase): add draft line removal and full credit suggestions`
- Adds draft line guards, serialized approval/editing and full credit suggestions.
- Files changed: `__manifest__.py`, `models/__init__.py`, `models/ab_purchase_notice_header.py`, `models/ab_purchase_notice_line.py`, `models/notice_batches.py`, `models/notice_amounts.py`, `models/notice_edit.py`, `views/ab_purchase_notice_header.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/2026-12-31-notice-draft-amount-workflow.md`.

## Current changes before commit

- The user explicitly submitted the required `carrot` approval after reviewing the existing-role permission change.
- Enable unlink only for `ab_purchase_notice_line` on the existing Purchase Data Entry ACL.
- Apply the existing `header_id.status = pending` record rule to unlink.
- Keep notice-header, purchase-header and product-source unlink grants unchanged; create no new role or membership.
- Retain server guards against saved notices, posted journals and posted inventory, including bulk removal and direct ORM calls.
- Bump the module to `19.0.1.0.9` and mark the workflow's permission gate approved.

Files changed:

- `ab_purchase/security/ir.model.access.csv`
- `ab_purchase/security/record_rules_purchase_notice_header.xml`
- `ab_purchase/__manifest__.py`
- `ab_purchase/changelog.d/2026-12-31-notice-draft-amount-workflow.md`
- `ab_purchase/changelog.d/2026-12-31-notice-data-entry-unlink.md`

## Verification

- Upgraded only `ab_purchase` on Demo `erp19`; confirmed the targeted ACL and rule unlink flags changed from false to true.
- Ten rollback-only checks passed with existing ordinary Data Entry user 2667, without adding groups or accounting permissions.
- Verified individual and bulk removal from pending notices, preserving the empty draft and original source.
- Verified no header/invoice/source unlink grant and no approval permission; saved-line removal and saved-notice line insertion were rejected.
- Verified Data Entry cannot remove pending lines with posted inventory or a posted journal.
- No Production rollout and no table-column changes.
