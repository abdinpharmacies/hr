# Abdin eCommerce Editor

Odoo 19 content studio for editor-owned pages and articles. The Owl workspace follows the visual language of `ab_core_ui`, with staged entrance animations, animated panels, responsive canvas transitions, block selection feedback, and reduced-motion support. All styles and components belong to this module.

## Using the studio

Open **eCommerce Editor** from Odoo. Pages, articles and reusable templates open directly in Odoo's native content editor inside Studio. Select **Page settings** for the internal name, page title, URL, summary, category, cover image, SEO and publication workflow; the native canvas stays mounted beside these settings.

- Add, drag, reorder, or remove hero, heading, text, image, button, and divider blocks. Drag directly on a preview block or in the layer list; the highlighted drop edge indicates its new position. Blocks swap with a coordinated hop, including when using the up/down buttons or undo/redo. Up/down buttons provide a keyboard and touch alternative to dragging. Library/editor navigation includes a short exit followed by the staged entrance. Reduced-motion preferences disable these travel effects.
- Change fonts, size, weight, italics, colors, spacing, corners, borders, alignment, mobile size, and device visibility.
- Click text to select and edit it. Click approved text three times, choose **Text style** in the canvas toolbar, or press Shift+F10 to open the focused menu. Continue typing in its **Text** field with live preview; expand **Text style** to change the color or font. **Apply changes** commits the wording and style together; **Cancel** restores the original. Ctrl+S applies pending text edits before saving, while textarea undo/redo stays local.
- Click a section background three times to open **Section color** while the surrounding workspace blurs. On compact buttons, use the empty padding or arrow. Select a product card to use **Card color** in the toolbar, or click its product text/background three times to open its own color menu. Card colors affect its surface and follow that product within the section when reordered. Product names, prices, images and commerce controls retain their source ownership. Preview an opaque color, then apply or cancel; applied colors support undo/redo and draft saves. Shift+F10 provides a keyboard alternative.
- Switch English/Arabic content and desktop/mobile previews. Arabic content uses RTL.
- Undo/redo edits, save drafts, and save named page templates or reusable sections.
- Edit page-body text, images and layouts through Odoo's native tools. Select text to use the original foreground/background color pickers, bold, italic, underline and alignment. Ctrl+S and **Save current changes** save the current native content without switching editors. Product/price values and linked storefront sections retain their source ownership; supported static linked fields remain available in the native inspector.
- There is no separate Design page layout mode or custom floating text toolbar. Native history handles content edits and reordering. Delete on a selected section moves it into **Recently deleted**, while typing in text or properties retains normal keyboard behavior. Deleted cards retain the section preview and name, with **Restore** and **Delete permanently** controls. Permanent deletion requires confirmation and removes the discarded copy from this session and its workspace undo/redo history; the reusable library item and published versions keep their existing ownership. Existing structured text formatting remains readable in historical drafts and revisions; newly authored native sections use validated HTML and v1 API plain-text fallbacks.
- Edit reusable templates from the library. Linked draft instances resolve their latest source when reviewed; detached instances become independent blocks.
- Save revisions and restore an older revision as a draft. Existing published content stays available during draft edits.
- Use **Storefront preview** after saving to view the draft inside the existing storefront header and footer. This route requires editor access. **Open live page** opens the released version.

The editor manages its own content routes, the storefront homepage, and page-body overlays for existing website pages and the supported storefront landing routes. Native blog records and transactional cart/checkout flows remain outside this integration. Commerce data and operations remain owned by Odoo's existing commerce modules.

### Reusable commerce sections

Use **Add section** in the rail or **Add section here** after the selected canvas block. Choose Best sellers, Selected products, New arrivals, Current offers, or Category products. Product sections can repeat on the same page. Choose a grid, carousel, banner with products, or compact list independently of the content source and saved product-card design. Selected products retain their manually chosen order; category search includes categories beyond the initial result page. Limits are bounded to 24 products per section.

Select a product section and use **Section settings** to reopen its configuration. Existing storefront tiles open their section instead of becoming disabled after insertion. Applying settings to the existing Best sellers block converts that block into a repeatable product section while retaining its styles and product-card display overrides. Other native sections keep their original data and editing paths.

**Save to My sections** stores a reusable section. Inserting from **My sections** creates an independent copy by default; explicitly enable **Keep linked to the saved section** to follow a compatible source in drafts. Published snapshots retain approved configuration. Structural source/layout/selection changes synchronize between English and Arabic, while separately authored headings remain language-specific. Default headings use the content language.

