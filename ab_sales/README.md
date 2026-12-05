# ERP sales mirrors

Install `ab_sales` on the reporting ERP. Stock remains the origin of sales and
returns. ERP imports capture the branch's recorded values; a saved bill does
not post stock, contact E-Plus, or start a cashier workflow. This profile is
for a clean ERP installation, not an in-place conversion of an operational POS.

Grant the integration account **Inventory Writer** (`ab_inventory.group_inventory_writer`)
and assign its **Inventory Stores**. Posting integrations such as `ab_central_sync`
are not needed. Normal users can read records in their assigned stores; Sales
Managers can read sales across stores. A manager who is also a writer can still
write only in the stores explicitly assigned to that account.

Import headers before lines. Supply a positive source `db_serial` and `rec_id`
on each record, a local `store_id` on standalone records, and the local
`header_id` on lines. Resolve relations against the ERP's masters before import.
For updates, find the existing source key including archived rows. Archive with
`active=False`; source keys, store and parent cannot be reassigned.

Optional master addons: `ab_sales_contract` (contracts and product-origin rules),
`ab_sales_doctor` (doctors), `ab_promo_program` (promotions), `ab_employee_access`
(employee access) and `ab_employee_access_sales` (job-to-role mappings).
