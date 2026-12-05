# Direct Branch replication (Odoo 19 JSON-2)

Configure these **Branch** System Parameters for scheduled model downloads and the passive user report:

| Key | Value |
| --- | --- |
| `server_address` | HTTPS base URL of the existing authoritative Odoo replication source |
| `server_db` | Database name on that source |
| `server_api_key` | API key of a source user authorized to read the required records, relations and fields |

Set `decryption_key` in the Branch Odoo server configuration. Save `server_api_key`, then select its parameter record and choose **Action → Encrypt Parameter Value**. The connection requires `fernet:` ciphertext and never falls back to a login/password or the Central operations key. Repeat the action after replacing the key. A valid prefixed value is validated without writing or re-encrypting it. Invalid ciphertext aborts the selection without partially encrypting other rows.

The encryption action is administrator-only and can be used on **any** selected nonempty parameter value. It encrypts the value, not its name. Select only parameters whose consumers decrypt Fernet values: for example, `server_address` and `server_db` must remain readable. This addon does not auto-encrypt on save or change the behavior of other installed addons.

Run the existing scheduled replication groups intended for the store. Direct downloads use the source user's Odoo ACLs/record rules, not the Central gateway's model-policy list. The source needs standard `/json/2` access, including `ir.model.data` read access when replicating user group mappings. The existing model mapping, `extra_fields`, archived-record handling and per-model checkpoints still apply. User identities and allowed group mappings can be copied, not source login passwords or password hashes.

Before enabling jobs on an existing Branch, verify that `server_address` and `server_db` identify the **same authoritative dataset** as its existing record IDs and replication cursors. Do not reuse cursors/force-ID mappings from a different database. Restrict source access to the records the branch should receive. Leave `ab_central_branch_connection.*`, `server_gateway`, and `database.uuid` unchanged for operational integrations; `server_user` and `server_password` are not read or deleted by this addon.
