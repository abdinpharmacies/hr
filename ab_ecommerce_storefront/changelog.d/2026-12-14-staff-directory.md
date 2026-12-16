# Employee directory and administrator controls

## Current changes before commit:

- List all existing internal user accounts, including inactive accounts, in the selected companies instead of only creator-tracked staff accounts.
- Keep staff details read-only for Website designers. Only Settings administrators can create accounts, open the native user editor, or request password links.
- Reject non-administrator direct calls and cross-company or portal targets before opening the editor or sending password links.
- Preserve the existing tracked-account views and XML IDs, and maintain both Arabic catalogs.
- Set explicit list/form action sequences so opening the menu shows existing employee data instead of a blank detail form.
- Remove the company field from the employee detail screen.

Validation:

- Targeted storefront upgrade passed on `codex_ecom_translation_20261012` with this checkout first among custom addon roots.
- Rollback-only ORM checks verified existing/inactive employee visibility, portal/company exclusion, non-administrator write/edit/reset/wizard rejection, administrator editor/reset delegation, and view compilation.
- Password delivery was mocked; no password email was sent by the checks.
- Reproduced the incorrect computed action order (`form`, `list`), then loaded the updated view XML in a rollback-only check and verified the menu action uses `res.users` with the order (`list`, `form`).
- Both Arabic catalogs passed `msgfmt --check-format`. The new directory view and role labels were verified in `ar_001` after a scoped overwrite import of the task terms; the old validation database retained English view values during the ordinary upgrade.
- The older validation database reports unrelated missing legacy-model tables and filestore attachments; no live database or service was changed.

Files changed:

- `ab_ecommerce_storefront/models/__init__.py`
- `ab_ecommerce_storefront/models/staff_account.py`
- `ab_ecommerce_storefront/models/staff_directory.py`
- `ab_ecommerce_storefront/wizard/staff_user.py`
- `ab_ecommerce_storefront/security/ir.model.access.csv`
- `ab_ecommerce_storefront/views/staff_user_views.xml`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-12-14-staff-directory.md`

## Relevant committed history

Commit: `a28adac1c1a99500c6099fb50cda201fab932725`
Author: Mohamed Fawzy
Date: 2026-11-02
Original subject: `ab_ecommerce_storefront/FIX: allow admin deletion of staff users`

- Adjust staff-account user linkage to support administrator-managed account removal.

Files changed:

- `ab_ecommerce_storefront/models/staff_account.py`

Commit: `2ff4e9b1`
Author: Mohamed Fawzy
Date: 2026-11-02
Original subject: `ab_ecommerce_storefront/IMP: manage website staff users by creator`

- Introduce the creator-tracked staff list, account wizard, company guards, and Arabic labels; see the existing [staff-management change record](2026-11-02-website-staff-management.md) for its file list and original checks.
