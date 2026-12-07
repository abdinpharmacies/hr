# Empty chatter draft crash

Baseline inspected: b4eb867696e3a105b53dd4014bf3d9e52bbd1240 | Alhassan Hossny | 2026-12-06 | ab_crm_website/FIX: simplify product review to catalog links

Current changes before commit:

- Skip website draft preservation when no conversation is selected. Existing pending submissions and separate order/support draft keys remain unchanged.
- Version `19.0.2.0.1`; no UI string changes.
- Regression tests load the real workspace and both patches, covering initial empty selection, clearing selection, target-specific drafts and pending submission retention.
- Local generated JavaScript assets are rebuilt without restarting the user server or changing customer data.

Files changed:

- `__manifest__.py`
- `static/src/reply.js`
- `changelog.d/2026-12-07-empty-chatter-draft.md`