Product sources include only published, saleable products belonging to the current website/company. Best sellers uses the existing website sales ranking across all confirmed sales; current offers uses the storefront offer resolver. Prices, stock, wishlist and cart controls remain owned by the existing storefront. Product selection and section configuration do not modify commerce data. Empty sections are hidden publicly and explained in the authenticated section preview.

### Designing a draft with Odoo building blocks

Odoo's native block and style engine is the default editor for every editable document and reusable template. The inspector follows Studio's light/dark theme, blue/violet accents and Arabic RTL layout. Insert a layout from **Blocks → Content**, then select its images, text or columns to edit their native properties: descriptions, tooltips, crop/reset, transformation, shapes, filters, format, quality, size, alignment, borders and spacing. Linked storefront sections remain available in the Studio rail and retain their data sources. Reusable templates stay linked; edit their source from the template library.

**Save current changes** collects and validates native content, saves the draft and keeps the same editor frame open. The main undo/redo buttons use native history first and retain Studio history for recycled/restored sections. Layer move buttons and layer dragging update the native DOM and history without remounting the canvas. Content-language switches collect the current edits before opening the other independent language. Back confirms before discarding unsaved work. Reviewed or scheduled content uses the read-only preview. Studio stores website sections in a validated HTML subset; existing v1 API clients receive a plain-text representation. Images uploaded from a saved document remain private during drafting. Generated SVG image shapes pass a server allowlist before private storage; original-image and transformation metadata remain in drafts and are stripped from rendered public HTML. Shared website theme settings, interactive Odoo forms and transaction configuration retain separate storage and publication workflows.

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

The native inspector integration passed 17 backend tests and real-browser image/column, draft/history, Arabic-interface and mobile checks on a disposable database. See `outputs/ab_ecommerce_editor_validation/native_inspector_20261207/VALIDATION.md`. These source changes have not been activated on `ecom19`.

The module has no demo records, install hooks, migrations, external database writes, or shared frontend patches. Its one scheduled task implements the requested publishing schedule.

## Homepage editing

**Themes** opens without opening or rebuilding the editor behind it. **Standard** is the original production storefront. **Create copy** duplicates Standard or an existing copy into an independent named homepage document. Clicking a card saves the working theme for the current user and website only; it does not open a document, change the currently open tree, save/discard pending content, or change any document state. The upper-right checkmark means **Selected for editor**. The choice survives reopening the module and is independent for each user and website.

Every theme card has a rename pencil, including Standard. The original storefront's custom label is shared within its website and remains independent of copy names, the working selection and the public default. Renaming requires editor access and a name of 1–160 characters.

Opening **Site map** later uses the saved working theme for its homepage node. Opening the homepage editor explicitly loads that copy's tree in the selected content language. Selecting Standard is also preference-only; opening it later shows the original read-only preview, even if a different copy is live. Missing or archived working choices fall back to Standard. Changing a choice while the map is already visible refreshes its metadata and clears the old preview context. Existing unsaved editor work stays untouched until an explicit navigation handles its normal confirmation.

**Set as default** is a separate publisher-only action that activates a saved copy as an immutable live snapshot. Homepage copies have no separate review, publication or scheduling phase. The house icon and **Default** badge describe that public website selection, not the personal editor choice. Selecting a card cannot change the public website, and changing the public default cannot change the saved working theme. Saving subsequent copy edits remains private until Set as default is used again. Page and blog review/publication workflows remain unchanged.

Copies preserve independent bilingual content and layout/style overrides; commerce/catalog sources retain their storefront ownership.

Choose **Edit homepage** in the library for the selected website. The first draft contains all nine current storefront sections, enabled and in their original order. Sections can be reordered, disabled, removed, and added again from the palette. Generic content blocks can be inserted between them. Native sections have a single instance per language to preserve carousel and accessibility identifiers.

The inspector edits supported static text and button links. Native previews retain the storefront styling; text and link overrides update immediately. English and Arabic layouts are independent, including an intentionally empty Arabic layout. Save and version restore keep homepage changes private; Set as default applies the selected saved copy directly. There are no homepage review or scheduling steps. Without an explicitly activated copy, the original section layout remains the fallback.

Product selection, prices, availability, banner slides/images, category images, and customer review records continue to use their existing storefront management screens. The shared header and footer open as separate Studio drafts from the site map; they are independent of each page body. Native sections with no source data can be enabled in the editor but remain empty on the storefront. Native sections remain single-instance per compatible page and can be saved as reusable sections. Inserting a native reusable section creates an editable copy; component design references can remain shared in drafts. Homepage block types are internal to this editor and are not exposed by the page/blog v1 API.

