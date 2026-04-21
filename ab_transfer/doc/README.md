# ab_transfer

`ab_transfer` handles internal stock transfer records in Odoo and pushes the transfer into the ePlus SQL Server database.

## What the module does

- `ab_transfer_header` stores the transfer header, source store, destination store, user, notes, and transfer status.
- `ab_transfer_line` stores the per-item transfer lines, quantities, expiry dates, and pricing fields used during posting.
- The send action validates the Odoo data first, then validates the SQL-side prerequisites, then writes the transfer header, lines, stock deductions, replication rows, and optional accounting documents in one transaction.

## Connector change

- The module now uses the shared `ab_eplus_connect` connector instead of opening `pyodbc` connections directly.
- The transfer action connects with `connect_eplus(..., param_str="?")`, which means the ODBC path is handled by the shared connector.
- Connection settings still come from the `ab_eplus.sql_*` system parameters used by this module.

## Notes

- The transfer code keeps the existing business rules and SQL payloads unchanged.
- The shared connector adds pooled connections, reconnect handling, and server validation.
