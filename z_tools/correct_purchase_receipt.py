"""Preview or correct one purchase line; the receiving Branch still confirms stock.

Run on vps-erp19 with authorized SSH access to the Branch, or from a workstation
with SSH access to both servers. The launcher opens an Odoo shell on each host.
Run the same command with --apply and the printed approval fingerprint only
after reviewing the preview. --pieces is total physical stock, including bonus.
Prices are per corrected purchase unit, in the invoice currency. The selling
price per physical piece is preserved unless --selling-price is provided.
"""

import argparse
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys


CENTRAL = 'vps-erp19'
CENTRAL_HOSTNAME = 'erp-abdinpharmacies-com'
ODOO = '/opt/odoo19'
RESULT_PREFIX = 'PURCHASE_CORRECTION:'
PRICE_STEP = Decimal('0.001')


class CorrectionError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise CorrectionError(message)


def decimal(value):
    amount = Decimal(str(value))
    require(amount.is_finite() and 0 <= amount < 10**13, 'Invalid amount or conversion factor.')
    return amount


def price(value):
    return decimal(value).quantize(PRICE_STEP, rounding=ROUND_HALF_UP)


def number(value):
    """Canonical decimal string for comparing the two instances."""
    return format(decimal(value).normalize(), 'f')


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def new_values(old, basis, request):
    box, unit, physical = (decimal(basis[key]) for key in ('box', 'unit', 'pieces_per_box'))
    require(min(box, unit, physical) > 0, 'The corrected UoM has no positive physical conversion.')
    old_box, old_unit, old_physical = (decimal(old[key]) for key in ('box', 'unit', 'pieces_per_box'))
    old_pieces_per_unit = old_unit * old_physical / old_box if old_box else Decimal(0)
    new_pieces_per_unit = unit * physical / box
    total = Decimal(request['pieces']) / new_pieces_per_unit
    if request['bonus_qty'] is None and old['bonus']:
        require(old_pieces_per_unit, 'The old bonus conversion is invalid; supply a verified --bonus-qty.')
        bonus = Decimal(old['bonus']) * old_pieces_per_unit / new_pieces_per_unit
        require(bonus == bonus.to_integral_value(),
                'The bonus cannot be carried as whole corrected units; supply --bonus-qty.')
    else:
        bonus = Decimal(request['bonus_qty'] or 0)
    qty = total - bonus
    require(qty > 0, 'The physical count must include a positive paid quantity after bonus.')
    require(qty.as_tuple().exponent >= -12 or abs(qty - qty.quantize(Decimal('1e-12'))) < Decimal('1e-20'),
            'The physical count is not exactly representable in the selected UoM. Choose a smaller unit.')
    if qty.as_tuple().exponent < -12:
        qty = qty.quantize(Decimal('1e-12'))
    old_total = decimal(old['qty']) * decimal(old['purchase_price'])
    purchase = price(old_total / qty if request['purchase_price'] is None else request['purchase_price'])
    if request['selling_price'] is None:
        require(old_pieces_per_unit, 'The old retail conversion is invalid; supply a verified --selling-price.')
        selling = price(decimal(old['selling_price']) * new_pieces_per_unit / old_pieces_per_unit)
    else:
        selling = price(request['selling_price'])
    return dict(qty=number(qty), bonus=int(bonus), purchase_price=number(purchase), selling_price=number(selling),
                gross_purchase_before=number(old_total), gross_purchase_after=number(qty * purchase))


def line_values(line):
    source = line.source_id
    return dict(line=line.id, batch=source.id, uom=source.uom_id.id, qty=number(source.qty), bonus=source.bonus,
                purchase_price=number(source.purchase_price), selling_price=number(source.price),
                box=number(source.basis_box_factor), unit=number(source.basis_unit_factor),
                pieces_per_box=number(source.basis_physical_per_box), updated=str(source.write_date))


def move_values(moves):
    return [[move.id, move.res_id, move.store_id.id, move.source_id.id, move.status, str(move.qty),
             str(move.write_date)] for move in moves.sorted('id')]


def catalog(env, product_id, request):
    product = env['ab_product'].browse(product_id).exists()
    unit = env['ab_product_uom'].browse(request['uom_id']).exists()
    require(product and product.active and product.code == request['product_code'],
            'The active product does not match the same Odoo record ID and product code.')
    require(unit and unit.active and unit in product.uom_ids,
            'The corrected UoM ID is not active in the product category.')
    return [product.id, product.uom_category_id.id, unit.id, unit.name, number(unit.factor)]