Editor previews are authenticated, website-scoped, excluded from indexing and caching, and rendered through an untracked preview template. The section frames disable scripts and interactions to prevent accidental shopping actions while dragging.

**Save reusable** captures the selected section, including pending canvas edits and the page's design settings. Saved native homepage sections use their storefront renderer in library thumbnails and the reusable editor, where their supported fields remain editable. Reinserted native sections preview before saving the destination draft. Saving a reusable section does not create a page or publish changes.

Homepage layer thumbnails now show complete, uncropped scaled snapshots of the native section preview, including the current images and styling. They update with text/style edits and undo without saving. The larger miniature appears above the layer name. Localized preview redirects are accepted only for the same document, section, language, and draft version. A neutral loading skeleton remains until the source preview loads; a failed or empty source cannot produce a useful image. Switching document/language isolates the snapshots. Thumbnail frames reuse the source HTML/styles, disable scripts and navigation interactions, and make no extra calls to the section-preview endpoint. Native canvas previews load eagerly to supply all nine thumbnails. Generic content blocks retain schematic thumbnails.

## Site map and existing pages

Choose **Site map** beside the creation buttons. The selected website's homepage, storefront landing pages, readable website pages, and Studio documents appear as cropped top-of-page previews. Arrows represent links found in the rendered page, including shared navigation. Select **Links from** to inspect one page's destinations. Only visible cards request previews, one at a time. The top-left crop remains anchored correctly in RTL. Preview HTML and its discovered links are cached in the current Studio workspace for five minutes, scoped to the website, user, language and company context. Reopening the map reuses cached snapshots; **Refresh previews** discards them and loads current pages. Saving a draft or changing its review/publication state clears the workspace cache. Closing the workspace action discards the cache. Other users’ edits and dynamic storefront data can remain stale until refresh or expiry. Links appear after their source preview loads. Script-generated links and individual product-detail routes are not enumerated. Preview requests fail closed when the browser is on a different website. Cold previews still render through the storefront and use its Odoo workers; cache hits avoid that page-render request, while styles and images may still use normal HTTP caching. Full worker isolation requires a separately routed Odoo service and is not configured by this addon.

Click a card to open it in this Studio. Existing storefront pages get a draft only on first opening. The current page body is discovered as independent semantic sections; the catalog exposes its hero, product filters, product list and recently viewed rail separately. Opening a draft with an Original page block expands it into editable section copies in the workspace, without rewriting its published snapshot. Source HTML is fetched once per content language, and section frames reuse that source rather than rendering the storefront separately for every part. Sections support selection, text/style edits, activation, removal/reinsertion, reusable copies, dragging, keyboard movement and undo/redo. Components sharing a structural row or nested layout stay together when reordered, preserving form and catalog wrappers. Removing product filters also removes the mobile offcanvas and its trigger. Static headings, paragraphs, form labels and button text can be edited directly in place without replacing their nested markup. Product values, input values, transactional behavior and shared navigation retain their source ownership. English and Arabic drafts remain independent. Native parts are web-only and stay outside the page/blog v1 content API. Existing published Original page snapshots retain their previous rendering contract.

Desktop native previews use a 1280px layout viewport and mobile previews use 390px, scaled to fit the available editor area. Resizing editor panels no longer changes storefront breakpoints. Frame heights follow image loading and responsive content changes; observers are replaced when the frame navigates and disconnected on cleanup.


## Component designs

Select a supported native section, then open **Page settings** for its model-backed component preferences. Use **Page settings** inside that inspector to return to page metadata. These preferences retain their existing validation and ownership; page-body text and HTML use the native editor:

- **Product card:** Standard, Image focus or Compact; background, text/accent colors, radius, padding, title size, image ratio/fit and text alignment.
- **Product list:** Grid or List, desktop/mobile column counts and item spacing. Card appearance is independent of listing layout.
- **Carousel:** Standard, Framed or Minimal, control color, radius, spacing and arrow/indicator visibility. Hero media geometry and existing autoplay behavior remain source-owned; recently viewed rails gain scoped accessible arrows/dots.

**Save design** stores a named design in the existing reusable-template library for the current website. Select it from **Saved design**, then adjust individual values for the selected section. Designs can be reused by compatible components across the homepage and catalog. Saved native sections can also be added to a compatible page as editable copies. Native sections with fixed commerce/accessibility IDs are not duplicated within the same page.

Review and publication resolve design references to immutable option values. Editing a saved design later can affect a linked draft, while the published revision retains its recorded values. All options are allowlisted and bounded server-side; a design from another website/company cannot be resolved. Existing text contrast checks also cover configured card text and price colors. Product prices, quantities, identifiers, purchase forms and stock logic are not edited by these presentation settings.

