# Administrator dashboard access

Current changes before commit:

- Align dashboard authorization with Sales Chatter for system administrators
  carrying the legacy CRM service flag. Previously the default administrator
  was incorrectly rejected before its administrator role was considered.
- Keep inactive/public accounts, all messaging-service accounts and
  non-administrator CRM service accounts blocked on both dashboard RPCs.
- Add a regression test using the affected administrator group combination,
  including denial when messaging-service membership is added.
- Bump the module version to `19.0.1.0.1`.

Files changed:

- `__manifest__.py`
- `models/dashboard.py`
- `tests/test_dashboard.py`
- `README.md`
- `VALIDATION.md`
- `changelog.d/2026-12-02-administrator-access.md`
