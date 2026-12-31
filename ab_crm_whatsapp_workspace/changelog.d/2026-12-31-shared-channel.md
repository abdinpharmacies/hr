# Shared provider channel

f2423e84 | Alhassan Hossny | 2026-12-31 | ab_crm_whatsapp_workspace/FIX: reuse the WhatsApp channel and isolate phone account history

- Reuse the WhatsApp channel for additional phone numbers and keep imported history and gateway events on the matching account.

Files changed:
- `__manifest__.py`
- `models/account.py`
- `models/gateway.py`
- `models/history.py`
