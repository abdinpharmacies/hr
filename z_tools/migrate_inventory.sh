#!/usr/bin/env bash
set -eu
umask 077

cd /opt/odoo19
odoo_shell=(
    /opt/odoo19/venv19/bin/python -B /opt/odoo19/server/odoo-bin shell
    -c /opt/odoo19/odoo19.conf -d abdin_replica19
    --no-http --workers=0 --max-cron-threads=0 --http-port=5069 --gevent-port=5072
)
if [[ $(id -un) != odoo19 ]]; then
    odoo_shell=(sudo -u odoo19 -- "${odoo_shell[@]}")
fi

"${odoo_shell[@]}" <<'PY'
import csv
import os
from collections import namedtuple
from contextlib import closing
from datetime import datetime, timezone
from decimal import Context, Decimal, Inexact
from pathlib import Path
from uuid import uuid4

import pyodbc

from odoo import fields

# Edit the settings only in a private copy outside the Git checkout.
MSSQL_HOST = '196.219.103.211'
MSSQL_DATABASE = 'genius'
MSSQL_USER = 'repl'
MSSQL_PASSWORD = 'REPLACE_WITH_ROTATED_PASSWORD'
MSSQL_TLS_HOSTNAME = ''  # Certificate hostname when it differs from the IP address.

# Both source prices must be for this product unit. Stock quantity is in pieces.
PRICE_UNIT_FIELD = 'unit_l_id'
EXPIRY_DATE = False  # Explicitly blank: the source query has no expiry column.
TAX_NAMES_BY_AMOUNT = {Decimal('0'): ('Exempt',)}
TAX_NAMES_BY_PRODUCT_AND_AMOUNT = {
    # (source product code, raw sell_tax as Decimal): (Odoo tax name, ...)
}

QUERY = '''
SELECT ic.itm_code AS product_code,
       ics.itm_id AS product_eplus_serial,
       ics.pharm_price AS purchase_price,
       ics.sell_price AS price,
       ics.sell_tax,
       ics.sto_id AS store_eplus_serial,
       ics.itm_qty AS qty
FROM item_class_store AS ics
JOIN item_catalog AS ic ON ics.itm_id = ic.itm_id
WHERE ics.sto_id = (SELECT sto_id FROM store WHERE activated = 1)
  AND ics.itm_qty > 0
'''

connection_string = (
    'DRIVER={ODBC Driver 18 for SQL Server};'
    f'SERVER={MSSQL_HOST};DATABASE={MSSQL_DATABASE};UID={MSSQL_USER};'
    'Encrypt=yes;TrustServerCertificate=no;'
    'PWD={' + MSSQL_PASSWORD.replace('}', '}}') + '};'
)
if MSSQL_TLS_HOSTNAME:
    connection_string += f'HostnameInCertificate={MSSQL_TLS_HOSTNAME};'

with closing(pyodbc.connect(connection_string, autocommit=True, timeout=15)) as connection:
    with closing(connection.cursor()) as cursor:
        cursor.execute(QUERY)
        rows = cursor.fetchall()

store_serials = {row.store_eplus_serial for row in rows}
if len(store_serials) != 1:
    raise ValueError('Expected positive-quantity inventory for exactly one active source store.')
store_serial, = store_serials
store = env['ab_store'].search(fields.Domain('eplus_serial', '=', store_serial), limit=2)
if len(store) != 1:
    raise ValueError(f'Expected exactly one Odoo store with E+ serial {store_serial}.')
products = env['ab_product'].with_context(lang='en_US').search(
    fields.Domain('eplus_serial', 'in', list({row.product_eplus_serial for row in rows})),
).grouped('eplus_serial')
taxes = env['ab_taxes'].with_context(lang='en_US').search([]).grouped('name')
source_model = env['ab_product_source']
move_model = env['ab_inventory']
piece_context = Context(traps=[Inexact])
SeedRow = namedtuple(
    'SeedRow', 'row pieces unit_name quantity reference_per_piece tax_names source_values',
)

reference = f'inventory-migrate-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}'
handoff = Path('/opt/odoo19') / f'{reference}.csv'
pending_handoff = handoff.with_suffix('.pending.csv')
print(f'Inventory import reference: {reference}', flush=True)

os.umask(0o077)
with pending_handoff.open('x', encoding='utf-8', newline='') as file:
    writer = csv.writer(file)
    writer.writerow((
        'run_reference', 'store_eplus_serial', 'product_code', 'product_eplus_serial',
        'purchase_price', 'price', 'sell_tax', 'qty_pieces', 'source_unit', 'qty_in_source_unit',
        'reference_per_piece', 'expiry_date', 'tax_names', 'branch_source_id',
        'branch_inventory_id', 'central_source_id',
    ))
    for offset in range(0, len(rows), 500):
        prepared = []
        for row in rows[offset:offset + 500]:
            product = products[row.product_eplus_serial]
            unit = product[PRICE_UNIT_FIELD]
            pieces = int(Decimal(str(row.qty)).to_integral_exact(context=piece_context))
            reference_per_piece = Decimal(str(product.unit_s_id.factor))
            quantity = pieces * reference_per_piece / Decimal(str(unit.factor))
            amount = None if row.sell_tax is None else Decimal(str(row.sell_tax))
            tax_names = TAX_NAMES_BY_PRODUCT_AND_AMOUNT.get((str(row.product_code), amount))
            if tax_names is None:
                tax_names = TAX_NAMES_BY_AMOUNT[amount]
            values = {
                'product_id': product.id,
                'uom_id': unit.id,
                'qty': float(quantity),
                'sales_reference_per_piece': float(reference_per_piece),
                'exp_date': EXPIRY_DATE,
                'price': float(row.price),
                'purchase_price': float(row.purchase_price),
                'taxes_ids': [fields.Command.set([taxes[name].id for name in tax_names])],
            }
            prepared.append(SeedRow(row, pieces, unit.name, quantity, reference_per_piece, tax_names, values))

        sources = source_model.create([item.source_values for item in prepared])
        moves = move_model.create([
            {
                'store_id': store.id,
                'source_id': source.id,
                'qty': item.pieces,
                'model_ref': 'ab_inventory',
                'header_ref': reference,
                'res_id': 0,
                'status': 'pending_main',
            }
            for source, item in zip(sources, prepared)
        ])
        for item, source, move in zip(prepared, sources, moves):
            row = item.row
            writer.writerow((
                reference, row.store_eplus_serial, row.product_code, row.product_eplus_serial,
                row.purchase_price, row.price, row.sell_tax, item.pieces, item.unit_name,
                item.quantity, item.reference_per_piece, EXPIRY_DATE or '', '; '.join(item.tax_names),
                source.id, move.id, '',
            ))

    file.flush()
    os.fsync(file.fileno())
    env.cr.commit()

pending_handoff.rename(handoff)
print(f'Staged {len(rows)} inventory lines. Central handoff: {handoff}', flush=True)
PY
