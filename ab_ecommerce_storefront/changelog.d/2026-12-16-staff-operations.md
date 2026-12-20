# Staff operation checkboxes — 2026-12-16

## Current changes before commit:

- Replace the native staff permission hierarchy with seven independent operation checkboxes, editable directly on the employee detail form, and an operation summary in the employee list.
- Restrict staff creation, editing, password links and the employee-management menu to system administrators, including direct RPC calls and company checks.
- Separate product images, product editing, barcode updates, inventory management, order/customer follow-up, business messages and website/reporting tools in menus, buttons and server access.
- Enable image editing on the Abdin product form and existing-product image batches without publishing products; keep barcode-only list access focused on barcode updates.
- Guard inventory jobs and their lines by company and warehouse, reject forged job results, and allow stock refresh without the bundled product import for inventory staff.
- Record old/new prices and costs, actor and timestamp in immutable company-scoped history.
- Maintain both Arabic catalogs and verify the operation names and form heading at runtime.
- See [permission validation and limitations](2026-12-16-staff-operations.md) for the 32 passing tests, upgrade evidence and existing installation blockers.

## Operation behavior

| Checkbox | Access |
| --- | --- |
| Product images | Main/pending images, product gallery and existing-product image batches; no publishing or product creation |
| Products | Create/edit products and publish/synchronize them; separate image/barcode choices remain required for those edits |
| Barcodes | Barcode update button, check dashboard and audited update workflow; no other catalogue header actions |
| Inventory | Inventory-manager capability, stock snapshots, branch stock and company-scoped synchronization jobs; stock refresh does not import products |
| Orders | Website orders and customer access within native sales/company rules |
| Business messages | Contact messages, business partnerships and internal review notes |
| Website tools | Website-designer and sales-reporting capabilities and the remaining website/reporting/configuration menus |

System administrators retain full storefront access and alone manage staff accounts. The website-tools checkbox does not grant system-administrator membership: native global Odoo Settings remain administrator-only. Existing direct Odoo groups are preserved, and the storefront operation overlay applies when staff are created or saved through this form. Inventory is a manager capability across permitted companies, not a new branch-user role.

## Employee detail form follow-up

- Display all seven operation checkboxes directly on the employee detail form instead of the text-only summary.
- Allow system administrators to save choices from that form; retain the credential wizard for account details.
- Validate raw group commands, caller and target company before changing membership. Administrator accounts display all operations as checked and read-only.
- Add four regression checks for the form widget, saving/revoking roles, denied non-admin/forged-group writes, and administrator display.
- Refresh the exported references for the existing Allowed Operations term in both Arabic catalogs.

## Passed validation

- Syntax checks for changed Python/XML and `git diff --check` passed.
- Targeted `ab_ecommerce_storefront` upgrade completed with exit 0 on `scratch_storefront_permissions_upgrade_20261216`, an isolated copy of `ecom19_dev`, using this checkout and the project venv. HTTP was disabled; ports 5069/5072, workers 0 and cron threads 0 were explicitly selected.
- The final temporary QA suite passed **32 test methods: 0 failed, 0 errors**. Odoo's statistics additionally count class setup/teardown and report 34 entries. Covered direct detail-form checkbox saving/revocation, administrator-only inline edits, and creation/editing, multiple choices and revocation, administrator-only management, forged groups, direct image edits, barcode auditing, product creation, immutable price history, cross-company denial, inventory-job forgery, inventory refresh without product imports, customer access and barcode-only buttons.
- Development QA source and reproduction instructions are kept outside the runtime addon in `outputs/validation/storefront-staff-permissions-20261216/`.
- Both `ar.po` and `ar_001.po` passed `msgfmt --check-format`; existing translations and msgids were preserved.
- Exported a fresh module POT from Odoo 19. Runtime comparison under `en_US` and `ar_001` verified all seven permission names, the checkbox heading and the price-history action. The older replica needed an overwrite import limited to 45 task-specific translation entries.
- No running user service was stopped, no live database was upgraded, and no actual inventory synchronization or external E-Plus writes were performed. The external stock refresh was mocked in its test. Native Odoo suppresses test email delivery.

## Existing validation limits

- Fresh installation requires Arabic activation because existing `ab_website` setup reads `ar_001`. After activation, the clean-install attempt stops at the existing `storefront_loyalty_offers.xml` record for missing `loyalty_program_ewallet_topup`, which attempts creation without the required name. This unrelated seed-data issue was not changed.
- The older upgrade replica reports existing missing legacy-model tables/constraints and a missing company-icon attachment. These warnings are separate from the passing focused permission tests; a clean installation of all dependencies is not claimed.
- No browser rendering test or live deployment was performed. XML view compilation and runtime language contexts were checked.

Files changed:

- `ab_ecommerce_storefront/__manifest__.py`
- `ab_ecommerce_storefront/changelog.d/2026-12-16-staff-operations.md`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/__init__.py`
- `ab_ecommerce_storefront/models/ab_product.py`
- `ab_ecommerce_storefront/models/barcode_update.py`
- `ab_ecommerce_storefront/models/business_partnership.py`
- `ab_ecommerce_storefront/models/contact_message.py`
- `ab_ecommerce_storefront/models/image_sync_batch.py`
- `ab_ecommerce_storefront/models/staff_directory.py`
- `ab_ecommerce_storefront/models/staff_permissions.py`
- `ab_ecommerce_storefront/models/staff_price_history.py`
- `ab_ecommerce_storefront/security/ir.model.access.csv`
- `ab_ecommerce_storefront/security/security_groups.xml`
- `ab_ecommerce_storefront/security/staff_operation_rules.xml`
- `ab_ecommerce_storefront/views/ab_product_views.xml`
- `ab_ecommerce_storefront/views/staff_operation_views.xml`
- `ab_ecommerce_storefront/views/staff_user_views.xml`
- `ab_ecommerce_storefront/wizard/staff_user.py`

## Relevant committed history

Commit: `123e3a7c`
Author: Mohamed Fawzy
Date: 2026-12-16
Original subject: `ab_ecommerce_storefront/IMP: add an administrator-managed staff directory`

- Show existing internal employees, including inactive accounts, in the company-scoped employee directory.
- Keep directory views read-only and require administrator access for account creation, editing and password links.
- Display effective account roles and preserve both Arabic catalogs.

Files changed:

- `ab_ecommerce_storefront/changelog.d/2026-12-14-staff-directory.md`
- `ab_ecommerce_storefront/changelog.d/current.md`
- `ab_ecommerce_storefront/i18n/ar.po`
- `ab_ecommerce_storefront/i18n/ar_001.po`
- `ab_ecommerce_storefront/models/__init__.py`
- `ab_ecommerce_storefront/models/staff_account.py`
- `ab_ecommerce_storefront/models/staff_directory.py`
- `ab_ecommerce_storefront/security/ir.model.access.csv`
- `ab_ecommerce_storefront/views/staff_user_views.xml`
- `ab_ecommerce_storefront/wizard/staff_user.py`
