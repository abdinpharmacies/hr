Current changes before commit:

- Return canonical reply data through a scoped workspace send method in the same transaction as the existing send operation, reducing the sequential reply-rendering path from two RPCs to one. Existing send APIs and durable operation handling remain intact.
- Keep browser rendering behind the committed RPC response, selection checks and canonical positive message IDs. Website target validation and submission deduplication remain enforced by the existing send path.
- Add focused server and browser regressions. No UI strings or schema change; Arabic catalogs remain unchanged.

Files changed:
- __manifest__.py
- models/targets.py
- static/src/reply.js
- tests/test_chat_ux.py
- changelog.d/2026-11-30-reply-response.md
