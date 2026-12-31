# Shared provider channel

e6fe843f | Alhassan Hossny | 2026-12-31 | ab_crm_website/FIX: scope orders and chat history to each storefront account

- Keep orders, live chats, identities and timeline entries scoped to their storefront account when multiple storefronts share Website.

Files changed:
- `__manifest__.py`
- `models/adapter.py`
- `models/chat.py`
- `models/read_index.py`
- `models/targets.py`