def central_route(env, store):
    require(store.active and store.allow_sale and store.sales_company_id, 'Invalid destination store.')
    replicas = env['ab_replica_db'].search([
        ('active', '=', True), ('receive_branch_sales', '=', True), ('sales_origin', '!=', False),
        ('sales_api_user_id', '!=', False), ('allowed_sales_store_ids', 'in', store.ids),
    ]).filtered(lambda row: store.sales_company_id in row.sales_api_user_id.company_ids)
    require(len(replicas) == 1, 'Expected one active Central receipt enrollment for the store.')
    return dict(store_id=store.id, serial=replicas.db_serial, origin=digest(replicas.sales_origin))


def branch_route(env, request, route):
    from odoo.addons.ab_sales.sales_hardware import read_sales_disk_serial

    replica = env['ab_replica_db'].get_current_from_config()
    store = env['ab_store'].browse(route['store_id']).exists()
    require(replica and replica.active and replica.db_serial == route['serial']
            and digest('hdd:' + read_sales_disk_serial()) == route['origin']
            and store and store.code == request['store'] and store in replica.allowed_sales_store_ids,
            'The selected Branch does not own the reviewed Central store.')
    require(env['ir.config_parameter'].get_param('ab_sales.central_db') == 'erp19'
            and env['ir.config_parameter'].get_param('ab_sales.central_url', '').rstrip('/')
            == 'https://erp.abdinpharmacies.com', 'The Branch targets a different Central database.')
    return store


def branch_snapshot(env, request, route):
    store = branch_route(env, request, route)
    batches = sorted({request['batch_id'], route['current_batch']})
    # Exact purchase key lookup in the existing receipt outbox JSON (no supported ORM search on this key).
    env.cr.execute("""
        SELECT id, sales_purchase_state, sales_purchase_payload->'lines'
          FROM ab_inventory_header
         WHERE store_id = %s AND sales_purchase_payload->>'key' = %s
         ORDER BY id
    """, (store.id, str(request['purchase_id'])))
    receipts = []
    for receipt_id, state, lines in env.cr.fetchall():
        selected = [[row['batch'], row['pieces']] for row in lines or [] if row['batch'] in batches]
        receipts.append([receipt_id, state, selected])
    sources = env['ab_product_source'].search([('res_id', 'in', batches)])
    moves = env['ab_inventory'].search([('store_id', '=', store.id), ('source_id', 'in', sources.ids)])
    credits = [[move.id, move.source_id.res_id, move.status, str(move.qty), move.header_id]
               for move in moves.sorted('id')]
    return dict(catalog=catalog(env, route['catalog'][0], request), receipts=receipts, movements=credits,
                correction_workflow='ab_inventory_correction_line' in env.registry)


