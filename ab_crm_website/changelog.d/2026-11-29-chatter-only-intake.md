# Chatter-only intake boundary

Current changes before commit:

- Verify that Telegram/WhatsApp messages and website order/message/revision intake remain messaging and website evidence only.
- Reject any attempted sales/return/accounting record creation, POS submission or branch billing RPC during the regression test, including duplicate delivery.
- Keep production behavior, manual Sales/POS actions, website snapshots and immutable history unchanged. No automatic invoice creation path was found in chatter intake.
- Keep this regression in development/CI; exclude tests from runtime packages. No runtime version, dependency, schema or UI string changes.

Files changed:

- `tests/test_adapter.py`
- `changelog.d/2026-11-29-chatter-only-intake.md`
