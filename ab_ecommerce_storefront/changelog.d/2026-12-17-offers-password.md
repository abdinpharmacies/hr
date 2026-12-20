# Offers permission and employee password action — 2026-12-17

## Current changes before commit:

- Add Manage Offers as an eighth checkbox in both staff editors, translated as إدارة العروض.
- Grant the native sales-manager capabilities needed by offer forms while retaining the storefront operation restrictions. Offer access does not grant staff administration, order access, product editing, general reports or price-list administration.
- Gate the offer menus and offer/loyalty model access using the independent operation. Keep existing native company rules and require product-edit permission for optional verified-brand linking during spreadsheet imports.
- Add Change Password to the employee detail header for system administrators. Open Odoo's native administrator password wizard, explicitly scope it to the selected employee, and retain administrator/company checks on direct calls. The native wizard clears its temporary password values after success.
- Preserve the existing module-scoped password visibility widget and unrelated working-tree changes.
- Maintain both Arabic catalogs using a fresh Odoo POT export and a task-scoped runtime translation import.

## Native administrator-dialog follow-up

- Route the detail-screen button through the core `res.users.action_change_password_wizard()` action and the native `change.password.wizard` model.
- Override incoming active-record context with the validated selected user, avoiding changes to the caller or another selected account.
- Keep existing module XML IDs and the earlier custom dialog available for existing references; the employee header now uses the standard Odoo flow.
- Re-run all 38 tests with the native wizard, verify its selected user and password-value cleanup, and retain denied non-admin/cross-company cases. Password writes are mocked in this test.

## Validation

- A separate database copy, `scratch_staff_offers_password_20261217`, was created from the prior isolated validation database. No live database or running user service was changed.
- The targeted storefront upgrade completed with exit 0, HTTP disabled, workers/cron threads 0, and ports 5069/5072.
- The final suite passed 38 test methods with 0 failures and 0 errors (40 statistics entries including setup/teardown). It covers offer grant/revocation, menu/ORM access, separation from product/order/report permissions, cross-company denial, the password action, confirmation and optional brand-linking restrictions.
- The earlier custom-dialog runtime English/Arabic checks confirmed eight operation choices, Manage Offers / إدارة العروض, Change Password / تغيير كلمة المرور, and both password inputs. The final native-dialog route is verified by the updated action/default-user/cleanup test. Both catalogs passed `msgfmt --check-format`.
- Password calls were mocked in the new action test; no existing account password was changed. External stock data was mocked by the existing suite. The copied database retains the previously documented unrelated legacy-schema and missing-filestore warnings.
- Existing clean-install blockers and native global Settings restrictions remain documented in the previous staff-operation change record. No deployment or browser interaction test is claimed.

Files changed:

- `ab_ecommerce_storefront/security/security_groups.xml`
- `ab_ecommerce_storefront/security/staff_operation_rules.xml`
- `ab_ecommerce_storefront/models/staff_directory.py`
- `ab_ecommerce_storefront/models/staff_permissions.py`
- `ab_ecommerce_storefront/wizard/staff_user.py`
- `ab_ecommerce_storefront/wizard/offer_sheet.py`
- `ab_ecommerce_storefront/views/staff_operation_views.xml`
- `ab_ecommerce_storefront/views/staff_user_views.xml`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/changelog.d/2026-12-17-offers-password.md`

## Relevant committed history

Commit: `123e3a7c`
Author: Mohamed Fawzy
Date: 2026-12-16
Original subject: `ab_ecommerce_storefront/IMP: add an administrator-managed staff directory`

- Establish the administrator-managed employee directory extended by these operations and password actions.
- The original file list and earlier validation are recorded in `2026-12-16-staff-operations.md`.