def central_snapshot(env, request, marker, *, lock=False):
    from odoo import Command

    header = env['ab_purchase_header'].browse(request['purchase_id']).exists()
    require(header and header.doc_code == request['invoice'] and header.store_id.code == request['store'],
            'Purchase ID, supplier invoice and store do not identify the same record.')
    if lock:
        header._lock_submission_rows(header)
    store = header.store_id
    route = central_route(env, store)
    notes = env['mail.message'].search([('model', '=', header._name), ('res_id', '=', header.id),
                                       ('body', 'ilike', marker)], limit=2)
    require(len(notes) <= 1, 'Multiple correction audit notes; review before proceeding.')
    if notes:
        match = re.search(re.escape(marker) + r' line=(\d+) batch=(\d+)', str(notes.body))
        require(match, 'The correction audit note is incomplete.')
        lines = header.line_ids.filtered(lambda line: (line.id, line.source_id.id) ==
                                         (int(match[1]), int(match[2])))
    else:
        lines = header.line_ids.filtered(lambda line: line.source_id.id == request['batch_id'])
    require(len(lines) == 1 and lines.product_id.code == request['product_code'],
            'The batch and product do not identify one purchase line. Check the current batch or the original audit note.')
    line = lines
    inventory = env['ab_inventory']
    moves = inventory.search([('model_ref', '=', line._name), ('res_id', 'in', header.line_ids.ids)])
    if lock:
        header._lock_submission_rows(moves)
        line.lock_for_update()
        line.source_id.lock_for_update()
        line.product_id.lock_for_update()
        env['ab_product_uom'].browse(request['uom_id']).exists().lock_for_update()
        line.invalidate_recordset()
    target = moves.filtered(lambda move: move.res_id == line.id)
    batch = line.source_id
    product_catalog = catalog(env, line.product_id.id, request)
    basis = batch._unit_basis(line.product_id, env['ab_product_uom'].browse(request['uom_id']))
    totals = dict(net_invoice=number(header.net_invoice), total_cost=number(header.total_cost),
                  total_tax=number(header.total_tax))
    data = dict(
        purchase_status=header.status, posted=bool(header.je_header_id.is_posted),
        **route,
        current_batch=batch.id, catalog=product_catalog,
        basis={key: number(basis[field]) for key, field in
               [('box', 'basis_box_factor'), ('unit', 'basis_unit_factor'), ('pieces_per_box', 'basis_physical_per_box')]},
        line=line_values(line), totals=totals, target=move_values(target),
        other=move_values(moves - target), updated=str(header.write_date), audit=notes.id or False,
        special_workflow=bool(header.branch_receipt_key or header._uses_store_ledger(store)),
        shared_batch=env['ab_purchase_line'].search_count([('source_id', '=', batch.id)], limit=2) != 1
        or bool(inventory.search_count([('source_id', '=', batch.id), ('id', 'not in', target.ids)], limit=1))
        or bool(env['ab_purchase_notice_line'].search_count([('source_id', '=', batch.id)], limit=1)),
        correction_workflow='ab_inventory_correction_line' in env.registry,
    )
    if not notes and header.status in ('prepending', 'pending') and 'saved' not in target.mapped('status'):
        if request.get('operator_id') or request.get('operator'):
            action = 'edit_draft' if header.status == 'prepending' else 'edit_pending_main'
            scoped, _ = correction_operator(env, header, line, request, action)
            data['operator_id'] = scoped.env.uid
        try:
            prices = new_values(data['line'], data['basis'], request)
        except CorrectionError as exc:
            data['price_issue'] = str(exc)
        else:
            # Evaluate Odoo's actual unit cost formula with the existing discount and taxes,
            # without creating a source or changing the catalog during preview.
            quoted = env['ab_product_source'].new(dict(
                purchase_price=float(prices['purchase_price']),
                extra_discount_percentage=batch.extra_discount_percentage,
                taxes_ids=[Command.set(batch.taxes_ids.ids)],
            ))
            data['proposed_unit_cost'] = number(quoted.unit_cost)
    return data, header, line, target


