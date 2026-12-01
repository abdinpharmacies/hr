Current changes before commit:

- Read and render the canonical committed reply through the existing targeted detail API before reconciling the whole workspace in the background.
- Keep the existing submission UUID, pending draft and upload handling. Recheck employee session, company, navigation, conversation and exact website target before uploads, queue submission, draft clearing and response application; bind uploads to the originating session token.
- Retain server authorization, target lifecycle locks, FIFO delivery, deduplication and financial behavior. No public API, payload, schema, dependency or UI source string changed.
- Batch selected Support target unread counts and latest previews, retaining each target's existing authorization and personal-preference checks and the original order-target path.
- Increment the patch version to 19.0.1.18.6; retain both Arabic catalogs unchanged.

Files changed:
- __manifest__.py
- static/src/reply.js
- models/targets.py
- tests/test_independent_chats.py
- changelog.d/2026-11-30-committed-reply-rendering.md
