# Branch access by operation

Use this guide to provision the custom Abdin POS and look up declared access across all 69 addons tracked on `branch19`. Start with the operation, then consult the ACL index below for the underlying models. The Branch terminal login, the employee entering a PIN, and the owner of a destination API key can be three different people or accounts.

## Configure a terminal and an employee

1. In Settings → Users, configure an internal terminal user and its companies. On the active Branch replica, include the store in **Allowed Sales Stores**. The store must be active and enabled for sales. If it has a POS service user, use that login. Settings administrators bypass the service-user match.
2. In **POS HR → Configuration → Roles**, enable the required screens and actions. Use **Employees** to enable POS login, configure the employee PIN, role and allowed stores. **Job Role Mappings** supplies roles from jobs during synchronization. Check the employee's actual profile, especially when custom permissions are enabled. Custom profiles take their screen permissions from the profile and their Branch stock permissions from the assigned role when present.
3. Sign in with the employee PIN for the selected store. In the matrix, **terminal** means this internal user and **POS** means effective employee permission `allow_pos_screen`. Cashier PIN login also calls POS employee login, so enable POS even for a cashier who only collects payments.

[Store and login checks](../ab_employee_access_sales/models/ab_employee_access_sales_pos_api.py) · [Effective permissions](../ab_employee_access_sales/models/ab_employee_access.py) · [Configuration menus](../ab_employee_access_sales/views/menus.xml)

The shared Branch stock gate also requires read access to the sales header and store and runs the installed sales-prevention check. The session must be active for this exact Odoo login, employee and store. [Shared authorization check](../ab_sales/models/purchase_receipt.py)

## Branch operations

| Operation | Odoo user | Employee permission and operational check |
|---|---|---|
| Open POS, change store, start a draft | Terminal | POS, valid PIN and eligible store. Draft edits and deletion precede any stock posting. |
| Submit sale | Terminal | POS and active store session. Successful validation commits Pending, verified stock deductions and sync work together. An approved shortage leaves the missing quantity awaiting reconciliation. |
| Check Bill after uncertain submission | Terminal, with read access to open the invoice | Look up the original token on Branch. An existing invoice opens under normal record access. Restore draft editing only after Branch confirms absence and the submission has finished. |
| View returns and find an original sale | Terminal | POS + `allow_return_screen`. |
| Submit a return | Terminal | Also enable `allow_return`. Return submission and cashier refund are distinct operations. |
| Open cashier, list pending documents, inspect or print a bill | Internal terminal in PIN mode | POS + `allow_cashier_screen`; session must belong to the logged-in user and eligible store. Base cashier entry without the PIN extension accepts Cashier, Sales Manager or Settings. |
| Collect payment, split tender, issue refund | Terminal in PIN mode | Same cashier permissions. Settle the pending sale or return for the session store. Settlement of an approved short sale does not deduct stock again. |
| Count drawer, stage and confirm handover, retry close delivery | Terminal in PIN mode | Store-bound cashier session and active employee with POS login. Use the original close reference for recovery. |
| Configure drawer opening | Settings (`base.group_system`) | The opening endpoint checks the Odoo user and drawer store directly. |
| List shortage bills and reconcile missing stock | Terminal | POS + `allow_reconcile_shortage_stock`. Reconcile outstanding quantity against available stock at the bill’s store. Payment state is independent. |
| View purchase receipts / approve receipt | Terminal | POS + `allow_purchase_receipt_screen`; approval additionally needs `allow_purchase_receipt_approve`. |
| Browse transfers, list, inspect detail | Terminal | POS + `allow_transfer_screen` and an enrolled store. Central must be reachable. |
| Request / cancel a transfer | Terminal | Transfer screen + `allow_transfer_request`. Product search accepts request or dispatch permission. |
| Dispatch / decline / select batches | Terminal | Transfer screen + `allow_transfer_dispatch`. |
| Receive a transfer | Terminal | Transfer screen + `allow_transfer_receive`. A view-only employee can inspect the transfer but fails the receive action check. Central also checks its own scope and document. |
| Direct stock operator posting | Sales Stock Operator + store in user's inventory stores, or Settings | User-authorized path. POS employee operations instead validate the session for the specific store and purpose. |
| Maintain roles, employees, mappings / inspect monitoring | POS HR Manager for configuration; Manager or Auditor for monitoring | Administrative Odoo access. An employee sales role alone grants neither menu. |

[POS submit](../ab_employee_access_sales/models/ab_sales_pos_api.py) · [Return gates](../ab_employee_access_sales/models/ab_sales_return_ui_api_inherit.py) · [Cashier entry](../ab_sales_cashier/models/ab_sales_cashier_api.py) · [Cashier PIN](../ab_employee_access_sales_cashier/models/ab_sales_cashier_api.py) · [Drawer and handover](../ab_sales_cashier/models/journal_workflow.py) · [Wallet](../ab_sales_cashier/models/handover.py) · [Transfers and action map](../ab_sales_transfer/models/transfer.py) · [Receipt](../ab_sales/models/purchase_receipt.py) · [Shortage](../ab_sales/models/shortage_reconciliation.py) · [Stock operator](../ab_sales/models/stock_ledger.py)

**Discounts, price changes, cancellations and manager approval.** The base employee profile exposes custom flags and discount limits. The sales role extension returns a narrower permission payload. No consumer of those four flags was found in the inspected sales and POS employee Python or JavaScript paths. Treat them as profile settings with unverified enforcement. The employee receipt and shortage actions above use the named employee permissions even though the Odoo group with XML ID `ab_sales.group_purchase_receiver` is labeled **Confirm Stock Shortages**. [Profile fields](../ab_employee_access/models/ab_employee_access.py) · [Sales role payload](../ab_employee_access_sales/models/ab_employee_access_sales_role.py)

## Stock Transfers desk (ab_transfer)

Open **Stock Transfers → Transfer POS** for backend access. From **Sales POS → Transfer POS**, the employee session supplies the origin and operator. The table gives the minimum backend group and the corresponding employee permissions for entry through Sales POS. For every employee route, also enable POS login and the POS screen.

| Operation | Backend Odoo group | Sales POS employee permissions |
|---|---|---|
| Inspect incoming transfers or outgoing history | Transfer Reader | View Transfers |
| Search available batches, save draft, submit or dispatch from origin | Transfer Operator | View Transfers + Dispatch Transfers |
| Cancel before receipt, confirm physical return, refresh a document’s status | Transfer Operator | View Transfers + Dispatch Transfers |
| Receive or report a count discrepancy at destination | Stock Receiver | View Transfers + Receive Transfers |
| Inspect pending purchases | Transfer Reader | View Purchase Receipts |
| Approve, reject or deliver a purchase receipt | Stock Receiver | View Purchase Receipts + Approve Purchase Receipts |
| View transfer costs | Transfer Manager | Costs are hidden in employee-session mode |

**Which transfer permission to assign.** The request/cancel rows in the earlier Branch table apply to the live transfer API in `ab_sales_transfer`. On the `ab_transfer` desk, saving and submitting an outgoing draft use **Dispatch Transfers**, as does cancelling it. **Request Transfers** alone does not authorize these actions. [Desk workflow](../ab_transfer/models/workflow.py) · [Desk cost checks](../ab_transfer/models/pending_receipt.py)

**Central handoff.** Saving a draft keeps stock available. Submission needs a reachable Central, an enrolled store, an authorized route and verified batches. The sender reserves the outgoing quantity before confirmation. The destination counts the physical pieces and Central confirms the full receipt before they become sellable. After an uncertain response, retry the original request. After cancellation, the sender confirms physical return before releasing the reservation. [Transfer lifecycle](../ab_transfer/README.md)

## Branch → Central

Configure the Branch connection with the Central URL, destination database and a **Central-issued** key for Inventory Writer (`ab_inventory.group_inventory_writer`). Match replica serial, company and allowed stores. Requests identify the destination database, originating replica and existing Branch database UUID. An employee PIN identifies the local operator. It supplies no Central API rights.

After the first complete stock download for a store, supported sales, returns, payments and refunds can proceed during a Central outage. Inspect pending delivery separately from Pending/Saved invoice status. For an uncertain delivery, check the original request and reuse its identity. Live transfers require a Central response and matching store ledger enrollment. Their home screen intersects employee roles with the roles Central returns. A cashier handover also has a separate delivery/retry step.