def plan(central, branch, request):
    require(central['catalog'] == branch['catalog'], 'Corrected product/category/UoM differs on Central and Branch.')
    if central['audit']:
        pending = central['target'] and central['target'][0][4]
        outcome = {
            'pending_store': 'waiting_for_branch_receipt',
            'pending_main': 'waiting_for_central_release',
            'saved': 'verify_branch_receipt',
        }.get(pending, 'already_applied')
        return dict(action='already_applied', outcome=outcome)
    if not request['pieces']:
        return dict(action='review_zero_count', outcome='no_changes',
                    reason='A zero count requires the owning rejection, cancellation or supplier correction workflow.')
    review_message = 'Use the authorized stock correction and, if needed, a linked supplier/accounting correction.'
    if central['purchase_status'] == 'saved' or any(move[4] == 'saved' for move in central['target']):
        supported = central['correction_workflow'] and branch['correction_workflow']
        return dict(action='review_posted', outcome='no_changes',
                    reason=('Use Inventory Management to hold, count and release a corrected batch. '
                            'The operator must reconcile any quantity or invoice-value difference separately.'
                            if supported else review_message))
    if (any(state in ('queued', 'attention') or (state == 'received' and batches)
            for _, state, batches in branch['receipts']) or branch['movements']):
        return dict(action='review_receipt', outcome='no_changes',
                    reason='Reconcile the original Branch receipt request and stock before making a correction.')
    if central['special_workflow'] or central['shared_batch']:
        return dict(action='review_linked_batch', outcome='no_changes',
                    reason='The batch has linked activity or belongs to a different receipt workflow.')
    if central['purchase_status'] == 'prepending' and not central['posted'] and not central['target']:
        action = 'edit_draft'
    elif (central['purchase_status'] == 'pending' and central['posted'] and len(central['target']) == 1
          and central['target'][0][2:4] == [central['store_id'], central['current_batch']]
          and central['target'][0][4] in ('pending_main', 'pending_store')
          and decimal(central['target'][0][5]) > 0):
        action = 'recall_edit_release' if central['target'][0][4] == 'pending_store' else 'edit_pending_main'
    else:
        return dict(action='review_status', outcome='no_changes',
                    reason='This status or movement history cannot be safely edited in place.')
    if central.get('price_issue'):
        return dict(action='review_quantity_or_price', outcome='no_changes', reason=central['price_issue'])
    values = new_values(central['line'], central['basis'], request)
    if 'proposed_unit_cost' in central:
        values['unit_cost'] = central['proposed_unit_cost']
    if action != 'edit_draft' and price(values['gross_purchase_before']) != price(values['gross_purchase_after']):
        return dict(action='review_invoice_total', outcome='no_changes', proposed=values,
                    reason='Changing the gross amount on a posted invoice requires a supplier/accounting correction.')
    if 'unit_cost' in values and decimal(values['selling_price']) < decimal(values['unit_cost']):
        return dict(action='review_selling_price', outcome='no_changes', proposed=values,
                    reason='Selling price would be below unit cost. Verify the supplier amount and selling price.')
    if (action != 'edit_draft' and central['line']['uom'] == request['uom_id']
            and any(central['line'][key] != value for key, value in central['basis'].items())):
        return dict(action='review_stale_basis', outcome='no_changes',
                    reason='The same UoM now has a different conversion. The submitted edit cannot replace this basis.')
    if (central['line']['uom'] == request['uom_id']
            and all(central['line'][key] == value for key, value in central['basis'].items())
            and all(central['line'][key] == values[key] for key in ('qty', 'bonus', 'purchase_price', 'selling_price'))):
        return dict(action='no_change', outcome='already_matches', proposed=values)
    return dict(action=action, proposed=values)


def operator_for(env, request, company):
    from odoo import SUPERUSER_ID

    selector = ('id', '=', request['operator_id']) if request.get('operator_id') else (
        'login', '=', request.get('operator'))
    user = env['res.users'].search([selector, ('active', '=', True)], limit=2)
    require(len(user) == 1 and user.id != SUPERUSER_ID and not user.share and company in user.company_ids,
            'Use an active, non-superuser Central Purchasing operator authorized for the store company.')
    return user


def correction_operator(env, header, line, request, action):
    company = header.store_id.sales_company_id
    user = operator_for(env, request, company)
    header = header.with_user(user).with_context(allowed_company_ids=company.ids)
    line = line.with_env(header.env)
    header.check_access('write')
    line.check_access('write')
    if action != 'edit_draft':
        header._check_purchase_approval()
    return header, line


