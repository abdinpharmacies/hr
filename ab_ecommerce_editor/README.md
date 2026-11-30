# Abdin eCommerce Editor

Odoo 19 content studio for editor-owned pages and articles. The Owl workspace follows the visual language of `ab_core_ui`, with staged entrance animations, animated panels, responsive canvas transitions, block selection feedback, and reduced-motion support. All styles and components belong to this module.

## Using the studio

Open **eCommerce Editor** from Odoo. Create a page or article, select a block on the canvas, and edit its content or design in the inspector. Select **Page settings** to edit the page title, URL, summary, category, cover image, and page design tokens.

- Add, drag, reorder, or remove hero, heading, text, image, button, and divider blocks. Drag directly on a preview block or in the layer list; the highlighted drop edge indicates its new position. Blocks swap with a coordinated hop, including when using the up/down buttons or undo/redo. Up/down buttons provide a keyboard and touch alternative to dragging. Library/editor navigation includes a short exit followed by the staged entrance. Reduced-motion preferences disable these travel effects.
- Change fonts, size, weight, italics, colors, spacing, corners, borders, alignment, mobile size, and device visibility.
- Switch English/Arabic content and desktop/mobile previews. Arabic content uses RTL.
- Undo/redo edits, save drafts, and save named page templates or reusable sections.
- Click static text directly in the canvas to type in place. This includes native page headings, paragraphs, form labels and button copy, homepage fields, and ordinary text blocks. Enter finishes the edit; Escape cancels the current typing session. F2 or Enter on a focused block opens its first editable text. Typing stays in the draft and forms do not submit while editing. Each typing session is one workspace undo step, including Ctrl+Z/Ctrl+Y inside native frames; Ctrl+S saves the draft. Pasted content remains plain text. Product/price values, input values and linked template instances keep their existing ownership; rich layout editing remains available through Design page layout.
- Edit reusable templates from the library. Linked draft instances resolve their latest source when reviewed; detached instances become independent blocks.
- Save revisions and restore an older revision as a draft. Existing published content stays available during draft edits.
- Use **Storefront preview** after saving to view the draft inside the existing storefront header and footer. This route requires editor access. **Open live page** opens the released version.

The editor manages its own content routes, the storefront homepage, and page-body overlays for existing website pages and the supported storefront landing routes. Native blog records and transactional cart/checkout flows remain outside this integration. Commerce data and operations remain owned by Odoo's existing commerce modules.

### Designing a draft with Odoo building blocks

Choose **Design page layout** in a document or reusable template to open the Odoo block and style tools inside Studio. Choose **Website section** from the block palette to work on one section. Insert a layout from **Blocks → Content**, select its text or columns to edit them, and use the phone control to check its mobile layout. Product listings and other linked storefront sections retain their data sources and can be arranged as units. Select a linked section to edit its supported text and links in the side panel.

**Apply to draft** returns the layout to Studio. **Save current changes** persists it in the current content language. Submitting for review freezes the layout, and publishing releases that revision. Studio stores static website sections in a validated HTML subset; existing v1 API clients receive a plain-text representation. Images uploaded from a saved document remain private during drafting. Shared website theme settings, interactive Odoo forms and transactional configuration have separate storage and publication workflows.

## Publishing and access

| Role | Access |
| --- | --- |
| Editor | Create and edit drafts/templates, upload images, save and restore versions, submit for review |
| Reviewer | Editor access plus return reviewed/scheduled work to draft |
| Publisher | Reviewer access plus publish or schedule a reviewed snapshot |
| Settings administrator | Inherits Publisher through module-owned security XML |

Documents, templates, and revisions have company record rules. Public reads are restricted to the current website and a published revision. Public methods validate permissions before scoped elevation. Native website designer permissions are not granted to editors.

Submitting for review freezes the complete content, resolved reusable sections, styles, translations, and SEO values. Publishing and scheduled publishing release that exact snapshot. Scheduled content is checked every five minutes; publication is skipped if its scheduler no longer has publisher access or access to the company. Scheduled dates entered in the browser are converted to UTC.

Revisions retain their author/date and release publisher/date. Their payload cannot be edited or deleted. Restoring a revision creates a draft; submit and publish it to roll back the public content. Draft save tokens prevent a stale session from overwriting a newer save, including saves within the same second.

Images uploaded through the editor remain private until included in a release. JPEG, PNG, and WebP uploads are limited to 5 MB and 20 million pixels. Image blocks require descriptions before review. Text contrast must reach 4.5:1. The content schema accepts plain text, validated static layout markup, approved styles, and safe links; it does not execute HTML, JavaScript, expressions, or arbitrary JSON code.

## Routes and JSON contract

