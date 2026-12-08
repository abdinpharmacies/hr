e88ea6f9 | hager yasser | 2026-12-03 | ab_odoo_connect/FIX: replace XML-RPC with shared JSON-2 transport

Current changes before commit:

- Send operational requests using the Sales URL, database and encrypted key settings without a legacy fallback.

Files changed:

- AGENTS.md
- ab_odoo_connect/__manifest__.py
- ab_odoo_connect/changelog.d/2026-12-08-central-api-settings.md
- ab_odoo_connect/json2.py
- tools/api_cycle/verify_branch.py
- tools/api_cycle/verify_shared_connection.py
- z_tools/upgrade_script.sh

Live verification: Verified the new Sales settings against store 1 and confirmed the queued destination fingerprint did not change. The upgrade script keeps the existing values and was syntax-checked, not executed.
