# Branch reference data and standard import/export

Branch Locations is a reference directory for chatter. Maintain English/Arabic names and addresses, region, coordinates, shared hotline, company/store mapping and Active. The shared hotline defaults to **19063**. There are no separate public-phone fields, source/review metadata, custom CSV wizard or review/activation workflow.

Use Odoo's standard **Import records** and **Actions → Export**. Enable **I want to update data (import-compatible export)** and retain the location **External ID** for repeat imports. Editable reference fields are included by default. The hidden revision counter is maintained internally to prevent sending a preview after its content changes; it is excluded from compatible exports.

For transfers between databases, use existing destination Company/Store External IDs or select their exact names instead. Never transfer database IDs. Company may be omitted to use the current destination company. Store names/codes must identify one destination store. A location has one immutable company/store mapping; unchanged mapping values are accepted on re-import. Use External ID to update the existing reference instead of creating duplicates.

Coordinates, name, address, region and store are required. Zero and geographic boundary coordinates are valid. Import records are active by default, or import Active explicitly. Managers can archive/unarchive references directly; changing text or coordinates keeps the Active setting and invalidates old previews. Configuration is limited to CRM managers and system administrators. Service accounts cannot modify it.

**Send location** uses the translated branch name/address and coordinates. **Send branch details** uses the translated name/address and shared hotline. Both use a snapshot of the current reference; already queued messages retain their original content. Chatter only exposes active references in the employee session's company whose store is active. Selecting a public location grants no inventory or routing permission. Existing employee/conversation checks and duplicate-send protection remain in place.

The staging CSV contains 42 reference locations with blank company/store mappings for completion before standard import. Historical source provenance remains in repository history and the historical `docs/data/callcenter-branch-locations.csv`; it is not a required database field. Do not infer a company/store mapping for another installation.
