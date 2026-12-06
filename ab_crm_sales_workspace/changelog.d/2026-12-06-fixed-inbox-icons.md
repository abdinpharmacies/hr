# 19.0.1.44.24 — Fixed Inbox channel icon placement

Developer: Alhassan Hossny

Previous relevant commit: e29981b04545ba625399d52776bdea7ba8244c74 | Alhassan Hossny | 2026-12-06 | ab_crm_sales_workspace/FIX: open Chatter and dismiss captured alerts

Current changes before commit:

- Place conversation names and channel icons in separate grid columns, anchoring icons at the logical end in English and Arabic layouts.
- Truncate long names on one line with a full-name tooltip, retaining mixed-language isolation.
- Wrap unread badges beneath the name; preserve previews, order labels, channel colors, website images, clicks, selected state and disabled behavior.
- Retain the channel span and direct icon children for existing template extensions. Saved contacts keep their existing layout.
- Increment the addon patch version; no backend or translation strings changed.

Validation:

- Targeted upgrade on isolated `crm_saved_replies_validation_20261206` succeeded at version `19.0.1.44.24`; log `/tmp/crm-inbox-icons-upgrade.log`.
- Backend XML/JavaScript and LTR/RTL CSS bundles compiled without errors; log `/tmp/crm-inbox-icons-assets.log`.
- All three workspace template extensions applied and the merged Owl template compiled.
- 144 synthetic browser cases passed across LTR/RTL, four name variants, three channel combinations, order/support images and widths 180/240/312px. Checked icon edge inset, top alignment, overlap, overflow, tooltip, eight unread badges, previews, clicks, selected background and disabled behavior.
- Both Arabic catalogs passed `msgfmt --check` with existing metadata-header warnings; whitespace checks passed.
- Browser checks use mocked state and do not certify real-provider delivery. No business-rule or permission changes; no backend test suite was required.
- Runtime packaging excludes tests and caches; validation helpers remain outside the addon under `/tmp/crm-inbox-icons/`.

Files changed:
- `ab_crm_sales_workspace/static/src/workspace.xml`
- `ab_crm_sales_workspace/static/src/workspace.scss`
- `ab_crm_sales_workspace/__manifest__.py`
- `ab_crm_sales_workspace/changelog.d/2026-12-06-fixed-inbox-icons.md`