Catalog design markers live on the persistent container outside the replaceable product grid, so filters and partial JSON pagination preserve the presentation. Full pagination routes resolve to the same native layout. Source-defined IDs/classes identify components; duplicate/anonymous source fragments may still need stable unique IDs when their source templates are changed. If a published native part no longer exists in the source, public delivery falls back to the unmodified source page rather than silently dropping its contents.

Authenticated section discovery loads the original page body independently of the draft's saved design references. An archived design therefore does not prevent opening the editor to select a replacement; review still validates every reference. Public website translations include the editor's scoped carousel controls in both Arabic locales.

The component update passed 18 backend tests on the disposable `scratch_ab_editor_components_20261126` database, using HTTP 5093/gevent 5094, workers 0 and cron threads 0. Browser evidence and development-only test sources are recorded in `outputs/ab_ecommerce_editor_validation/native_components_validation.md`. The existing `ecom19` database was not upgraded for this update, and its running service was not restarted. Activating the new code there requires a targeted upgrade of `ab_ecommerce_editor`.

The subsequent in-place text update passed 22 backend tests through targeted install/upgrade on disposable `scratch_ab_editor_inline_20261126` and a complete Chrome workflow covering direct contact-form text editing, generic text, English/Arabic, mobile, composition, keyboard history, draft persistence, review locks and publication. See `outputs/ab_ecommerce_editor_validation/inline_text_validation.md`. The canvas uses focusable block containers so editable text and native frame hit testing work correctly in RTL.


### New Year theme and visual settings

The configured **New Year** homepage copy appears directly in **Themes**. It retains the Standard homepage sections, product sources and commerce behavior. Select its existing card and open its homepage from the site map. There is no dedicated New Year creation button; ordinary **Create copy** continues to duplicate any selected theme.

**Theme settings** in the homepage toolbar lets editors choose any color preset, customize seven palette colors and card corners, and reset the colors to the selected preset. Seasonal controls enable or disable the greeting banner, choose no/light/dense snow, show or hide Santa and the garland, place Santa at the logical start/end, and edit separate English and Arabic greetings (180 characters each). These controls also work on other homepage copies. Snow is a static decorative texture; it does not loop or capture pointer input. Santa is a local SVG asset.

**Apply to draft** creates an editor history step; **Cancel** discards the dialog changes. Opening settings safely collects pending native-builder changes. Save the draft normally, then a publisher can choose **Set as default**. Later edits stay private until applied again. Restore **Standard** at any time from Themes. Upgrades preserve the existing configured copy and its current publication state.

The existing v1 style contract gains optional validated `palette` and `seasonal` objects plus the `new_year` preset. The storefront owns decoration rendering; API clients receive the optional style data without any change to commerce records. Existing header/footer, reusable section, content, background, image and component controls retain their existing ownership and publishing behavior.


### Independent theme headers and footers

The site map has separate **Header** and **Footer** cards above the homepage for the editor's selected working theme. Each theme owns separate bilingual Studio documents for these regions; Standard owns its original pair. The authenticated cards preview the selected theme's drafts, fit tall footers inside the thumbnail, and use theme-scoped cache keys. Header/footer cards stay outside the page-link graph and general content library.

Opening either card uses the existing native-section editor, including inline text, styling, images, layers and undo/redo. Copying a theme creates independent header/footer drafts from the source theme. Existing copies retain their regions when Standard changes later. Ownership and uniqueness are enforced server-side by website, theme and region; another website's theme cannot be assigned. Existing unassigned region documents belong to Standard. Opening an existing theme without region documents initializes its own copies through the normal editor action; there are no migration hooks or background data rewrites.

The public renderer resolves the website's default theme and uses only that theme's published header/footer versions, on homepage and other storefront pages. Selecting a working theme changes the editor and site map only. Saving edits keeps the old published versions live. Publisher-only **Set as default** publishes the selected theme and its saved regions atomically. The button is disabled for the current default; select another theme before activating this theme again. Standard restores its own pair. Another theme's drafts are never released by this action. Reviewed or scheduled region content uses its reviewed snapshot, and validation failure rolls back the activation.

The Themes dialog is available in both region editors. It saves pending edits before activation; a failed save prevents publication. English/Arabic text remains independent and existing design synchronization remains available. Source website views retain live cart, wishlist, account, language and current-location behavior. Studio ACLs, company rules, review locks, immutable revisions and publisher audit apply to direct ORM/RPC calls. No Odoo website-editor action is opened and native website views are not written.
