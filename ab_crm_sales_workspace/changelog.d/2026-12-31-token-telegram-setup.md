# Local Telegram account setup

8936c3e8 | Alhassan Hossny | 2026-12-31 | ab_crm_sales_workspace/FEAT: pair Telegram bots on one channel and isolate Chatter routing

- Replace the System Parameters token flow with a token-only Messaging Accounts dialog and separate administrator connection settings without a service-user selector.
- Reuse the Telegram account's Messaging Service mapping during pairing.
- Explain rejected BotFather tokens in the pairing dialog and run existing-account checks only when requested.
- Verify each bot through telegram_status and show polling separately from Odoo enablement.
- Keep connection details in Advanced Telegram Settings and synchronize account diagnostics.
- Fix the account-selection condition so the Telegram dialog renders in Owl.
- Derive and reuse bot identities through FastTelegram, show identity, readiness and Odoo authorization separately, and require the checks before intake.
- Remove automatic Call Center inheritance of CRM Agent while preserving explicit role assignment.
- Update Arabic translations and the setup instructions.
- Pair additional bots under the existing Telegram channel and keep Sales Chatter routing and contact links specific to each account.

Files changed:
- `README.md`
- `__manifest__.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/catalog_identification.py`
- `models/customer_streams.py`
- `models/read_index.py`
- `models/telegram_setup.py`
- `models/workspace.py`
- `security/security_groups.xml`
- `static/src/telegram_setup.js`
- `static/src/telegram_setup.xml`
- `views/telegram_setup.xml`
