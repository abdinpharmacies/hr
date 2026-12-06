# 19.0.1.44.25 — Distinct and larger channel icons

Developer: Alhassan Hossny

Previous relevant commit: da6acc54 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/FIX: anchor Inbox channel icons

Current changes before commit:

- Use distinct shopping-cart and comments font icons for website orders and support. Preserve other channel icons in mixed-channel entries.
- Enlarge Inbox icons to 24px and header icons to 28px while retaining logical-end alignment and existing selection colors.
- Replace the website header image with its matching font icon; retain support/order labels and navigation behavior.
- Increment patch version; no backend/API or source translation strings changed.

Validation:

- Targeted upgrade of both affected addons on isolated `crm_saved_replies_validation_20261206` succeeded; `/tmp/crm-inbox-icons-upgrade-v2.log`.
- Backend XML/JavaScript and LTR/RTL styles compiled. All three workspace extensions and the merged Owl template compiled.
- 432 synthetic browser cases with actual Font Awesome glyphs passed: both directions, four name variants, three channel combinations, both website kinds, three widths and zero/fallback/multiple unread badges. Checked glyphs, 24px size, insets, overlap, overflow, tooltips, badges, previews, selection, clicks and disabled behavior.
- Four header cases passed for website orders, website support, Telegram and WhatsApp: correct glyph, 28px size, inactive/active opacity, click and disabled state.
- Four additional LTR/RTL order/support cases verified selected website channel coloring.
- Narrow RTL rendering visually inspected; real provider calls were not made. Runtime packages exclude development tests and caches.

Files changed:
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/static/src/workspace.js`
- `ab_crm_sales_workspace/static/src/workspace.scss`
- `ab_crm_sales_workspace/static/src/chat_controls.xml`
- `ab_crm_sales_workspace/static/src/chat_controls.scss`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-distinct-channel-icons.md`
