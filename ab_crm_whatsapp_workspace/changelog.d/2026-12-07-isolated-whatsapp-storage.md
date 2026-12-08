# Independent CRM WhatsApp storage — 19.0.3.0.0

Developer: Alhassan Hossny

Baseline inspected: 678edd94 | Alhassan Hossny | 2026-12-07 | ab_crm_whatsapp_workspace/FEAT: share WhatsApp history and account operations across CRM

Current changes before commit:

- Remove the `ab_whatsapp_api` dependency, old dashboard patch and legacy webhook inheritance.
- Own separate CRM WhatsApp history, channel profiles, templates and private service helpers. Route history, receipts, template authorization and projection to the CRM models; remove the legacy dashboard session bypass.
- Preserve gateway/queue, replay, history immutability, account permissions and validated template/media controls. Do not change or uninstall the legacy addon.
- Add the missing-migration guard and both Arabic catalogs for the CRM-owned models. Existing installations require the explicit data-preserving migration in `tools/crm_whatsapp_isolation/README.md` before restart/upgrade.
- Keep SQL constraint messages as literals so registry loading does not attempt translation before a language is available.

Validation:

Fresh installation passed with no installed legacy addon or legacy tables. Isolated existing-database copy/upgrade preserved 92 history records, six profiles and one referenced template with identical fingerprints. Independent behavior checks passed on both databases, and all 33 workspace regressions passed with zero failures/errors. English/Arabic model labels, both PO catalogs, XML, Python and whitespace checks passed. Meta traffic was mocked. The local `callcenter` database is installed at `19.0.3.0.0` with the isolation marker and 92 CRM history records; production was not migrated.

Files changed:

- `README.md`
- `__init__.py`
- `__manifest__.py`
- `changelog.d/2026-12-07-isolated-whatsapp-storage.md`
- `controllers/__init__.py`
- `controllers/webhook.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/account.py`
- `models/common.py`
- `models/gateway.py`
- `models/history.py`
- `models/service.py`
- `models/storage.py`
- `models/workspace.py`
- `security/ir.model.access.csv`
- `security/record_rules.xml`
- `static/src/dashboard.js`
