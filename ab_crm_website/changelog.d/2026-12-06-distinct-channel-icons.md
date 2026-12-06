# 19.0.1.18.14 — Distinct and larger channel icons

Developer: Alhassan Hossny

Previous relevant commit: 1a34d612dac9fd3370cca9d3377675c5485fb28f | Alhassan Hossny | 2026-12-03 | ab_crm_website/FIX: align staff access and verify configured order links

Current changes before commit:

- Replace order/support channel-button images with shopping-cart/comments font icons so existing active, hover and disabled styles apply consistently.
- Remove the globe-to-image CSS replacement and obsolete image sizing; retain existing accessible labels and their Arabic translations.
- Increment patch version; no backend/API or source translation strings changed.

Validation:

- Targeted upgrade of both affected addons on isolated `crm_saved_replies_validation_20261206` succeeded; `/tmp/crm-inbox-icons-upgrade-v2.log`.
- Backend XML/JavaScript and LTR/RTL styles compiled. All three workspace extensions and the merged Owl template compiled.
- 432 synthetic browser cases with actual Font Awesome glyphs passed: both directions, four name variants, three channel combinations, both website kinds, three widths and zero/fallback/multiple unread badges. Checked glyphs, 24px size, insets, overlap, overflow, tooltips, badges, previews, selection, clicks and disabled behavior.
- Four header cases passed for website orders, website support, Telegram and WhatsApp: correct glyph, 28px size, inactive/active opacity, click and disabled state.
- Four additional LTR/RTL order/support cases verified selected website channel coloring.
- Narrow RTL rendering visually inspected; real provider calls were not made. Runtime packages exclude development tests and caches.

Files changed:
- `ab_crm_website/__manifest__.py`
- `ab_crm_website/static/src/order.xml`
- `ab_crm_website/static/src/order.scss`
- `ab_crm_website/changelog.d/2026-12-06-distinct-channel-icons.md`
