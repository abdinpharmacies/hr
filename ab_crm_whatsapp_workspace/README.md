# WhatsApp Sales Chatter

This addon depends on CRM messaging, CRM WhatsApp, Sales Chatter and HR. It has no
runtime, asset, controller or transitive manifest dependency on `ab_whatsapp_api`.

CRM owns `ab_crm_whatsapp_history`, `ab_crm_whatsapp_profile`,
`ab_crm_whatsapp_template` and the private `ab_crm_whatsapp_service` helpers.
Profiles describe channel identities; `ab_crm_contacts` remains the person model.
Messages continue through the signed gateway and durable CRM queue. Existing
session, account, template, replay, history immutability and media controls apply.
The old WhatsApp dashboard, webhook and public service API are neither extended
nor used. If the legacy addon is separately installed, its routes and behavior
belong to that addon; CRM does not disable them or uninstall it.

Template inventory uses the existing Odoo configuration keys `whatsapp_token`,
`whatsapp_phone_number_id`, `whatsapp_business_account_id` and
`whatsapp_api_version` (validated value `v26.0`). These keys do not require the old
addon. Provider activation and credentials remain separate from installation.

Existing installations must run the explicit isolation migration before upgrading
to `19.0.3.0.0`. It copies CRM-linked history and its channel profiles, plus templates
referenced by CRM accounts/messages, preserving IDs. Legacy source records remain
in their original tables. See [migration instructions](../tools/crm_whatsapp_isolation/README.md).
Fresh installations need no migration and do not install the legacy addon.

CRM history linking remains bounded and resumable. Historical imports do not
create fresh inbound evidence or send messages. Approved templates queue outside
the service window; ordinary replies require authenticated fresh inbound evidence.
Media/reactions retain their validation controls. Production addon packages exclude
validation scripts, test fixtures and caches.
