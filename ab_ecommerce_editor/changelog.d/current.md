# Recent commits

Author: Mohamed Fawzy
Date: 2026-11-04
Commit: 76e1336af5d884673ee565008dd2c140e78c3e6e
Subject: feat(ab_ecommerce_editor): add visual content studio with versioned publishing

- Add an animated content studio with staged entry, panel transitions, live draft preview, RTL, mobile canvas, and reduced-motion support.
- Add gentle independent floating motion to the library hero accent shapes, respecting reduced-motion preferences.
- Open the module menu directly on the normal content editor inside Odoo.
- Make the Abdin Studio brand section in the editor header the Open workspace / Close workspace control, animating the same editor into and out of full-screen mode without resetting its current document.
- Add three independent header controls for the tools rail, bottom recently deleted panel, and inspector, and show an expand/collapse indicator beside the Abdin Studio identity.
- Keep layer selection, drag ordering, and keyboard move controls in the tools rail; place recently deleted blocks in the bottom panel and translate its controls into both Arabic locales.
- Keep all three panel controls visible together on tablet widths and allow the tools, recently deleted, and inspector panels to be resized with pointer handles or arrow keys.
- Save each editor's panel visibility and dimensions in a module-owned, per-user layout record, with server-side ownership rules and fresh-install defaults.
- Add a per-user dark theme toggle for the editor and library while preserving the existing light theme as default and keeping the storefront preview in its authored colors.
- Style editor, library, rail, preview, and inspector scrollbars with the module's blue/violet colors and a slim rounded track.
- Add direct preview dragging with a visible drop marker and paired hop animations; synchronize preview/layers and preserve canvas nodes during reordering and undo/redo.
- Add animated library/editor exits.
- Place the Back control on the outer side of Save current changes in the editor header, keeping its unsaved-changes confirmation and pointing its arrow left in both languages.
- Enable Save current changes only while the editor has unsaved changes.
- Compare editable draft content with its saved snapshot so Save current changes disables again after reverting edits, undo, redo, or restored block styling, including reusable templates.
- Clear the selected block when clicking outside blocks and editing controls, returning the inspector to page settings.
- Arm a wide red delete border with a long press on a preview block, animate it out on deletion, and open Duplicate/Remove actions above the block on a quick double click.
- Keep removed blocks in a temporary, document-scoped bottom panel, with animated restoration to their prior position.
- Let editors drag a block from the preview or layer list into the bottom deleted-blocks panel, and drag a deleted block back into a chosen layer or preview position.
- Change the Arabic library headline to "صمم تجربتك" in both supported Arabic locales.
- Rename reusable content labels from قالب/قوالب to نموذج محتوى/نماذج المحتوى in both Arabic locales.
- Keep the library exit faded through the next render frame so opening a card does not briefly flash the library again.
- Place the live-preview message in the center of the canvas toolbar and remove its separate bottom strip.
- Let editors collapse the canvas toolbar with an upward chevron beside the page breadcrumb and reopen it from a compact downward tab above the preview; remember the choice per user.
- Create pages and articles using styled blocks, reusable templates, synchronized or detached sections, and undo/redo.
- Separate drafts from immutable published versions, with review, scheduled publication, restore, and publisher audit records.
- Add company-scoped editor roles, checked website assignments, safe image uploads, schema validation, and stale-save protection.
- Render editor-owned content inside the existing storefront and expose versioned JSON with compatibility fallback and conditional caching.
- Add complete English source strings and Arabic catalogs for ar and ar_001. Keep Flutter renderer integration deferred.

Files changed:

