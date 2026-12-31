67ebaa20 | emadco88 | 2026-12-19 | ab_employee_access_sales_cashier/ UPD move permission from employee to role

- Configure online treasury transfer access once on a POS role. The cashier UI and transfer endpoint require an active role granting that permission; per-employee overrides no longer apply.

Files changed:
- `__manifest__.py`
- `changelog.d`
- `models/ab_sales_cashier_api.py`, `models/treasury_transfer.py`
- `views/employee_treasury_permission.xml`
- `i18n/ar.po`, `i18n/ar_001.po`

1a3d8fc5 | emadco88 | 2026-12-10 | Allow PIN-authorized internal users to close cashier drawers

- Expose Close Cashier to internal users with a validated employee Cashier PIN session, without requiring a separate Odoo Cashier group.
- Keep handover hidden before PIN authentication.

Files changed:

- ab_employee_access_sales_cashier/changelog.d
- ab_employee_access_sales_cashier/models/ab_sales_cashier_api.py

1dc50e0e | Alhassan Hossny | 2026-10-28 | ab_employee_access_sales_cashier/feat: add optional PIN-authenticated cashier access

- Move employee PIN and session enforcement for cashier operations into an optional bridge module.
- Keep employee POS and return access available when the cashier module is not installed.
- Add complete Arabic catalogs for both supported language codes and translate frontend messages.

Files changed:

- ab_employee_access_sales_cashier/__init__.py
- ab_employee_access_sales_cashier/__manifest__.py
- ab_employee_access_sales_cashier/changelog.d
- ab_employee_access_sales_cashier/i18n/ar.po
- ab_employee_access_sales_cashier/i18n/ar_001.po
- ab_employee_access_sales_cashier/models/__init__.py
- ab_employee_access_sales_cashier/models/ab_sales_cashier_api.py
- ab_employee_access_sales_cashier/static/src/cashier/cashier_patch.js
- ab_employee_access_sales_cashier/static/src/cashier/cashier_templates.xml
- ab_employee_access_sales_cashier/static/src/cashier/cashier.scss

Validation:

- Fresh isolated installation of the cashier bridge passed with the native sales stack.
- Both Arabic catalogs pass `msgfmt --check-format` with no untranslated entries.

905d03c9 | emadco88 | 2026-12-08 | ab_employee_access_sales_cashier/ UPD open the PIN Cashier window to internal users

- Expose the Cashier window to internal Branch users when the PIN bridge is installed.
- Enforce the active cashier session’s Odoo user and expose handover controls only to previously authorized users.

Files changed:

- ab_employee_access_sales_cashier/__manifest__.py
- ab_employee_access_sales_cashier/changelog.d
- ab_employee_access_sales_cashier/models/ab_sales_cashier_api.py
- ab_employee_access_sales_cashier/views/cashier_menu.xml

Live verification: the Cashier menu is available to internal users on Branch.
Internal account `2449` completed a sale payment using the active PIN session
without receiving any legacy cashier access.

8c91cb73 | emadco88 | 2026-12-19 | ab_sales_cashier UPD send to central

- Allow assigned PIN-authenticated employees to transfer treasury funds online and retry the same reference if Central's reply is lost.

Files changed:
- `__manifest__.py`
- `models/__init__.py`, `models/ab_sales_cashier_api.py`, `models/treasury_transfer.py`
- `views/employee_treasury_permission.xml`
- `static/src/cashier/cashier_patch.js`, `static/src/cashier/cashier_templates.xml`
- `static/src/cashier/treasury_transfer_dialog.js`, `static/src/cashier/treasury_transfer_dialog.xml`
- `i18n/ar.po`, `i18n/ar_001.po`


0e5255b4 | hager yasser | 2026-12-23 | ab_employee_access_sales_cashier/FIX: preserve treasury transfer references in IndexedDB across retries

- Persist pending Treasury-to-Central transfer references in IndexedDB, including migration of existing ab.cashier.treasury.v1 keys.
- Commit or recover the existing reference before sending; keep the original reference after lost replies.
- Preserve the review step when another tab has a different pending transfer and avoid sending an unseen transfer automatically.
- Remove only the acknowledged reference, preserving newer transfers created by another tab.
- Retain existing server APIs, role/store checks and translated messages. No schema, dependency, security or hook changes.

Files changed:

- ab_employee_access_sales_cashier/static/src/cashier/treasury_transfer_dialog.js
- ab_employee_access_sales_cashier/changelog.d

Validation:

- Targeted ab_widgets and ab_employee_access_sales_cashier upgrades passed in isolated database codex_cashier_timezone_20261222 after the earlier eight-module validation.
- Firefox 156 on Linux Mint 22.3 and Chrome each passed 26 native browser checks, including treasury migration, durable pre-send reference, lost-reply retry, cross-tab review, failed-persistence blocking and safe acknowledgement cleanup.
- Actual English/Arabic Odoo assets and all storage services loaded without failed modules. Existing cashier-handover save/read/cleanup passed.
- JavaScript syntax and Git whitespace checks passed. No localStorage writes remain in the custom modules; legacy reads/removals remain only for migration.
- Logs and tests are under /tmp/all-browser-storage/. No production deployment or commit.


## Recent relevant commit

- Commit: `0e5255b4`
- Author: hager yasser
- Date: 2026-12-23
- Original subject: ab_employee_access_sales_cashier/FIX: preserve treasury transfer references in IndexedDB across retries
- Preserve the original treasury transfer identity while a reply is uncertain.

Files changed:

- ab_employee_access_sales_cashier/static/src/cashier/treasury_transfer_dialog.js
- ab_employee_access_sales_cashier/changelog.d

c9f6b6d6 | emadco88 | 2026-12-25 | ab_employee_access_sales_cashier: send treasury account IDs

- Send the verified local treasury and Central account IDs to Central instead of account references.

Files changed:

- ab_employee_access_sales_cashier/models/treasury_transfer.py
- ab_employee_access_sales_cashier/changelog.d

Current changes before commit:

- Show the selected treasury's posted balance and currency for the current store in Transfer to Central, including when restoring a pending transfer.
- Keep the existing permission checks and Central transfer validation. Provide the balance label in English and Arabic.

Files changed:

- ab_employee_access_sales_cashier/changelog.d
- ab_employee_access_sales_cashier/i18n/ar.po
- ab_employee_access_sales_cashier/i18n/ar_001.po
- ab_employee_access_sales_cashier/models/treasury_transfer.py
- ab_employee_access_sales_cashier/static/src/cashier/treasury_transfer_dialog.js
- ab_employee_access_sales_cashier/static/src/cashier/treasury_transfer_dialog.xml