| Route | Purpose |
| --- | --- |
| `/editor/page/<slug>` | Published page |
| `/editor/blog/<slug>` | Published article |
| `/editor/blog` | Latest published articles |
| `/editor/preview/<document_id>` | Authenticated draft preview, no-store/noindex |
| `/api/v1/editor/content/<kind>/<slug>` | Current published configuration |
| `/api/v1/editor/content/<kind>/<slug>/versions/<number>` | A specific previously released revision |

The JSON response is wrapped in `data`. [The v1 JSON Schema](static/schema/content-v1.json) describes this payload. Query parameters:

- `schema=1`: unsupported schema versions return HTTP 409.
- `lang=en_US`, `lang=ar`, or `lang=ar_001`: explicit content language; Arabic normalizes to `ar_001`.
- `components=hero,heading,text,image,button,divider`: capabilities supported by the consuming renderer. Unsupported components become `unsupported` entries with a plain-text fallback and are listed in `unsupported_components`. Clients must handle that fallback explicitly.

Responses contain the schema version, revision number, resolved content, design tokens with Flutter overrides, SEO metadata, and release time. ETags vary by website, revision, language, and capability list; matching conditional requests return 304. Responses use a bounded 60-second cache. Unreleased revisions are never exposed by the version route.

The web renderer uses the shared tokens plus web overrides. Flutter rendering and integration in `/home/abdin_02/flutter_apps/ab_modern_ecommerce_app` are deferred at the user's request. A Flutter renderer must register these components and properties before consuming the configuration; this module does not add executable components to an installed app.

## Validation

Development checks run on the neutralized database `codex_editor_validation_20261028`, using HTTP 5069/gevent 5072, workers 0, and cron threads 0. Test source and screenshots are kept outside the runtime addon in `outputs/ab_ecommerce_editor_validation`. Both Arabic catalogs are exported from Odoo's POT references and checked with `msgfmt --check-format`.

The recorded baseline passed 23 backend regression tests, 10 browser checks, and JSON Schema validation for English, Arabic, and compatibility-fallback responses. Later updates have focused validation records; the latest drag-to-trash interactions still need browser verification. See the local `outputs/ab_ecommerce_editor_validation/VALIDATION.md` for the evidence and remaining scope. These validation artifacts are outside this module's Git import. The module is installed in local `ecom19`; refresh Odoo and open **eCommerce Editor**.

The module has no demo records, install hooks, migrations, external database writes, or shared frontend patches. Its one scheduled task implements the requested publishing schedule.

## Homepage editing

Choose **Edit homepage** in the library for the selected website. The first draft contains all nine current storefront sections, enabled and in their original order. Sections can be reordered, disabled, removed, and added again from the palette. Generic content blocks can be inserted between them. Native sections have a single instance per language to preserve carousel and accessibility identifiers.

The inspector edits supported static text and button links. Native previews retain the storefront styling; text and link overrides update immediately. English and Arabic layouts are independent, including an intentionally empty Arabic layout. Save, review, publish, schedule, and restore use the existing document workflow. Saving alone never changes the public homepage; without an active published homepage document, the original section layout remains the fallback.

Product selection, prices, availability, banner slides/images, category images, and customer review records continue to use their existing storefront management screens. The shared header/footer and their menus remain outside this page-body editor. Native sections with no source data can be enabled in the editor but remain empty on the storefront. Native sections remain single-instance per compatible page and can be saved as reusable sections. Inserting a native reusable section creates an editable copy; component design references can remain shared in drafts. Homepage block types are internal to this editor and are not exposed by the page/blog v1 API.

Editor previews are authenticated, website-scoped, excluded from indexing and caching, and rendered through an untracked preview template. The section frames disable scripts and interactions to prevent accidental shopping actions while dragging.

Homepage layer thumbnails now show complete, uncropped scaled snapshots of the native section preview, including the current images and styling. They update with text/style edits and undo without saving. The larger miniature appears above the layer name. Localized preview redirects are accepted only for the same document, section, language, and draft version. A neutral loading skeleton remains until the source preview loads; a failed or empty source cannot produce a useful image. Switching document/language isolates the snapshots. Thumbnail frames reuse the source HTML/styles, disable scripts and navigation interactions, and make no extra calls to the section-preview endpoint. Native canvas previews load eagerly to supply all nine thumbnails. Generic content blocks retain schematic thumbnails.

## Site map and existing pages

