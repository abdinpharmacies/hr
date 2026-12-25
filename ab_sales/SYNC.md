# Central Branch sync

`ab_sales_sync_request.sync_branch_document(serial, origin, document)` still
accepts `branch-record-1` invoices and returns. A `branch-sync-2` envelope
dispatches to allowlisted workflow handlers:

```json
{
  "schema": "branch-sync-2",
  "operation": "inventory.post",
  "store": "STORE_CODE",
  "payload": {
    "db_serial": 75,
    "rows": [{"res_id": 101, "model_ref": "ab_sales_line", "line": 201, "source": 301, "qty": -1}]
  },
  "optional": {"source_note": "Reference from the Branch"}
}
```

| Operation | Payload | Result |
|---|---|---|
| `sale.submit`, `return.submit` | Existing `branch-record-1` document; envelope can supply schema, kind and store | Existing document acknowledgment |
| `inventory.post` | `db_serial`, `rows` | Existing movement acknowledgment |
| `cashier.journal` | Existing journal entry body; envelope supplies store and request origin | Existing journal acknowledgment |
| `transfer.dispatch`, `transfer.receive`, `transfer.reject`, `transfer.cancel` | Existing transfer event; operation can supply the action | Existing transfer event acknowledgment |
| `transfer_request.submit` | `employee`, `requests` | Accepted request keys |

For `sale.submit`, `return.submit`, and `inventory.post`, `branch-sync-3`
replaces envelope `store` with a numeric `store_id`. Omit `store` from the
nested payload. Central authorizes the ID within the replica's allowed stores;
it does not look up a store code on this path. Central keeps the original
receipt format so an already accepted sale or return retains its identity.
Older envelopes remain supported during the rollout.

Purchase, transfer, and standalone receipt snapshots include shared product,
unit, and tax record IDs. Updated Branches require those IDs rather than
looking up master records by name or code.

Optional values are bounded, have no business authority, and are not merged
into required action fields. Receivers explicitly allow optional mappings.
The original values and issue codes are retained on the affected header;
records with warnings are not necessarily blocked. Relation mappings use
explicit Central XML IDs with model, read access, store and company checks,
not raw Branch numeric IDs. A waiting or rejected operation is not reported
as received. Existing idempotency identities and acknowledgments remain
authoritative. The handler registry does not expose generic ORM writes.

Branch clients may continue using their original endpoints. The historical
bill importer remains a separate administrative operation.