The repository's environment instructions assign **Connect to Central** to an administrator. Exact deployed Central controller permissions and synchronization monitoring groups are unverified where the corresponding addon source is absent from this checkout. Check these on the destination before provisioning. [Inventory groups](../ab_inventory/security/security_groups.xml) · [Transfer response handling](../ab_sales_transfer/models/transfer.py)

## Call Center → Branch

Use a Branch-issued bearer key owned by an active internal Branch user. Branch verifies ownership, its configured database serial, exactly one active replica, a readable active sales store in the replica's allowed list, and permitted company. When submitting source identity, the caller also needs `ab_sales.group_call_center` and a valid source replica identity. These API operations use the authenticated Branch user. They do not use the terminal employee PIN flow. The remote Call Center application's local operator roles are unverified here.

| API operation | Branch-side access to check |
|---|---|
| Capabilities, stock balances, inventory snapshot, daily sales | Store scope and read access. Inventory and sales-day services check their respective models. Snapshot continuation belongs to the same owner, store and snapshot kind. |
| Find / create customer | Read customer for lookup; create customer for creation. Reuse the operation token on retry. |
| Search bills, open details, print, update notes | Call Center bill scope and readable original record. Updating notes also requires write access on that record. |
| Submit or revise sale | Read sales header, line, product and UoM. Posting checks create and write on sales header and line. Existing records remain subject to record access and workflow state. Use the original token for status or reconciliation. |
| Submit return | Same base reads plus return header and line reads. Return posting checks create and write on the return header and line. |
| Check invoice or token status | Use the store and original reference; record reads apply. Branch reachability is required to confirm the result. |

[Credential checks](../ab_branch_api/models/credentials.py) · [Replica, store and business ACL checks](../ab_branch_api/models/branch_api.py) · [Source identity](../ab_branch_api/models/source_identity.py) · [Call Center services](../ab_branch_api/models/callcenter_services.py) · [Posting and customer operations](../ab_branch_api/models/native_v2.py)

## Reading the access index

Start with the operation above to identify the actor and store. Use the module entries below to check the model grant and record scope. **R** reads, **W** writes, **C** creates and **D** deletes. Grants add across effective groups. A blank ACL group applies to all user types. Local IDs belong to the declaring addon. A module can use a dependency’s models and rights without declaring any ACLs itself.

The index covers static group, ACL and record-rule declarations loaded by each addon manifest. Menu restrictions, employee PIN checks, endpoint validation, live group assignments and installed modules are separate layers. The operation tables explain the POS and integration checks traced in this checkout.

## Sales, checkout and delivery

### ab_sales