Choose **Site map** beside the creation buttons. The selected website's homepage, storefront landing pages, readable website pages, and Studio documents appear as cropped top-of-page previews. Arrows represent links found in the rendered page, including shared navigation. Select **Links from** to inspect one page's destinations. Only visible cards request previews, one at a time. The top-left crop remains anchored correctly in RTL. Preview HTML and its discovered links are cached in the current Studio workspace for five minutes, scoped to the website, user, language and company context. Reopening the map reuses cached snapshots; **Refresh previews** discards them and loads current pages. Saving a draft or changing its review/publication state clears the workspace cache. Closing the workspace action discards the cache. Other users’ edits and dynamic storefront data can remain stale until refresh or expiry. Links appear after their source preview loads. Script-generated links and individual product-detail routes are not enumerated. Preview requests fail closed when the browser is on a different website. Cold previews still render through the storefront and use its Odoo workers; cache hits avoid that page-render request, while styles and images may still use normal HTTP caching. Full worker isolation requires a separately routed Odoo service and is not configured by this addon.

Click a card to open it in this Studio. Existing storefront pages get a draft only on first opening. The current page body is discovered as independent semantic sections; the catalog exposes its hero, product filters, product list and recently viewed rail separately. Opening a draft with an Original page block expands it into editable section copies in the workspace, without rewriting its published snapshot. Source HTML is fetched once per content language, and section frames reuse that source rather than rendering the storefront separately for every part. Sections support selection, text/style edits, activation, removal/reinsertion, reusable copies, dragging, keyboard movement and undo/redo. Components sharing a structural row or nested layout stay together when reordered, preserving form and catalog wrappers. Removing product filters also removes the mobile offcanvas and its trigger. Static headings, paragraphs, form labels and button text can be edited directly in place without replacing their nested markup. Product values, input values, transactional behavior and shared navigation retain their source ownership. English and Arabic drafts remain independent. Native parts are web-only and stay outside the page/blog v1 content API. Existing published Original page snapshots retain their previous rendering contract.

Desktop native previews use a 1280px layout viewport and mobile previews use 390px, scaled to fit the available editor area. Resizing editor panels no longer changes storefront breakpoints. Frame heights follow image loading and responsive content changes; observers are replaced when the frame navigates and disconnected on cleanup.


## Component designs

Select a supported native section and use its component settings in the inspector:

- **Product card:** Standard, Image focus or Compact; background, text/accent colors, radius, padding, title size, image ratio/fit and text alignment.
- **Product list:** Grid or List, desktop/mobile column counts and item spacing. Card appearance is independent of listing layout.
- **Carousel:** Standard, Framed or Minimal, control color, radius, spacing and arrow/indicator visibility. Hero media geometry and existing autoplay behavior remain source-owned; recently viewed rails gain scoped accessible arrows/dots.

**Save design** stores a named design in the existing reusable-template library for the current website. Select it from **Saved design**, then adjust individual values for the selected section. Designs can be reused by compatible components across the homepage and catalog. Saved native sections can also be added to a compatible page as editable copies. Native sections with fixed commerce/accessibility IDs are not duplicated within the same page.

Review and publication resolve design references to immutable option values. Editing a saved design later can affect a linked draft, while the published revision retains its recorded values. All options are allowlisted and bounded server-side; a design from another website/company cannot be resolved. Existing text contrast checks also cover configured card text and price colors. Product prices, quantities, identifiers, purchase forms and stock logic are not edited by these presentation settings.

Catalog design markers live on the persistent container outside the replaceable product grid, so filters and partial JSON pagination preserve the presentation. Full pagination routes resolve to the same native layout. Source-defined IDs/classes identify components; duplicate/anonymous source fragments may still need stable unique IDs when their source templates are changed. If a published native part no longer exists in the source, public delivery falls back to the unmodified source page rather than silently dropping its contents.

Authenticated section discovery loads the original page body independently of the draft's saved design references. An archived design therefore does not prevent opening the editor to select a replacement; review still validates every reference. Public website translations include the editor's scoped carousel controls in both Arabic locales.

The component update passed 18 backend tests on the disposable `scratch_ab_editor_components_20261126` database, using HTTP 5093/gevent 5094, workers 0 and cron threads 0. Browser evidence and development-only test sources are recorded in `outputs/ab_ecommerce_editor_validation/native_components_validation.md`. The existing `ecom19` database was not upgraded for this update, and its running service was not restarted. Activating the new code there requires a targeted upgrade of `ab_ecommerce_editor`.

The subsequent in-place text update passed 22 backend tests through targeted install/upgrade on disposable `scratch_ab_editor_inline_20261126` and a complete Chrome workflow covering direct contact-form text editing, generic text, English/Arabic, mobile, composition, keyboard history, draft persistence, review locks and publication. See `outputs/ab_ecommerce_editor_validation/inline_text_validation.md`. The canvas uses focusable block containers so editable text and native frame hit testing work correctly in RTL.
