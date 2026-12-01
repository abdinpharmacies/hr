# Production delivery cleanup

Removed development test files from the delivery branch. Runtime models and business data are retained. Test assets are archived outside the runtime checkout.

Developer: Alhassan Hossny

Previous module commit: 959631b3 | Alhassan Hossny | 2026-11-26 | crm_messaging_gateway/TEST: keep pending timing tests local

Current changes before commit:

- Prepare this module for runtime-only delivery; retain its production behavior and the reviewed updates.

Files changed:
- `crm_messaging_gateway/README.md`
- `crm_messaging_gateway/app/auth_receiver.py`
- `crm_messaging_gateway/app/auth_worker.py`
- `crm_messaging_gateway/app/backup.py`
- `crm_messaging_gateway/app/config.py`
- `crm_messaging_gateway/app/main.py`
- `crm_messaging_gateway/app/ops.py`
- `crm_messaging_gateway/app/queue_transfer.py`
- `crm_messaging_gateway/app/receiver.py`
- `crm_messaging_gateway/app/sqlite_storage.py`
- `crm_messaging_gateway/app/storage.py`
- `crm_messaging_gateway/app/worker.py`
- `crm_messaging_gateway/tests/test_animations_receipts.py`
- `crm_messaging_gateway/tests/test_authentication.py`
- `crm_messaging_gateway/tests/test_branch_locations.py`
- `crm_messaging_gateway/tests/test_dev_services.py`
- `crm_messaging_gateway/tests/test_dual_channel.py`
- `crm_messaging_gateway/tests/test_edits.py`
- `crm_messaging_gateway/tests/test_gateway.py`
- `crm_messaging_gateway/tests/test_incoming_attachments.py`
- `crm_messaging_gateway/tests/test_locations.py`
- `crm_messaging_gateway/tests/test_odoo_conflicts.py`
- `crm_messaging_gateway/tests/test_polling.py`
- `crm_messaging_gateway/tests/test_reception_health.py`
- `crm_messaging_gateway/tests/test_reconcile.py`
- `crm_messaging_gateway/tests/test_sqlite_storage.py`
- `crm_messaging_gateway/tests/test_storage.py`
- `crm_messaging_gateway/tests/test_website.py`
- `crm_messaging_gateway/tests/test_website_diagnostics.py`
- `crm_messaging_gateway/tests/test_website_media.py`
- `crm_messaging_gateway/tests/test_whatsapp_reception.py`
- `crm_messaging_gateway/tests/test_worker_scheduling.py`