def apply_correction(env, request, marker, approved, branch, inventory_before):
    from odoo import Command

    current, header, line, move = central_snapshot(env, request, marker, lock=True)
    if current['audit']:
        return dict(outcome='already_applied', batch=current['current_batch'], note=current['audit'])
    require(current == inventory_before, 'Central changed since review. Run a fresh preview.')
    spec = plan(current, branch, request)
    require(spec['action'] in ('edit_draft', 'edit_pending_main', 'recall_edit_release')
            and approved == approval(request, current, branch, spec), 'Approval no longer matches the correction.')
    header, line = correction_operator(env, header, line, request, spec['action'])
    move = move.with_env(header.env)

    values = spec['proposed']
    unit = request['uom_id']
    vals = dict(uom_id=unit, purchase_uom_id=unit, qty=float(values['qty']), bonus=values['bonus'],
                price=float(values['selling_price']), purchase_price=float(values['purchase_price']))
    if spec['action'] == 'recall_edit_release':
        move.btn_pending_main()
        require(move.status == 'pending_main', 'The original staged movement was not recalled.')
    if spec['action'] == 'edit_draft':
        if line.uom_id.id != unit or any(current['line'][key] != value for key, value in current['basis'].items()):
            replacement = line.source_id.copy(vals)
            line.write({'source_id': replacement.id})
        else:
            line.write({key: value for key, value in vals.items() if key not in ('uom_id', 'purchase_uom_id')})
    else:
        header.write({'line_ids': [Command.update(line.id, vals)]})
    source = line.source_id
    require(source.uom_id.id == unit and source.purchase_uom_id.id == unit
            and source._purchase_document_stock_quantity() == request['pieces']
            and price(source.price) == price(values['selling_price'])
            and price(source.purchase_price) == price(values['purchase_price']),
            'Resulting UoM, prices or physical count do not match the reviewed values.')
    source.constrains_price_cost()
    if move:
        require(move.source_id == source and move.qty == request['pieces'] and move.status == 'pending_main',
                'The existing purchase movement does not match the corrected pending line.')
    if spec['action'] == 'recall_edit_release':
        move.btn_pending_store()
        receiver = env['ab_sales_sync_request'].with_context(lang='en_US')
        snapshot, _, released = receiver._purchase_snapshot(header.sudo(), receiver._purchase_moves(header.sudo()))
        require(move.id in released.ids and any(row['batch'] == source.id and row['pieces'] == request['pieces']
                                                for row in snapshot['lines']),
                'The corrected line is not receivable from Branch Pending Stock.')
    other = env['ab_inventory'].search([('model_ref', '=', line._name),
                                      ('res_id', 'in', (header.line_ids - line).ids)])
    require(move_values(other) == current['other'], 'Another purchase movement changed; rolling back.')
    note = header.message_post(
        body=(f'{marker} line={line.id} batch={source.id}\n'
              f'Original batch: {request["batch_id"]}; corrected unit: {unit}; physical pieces: {request["pieces"]}.\n'
              f'Paid quantity: {current["line"]["qty"]} -> {values["qty"]}; '
              f'purchase price: {current["line"]["purchase_price"]} -> {values["purchase_price"]}; '
              f'selling price: {current["line"]["selling_price"]} -> {values["selling_price"]}.\n'
              f'Reason: {request["reason"]}'),
        subtype_xmlid='mail.mt_note',
    )
    return dict(outcome={'recall_edit_release': 'waiting_for_branch_receipt',
                         'edit_pending_main': 'waiting_for_central_release',
                         'edit_draft': 'draft_corrected'}[spec['action']], batch=source.id, note=note.id)


def approval(request, central, branch, spec):
    return digest(['purchase-correction-v1', request, central, branch, spec])


def product_facts(product, request):
    return dict(catalog=catalog(product.env, product.id, request), valid_units=sorted(product.uom_ids.ids),
                sales_uom=product.uom_id.id or False, purchase_uom=product.uom_pur_id.id or False,
                default_price=number(product.default_price), default_cost=number(product.default_cost))


def product_plan(central, branch, unit):
    require(central['catalog'] == branch['catalog'] and central['valid_units'] == branch['valid_units'],
            'The product or eligible UoMs differ between Central and Branch; check catalog replication.')
    fields = ('sales_uom', 'purchase_uom')
    corrected = all(central[field] == unit for field in fields)
    if corrected:
        replicated = all(branch[field] == unit for field in fields)
        return 'replicated' if replicated else 'waiting_for_replication'
    require(not any(central[field] in central['valid_units'] and central[field] != unit for field in fields),
            'This would replace a valid default UoM. Only missing or incompatible defaults may be repaired.')
    require(central['repair_available'], 'The updated ab_product_source code is not running on Central.')
    return 'repair_defaults'


def product_worker(env, job):
    request, role = job['request'], job['role']
    product = env['ab_product'].browse(request['product_id']).exists()
    require(product, 'The exact product ID does not exist on this database.')
    if role == 'branch':
        branch_route(env, request, job['central'])
        return product_facts(product, request)
    store = env['ab_store'].search([('code', '=', request['store'])], limit=1)
    route = central_route(env, store)
    company = store.sales_company_id
    user = operator_for(env, request, company)
    product = product.with_user(user).with_context(allowed_company_ids=company.ids)
    product.check_access('write')
    if role == 'apply':
        product.lock_for_update()
        product.invalidate_recordset()
    state = dict(product_facts(product, request), **route, operator_id=user.id,
                 updated=str(product.write_date), repair_available=hasattr(product, '_repair_incompatible_default_units'))
    if role == 'central':
        return state
    branch = job['branch']
    unit = request['uom_id']
    require(state == job['central'] and product_plan(state, branch, unit) == 'repair_defaults'
            and job['approval'] == product_approval(request, state, branch),
            'Product defaults changed since review. Run a fresh preview.')
    product._repair_incompatible_default_units(product.env['ab_product_uom'].browse(unit))
    updated = product_facts(product, request)
    require(updated == dict(state_facts(state), sales_uom=unit, purchase_uom=unit),
            'Unexpected catalog or price change; rolling back the product correction.')
    return dict(outcome='waiting_for_replication', central=updated, operator_id=user.id, reason=request['reason'])


