# Empty chatter draft crash

Baseline inspected: c0ecba407776e95374b3e9b57fdb43dc891e6f67 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/Perf : - Removed unused source, phone, review/history fields, directory key, and custom import workflow. - Kept branch names, addresses, coordinates, region, hotline 19063, company/store links, and Active. - Preserved chatter permissions and duplicate/stale-send protection.

Current changes before commit:

- Allow draft-key resolution while no conversation is selected. The shared autosave effect can run immediately after employee login, before the inbox selects a conversation.
- Version `19.0.2.0.1`; no UI string changes.
- Regression tests load the real workspace and both patches, covering initial empty selection, clearing selection, target-specific drafts and pending submission retention.
- Local generated JavaScript assets are rebuilt without restarting the user server or changing customer data.

Files changed:

- `__manifest__.py`
- `static/src/chat_controls.js`
- `changelog.d/2026-12-07-empty-chatter-draft.md`
