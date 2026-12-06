# Standalone CRM access

Human access is controlled by CRM/OMS Staff or Manager. The existing Sales Operations Agent group continues to imply Staff. Chatter is under Sales beside POS and still requires an employee PIN. Both browser and linked employee users must be active internal CRM users in the current company. Dedicated integration users cannot log in to Chatter. Saved-reply management remains under CRM / OMS → Inbox → Saved replies.

System administrators retain the legacy exception for the generic CRM service role, including employee-linked administrator users. Dedicated Messaging Service Accounts remain blocked even with administrator membership; non-admin generic service users remain blocked. Active internal-user, allowed-company, CRM Staff and PIN/session checks still apply.

Routing branches and channel/account identifiers remain intact. Authorized Staff, Intake Replica and Intake Store are retired. Messaging and history do not require sales-store access. Store-dependent lookup uses existing sales and employee permissions, and asks for a store when multiple choices exist. Actual POS handoff still validates its own session, employee, user and permitted store.

The 19.0.1.44.18 pre-upgrade migration marks only the obsolete replica field metadata as nonstored before Odoo removes that metadata. This prevents automatic deletion of the legacy column. Ship this bounded production migration with the runtime package. No legacy relation rows or columns are manually dropped.

## Website order links

On the production Callcenter, use **CRM / OMS → Inbox → Messaging Accounts → Website account → Website Odoo base URL**. A CRM manager sets `website_backend_url` to `https://abdinpharmacies.com`. Keep local/test origins environment-specific. Do not change `web.base.url` for this purpose.

The existing URL is `{website_backend_url}/odoo/storefront-callcenter/backend-order/{provider_account}/{order_uuid}`. Existing and new order messages resolve the current account setting; source/order identifiers and ecommerce authentication remain unchanged. An authenticated ecommerce staff acceptance check remains required; no cross-system login is added.

## Local validation

- Isolated clone: `crm_standalone_final_20261203`, originating from synthetic `crm_dashboard_validation_20261202`.
- Targeted core, messaging, Chatter, website and dashboard upgrade; WhatsApp workspace installed in isolation.
- 19 focused tests, zero failures/errors: CRM-only login, PIN throttling, expired/revoked sessions, wrong browser/company, linked employee permissions, all three service-account mappings, Telegram/WhatsApp replay and cross-account denial, contacts/inbox/history, POS store/employee mismatch, dashboard and existing/new order URLs.
- Runtime English/Arabic login errors and CRM-only Chatter menu visibility verified; both changed Arabic catalog pairs pass gettext checks.
- Legacy replica column and CRM record counts survive upgrade. The baseline has no website orders/mappings or Authorized Staff relation rows; production before/after snapshots must verify those populated records separately.
- Logs: `/tmp/crm-standalone-verified-tests.log`; runtime check `/tmp/crm_standalone_runtime.py`; preservation check `/tmp/crm_standalone_preservation.py`.
- Temporary invocations use no HTTP, ports 5069/5072, workers=0 and max-cron-threads=0. Channels disabled; no provider messages sent. User processes on 4091/4092 untouched.

## Rollout and recovery

Take and verify a current database, filestore, configuration and channel recovery point. Pause the three channel owners and production Odoo, record previous revision and data/group snapshots, fast-forward to the tested revision, and upgrade only the six changed addons with cron/HTTP disabled. Set the production website account origin using ORM, verify data/group preservation and service mappings, then resume Odoo and channel owners. Refresh/reload backend assets and verify HTTPS, Chatter, dashboard and order links.

If validation fails, keep channel workers paused and restore the recorded previous source and database together using the recovery point; preserve post-snapshot channel events for reconciliation. Do not blindly downgrade source against an upgraded database or replay queues.