def state_facts(state):
    return {key: state[key] for key in
            ('catalog', 'valid_units', 'sales_uom', 'purchase_uom', 'default_price', 'default_cost')}


def product_approval(request, central, branch):
    return digest(['product-default-repair-v1', request, central, branch])


def worker(env, job):
    """Run one guarded transaction in the noninteractive remote Odoo shell."""
    role, request = job['role'], job['request']
    hostname = socket.gethostname().split('.')[0]
    is_central = role in ('central', 'apply')
    require(os.geteuid() != 0 and ((is_central and hostname == CENTRAL_HOSTNAME and env.cr.dbname == 'erp19')
            or (role == 'branch' and hostname == job['branch_host'] and env.cr.dbname == 'abdin_replica19')),
            'The remote host, database, or OS user does not match the requested role.')
    try:
        if role != 'apply':
            env.cr.execute('SET TRANSACTION READ ONLY')
        env.cr.execute('SHOW transaction_read_only')
        require(env.cr.fetchone()[0] == ('off' if role == 'apply' else 'on'), 'Unexpected transaction mode.')
        env.cr.execute("SET LOCAL statement_timeout = '20s'")
        env.cr.execute("SET LOCAL lock_timeout = '5s'")
        env = env(context=dict(env.context, lang='en_US', tracking_disable=False))
        if job.get('mode') == 'product-defaults':
            result = product_worker(env, job)
            if role == 'apply':
                env.cr.commit()
            return result
        marker = 'purchase-correction-' + digest(request)
        if role == 'central':
            return central_snapshot(env, request, marker)[0]
        if role == 'branch':
            return branch_snapshot(env, request, job['central'])
        result = apply_correction(env, request, marker, job['approval'], job['branch'], job['central'])
        env.cr.commit()
        return result
    finally:
        env.cr.rollback()


