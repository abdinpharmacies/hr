# Site map previews

## Recent relevant commit

Commit: `f7023ddfe460c23d2607375512a62ab567997f47`
Author: Mohamed Fawzy
Date: 2026-11-24
Original subject: `ab_ecommerce_editor/IMP: design website sections in Studio drafts`

- Open the website builder from Studio drafts.

Files changed: Studio models, controllers, views, assets, translations and changelog.

## Current changes before commit:

- Cache private Site map previews for five minutes and load visible cards one at a time, with refresh and cleanup handling.
- Anchor RTL preview crops to the physical left edge and translate the preview controls in both Arabic catalogs.

Files changed:

- `static/src/site_map.js`
- `static/src/site_map.scss`
- `static/src/site_map.xml`
- `static/src/editor_workspace.js`
- `static/src/editor_workspace.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `changelog.d/2026-11-30-site-map-previews.md`