- `__init__.py`
- `__manifest__.py`
- `controllers/__init__.py`
- `controllers/editor_content.py`
- `data/scheduled_publish.xml`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/editor_layout.py`
- `models/editor_document.py`
- `models/editor_template.py`
- `security/ir.model.access.csv`
- `security/record_rules.xml`
- `security/security_groups.xml`
- `static/description/icon.svg`
- `static/schema/content-v1.json`
- `static/src/editor_public.scss`
- `static/src/editor_workspace.js`
- `static/src/editor_workspace.scss`
- `static/src/editor_workspace.xml`
- `views/editor_templates.xml`
- `views/editor_views.xml`

## Recent documentation commit

Commit: 4044d8c1104fa54f7da8b1028cc66e726a03e29e
Author: Mohamed Fawzy
Date: 2026-11-04
Subject: docs(ab_ecommerce_editor): document studio workflows and validation

- Document studio usage, interaction requirements, and prior validation evidence.

Files changed:

- `AGENTS.md`
- `README.md`
- `changelog.d/current.md`

## Recent homepage commit

Commit: 98be07e4174a94724f7ef0fc923d9f2c5223e5a4
Author: Mohamed Fawzy
Date: 2026-11-15
Subject: ab_ecommerce_editor/IMP: edit and publish homepage sections

- Add a website-scoped homepage draft containing the nine existing storefront sections, enabled in their original order.
- Repair the Arabic homepage HTTP 500 caused by English-text XPath selectors. Use structural anchors for dynamic sections and editor-owned static markup for repeated service/highlight/support items, preserving content keys and translations. Validate real combined templates in installed English/Arabic locales and confirm the running storefront returns HTTP 200 in both languages after a bounded view-only repair.
- Fix thumbnail placeholders after localized preview redirects by checking document/section/language/version identity instead of exact URL equality; support the existing storefront wrapper and reject stale or foreign frames. Fit the complete section above its layer name without cropping, with a neutral loading skeleton.
- Show real homepage section snapshots in the layer list using the existing native preview DOM, retaining its images, styles, and Arabic direction. Update snapshots with unsaved text/style edits and undo, isolate them in noninteractive scriptless frames, and avoid additional server preview requests. Generic blocks retain vector thumbnails and compact two-line labels.
- Reorder sections from layers or preview, toggle their active state, remove and re-add them, and insert generic blocks by clicking or dragging from the palette.
- Edit supported static text and section links, retaining dynamic storefront product, banner, category, and review data.
- Show native sections in isolated previews, update text immediately, scroll to selected sections, and keep layer controls within the tools panel.
- Preserve independent Arabic/English layouts, publication permissions, review locks, immutable published snapshots, and original-homepage fallback.
- Validate native section uniqueness, allowed fields, links, active flags, and website/company access server-side.
- Exclude authenticated homepage previews from indexing, caching, visitor tracking, and shopping interactions.
- Maintain both Arabic catalogs and document the homepage boundaries and v1 API compatibility.
- Validate with 28 passing backend tests, existing dirty-state/navigation checks, seven browser check groups, targeted isolated upgrades, runtime Arabic labels, and static asset/catalog checks. Evidence and environment limitations are in outputs/ab_ecommerce_editor_validation/homepage_validation.md.

Files changed:

- `README.md`
- `__manifest__.py`
- `changelog.d/current.md`
- `controllers/editor_content.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/editor_document.py`
- `models/homepage.py`
- `models/homepage_content.py`
- `static/schema/content-v1.json`
- `static/schema/homepage-sections.json`
- `static/src/editor_public.scss`
- `static/src/editor_workspace.js`
- `static/src/editor_workspace.scss`
- `static/src/editor_workspace.xml`
- `static/src/img/layer-previews.svg`
- `views/editor_templates.xml`
- `views/homepage.xml`

## Storefront page editing

Commit: 86e75ac8
Author: Mohamed Fawzy
Date: 2026-11-16
Subject: ab_ecommerce_editor/IMP: map and edit storefront pages

- Add the bilingual Site map button, cropped native page previews, and arrows derived from rendered links, with keyboard controls and RTL support.
- Open mapped pages inside the custom Studio. Preserve existing page layouts and forms in a protected native block; support static heading overrides and additional content around the original body.
- Keep imports as drafts and apply only authorized published snapshots to their original website routes. Validate website/company access, allowed routes, unique page ownership, and the required native section.
- Fit 1280px desktop and 390px mobile native viewports inside the editor without changing their responsive breakpoints. Track frame height changes and replace observers after navigation.
- Maintain both Arabic catalogs and document the supported editing boundaries.

Files changed:

- `README.md`
- `__manifest__.py`
- `changelog.d/current.md`
- `controllers/editor_content.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/editor_document.py`
- `models/site_map.py`
- `models/site_page_render.py`
- `static/src/editor_workspace.js`
- `static/src/editor_workspace.scss`
- `static/src/editor_workspace.xml`
- `static/src/site_map.js`
- `static/src/site_map.scss`
- `static/src/site_map.xml`
- `views/editor_templates.xml`

## Recent website builder commit

Commit: f7023ddfe460c23d2607375512a62ab567997f47
Author: Mohamed Fawzy
Date: 2026-11-24
Subject: ab_ecommerce_editor/IMP: design website sections in Studio drafts

- Open Odoo's HTML builder from the Studio workspace for the full page body or a single section. Include the native layout picker, text and style tools, mobile preview, and editable labels and links for linked storefront sections.
- Apply layouts to the selected language's draft and keep website releases behind Studio review and publisher permissions. Validate static markup on the server, stage uploaded images privately, and render website sections as text for v1 JSON clients.
- Add both Arabic translations and document the supported editing scope.

Files changed:

- `README.md`
- `__manifest__.py`
- `changelog.d/current.md`
- `controllers/editor_content.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/editor_document.py`
- `models/homepage.py`
- `models/website_section.py`
- `static/src/editor_workspace.js`
- `static/src/editor_workspace.scss`
- `static/src/editor_workspace.xml`
- `static/src/section_builder.js`
- `static/src/section_builder.xml`
- `views/editor_templates.xml`

## Changes included in 3dd1fb07:

- Remove the speed monitor controls from Studio previews and fix blank RTL Site map crops. Cache visible Site map snapshots privately for five minutes and load fresh cards one at a time, with refresh, timeout and cleanup handling.
- Expand imported storefront bodies into independent semantic sections. Keep nested layout regions coherent, preserve live catalog/forms and source IDs, and support removal/reinsertion, editable reusable copies, keyboard/drag movement and undo/redo.
- Separate product-card designs (Standard, Image focus, Compact), product-list layouts (Grid, List) and carousel designs (Standard, Framed, Minimal). Add per-component colors, spacing, typography/image and navigation settings, plus named website-scoped design presets.
- Resolve shared designs into immutable published values, validate options and card contrast server-side, retain existing permissions/company rules and v1 API boundaries, and preserve source markup if a published part becomes unavailable.
- Preserve presentation through catalog partial navigation and full pagination; remove both desktop and mobile filters together. Add scoped carousel rail controls with RTL, reduced-motion, final-page and resize handling.
- Maintain English/Arabic UI pairs in both catalogs and document the supported component boundaries. Validation evidence and development-only tests live outside the runtime addon.
- Keep source discovery openable when a saved design is archived, while retaining review validation; include carousel control translations in public website translations.
- Show the saved component option and preset correctly when the inspector is created, including Arabic and undo.
- Edit static text directly in the preview, including contact paragraphs, form labels and button copy, homepage fields and ordinary blocks. Preserve required marks, icons, forms and original heading keys; protect dynamic record values, prices and read-only regions.
- Keep text selection and composition intact while typing, group each session into one undo step, support Escape/Enter and Ctrl+S/Ctrl+Z/Ctrl+Y, and clean up editing when frames, language or documents change.

Files changed:

- `README.md`
- `__manifest__.py`
- `changelog.d/current.md`
- `controllers/editor_content.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/component_design.py`
- `models/component_models.py`
- `models/editor_document.py`
- `models/editor_template.py`
- `models/native_sections.py`
- `models/site_map.py`
- `models/site_page_render.py`
- `static/src/component_carousel.js`
- `static/src/component_design.scss`
- `static/src/editor_workspace.js`
- `static/src/editor_workspace.scss`
- `static/src/editor_workspace.xml`
- `static/src/native_page_parts.js`
- `static/src/inline_text.js`
- `static/src/site_map.js`
- `static/src/site_map.scss`
- `static/src/site_map.xml`
- `views/homepage.xml`

## Recent cleanup commit

Commit: 8eaf5c206f8cdd1061beb35ea915bc1587668639
Author: Mohamed Fawzy
Date: 2026-11-30
Subject: ab_ecommerce_editor/LINT: trim trailing blank lines in component design helpers

- Remove surplus blank lines from the component design helper.

Files changed:

- `models/component_design.py`
- `changelog.d/current.md`

## a499662d

Author: Mohamed Fawzy
Date: 2026-12-16
Original commit subject: ab_ecommerce_editor/IMP: add library previews and recoverable content actions

- Add isolated template/page/article previews and three-dot rename/archive actions with temporary restoration.
- Preserve linked uses of archived templates and normal document publishing permissions.

Files changed:

- `__manifest__.py`, `controllers/editor_content.py`, `models/editor_document.py`
- `static/src/editor_workspace.js`, `static/src/editor_workspace.xml`, `static/src/editor_workspace.scss`, `static/src/template_preview.js`
- `views/editor_templates.xml`, `i18n/ar.po`, `i18n/ar_001.po`, `changelog.d/current.md`

## 85d74a2175520d56d9edd23e33994c25bbce277e

Author: Mohamed Fawzy
Date: 2026-12-16
Original commit subject: ab_ecommerce_editor/IMP: extend the bilingual storefront authoring workspace

- Add bilingual section authoring, independent homepage theme copies and editor controls for images, backgrounds, galleries and icons.

Files changed:

- `README.md`
- `__manifest__.py`
- `changelog.d/current.md`
- `controllers/editor_content.py`
- `i18n/ar.po`
- `i18n/ar_001.po`
- `models/__init__.py`
- `models/card_text.py`
- `models/editor_document.py`
- `models/editor_layout.py`
- `models/homepage.py`
- `models/homepage_content.py`
- `models/native_image.py`
- `models/native_sections.py`
- `models/product_section.py`
- `models/rich_text.py`
- `models/section_background.py`
- `models/section_gallery.py`
- `models/section_icon.py`
- `models/site_map.py`
- `models/site_page_render.py`
- `models/themes.py`
- `models/website_section.py`
- `static/schema/content-v1.json`
- `static/src/bilingual_design.js`
- `static/src/component_design.scss`
- `static/src/editor_public.scss`
- `static/src/editor_workspace.js`
- `static/src/editor_workspace.scss`
- `static/src/editor_workspace.xml`
- `static/src/icon_catalog.json`
- `static/src/inline_text.js`
- `static/src/native_page_parts.js`
- `static/src/notifications.js`
- `static/src/product_section.scss`
- `static/src/rich_text.js`
- `static/src/section_builder.js`
- `static/src/section_builder.xml`
- `static/src/section_focus.js`
- `static/src/section_focus.scss`
- `static/src/section_focus.xml`
- `static/src/section_icon.js`
- `static/src/section_library.js`
- `static/src/section_library.scss`
- `static/src/section_library.xml`
- `static/src/template_preview.js`
- `static/src/theme_public.scss`
- `static/src/themes.js`
- `static/src/themes.json`
- `static/src/themes.scss`
- `static/src/themes.xml`
- `views/editor_templates.xml`
- `views/homepage.xml`
- `views/product_section.xml`

## Current changes before commit:

- Apply saved header search and delivery background colors to both desktop and mobile controls, so changing the preview width does not reveal the original colors.
- Preserve explicitly different colors on responsive controls, unrelated elements, published snapshots and theme isolation.
- No user-facing strings changed; both Arabic catalogs retain their existing entries.

Files changed:

- `ab_ecommerce_editor/models/site_page_render.py`
- `ab_ecommerce_editor/changelog.d/current.md`

## Recent commit

Commit: `94825b34`
Author: Mohamed Fawzy
Date: 2026-12-20
Original subject: `ab_ecommerce_editor/IMP: give each theme independent headers and footers`

- Deployment preflight: targeted upgrade and 19 shared-region/seasonal tests passed on scratch_ab_editor_usage_20261213; 16 JavaScript lifecycle/navigation/activation checks passed. Evidence remains in outputs/validation/deploy-20261220.

- Add independent Header/Footer Studio documents for each homepage theme, including Standard, with authenticated site-map previews and bilingual native-section editing.
- Copy region drafts with their owning theme and activate only the selected theme's saved regions atomically under publisher permissions.
- Preserve company/website isolation, immutable ownership, reviewed snapshots, live commerce controls and ordinary page bodies.
- Keep the already-default activation button disabled and save pending shared-region changes before switching themes.
- Maintain both Arabic catalogs and document the supported flow. Keep validation code and evidence outside the runtime addon.

Files changed:

- `ab_ecommerce_editor/README.md`
- `ab_ecommerce_editor/changelog.d/current.md`
- `ab_ecommerce_editor/controllers/editor_content.py`
- `ab_ecommerce_editor/i18n/ar.po`
- `ab_ecommerce_editor/i18n/ar_001.po`
- `ab_ecommerce_editor/models/homepage.py`
- `ab_ecommerce_editor/models/site_map.py`
- `ab_ecommerce_editor/models/site_page_render.py`
- `ab_ecommerce_editor/static/src/editor_workspace.js`
- `ab_ecommerce_editor/static/src/editor_workspace.xml`
- `ab_ecommerce_editor/static/src/site_map.js`
- `ab_ecommerce_editor/static/src/site_map.scss`
- `ab_ecommerce_editor/static/src/site_map.xml`
- `ab_ecommerce_editor/static/src/themes.xml`

## Recent commit

Commit: `859ec309`
Author: Mohamed Fawzy
Date: 2026-12-20
Original subject: `ab_ecommerce_editor/IMP: keep desktop studio actions on one row`

- Keep desktop actions in one row while preserving mobile wrapping and RTL.

Files changed:

- `ab_ecommerce_editor/changelog.d/2026-12-20-header.md`
- `ab_ecommerce_editor/static/src/editor_workspace.scss`

## Recent commit

Commit: `9142eb22`
Author: Mohamed Fawzy
Date: 2026-12-20
Original subject: `ab_ecommerce_editor/IMP: add seasonal homepage theme settings`

- Add validated homepage palette and seasonal settings with bilingual greetings and draft/public rendering.

Files changed:

- `ab_ecommerce_editor/README.md`
- `ab_ecommerce_editor/__manifest__.py`
- `ab_ecommerce_editor/changelog.d/2026-12-20-theme-settings.md`
- `ab_ecommerce_editor/controllers/editor_content.py`
- `ab_ecommerce_editor/i18n/ar.po`
- `ab_ecommerce_editor/i18n/ar_001.po`
- `ab_ecommerce_editor/models/editor_document.py`
- `ab_ecommerce_editor/models/themes.py`
- `ab_ecommerce_editor/static/schema/content-v1.json`
- `ab_ecommerce_editor/static/src/editor_workspace.js`
- `ab_ecommerce_editor/static/src/editor_workspace.xml`
- `ab_ecommerce_editor/static/src/img/new-year-santa.svg`
- `ab_ecommerce_editor/static/src/theme_public.scss`
- `ab_ecommerce_editor/static/src/themes.js`
- `ab_ecommerce_editor/static/src/themes.json`
- `ab_ecommerce_editor/static/src/themes.scss`
- `ab_ecommerce_editor/static/src/themes.xml`
- `ab_ecommerce_editor/views/homepage.xml`