def remote(host, job):
    central = job['role'] != 'branch'
    cmd = ['runuser', '-u', 'odoo19', '--', 'env', 'PYTHONDONTWRITEBYTECODE=1']
    if job['role'] != 'apply':
        cmd.append('PGOPTIONS=-c default_transaction_read_only=on')
    config = 'conf-erp19.conf' if central else 'odoo19.conf'
    cmd += [f'{ODOO}/venv19/bin/python3', f'{ODOO}/server/odoo-bin', 'shell',
            '-c', f'{ODOO}/{config}', '-d', 'erp19' if central else 'abdin_replica19',
            '--no-http', '--workers=0', '--max-cron-threads=0']
    local = central and host == CENTRAL and socket.gethostname().split('.')[0] == CENTRAL_HOSTNAME
    if local:
        require(os.geteuid() == 0, 'On vps-erp19 run the launcher as root so it can start Odoo as odoo19.')
    else:
        cmd = ['ssh', '-T', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=10', host, shlex.join(cmd)]
    script = Path(__file__).read_text(encoding='utf-8') + f'\nremote_entry(env, {job!r})\n'
    try:
        result = subprocess.run(cmd, input=script, text=True, stdout=subprocess.PIPE, check=False, timeout=150)
    except subprocess.TimeoutExpired:
        raise CorrectionError(f'{host} timed out. Re-run the preview before retrying any apply.') from None
    frames = [line[len(RESULT_PREFIX):] for line in result.stdout.splitlines() if line.startswith(RESULT_PREFIX)]
    require(result.returncode == 0 and len(frames) == 1,
            f'{host} gave no definitive result. Re-run the preview before retrying any apply.')
    data = json.loads(frames[0])
    require('error' not in data, f'{host}: {data.get("error")}')
    return data


def remote_entry(env, job):
    from odoo.exceptions import UserError
    import psycopg2

    try:
        result = worker(env, job)
    except (CorrectionError, UserError, ArithmeticError, ValueError) as exc:
        result = {'error': str(exc)}
    except psycopg2.Error as exc:
        result = {'error': f'Database error ({exc.pgcode or "connection error"}); recheck before retrying.'}
    print(RESULT_PREFIX + json.dumps(result, sort_keys=True), flush=True)


def positive_id(value):
    result = int(value)
    if not 0 < result < 2**31:
        raise argparse.ArgumentTypeError('Expected a positive integer below 2^31.')
    return result


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, epilog='Run %(prog)s product-defaults --help to repair catalog UoM defaults separately.')
    parser.add_argument('--branch', required=True, help='Branch SSH alias, e.g. abdin-54')
    parser.add_argument('--store', required=True, help='Odoo store code')
    parser.add_argument('--purchase-id', required=True, type=positive_id)
    parser.add_argument('--invoice', required=True, help='Supplier invoice number')
    parser.add_argument('--batch-id', required=True, type=positive_id, help='Original Central batch ID')
    parser.add_argument('--product-code', required=True)
    parser.add_argument('--uom-id', required=True, type=positive_id)
    parser.add_argument('--pieces', required=True, type=int, help='Verified total physical pieces including bonus')
    parser.add_argument('--bonus-qty', type=int, help='Verified bonus quantity in the corrected UoM (default: carry original)')
    parser.add_argument('--purchase-price', help='Explicit purchase price per corrected unit (default: preserve the gross line amount)')
    parser.add_argument('--selling-price', help='Explicit selling price per corrected unit (default: preserve selling price per piece)')
    operator = parser.add_mutually_exclusive_group()
    operator.add_argument('--operator', help='Your Central Odoo Purchasing login')
    operator.add_argument('--operator-id', type=positive_id, help='Your Central Odoo Purchasing user ID')
    parser.add_argument('--reason', required=True, help='Physical verification and reason for correction; written to the invoice')
    parser.add_argument('--apply', metavar='APPROVAL', help='Apply the exact approved preview to Central')
    args = parser.parse_args(argv)
    if (not re.fullmatch(r'abdin-[0-9]+', args.branch)
            or not all(value.strip() and len(value) <= 128 for value in (args.store, args.invoice, args.product_code))
            or not 0 < len(args.reason.strip()) <= 500
            or not 0 <= args.pieces < 2**31
            or (args.bonus_qty is not None and not 0 <= args.bonus_qty < 2**31)):
        parser.error('Invalid Branch alias, document reference, physical/bonus quantity or reason.')
    if args.apply and (not re.fullmatch('[0-9a-f]{64}', args.apply) or not (args.operator or args.operator_id)):
        parser.error('--apply requires the preview fingerprint and --operator or --operator-id.')
    try:
        for key in ('purchase_price', 'selling_price'):
            if (value := getattr(args, key)) is not None:
                require(decimal(value) == price(value), 'Prices must have at most three decimal places.')
                setattr(args, key, number(value))
    except (CorrectionError, ArithmeticError) as exc:
        parser.error(str(exc) or 'Invalid price.')
    return args