Abdin Sales · [Manifest](../ab_sales/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Cashier | group_ab_sales_cashier | [(4, ref('base.group_user'))] |
| Pharmacist | group_ab_sales_pharmacist | — |
| Manager | group_ab_sales_manager | — |
| Marketing | group_ab_sales_marketing | — |
| Assistant | group_ab_sales_assistant | — |
| Cosmetics Salesman | group_ab_sales_cosmetics | — |
| base.group_system | base.group_system | [ (4, ref('ab_sales.group_ab_sales_cashier')), (4, ref('ab_sales.group_ab_sales_pharmacist')), (4, ref('ab_sales.group_ab_sales_manager')), ] |
| Call Center | group_call_center | [(4, ref('base.group_user'))] |
| Sales Stock Operator | group_sales_stock_operator | [Command.link(ref('base.group_user'))] |
| Confirm Stock Shortages | group_purchase_receiver | [(4, ref('base.group_user'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| group_sales_stock_operator | ab_product_source.model_ab_product_source | R |
| base.group_user | model_ab_product_balance_wizard | RWCD |
| base.group_system | model_ab_sales_unavailable_wizard | RWCD |
| base.group_system | model_ab_sales_unavailable_wizard_line | RWCD |
| base.group_user | model_ab_sales_unavailable_wizard | RW |
| base.group_user | model_ab_sales_unavailable_wizard_line | R |
| base.group_user | model_ab_sales_ui_api | RWCD |
| base.group_user | model_ab_sales_return_header | RWCD |
| base.group_user | model_ab_sales_return_line | RWCD |
| base.group_system | model_ab_sales_inventory | RWCD |
| base.group_user | model_ab_sales_inventory | R |
| base.group_user | model_ab_sales_inventory_report | R |
| base.group_system | model_ab_sales_per_day | RWCD |
| base.group_user | model_ab_sales_per_day | R |
| base.group_system | model_ab_sales_per_day_sync_state | RWCD |
| base.group_user | model_ab_sales_header | RWCD |
| base.group_user | model_ab_sales_line | RWCD |
| base.group_user | model_ab_sales_pos_api | RWCD |
| base.group_system | model_ab_product_rank | RWCD |
| base.group_user | model_ab_product_rank | R |
| base.group_system | model_ab_sales_pos_settings | RWCD |
| base.group_user | model_ab_sales_pos_settings | RWC |
| base.group_system | model_ab_sales_pos_draft_cache | RWCD |
| base.group_system | model_ab_sales_pos_replication_turn | RWCD |
| base.group_user | model_ab_sales_pos_replication_turn | RWC |
| base.group_system | model_ab_printer | RWCD |
| ab_store.see_stores_ips | model_ab_printer | RWCD |
| base.group_system | model_ab_product_metadata | RWC |
| base.group_user | model_ab_product_metadata | R |
| base.group_system | model_ab_sales_pos_draft_scope | RWC |
| base.group_system | model_ab_sales_store_totals_snapshot | R |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Sales return batches in assigned stores | ab_product_source.model_ab_product_source | [Command.link(ref('group_sales_stock_operator'))] | [('sales_inventory_move_ids.store_id', 'in', user.inventory_store_ids.ids)] | R |
| Sales Header: CRUD not saved | model_ab_sales_header | [(4, ref('ab_sales.group_ab_sales_manager'))] | [('status', 'not in', ['saved', 'pending', 'cancelled'])] | RWCD |
| Sales Header: Readonly saved | model_ab_sales_header | [(4, ref('ab_sales.group_ab_sales_manager'))] | [('status', 'in', ['saved', 'pending', 'cancelled'])] | R |
| Sales Line: CRUD not saved | model_ab_sales_line | [(4, ref('ab_sales.group_ab_sales_manager'))] | [('header_id.status', 'not in', ['saved', 'pending', 'cancelled'])] | RWCD |
| Sales Line: Readonly saved | model_ab_sales_line | [(4, ref('ab_sales.group_ab_sales_manager'))] | [('header_id.status', 'in', ['saved', 'pending', 'cancelled'])] | R |
| Sales Header: CRUD not saved (user) | model_ab_sales_header | [(4, ref('base.group_user'))] | [('status', 'not in', ['saved', 'pending', 'cancelled'])] | RWCD |
| Sales Header: Readonly saved (user) | model_ab_sales_header | [(4, ref('base.group_user'))] | [('status', 'in', ['saved', 'pending', 'cancelled'])] | R |
| Sales Line: CRUD not saved (user) | model_ab_sales_line | [(4, ref('base.group_user'))] | [('header_id.status', 'not in', ['saved', 'pending', 'cancelled'])] | RWCD |
| Sales Line: Readonly saved (user) | model_ab_sales_line | [(4, ref('base.group_user'))] | [('header_id.status', 'in', ['saved', 'pending', 'cancelled'])] | R |
| POS Settings: user own records | model_ab_sales_pos_settings | [(4, ref('base.group_user'))] | [('user_id', '=', user.id)] | RWC |
| POS Settings: system full access | model_ab_sales_pos_settings | [(4, ref('base.group_system'))] | [(1, '=', 1)] | RWCD |
| POS Draft Cache: user own records | model_ab_sales_pos_draft_cache | [(4, ref('base.group_user'))] | [('user_id', '=', user.id)] | RWC |
| POS Draft Cache: system full access | model_ab_sales_pos_draft_cache | [(4, ref('base.group_system'))] | [(1, '=', 1)] | RWCD |

[groups_sales.xml](../ab_sales/security/groups_sales.xml) · [purchase_receipts.xml](../ab_sales/security/purchase_receipts.xml) · [rules_sales.xml](../ab_sales/security/rules_sales.xml) · [ir.model.access.csv](../ab_sales/security/ir.model.access.csv)

### ab_sales_cashier

Abdin Sales Cashier · [Manifest](../ab_sales_cashier/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_sales_cashier_api | RWCD |
| ab_sales.group_ab_sales_manager | model_ab_sales_cashier_api | RWCD |
| base.group_system | model_ab_sales_cashier_account | R |
| ab_sales.group_ab_sales_manager | model_ab_sales_cashier_account | R |
| base.group_system | model_ab_sales_cashier_header | R |
| ab_sales.group_ab_sales_manager | model_ab_sales_cashier_header | R |
| base.group_system | model_ab_sales_cashier_line | R |
| ab_sales.group_ab_sales_manager | model_ab_sales_cashier_line | R |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| ab_sales_cashier_account store scope | model_ab_sales_cashier_account | Global | [(1,'=',1)] if user.has_group('base.group_system') else (['\|',('store_ids','=',False),('store_ids','in',user.inventory_store_ids.ids)] if user.inventory_store_ids else [(0,'=',1)]) | RWCD |
| ab_sales_cashier_header store scope | model_ab_sales_cashier_header | Global | [(1,'=',1)] if user.has_group('base.group_system') else [('store_id','in',user.inventory_store_ids.ids)] | RWCD |
| ab_sales_cashier_line store scope | model_ab_sales_cashier_line | Global | [(1,'=',1)] if user.has_group('base.group_system') else [('store_id','in',user.inventory_store_ids.ids)] | RWCD |

[record_rules.xml](../ab_sales_cashier/security/record_rules.xml) · [ir.model.access.csv](../ab_sales_cashier/security/ir.model.access.csv)

### ab_sales_channel

Abdin Sales Channel · [Manifest](../ab_sales_channel/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_sales_channel | R |
| ab_sales.group_ab_sales_manager | model_ab_sales_channel | RWC |
| base.group_system | model_ab_sales_channel | RWC |

[ir.model.access.csv](../ab_sales_channel/security/ir.model.access.csv)

### ab_sales_contract

Abdin Sales Contract · [Manifest](../ab_sales_contract/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_contract_product_origin | R |
| base.group_system | model_ab_contract | RWCD |
| base.group_system | model_ab_contract_product_origin | RWCD |
| ab_sales.group_ab_sales_manager | model_ab_contract | R |
| ab_sales.group_ab_sales_manager | model_ab_contract_product_origin | R |

[ir.model.access.csv](../ab_sales_contract/security/ir.model.access.csv)

### ab_sales_delivery_tracking

Abdin Sales Delivery Tracking · [Manifest](../ab_sales_delivery_tracking/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Manager | group_ab_sales_delivery_tracking_manager | [(4, ref('ab_sales.group_ab_sales_manager'))] |
| base.group_system | base.group_system | [(4, ref('ab_sales_delivery_tracking.group_ab_sales_delivery_tracking_manager'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| ab_sales_delivery_tracking.group_ab_sales_delivery_tracking_manager | model_ab_delivery_request | RWC |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Delivery Requests: manager access | model_ab_delivery_request | [(4, ref('ab_sales_delivery_tracking.group_ab_sales_delivery_tracking_manager'))] | [(1, '=', 1)] | RWC |

[security_groups.xml](../ab_sales_delivery_tracking/security/security_groups.xml) · [record_rules.xml](../ab_sales_delivery_tracking/security/record_rules.xml) · [ir.model.access.csv](../ab_sales_delivery_tracking/security/ir.model.access.csv)

### ab_sales_doctor

Abdin Sales Doctor Prescription · [Manifest](../ab_sales_doctor/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_doctor | RWC |
| base.group_user | model_ab_doctor | R |
| base.group_user | model_ab_product_doctor_prescription | RWCD |

[ir.model.access.csv](../ab_sales_doctor/security/ir.model.access.csv)

### ab_sales_lead

Abdin Sales Lead · [Manifest](../ab_sales_lead/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_sales_lead | RC |
| ab_sales.group_ab_sales_manager | model_ab_sales_lead | RWCD |
| base.group_system | model_ab_sales_lead | RWCD |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Sales Lead: users can create and read all leads | model_ab_sales_lead | [(4, ref('base.group_user'))] | [(1, '=', 1)] | RC |
| Sales Lead: manager full access | model_ab_sales_lead | [(4, ref('ab_sales.group_ab_sales_manager'))] | [(1, '=', 1)] | RWCD |
| Sales Lead: system full access | model_ab_sales_lead | [(4, ref('base.group_system'))] | [(1, '=', 1)] | RWCD |

[ir.model.access.csv](../ab_sales_lead/security/ir.model.access.csv) · [rules_sales_lead.xml](../ab_sales_lead/security/rules_sales_lead.xml)

### ab_sales_printing

Connect the Sales bill wizard to shared CUPS printing · [Manifest](../ab_sales_printing/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_sales_promo

Abdin Sales Promo · [Manifest](../ab_sales_promo/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| ab_sales.group_ab_sales_marketing | ab_promo_program.model_ab_promo_program | RWC |
| ab_sales.group_ab_sales_marketing | ab_promo_program.model_ab_promo_program_wizard | RWCD |

[ir.model.access.csv](../ab_sales_promo/security/ir.model.access.csv)

### ab_sales_queue

Abdin Sales Queue · [Manifest](../ab_sales_queue/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_contract

ab_contract · [Manifest](../ab_contract/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_contract | RWCD |
| base.group_user | model_ab_contract | R |

[ir.model.access.csv](../ab_contract/security/ir.model.access.csv)

### ab_customer

Customer · [Manifest](../ab_customer/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Customer Branch | group_customer_branch | — |
| Customer Marketing | group_customer_marketing | — |
| Customer Viewer | group_customer_viewer | — |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_customer | R |

[security_groups.xml](../ab_customer/security/security_groups.xml) · [ir.model.access.csv](../ab_customer/security/ir.model.access.csv)

### ab_promo_program

Promotion Programs · [Manifest](../ab_promo_program/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | ab_promo_program.model_ab_promo_program | RWC |
| base.group_system | model_ab_promo_program_wizard | RWCD |
| base.group_user | ab_promo_program.model_ab_promo_program | R |

[ir.model.access.csv](../ab_promo_program/security/ir.model.access.csv)

## Inventory, transfers and purchasing

### ab_inventory

Abdin Inventory · [Manifest](../ab_inventory/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Inventory User | group_inventory_user | — |
| Inventory Manager | group_inventory_manager | [(4, ref('group_inventory_user'))] |
| Inventory Writer | group_inventory_writer | [Command.link(ref('base.group_user'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_inventory_process | RWCD |
| base.group_system | model_ab_inventory | RWCD |
| base.group_user | model_ab_inventory_header | R |
| base.group_system | model_ab_inventory_header | RWCD |
| base.group_user | model_ab_product_source_pending | R |
| group_inventory_user | model_ab_inventory | R |
| group_inventory_user | model_ab_inventory_period_report | RWCD |
| base.group_system | model_ab_inventory_period_report | RWCD |
| group_inventory_user | model_ab_inventory_period_report_line | RWCD |
| base.group_system | model_ab_inventory_period_report_line | RWCD |
| group_inventory_user | model_ab_inventory_balance_report | RWCD |
| base.group_system | model_ab_inventory_balance_report | RWCD |
| group_inventory_user | model_ab_inventory_balance_report_line | RWCD |
| base.group_system | model_ab_inventory_balance_report_line | RWCD |
| group_inventory_user | model_ab_inventory_period_movement_line | RWCD |
| base.group_system | model_ab_inventory_period_movement_line | RWCD |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Inventory: assigned stores | model_ab_inventory | [(4, ref('group_inventory_user'))] | [('store_id', 'in', user.inventory_store_ids.ids)] | R |
| Inventory: manager all stores | model_ab_inventory | [(4, ref('group_inventory_manager')), (4, ref('base.group_system'))] | [(1, '=', 1)] | R |
| Inventory report: assigned stores | model_ab_inventory_period_report | [(4, ref('group_inventory_user'))] | [('store_id', 'in', user.inventory_store_ids.ids)] | RWCD |
| Inventory report: manager all stores | model_ab_inventory_period_report | [(4, ref('group_inventory_manager')), (4, ref('base.group_system'))] | [(1, '=', 1)] | RWCD |
| Inventory report lines: assigned stores | model_ab_inventory_period_report_line | [(4, ref('group_inventory_user'))] | [('report_id.store_id', 'in', user.inventory_store_ids.ids)] | RWCD |
| Inventory report lines: manager all stores | model_ab_inventory_period_report_line | [(4, ref('group_inventory_manager')), (4, ref('base.group_system'))] | [(1, '=', 1)] | RWCD |
| Inventory report movements: assigned stores | model_ab_inventory_period_movement_line | [(4, ref('group_inventory_user'))] | [('report_id.store_id', 'in', user.inventory_store_ids.ids)] | RWCD |
| Inventory report movements: manager all stores | model_ab_inventory_period_movement_line | [(4, ref('group_inventory_manager')), (4, ref('base.group_system'))] | [(1, '=', 1)] | RWCD |
| Stock balance: assigned stores | model_ab_inventory_balance_report | [(4, ref('group_inventory_user'))] | [('store_id', 'in', user.inventory_store_ids.ids)] | RWCD |
| Stock balance: manager all stores | model_ab_inventory_balance_report | [(4, ref('group_inventory_manager')), (4, ref('base.group_system'))] | [(1, '=', 1)] | RWCD |
| Stock balance lines: assigned stores | model_ab_inventory_balance_report_line | [(4, ref('group_inventory_user'))] | [('report_id.store_id', 'in', user.inventory_store_ids.ids)] | RWCD |
| Stock balance lines: manager all stores | model_ab_inventory_balance_report_line | [(4, ref('group_inventory_manager')), (4, ref('base.group_system'))] | [(1, '=', 1)] | RWCD |

[security_groups.xml](../ab_inventory/security/security_groups.xml) · [ir.model.access.csv](../ab_inventory/security/ir.model.access.csv) · [record_rules.xml](../ab_inventory/security/record_rules.xml)

### ab_transfer

Branch Stock Transfers · [Manifest](../ab_transfer/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Transfer Reader | group_transfer_reader | [Command.link(ref('base.group_user'))] |
| Stock Receiver | group_transfer_receiver | [Command.link(ref('group_transfer_reader'))] |
| Transfer Operator | group_transfer_operator | [Command.link(ref('group_transfer_receiver'))] |
| Transfer Manager | group_transfer_manager | [Command.link(ref('group_transfer_operator'))] |
| base.group_system | base.group_system | [Command.link(ref('group_transfer_manager'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| group_transfer_reader | model_ab_transfer_header | R |
| group_transfer_reader | model_ab_transfer_line | R |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Transfers: allowed companies | model_ab_transfer_header | Global | [('company_id', 'in', company_ids)] | RWCD |
| Transfer lines: allowed companies | model_ab_transfer_line | Global | [('header_id.company_id', 'in', company_ids)] | RWCD |
| Transfers: assigned stores | model_ab_transfer_header | [Command.link(ref('group_transfer_reader'))] | ['\|', ('from_store_id', 'in', user.inventory_store_ids.ids), ('to_store_id', 'in', user.inventory_store_ids.ids)] | RWCD |
| Transfer lines: assigned stores | model_ab_transfer_line | [Command.link(ref('group_transfer_reader'))] | ['\|', ('header_id.from_store_id', 'in', user.inventory_store_ids.ids), ('header_id.to_store_id', 'in', user.inventory_store_ids.ids)] | RWCD |
| Transfers: manager access | model_ab_transfer_header | [Command.link(ref('group_transfer_manager'))] | [(1, '=', 1)] | RWCD |
| Transfer lines: manager access | model_ab_transfer_line | [Command.link(ref('group_transfer_manager'))] | [(1, '=', 1)] | RWCD |
| Transfer movements: assigned stores | ab_inventory.model_ab_inventory_header | Global | [(1, '=', 1)] if user.has_group('ab_transfer.group_transfer_manager') else ['\|', ('model_ref', '!=', 'ab_transfer_header'), '\|', ('store_id', 'in', user.inventory_store_ids.ids), ('to_store_id', 'in', user.inventory_store_ids.ids)] | RWCD |

[security_groups.xml](../ab_transfer/security/security_groups.xml) · [record_rules.xml](../ab_transfer/security/record_rules.xml) · [ir.model.access.csv](../ab_transfer/security/ir.model.access.csv)

Readers see transfers involving an assigned inventory store in their enabled companies. Managers can read across stores in those companies. Backend workflow selection also checks replica enrollment. [Store selection](../ab_transfer/models/workflow.py)

### ab_branch_transfer

Branch Transfers · [Manifest](../ab_branch_transfer/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_sales_transfer

Sales Transfers · [Manifest](../ab_sales_transfer/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_stock_recycling

ab_stock_recycling · [Manifest](../ab_stock_recycling/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| User | group_ab_stock_recycling_user | [(4, ref('base.group_user'))] |
| Manager | group_ab_stock_recycling_manager | [(4, ref('group_ab_stock_recycling_user'))] |
| Administrator | group_ab_stock_recycling_admin | [(4, ref('group_ab_stock_recycling_manager'))] |
| base.group_system | base.group_system | [(4, ref('group_ab_stock_recycling_admin'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| group_ab_stock_recycling_user | model_ab_stock_recycling_header | RWCD |
| group_ab_stock_recycling_user | model_ab_stock_recycling_line | RWCD |
| group_ab_stock_recycling_user | model_ab_stock_recycling_need | RWCD |
| group_ab_stock_recycling_user | model_ab_stock_recycling_dist | RWCD |
| group_ab_stock_recycling_user | model_ab_stock_recycling_excluded_item | RWCD |
| group_ab_stock_recycling_user | model_ab_stock_recycling_to_cycle | RWCD |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| rule_ab_stock_recycling_header_user | model_ab_stock_recycling_header | [(4, ref('group_ab_stock_recycling_user'))] | [ '\|', ('create_uid', '=', False), ('create_uid', '=', user.id), ] | RWCD |
| rule_ab_stock_recycling_header_manager | model_ab_stock_recycling_header | [(4, ref('group_ab_stock_recycling_manager'))] | [(1, '=', 1)] | RWCD |

[security_groups.xml](../ab_stock_recycling/security/security_groups.xml) · [record_rules.xml](../ab_stock_recycling/security/record_rules.xml) · [ir.model.access.csv](../ab_stock_recycling/security/ir.model.access.csv)

### ab_stock_report

Show the latest stock movements for a product from BConnect. · [Manifest](../ab_stock_report/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_stock_report_wizard | RWCD |
| base.group_user | model_ab_stock_report_wizard_line | RWCD |
| base.group_user | model_ab_stock_report_cache_line | RWCD |
| base.group_user | model_ab_stock_report_refresh_job | RWCD |
| base.group_user | model_ab_stock_report_store_balance_wizard_line | RWCD |
| base.group_user | model_ab_stock_report_store_balance_cache | R |
| base.group_user | model_ab_stock_report_store_balance_job | R |

[ir.model.access.csv](../ab_stock_report/security/ir.model.access.csv)

### ab_stock_update

Stock Update · [Manifest](../ab_stock_update/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Manager | group_ab_stock_update_manager | [(4, ref('base.group_user'))] |
| base.group_system | base.group_system | [(4, ref('group_ab_stock_update_manager'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| group_ab_stock_update_manager | model_ab_stock_update_run | RW |
| group_ab_stock_update_manager | model_ab_stock_update_line | R |
| group_ab_stock_update_manager | model_ab_stock_update_confirm_wizard | RWCD |

[security_groups.xml](../ab_stock_update/security/security_groups.xml) · [ir.model.access.csv](../ab_stock_update/security/ir.model.access.csv)

### ab_store

Short (1 phrase/line) summary of the module's purpose, used as
        subtitle on modules listing or apps.openerp.com · [Manifest](../ab_store/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Login From Anywhere | ab_login_from_anywhere | [(4, ref('base.group_user'))] |
| See Stores IPs | see_stores_ips | [(4, ref('base.group_user'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_store | R |
| base.group_user | model_ab_store_ip | R |
| base.group_user | model_ab_replica_db | R |
| base.group_system | model_ab_replica_db | RWC |

[security_group.xml](../ab_store/security/security_group.xml) · [ir.model.access.csv](../ab_store/security/ir.model.access.csv)

### ab_supplier

Short (1 phrase/line) summary of the module's purpose, used as
        subtitle on modules listing or apps.openerp.com · [Manifest](../ab_supplier/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_supplier | RWCD |
| base.group_system | model_ab_supplier_bracket | RWCD |
| base.group_system | model_ab_supplier_discount | RWCD |
| base.group_system | model_ab_supplier_contact | RWCD |
| base.group_system | model_ab_supplier_note | RWCD |
| base.group_system | model_ab_supplier_schedule_note | RWCD |
| base.group_system | model_ab_supplier_compensation | RWCD |
| base.group_system | model_ab_supplier_marketing | RWCD |
| base.group_system | model_ab_supplier_payment_type | RWCD |

[ir.model.access.csv](../ab_supplier/security/ir.model.access.csv)

### ab_supplier_claim_cycle

Supplier Claim Cycle · [Manifest](../ab_supplier_claim_cycle/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Supplier Claim Secretary | supplier_claim_group_user | — |
| supplier claim reviewer | supplier_claim_group_reviewer | — |
| supplier claim admin | supplier_claim_group_admin | — |
| base.group_system | base.group_system | [(4, ref('supplier_claim_group_admin'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| supplier_claim_group_user | model_ab_supplier_claim_cycle | RWC |
| supplier_claim_group_admin | model_ab_supplier_claim_cycle | RWCD |
| supplier_claim_group_reviewer | model_ab_supplier_claim_cycle | R |
| supplier_claim_group_admin | ab_supplier.model_ab_supplier | RWC |
| supplier_claim_group_user | ab_supplier.model_ab_supplier | R |
| supplier_claim_group_user | model_ab_supplier_claim_escalation | R |
| supplier_claim_group_admin | model_ab_supplier_claim_escalation | RWCD |
| supplier_claim_group_reviewer | model_ab_supplier_claim_escalation | R |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| rule_suppliers_pervent | ab_supplier_claim_cycle.model_ab_supplier_claim_cycle | [(4, ref('ab_supplier_claim_cycle.supplier_claim_group_user'))] | [(0, '=', 1 )] | RWCD |
| rule_closed_allow | ab_supplier_claim_cycle.model_ab_supplier_claim_cycle | [(4, ref('ab_supplier_claim_cycle.supplier_claim_group_user'))] | [('status', '!=', 'closed'),('user_id', '=', user.id)] | RWC |
| rule_closed_status | ab_supplier_claim_cycle.model_ab_supplier_claim_cycle | [(4, ref('ab_supplier_claim_cycle.supplier_claim_group_user'))] | [('status', '=', 'closed'), ('user_id', '=', user.id)] | R |

[groups.xml](../ab_supplier_claim_cycle/security/groups.xml) · [ir.model.access.csv](../ab_supplier_claim_cycle/security/ir.model.access.csv) · [record_rules.xml](../ab_supplier_claim_cycle/security/record_rules.xml)

### ab_product

Abdin Product · [Manifest](../ab_product/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Price Data Manager | group_ab_product_price_manager | [(4, ref('base.group_user'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_product_origin | R |
| base.group_user | model_ab_usage_causes | R |
| base.group_user | model_ab_product_card | R |
| base.group_user | model_ab_scientific_group | R |
| base.group_user | model_ab_product_tag | R |
| base.group_user | model_ab_product_barcode | R |
| base.group_user | model_ab_product_barcode_temp | RWC |
| base.group_user | model_ab_product | R |
| base.group_user | model_ab_product_group | R |
| base.group_user | model_ab_product_company | R |
| base.group_user | model_ab_usage_manner | R |
| base.group_user | model_ab_product_uom_category | R |
| base.group_user | model_ab_product_uom | R |
| base.group_system | model_ab_product_management_field_rule | RWCD |

[security_groups.xml](../ab_product/security/security_groups.xml) · [ir.model.access.csv](../ab_product/security/ir.model.access.csv)

### ab_product_source

Abdin Product Source · [Manifest](../ab_product_source/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | ab_product_source.model_ab_product_source | RWCD |

[ir.model.access.csv](../ab_product_source/security/ir.model.access.csv)

## Accounting, cash and taxes

### ab_accounting

Accounting Module · [Manifest](../ab_accounting/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Accountant | group_ab_accounting_accountant | [(4, ref('base.group_user'))] |
| Reviewer | group_ab_accounting_reviewer | [(4, ref('group_ab_accounting_accountant')),] |
| Manager | group_ab_accounting_manager | [(4, ref('group_ab_accounting_reviewer')),] |
| Reports | group_ab_accounting_report | [(4, ref('group_ab_accounting_accountant')),] |
| base.group_system | base.group_system | [(4, ref('group_ab_accounting_manager')),] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_accounting_je_header | RWCD |
| base.group_system | model_ab_accounting_je_line | RWCD |
| base.group_system | model_ab_accounting_account_guide | RWCD |
| base.group_system | model_ab_accounting_doctype | RWCD |
| base.group_system | model_ab_accounting_allowed_field | RWCD |
| base.group_system | model_ab_accounting_allowed_field_auth | RWCD |
| base.group_system | ab_costcenter.model_ab_costcenter | RWCD |
| base.group_system | ab_store.model_ab_store | RWCD |
| base.group_system | model_ab_accounting_account_auth | RWCD |
| base.group_system | model_ab_accounting_je_line_qry | R |
| group_ab_accounting_accountant | model_ab_accounting_account_guide | R |
| group_ab_accounting_accountant | model_ab_accounting_account_auth | R |
| group_ab_accounting_accountant | model_ab_accounting_allowed_field_auth | R |
| group_ab_accounting_accountant | model_ab_accounting_doctype | R |
| group_ab_accounting_accountant | ab_costcenter.model_ab_costcenter | R |
| group_ab_accounting_accountant | ab_store.model_ab_store | R |
| group_ab_accounting_accountant | model_ab_accounting_account_statement | RWCD |
| group_ab_accounting_accountant | base.model_ir_model_fields | R |
| group_ab_accounting_accountant | model_ab_accounting_je_header | RWCD |
| group_ab_accounting_accountant | model_ab_accounting_je_line | RWCD |
| group_ab_accounting_accountant | model_ab_accounting_je_line_qry | R |
| group_ab_accounting_manager | model_ab_due_salaries_payment_redirect_to | RWCD |
| group_ab_accounting_manager | model_ab_costcenter_deduction_forbidden | RWCD |
| group_ab_accounting_accountant | model_ab_costcenter_deduction_forbidden | R |
| group_ab_accounting_manager | model_ab_due_salaries_wizard | RWCD |
| group_ab_accounting_manager | model_ab_costcenter_deduction_month_prevented | RWCD |
| group_ab_accounting_accountant | model_ab_costcenter_deduction_month_prevented | R |
| ab_accounting.group_ab_accounting_accountant | model_ab_accounting_auth_group | R |
| base.group_system | model_ab_accounting_auth_group | RWCD |
| group_ab_accounting_report | model_ab_accounting_je_line | R |
| group_ab_accounting_report | model_ab_accounting_je_header | R |
| base.group_system | model_ab_accounting_account_first_level | RWCD |
| base.group_system | model_ab_accounting_account_second_level | RWCD |
| base.group_system | model_ab_accounting_account | RWCD |
| base.group_user | model_ab_accounting_account_first_level | R |
| base.group_user | model_ab_accounting_account_second_level | R |
| base.group_user | model_ab_accounting_account | R |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| rule_ab_accounting_je_line_prevent_all | model_ab_accounting_je_line | [(4, ref('ab_accounting.group_ab_accounting_accountant'))] | [(0, '=', 1)] | RWCD |
| rule_ab_accounting_je_line_entry_allowed_accounts | model_ab_accounting_je_line | [(4, ref('ab_accounting.group_ab_accounting_accountant'))] | [ '\|', '\|', '\|', ('create_uid', '=', False), ('account_id.always_show_account', '=', True), ('create_uid', '=', user.id), ('create_uid', 'in', user.responsible_for_ids.ids), ] | RWCD |
| rule_ab_accounting_je_line_qry_prevent_all | model_ab_accounting_je_line_qry | [(4, ref('ab_accounting.group_ab_accounting_accountant'))] | [(0, '=', 1)] | RWCD |
| rule_ab_accounting_je_line_qry_accountant | model_ab_accounting_je_line_qry | [(4, ref('group_ab_accounting_accountant'))] | [ '\|', '\|', '\|', '&', ('account_id.prevent_enquiry', '=', False), ('account_id.allow_account', '=', True), ('account_id.always_show_account', '=', True), ('create_uid', '=', user.id), ('create_uid', 'in', user.responsible_for_ids.ids), ] | RWCD |
| rule_ab_accounting_je_header_prevent_all | model_ab_accounting_je_header | [(4, ref('ab_accounting.group_ab_accounting_accountant'))] | [(0, '=', 1)] | RWCD |
| rule_ab_accounting_je_header_accountant | model_ab_accounting_je_header | [(4, ref('ab_accounting.group_ab_accounting_accountant'))] | [(1, '=', 1)] | RWCD |
| accountant_his_own_account_statement_reports | model_ab_accounting_account_statement | [(4, ref('group_ab_accounting_accountant'))] | [('create_uid', '=', user.id), ] | RWCD |
| rule_ab_accounting_je_line_reviewer | model_ab_accounting_je_line | [(4, ref('ab_accounting.group_ab_accounting_reviewer'))] | [ '\|', '\|', '\|', ('create_uid', '=', False), ('account_id.always_show_account', '=', True), ('create_uid', '=', user.id), ('create_uid', 'in', user.responsible_for_ids.ids), ] | RWC |
| rule_ab_accounting_je_header_reviewer | model_ab_accounting_je_header | [(4, ref('ab_accounting.group_ab_accounting_reviewer'))] | [(1, '=', 1)] | RWCD |
| manager_account_header | model_ab_accounting_je_header | [(4, ref('group_ab_accounting_manager'))] | [ (1, '=', 1), ] | RWCD |
| manager_journal_entries | model_ab_accounting_je_line | [(4, ref('group_ab_accounting_manager'))] | [ (1, '=', 1), ] | RWCD |
| manager_journal_entries_qry | model_ab_accounting_je_line_qry | [(4, ref('group_ab_accounting_manager'))] | [(1, '=', 1), ] | RWCD |
| rule_ab_accounting_je_line_report | model_ab_accounting_je_line | [(4, ref('group_ab_accounting_report'))] | [(1, '=', 1)] | R |
| rule_ab_accounting_je_header_report | model_ab_accounting_je_header | [(4, ref('group_ab_accounting_report'))] | [(1, '=', 1)] | R |

[security_groups.xml](../ab_accounting/security/security_groups.xml) · [security_rules.xml](../ab_accounting/security/security_rules.xml) · [ir.model.access.csv](../ab_accounting/security/ir.model.access.csv)

### ab_accounting_cash

Abdin Branch Cash Accounting · [Manifest](../ab_accounting_cash/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| ab_accounting.group_ab_accounting_accountant | model_ab_accounting_cash_config | R |
| ab_accounting.group_ab_accounting_manager | model_ab_accounting_cash_config | RWC |
| ab_accounting.group_ab_accounting_accountant | model_ab_accounting_cash_entry | R |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Cash accounting configuration company | model_ab_accounting_cash_config | Global | [('company_id', 'in', company_ids)] | RWCD |
| Cash accounting configuration branch | model_ab_accounting_cash_config | Global | [(1, '=', 1)] if user.has_group('base.group_system') or user.has_group('ab_accounting.group_ab_accounting_manager') else [('store_id', 'not in', user.store_ids.ids)] | RWCD |
| Cash accounting entry company | model_ab_accounting_cash_entry | Global | [('company_id', 'in', company_ids)] | RWCD |
| Cash accounting entry branch | model_ab_accounting_cash_entry | Global | [(1, '=', 1)] if user.has_group('base.group_system') or user.has_group('ab_accounting.group_ab_accounting_manager') else [('store_id', 'not in', user.store_ids.ids)] | RWCD |

[record_rules.xml](../ab_accounting_cash/security/record_rules.xml) · [ir.model.access.csv](../ab_accounting_cash/security/ir.model.access.csv)

### ab_costcenter

Abdin Cost Centers · [Manifest](../ab_costcenter/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_costcenter | RWCD |

[ir.model.access.csv](../ab_costcenter/security/ir.model.access.csv)

### ab_taxes

ab_taxes · [Manifest](../ab_taxes/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Taxes | group_ab_taxes_user | [(4, ref('base.group_user'))] |
| Taxes Super | group_ab_taxes_super | [(4, ref('ab_taxes.group_ab_taxes_user'))] |
| base.group_system | base.group_system | [ (4, ref('ab_taxes.group_ab_taxes_user')), (4, ref('ab_taxes.group_ab_taxes_super')) ,] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_taxes | RWCD |
| group_ab_taxes_user | model_ab_taxes | R |
| group_ab_taxes_super | model_ab_taxes | RWC |
| base.group_system | model_ab_purchase_tax_invoices | RWCD |
| group_ab_taxes_user | model_ab_purchase_tax_invoices | R |
| group_ab_taxes_super | model_ab_purchase_tax_invoices | RWC |
| base.group_system | model_ab_download_tax_invoices_pdf_wizard | RWCD |
| group_ab_taxes_user | model_ab_download_tax_invoices_pdf_wizard | RWCD |
| group_ab_taxes_super | model_ab_download_tax_invoices_pdf_wizard | RWCD |

[security_groups.xml](../ab_taxes/security/security_groups.xml) · [ir.model.access.csv](../ab_taxes/security/ir.model.access.csv)

## Employee access and identity

### ab_employee_access

Employee access profiles used by POS HR flows. · [Manifest](../ab_employee_access/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_employee_access | RWC |
| base.group_user | model_ab_employee_access | R |
| base.group_system | model_ab_employee_access_sales_role | RWCD |
| base.group_user | model_ab_employee_access_sales_role | R |

[ir.model.access.csv](../ab_employee_access/security/ir.model.access.csv)

### ab_employee_access_sales

Branch service-user POS with employee PIN, roles, shifts, and audit logs. · [Manifest](../ab_employee_access_sales/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| POS HR Manager | group_ab_employee_access_sales_manager | [(4, ref('base.group_user'))] |
| POS HR Auditor | group_ab_employee_access_sales_auditor | [(4, ref('base.group_user'))] |
| base.group_system | base.group_system | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_manager'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| ab_employee_access_sales.group_ab_employee_access_sales_manager | model_ab_employee_access_sales_job_role_mapping | RWCD |
| base.group_user | model_ab_employee_access_sales_pos_api | RWCD |
| ab_employee_access_sales.group_ab_employee_access_sales_manager | model_ab_employee_access_sales_role | RWCD |
| ab_employee_access_sales.group_ab_employee_access_sales_auditor | model_ab_employee_access_sales_role | R |
| ab_employee_access_sales.group_ab_employee_access_sales_manager | model_ab_employee_access | RWCD |
| ab_employee_access_sales.group_ab_employee_access_sales_auditor | model_ab_employee_access | R |
| ab_employee_access_sales.group_ab_employee_access_sales_manager | model_ab_employee_access_sales_shift | RWC |
| ab_employee_access_sales.group_ab_employee_access_sales_auditor | model_ab_employee_access_sales_shift | R |
| ab_employee_access_sales.group_ab_employee_access_sales_manager | model_ab_employee_access_sales_pos_session | RWC |
| ab_employee_access_sales.group_ab_employee_access_sales_auditor | model_ab_employee_access_sales_pos_session | R |
| ab_employee_access_sales.group_ab_employee_access_sales_manager | model_ab_employee_access_sales_operation_log | R |
| ab_employee_access_sales.group_ab_employee_access_sales_auditor | model_ab_employee_access_sales_operation_log | R |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| POS HR roles all for managers | model_ab_employee_access_sales_role | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_manager'))] | [(1, '=', 1)] | RWCD |
| POS HR employee profiles all for managers | model_ab_employee_access | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_manager'))] | [(1, '=', 1)] | RWCD |
| POS HR shifts all for managers | model_ab_employee_access_sales_shift | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_manager'))] | [(1, '=', 1)] | RWC |
| POS HR sessions all for managers | model_ab_employee_access_sales_pos_session | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_manager'))] | [(1, '=', 1)] | RWC |
| POS HR logs all for managers | model_ab_employee_access_sales_operation_log | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_manager'))] | [(1, '=', 1)] | R |
| POS HR employee profiles read for auditors | model_ab_employee_access | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_auditor'))] | [(1, '=', 1)] | R |
| POS HR shifts read for auditors | model_ab_employee_access_sales_shift | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_auditor'))] | [(1, '=', 1)] | R |
| POS HR sessions read for auditors | model_ab_employee_access_sales_pos_session | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_auditor'))] | [(1, '=', 1)] | R |
| POS HR logs read for auditors | model_ab_employee_access_sales_operation_log | [(4, ref('ab_employee_access_sales.group_ab_employee_access_sales_auditor'))] | [(1, '=', 1)] | R |

[security_groups.xml](../ab_employee_access_sales/security/security_groups.xml) · [ir.model.access.csv](../ab_employee_access_sales/security/ir.model.access.csv) · [record_rules.xml](../ab_employee_access_sales/security/record_rules.xml)

### ab_employee_access_sales_cashier

Abdin Employee Cashier Access · [Manifest](../ab_employee_access_sales_cashier/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_hr

Replicated employees, departments, and jobs · [Manifest](../ab_hr/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| HR Basic Data | group_ab_hr_basic_data | — |
| HR Coordinator | group_ab_hr_co | [Command.link(ref('group_ab_hr_basic_data'))] |
| HR Manager | group_ab_hr_manager | [Command.link(ref('group_ab_hr_co'))] |
| HR Administrator | group_ab_hr_admin | [Command.link(ref('group_ab_hr_manager'))] |
| base.group_system | base.group_system | [Command.link(ref('group_ab_hr_admin'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_hr_employee | R |
| base.group_user | model_ab_hr_department | R |
| base.group_user | model_ab_hr_job | R |
| base.group_user | ab_costcenter.model_ab_costcenter | R |

[security_groups.xml](../ab_hr/security/security_groups.xml) · [ir.model.access.csv](../ab_hr/security/ir.model.access.csv)

### ab_users

MAIN-owned user identity placeholders for branch synchronization · [Manifest](../ab_users/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_users | RWC |

[ir.model.access.csv](../ab_users/security/ir.model.access.csv)

## Branch API, replication and integrations

### ab_branch_api

Branch API · [Manifest](../ab_branch_api/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_branch_api | R |
| base.group_system | model_ab_branch_api_operation | R |
| base.group_system | model_ab_branch_api_snapshot | R |
| ab_sales.group_ab_sales_manager | ab_customer.model_ab_customer | RC |
| ab_sales.group_call_center | ab_customer.model_ab_customer | RC |

[ir.model.access.csv](../ab_branch_api/security/ir.model.access.csv)

### ab_employee_access_sales_replication

ab_employee_access_sales_replication · [Manifest](../ab_employee_access_sales_replication/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_eplus_connect

Connect to the external sales database · [Manifest](../ab_eplus_connect/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_odoo_connect

ab_odoo_connect · [Manifest](../ab_odoo_connect/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_odoo_replication

ab_odoo_replication · [Manifest](../ab_odoo_replication/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_odoo_replication | RWCD |
| base.group_system | model_ab_odoo_replication_log | RWCD |
| base.group_system | model_ab_odoo_replication_override | RWC |
| base.group_system | model_ab_odoo_replication_override_write_rule | RWCD |

[ir.model.access.csv](../ab_odoo_replication/security/ir.model.access.csv)

### ab_odoo_replication_ctrl

Allow local writes on replicated databases while preserving write_date. · [Manifest](../ab_odoo_replication_ctrl/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_odoo_replication_upload

ab_odoo_replication_upload · [Manifest](../ab_odoo_replication_upload/__manifest__.py)

[ir.model.access.csv](../ab_odoo_replication_upload/security/ir.model.access.csv)

### ab_odoo_sync

Shared contracts and rules for branch upload synchronization · [Manifest](../ab_odoo_sync/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_odoo_sync_upload

Queue branch records for upload to the reporting database · [Manifest](../ab_odoo_sync_upload/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_odoo_sync_client_token | RD |
| base.group_system | model_ab_odoo_sync_upload_source | RWCD |
| base.group_system | model_ab_odoo_sync_outbox | RWC |

[ir.model.access.csv](../ab_odoo_sync_upload/security/ir.model.access.csv)

### ab_sales_models_replication

ab_sales_models_replication · [Manifest](../ab_sales_models_replication/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_sales_odoo_sync_upload

Sales and return source configuration for Odoo Sync Upload · [Manifest](../ab_sales_odoo_sync_upload/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### fastrag_connector

Connect Odoo to a standalone FastRAG server · [Manifest](../fastrag_connector/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_fastrag_api_tester | RWCD |

[ir.model.access.csv](../fastrag_connector/security/ir.model.access.csv)

### integration_queue_job

Lightweight background jobs module used as a technical dependency for VentorTech integration modules.
Built on top of Job Queue module from OCA (https://github.com/OCA/queue). · [Manifest](../integration_queue_job/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Job Queue Manager | group_queue_job_manager | — |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| group_queue_job_manager | model_queue_job | RWCD |
| group_queue_job_manager | model_queue_job_function | RWCD |
| group_queue_job_manager | model_queue_job_channel | RWCD |
| group_queue_job_manager | model_queue_requeue_job | RWCD |
| group_queue_job_manager | model_queue_jobs_to_done | RWCD |
| group_queue_job_manager | model_queue_jobs_to_cancelled | RWCD |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Job Queue multi-company | model_queue_job | Global | ['\|', ('company_id', '=', False), ('company_id', 'in', company_ids)] | RWCD |

[security.xml](../integration_queue_job/security/security.xml) · [ir.model.access.csv](../integration_queue_job/security/ir.model.access.csv)

### queue_job

Job Queue · [Manifest](../queue_job/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Job Queue Manager | group_queue_job_manager | — |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| queue_job.group_queue_job_manager | queue_job.model_queue_job | RWCD |
| queue_job.group_queue_job_manager | queue_job.model_queue_job_lock | R |
| queue_job.group_queue_job_manager | queue_job.model_queue_job_function | RWCD |
| queue_job.group_queue_job_manager | queue_job.model_queue_job_channel | RWCD |
| queue_job.group_queue_job_manager | queue_job.model_queue_requeue_job | RWCD |
| queue_job.group_queue_job_manager | queue_job.model_queue_jobs_to_done | RWCD |
| queue_job.group_queue_job_manager | queue_job.model_queue_jobs_to_cancelled | RWCD |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Job Queue multi-company | model_queue_job | Global | ['\|', ('company_id', '=', False), ('company_id', 'in', company_ids)] | RWCD |

[security.xml](../queue_job/security/security.xml) · [ir.model.access.csv](../queue_job/security/ir.model.access.csv)

## Reporting and exports

### ab_sales_dashboard

Sales Dashboard · [Manifest](../ab_sales_dashboard/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| User | group_ab_sales_dashboard_user | [(4, ref('base.group_user'))] |
| Manager | group_ab_sales_dashboard_manager | [(4, ref('group_ab_sales_dashboard_user'))] |
| base.group_system | base.group_system | [(4, ref('ab_sales_dashboard.group_ab_sales_dashboard_manager'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_snapshot | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_snapshot | RWCD |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_collection_line | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_collection_line | RWCD |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_user_line | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_user_line | RWCD |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_item_line | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_item_line | RWCD |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_invoice_line | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_invoice_line | RWCD |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_daily_store_fact | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_daily_store_fact | RWC |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_daily_collection_fact | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_daily_collection_fact | RWC |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_daily_user_fact | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_daily_user_fact | RWC |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_daily_item_fact | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_daily_item_fact | RWC |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_sync_coverage | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_sync_coverage | RWC |
| group_ab_sales_dashboard_user | model_ab_sales_dashboard_fact_coverage | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_fact_coverage | RWC |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_product_sales_report | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_report_archive | RWC |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_reconciliation_job | RWC |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_reconciliation_chunk | RWC |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_report_telemetry | R |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_fact_decision | RWCD |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_sync_state | RWC |
| group_ab_sales_dashboard_manager | model_ab_sales_dashboard_sync_wizard | RWCD |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Sales dashboard reports are visible to dashboard users | model_ab_sales_dashboard_snapshot | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard collection lines are visible to dashboard users | model_ab_sales_dashboard_collection_line | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard user lines are visible to dashboard users | model_ab_sales_dashboard_user_line | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard item lines are visible to dashboard users | model_ab_sales_dashboard_item_line | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard invoice lines are visible to dashboard users | model_ab_sales_dashboard_invoice_line | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard daily store facts are visible to dashboard users | model_ab_sales_dashboard_daily_store_fact | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard daily collection facts are visible to dashboard users | model_ab_sales_dashboard_daily_collection_fact | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard daily user facts are visible to dashboard users | model_ab_sales_dashboard_daily_user_fact | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard daily item facts are visible to dashboard users | model_ab_sales_dashboard_daily_item_fact | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard sync coverage is visible to dashboard users | model_ab_sales_dashboard_sync_coverage | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard fact coverage is visible to dashboard users | model_ab_sales_dashboard_fact_coverage | [(4, ref('group_ab_sales_dashboard_user'))] | [(1, '=', 1)] | RWCD |
| Product sales report is visible to dashboard managers | model_ab_sales_dashboard_product_sales_report | [(4, ref('group_ab_sales_dashboard_manager'))] | [(1, '=', 1)] | RWCD |
| Archived sales dashboard reports are visible to dashboard managers | model_ab_sales_dashboard_report_archive | [(4, ref('group_ab_sales_dashboard_manager'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard reconciliation jobs are visible to dashboard managers | model_ab_sales_dashboard_reconciliation_job | [(4, ref('group_ab_sales_dashboard_manager'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard reconciliation chunks are visible to dashboard managers | model_ab_sales_dashboard_reconciliation_chunk | [(4, ref('group_ab_sales_dashboard_manager'))] | [(1, '=', 1)] | RWCD |
| Reporting telemetry is visible to dashboard managers | model_ab_sales_dashboard_report_telemetry | [(4, ref('group_ab_sales_dashboard_manager'))] | [(1, '=', 1)] | RWCD |
| Sales dashboard sync states are visible to dashboard managers | model_ab_sales_dashboard_sync_state | [(4, ref('group_ab_sales_dashboard_manager'))] | [(1, '=', 1)] | RWCD |

[security_groups.xml](../ab_sales_dashboard/security/security_groups.xml) · [record_rules.xml](../ab_sales_dashboard/security/record_rules.xml) · [ir.model.access.csv](../ab_sales_dashboard/security/ir.model.access.csv)

### ab_sales_promo_report

Abdin Sales Promo Report · [Manifest](../ab_sales_promo_report/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Sales Promo Reports | group_ab_sales_promo_reports | [(4, ref('base.group_user'))] |
| base.group_system | base.group_system | [(4, ref('group_ab_sales_promo_reports'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| ab_sales_promo_report.group_ab_sales_promo_reports | model_ab_sales_promo_report_line | RWCD |
| ab_sales_promo_report.group_ab_sales_promo_reports | model_ab_sales_promo_report_wizard | RWCD |
| base.group_system | model_ab_sales_promo_report_line | RWCD |
| base.group_system | model_ab_sales_promo_report_wizard | RWCD |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| Sales Promo Report Lines: own records | model_ab_sales_promo_report_line | [(6, 0, [ref('group_ab_sales_promo_reports')])] | [('create_uid', '=', user.id)] | RWCD |

[security_groups.xml](../ab_sales_promo_report/security/security_groups.xml) · [ir.model.access.csv](../ab_sales_promo_report/security/ir.model.access.csv) · [record_rules.xml](../ab_sales_promo_report/security/record_rules.xml)

### report_xlsx

Base module to create xlsx report · [Manifest](../report_xlsx/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_import_export_fix

Import and export fixes for Abdin custom workflows. · [Manifest](../ab_import_export_fix/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

## Interface, printing and announcements

### ab_announcement

Announcements · [Manifest](../ab_announcement/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_announcement | R |
| base.group_system | model_ab_announcement | RWCD |
| ab_hr.group_ab_hr_co | model_ab_announcement | RWCD |

[ir.model.access.csv](../ab_announcement/security/ir.model.access.csv)

### ab_printing

Abdin Printing · [Manifest](../ab_printing/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### ab_widgets

Abdin Widgets · [Manifest](../ab_widgets/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### abdin_css

This is Abdin Pharmacies CSS. · [Manifest](../abdin_css/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### abdin_et

Extra Tools · [Manifest](../abdin_et/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_message_wiz | RWCD |

[ir.model.access.csv](../abdin_et/security/ir.model.access.csv)

### muk_web_appsbar

Adds a sidebar to the main screen · [Manifest](../muk_web_appsbar/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### muk_web_chatter

Adds options for the chatter · [Manifest](../muk_web_chatter/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### muk_web_colors

Customize your Odoo colors · [Manifest](../muk_web_colors/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### muk_web_dialog

Adds options for the dialogs · [Manifest](../muk_web_dialog/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### muk_web_group

Adds expand/collapse for views · [Manifest](../muk_web_group/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### muk_web_refresh

Refresh list, kanban, and form views manually · [Manifest](../muk_web_refresh/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

### muk_web_theme

Odoo Community Backend Theme · [Manifest](../muk_web_theme/__manifest__.py)

This addon declares no groups, model ACLs or record rules in its manifest data.

## Development and maintenance

### ab_odoo_update

ab_odoo_update · [Manifest](../ab_odoo_update/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_system | model_ab_odoo_update | RWCD |

[ir.model.access.csv](../ab_odoo_update/security/ir.model.access.csv)

### ab_sales_test

Abdin Sales Regression Tests · [Manifest](../ab_sales_test/__manifest__.py)

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| base.group_user | model_ab_sales_test_case | RW |
| base.group_system | model_ab_sales_test_case | RWCD |

[ir.model.access.csv](../ab_sales_test/security/ir.model.access.csv)

### ab_template

ab_template · [Manifest](../ab_template/__manifest__.py)

[ir.model.access.csv](../ab_template/security/ir.model.access.csv)

### ab_test

Relational source models for AB Odoo Sync simulation · [Manifest](../ab_test/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Test User | group_ab_test_user | — |
| Test Manager | group_ab_test_manager | [Command.link(ref('group_ab_test_user'))] |
| base.group_system | base.group_system | [Command.link(ref('group_ab_test_manager'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| group_ab_test_user | model_ab_test_category | RWCD |
| group_ab_test_user | model_ab_test_tag | RWCD |
| group_ab_test_user | model_ab_test_header | RWCD |
| group_ab_test_user | model_ab_test_line | RWCD |
| group_ab_test_user | model_ab_test_delete_cascade_parent | RWCD |
| group_ab_test_user | model_ab_test_delete_cascade_child | RWCD |
| group_ab_test_user | model_ab_test_delete_set_null_parent | RWCD |
| group_ab_test_user | model_ab_test_delete_set_null_child | RWCD |
| group_ab_test_user | model_ab_test_delete_restrict_parent | RWCD |
| group_ab_test_user | model_ab_test_delete_restrict_child | RWCD |
| base.group_system | model_ab_test_header_relation | RWCD |
| group_ab_test_user | model_ab_test_customer_reference | RWCD |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| AB Sync Test Category: all records | model_ab_test_category | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Tag: all records | model_ab_test_tag | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Header: all records | model_ab_test_header | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Line: all records | model_ab_test_line | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Cascade Delete Parent: all records | model_ab_test_delete_cascade_parent | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Cascade Delete Child: all records | model_ab_test_delete_cascade_child | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Set Null Delete Parent: all records | model_ab_test_delete_set_null_parent | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Set Null Delete Child: all records | model_ab_test_delete_set_null_child | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Restrict Delete Parent: all records | model_ab_test_delete_restrict_parent | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Restrict Delete Child: all records | model_ab_test_delete_restrict_child | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Customer Reference: all records | model_ab_test_customer_reference | [Command.link(ref('group_ab_test_user'))] | [(1, '=', 1)] | RWCD |

[security_groups.xml](../ab_test/security/security_groups.xml) · [record_rules.xml](../ab_test/security/record_rules.xml) · [customer_reference_rules.xml](../ab_test/security/customer_reference_rules.xml) · [ir.model.access.csv](../ab_test/security/ir.model.access.csv) · [customer_reference_access.xml](../ab_test/security/customer_reference_access.xml)

### ab_test_sync

Typed MAIN staging models for AB Odoo Sync simulation · [Manifest](../ab_test_sync/__manifest__.py)

**Groups**

| Group | XML ID | Implied group declaration |
|---|---|---|
| Sync Test Manager | group_ab_test_sync_manager | — |
| base.group_system | base.group_system | [Command.link(ref('group_ab_test_sync_manager'))] |

**Model grants**

| Group | Model reference | Rights |
|---|---|---|
| group_ab_test_sync_manager | model_ab_test_category__sync | R |
| group_ab_test_sync_manager | model_ab_test_tag__sync | R |
| group_ab_test_sync_manager | model_ab_test_header__sync | R |
| group_ab_test_sync_manager | model_ab_test_line__sync | R |

**Record rules**

| Rule | Model | Groups | Domain | Applies to |
|---|---|---|---|---|
| AB Sync Test Category Mirror: all records | model_ab_test_category__sync | [Command.link(ref('group_ab_test_sync_manager'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Tag Mirror: all records | model_ab_test_tag__sync | [Command.link(ref('group_ab_test_sync_manager'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Header Mirror: all records | model_ab_test_header__sync | [Command.link(ref('group_ab_test_sync_manager'))] | [(1, '=', 1)] | RWCD |
| AB Sync Test Line Mirror: all records | model_ab_test_line__sync | [Command.link(ref('group_ab_test_sync_manager'))] | [(1, '=', 1)] | RWCD |

[security_groups.xml](../ab_test_sync/security/security_groups.xml) · [record_rules.xml](../ab_test_sync/security/record_rules.xml) · [ir.model.access.csv](../ab_test_sync/security/ir.model.access.csv)

