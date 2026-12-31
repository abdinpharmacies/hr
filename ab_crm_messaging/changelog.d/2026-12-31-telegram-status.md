# Shared provider connections and Telegram status

0e86ea3d | Alhassan Hossny | 2026-12-31 | ab_crm_messaging/FEAT: share provider connections across messaging accounts

- Accept Telegram status requests with the account code and provider ID for the authorized service user.
- Share one FastAPI connection per active provider channel. List linked accounts on the channel and keep conversations, identities, attachments and receipts separate by account.

Files changed:
- `__manifest__.py`
- `controllers/gateway.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/connection.py`
- `models/media.py`
- `models/messaging.py`
- `models/read_receipts.py`
- `views/views.xml`