def product_defaults(argv):
    parser = argparse.ArgumentParser(description='Repair missing/incompatible product UoM defaults on Central only.')
    parser.add_argument('--branch', required=True, help='Branch SSH alias to verify catalog replication')
    parser.add_argument('--store', required=True, help='Odoo store code on the verification Branch')
    parser.add_argument('--product-id', required=True, type=positive_id)
    parser.add_argument('--product-code', required=True)
    parser.add_argument('--uom-id', required=True, type=positive_id)
    parser.add_argument('--operator-id', required=True, type=positive_id)
    parser.add_argument('--reason', required=True)
    parser.add_argument('--apply', metavar='APPROVAL', help='Apply the exact approved product-default preview')
    args = parser.parse_args(argv)
    if (not re.fullmatch(r'abdin-[0-9]+', args.branch) or not 0 < len(args.reason.strip()) <= 500
            or not all(value.strip() and len(value) <= 128 for value in (args.store, args.product_code))
            or (args.apply and not re.fullmatch('[0-9a-f]{64}', args.apply))):
        parser.error('Invalid Branch alias, store, product code, reason or fingerprint.')
    request = vars(args).copy()
    branch_host = request.pop('branch')
    reviewed = request.pop('apply')
    request['reason'] = request['reason'].strip()
    job = dict(mode='product-defaults', request=request, branch_host=branch_host)
    central = remote(CENTRAL, dict(job, role='central'))
    branch = remote(branch_host, dict(job, role='branch', central=central))
    print(json.dumps(dict(product=request['product_code'], central=state_facts(central), branch=branch,
                          requested_uom=args.uom_id, reason=request['reason']), indent=2), flush=True)
    action = product_plan(central, branch, args.uom_id)
    if action == 'replicated':
        print('Both databases have the requested defaults. No records changed.')
        return 0
    if action == 'waiting_for_replication':
        print('Central already has the defaults. Wait for normal product replication, then rerun this preview.')
        return 0
    stamp = product_approval(request, central, branch)
    if not reviewed:
        print(f'Approval fingerprint: {stamp}\nPreview only; no records changed.')
        return 0
    require(stamp == reviewed, 'The product preview changed; review it again before applying.')
    result = remote(CENTRAL, dict(job, role='apply', central=central, branch=branch, approval=reviewed))
    print(json.dumps(result, sort_keys=True), flush=True)
    print('Central defaults repaired. Wait for normal product replication, then rerun the preview.')
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['product-defaults']:
        return product_defaults(argv[1:])
    args = parse_args(argv)
    request = vars(args).copy()
    branch_host = request.pop('branch')
    reviewed = request.pop('apply')
    request['reason'] = request['reason'].strip()
    job = dict(request=request, branch_host=branch_host)
    central = remote(CENTRAL, dict(job, role='central'))
    branch = remote(branch_host, dict(job, role='branch', central=central))
    spec = plan(central, branch, request)
    stamp = approval(request, central, branch, spec)
    stock = {key: branch[key] for key in ('receipts', 'movements')}
    print(json.dumps(dict(purchase=request['purchase_id'], invoice=request['invoice'], store=request['store'],
                          central_status=central['purchase_status'], current=central['line'],
                          central_movements=central['target'], posted_totals=central['totals'],
                          branch=stock, requested_pieces=request['pieces'], requested_uom=request['uom_id'],
                          **spec), indent=2), flush=True)
    if spec['action'] == 'already_applied':
        if spec['outcome'] == 'verify_branch_receipt':
            if any(move[1] == central['current_batch'] and move[2] == 'saved' and
                   decimal(move[3]) == request['pieces'] and
                   any(receipt == move[4] and state == 'received' and [move[1], request['pieces']] in batches
                       for receipt, state, batches in branch['receipts']) for move in branch['movements']
                   if not move[3].startswith('-')):
                print('The corrected batch was received at the Branch.')
            else:
                print('Central saved the receipt; the original Branch delivery still needs reconciliation.')
                return 2
        return 0
    if spec['action'].startswith('review_'):
        return 2
    if spec['action'] == 'no_change':
        return 0
    if not reviewed:
        print(f'Approval fingerprint: {stamp}' if args.operator or args.operator_id
              else 'Supply --operator or --operator-id to get an approval fingerprint.')
        print('Preview only; no records changed.')
        return 0
    require(reviewed == stamp, 'The preview fingerprint changed; review the current state before applying.')
    result = remote(CENTRAL, dict(job, role='apply', central=central, branch=branch, approval=reviewed))
    print(json.dumps(result, sort_keys=True), flush=True)
    if result['outcome'] == 'waiting_for_branch_receipt':
        print('Central staged the correction. An authorized receiver must confirm it in Branch Pending Stock.')
        try:
            checked = remote(branch_host, dict(job, role='branch', central=central | {'current_batch': result['batch']}))
        except (CorrectionError, OSError) as exc:
            print(f'Central committed; immediate Branch verification failed: {exc}', file=sys.stderr)
            return 2
        if checked != branch:
            print('Branch receipt state changed during apply. Re-run the preview to reconcile both sides.')
            return 2
        print('No Branch credit was posted by the script. Re-run the same preview after receipt to verify both sides.')
    return 0


if __name__ == '__main__' and 'env' not in globals():
    try:
        sys.exit(main())
    except (CorrectionError, OSError, ArithmeticError, ValueError) as exc:
        sys.exit(f'Purchase correction stopped: {exc}')
