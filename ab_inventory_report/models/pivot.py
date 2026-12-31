"""Inventory calculations shared by the paged view and the full workbook."""

from collections import Counter, defaultdict
from math import fsum

from odoo import fields
from odoo.exceptions import AccessError, ValidationError

from .pivot_excel import inventory_workbook


STATUS_FIELDS = ('saved', 'pending_store', 'pending_main')
PAGE_SIZE = 100


def _labels(records, label):
    names = {record.id: label(record) for record in records}
    counts = Counter(text.casefold() for text in names.values())
    return {key: text if counts[text.casefold()] == 1 else f'{text} [#{key}]'
            for key, text in names.items()}


def report_scope(report):
    # Read the entire saved selection, then intersect it with the current
    # viewer's scope. An inaccessible selection must never mean all stores.
    selected = report.sudo().with_context(active_test=False)
    domain = fields.Domain('active', '=', True) & fields.Domain('store_type', '=', 'branch')
    if selected.store_ids:
        domain &= fields.Domain('id', 'in', selected.store_ids.ids)
    stores = report.env['ab_store'].search(domain, order='name, id')
    if not stores:
        raise AccessError(report.env._('Select active branches you are allowed to read.'))
    statuses = [key for key in STATUS_FIELDS if report['include_' + key]]
    if not statuses:
        raise ValidationError(report.env._('Select at least one inventory status.'))
    domain = fields.Domain('store_id', 'in', stores.ids) & fields.Domain('status', 'in', statuses)
    domain &= fields.Domain('source_id', '!=', False)
    if 'native_ledger_origin' in stores._fields:
        legacy = stores.sudo().filtered(lambda s: s.native_ledger_origin and not s.live_replica_id)
        if legacy:
            domain &= (fields.Domain('store_id', 'not in', legacy.ids)
                       | fields.Domain('native_source_unit_id', '!=', False))
    if selected.product_ids:
        domain &= fields.Domain('product_id', 'in', selected.product_ids.ids)
    if report.expiry_from and report.expiry_to and report.expiry_from > report.expiry_to:
        raise ValidationError(report.env._('Expiry From must be on or before Expiry To.'))
    if report.expiry_from:
        domain &= fields.Domain('source_id.exp_date', '>=', report.expiry_from)
    if report.expiry_to:
        domain &= fields.Domain('source_id.exp_date', '<=', report.expiry_to)
    return stores, domain, statuses


def _totals(inventory, domain, balance):
    # Keep one representative per distinct conversion basis. No batch
    # payloads are stored or returned to the viewer.
    groups = ['store_id', 'status', 'product_id', 'source_id.uom_id',
              'source_id.basis_unit_factor', 'source_id.basis_box_factor',
              'source_id.basis_physical_per_box']
    parts = defaultdict(list)
    for store, status, product, *basis, sample, qty in inventory._read_group(
            domain, groups, ['source_id:min', 'qty:sum']):
        if product:
            parts[product.id, status, store.id].append((sample, qty))
    matches = {
        'all': lambda q: True, 'zero': lambda q: q == 0, 'nonzero': lambda q: q != 0,
        'positive': lambda q: q > 0, 'negative': lambda q: q < 0,
    }[balance]
    totals = {}
    for key, items in parts.items():
        qty = round(fsum(q for _, q in items), 6)
        if matches(qty):
            totals[key] = qty, items
    return totals


def _sales_quantities(inventory, totals, product_ids):
    samples = {}
    for (pid, status, store), (_, items) in totals.items():
        if pid in product_ids:
            for source, qty in items:
                samples[source] = pid
    inventory.env['ab_product_source'].browse(list(samples)).fetch([
        'uom_id', 'basis_box_factor', 'basis_unit_factor', 'basis_physical_per_box'])
    checks = inventory.browse([
        inventory.new({'source_id': source, 'product_id': pid, 'qty': 1}).id
        for source, pid in samples.items()
    ])
    checks._compute_qty_in_sales_unit()
    return {move.source_id.id for move in checks if move.sales_qty_state == 'available'}


def calculate(report, name, offset=0, *, excel=False):
    report._check_viewer()
    if type(offset) is not int or offset < 0:
        raise ValidationError(report.env._('Invalid page offset.'))
    stores, domain, statuses = report_scope(report)
    inventory = report.env['ab_inventory'].sudo().with_context({})
    totals = _totals(inventory, domain, report.balance)
    products = report.env['ab_product'].with_context(active_test=False).search_fetch(
        fields.Domain('id', 'in', list({pid for pid, _, _ in totals})),
        ['name', 'code'], order='name, id')
    total = len(products)
    names = _labels(products, lambda p: f'[{p.code}] {p.name}' if p.code else p.name)
    if not excel:
        offset = min(max(0, (total - 1) // PAGE_SIZE), max(0, offset // PAGE_SIZE)) * PAGE_SIZE
        products = products.browse(products.ids[offset:offset + PAGE_SIZE])
    ids = set(products.ids)
    products.fetch(['uom_id', 'uom_category_id'])
    products.mapped('unit_s_id')
    products.mapped('uom_ids')
    valid = _sales_quantities(inventory, totals, ids)
    labels = {
        'saved': report.env._('Saved'),
        'pending_store': report.env._('Pending Store'),
        'pending_main': report.env._('Pending Main'),
    }
    columns = _labels(stores, lambda s: s.display_name)
    cells = defaultdict(dict)
    for (pid, status, sid), data in totals.items():
        if pid in ids:
            cells[pid, status][sid] = data
    unavailable = report.env._('Unavailable')
    rows = []
    for product in products:
        smallest, sales = product.unit_s_id, product.uom_id
        for status in statuses:
            amounts = cells.get((product.id, status))
            if not amounts:
                continue
            values = {}
            for sid, (qty, parts) in amounts.items():
                # Stock is stored in physical units. Convert only the net balance
                # and never substitute an unconverted quantity for a sales value.
                values[sid] = None
                if all(source in valid for source, _ in parts):
                    values[sid] = fields.Float.round(qty * smallest.factor / sales.factor, precision_digits=2)
            rows.append(dict(product=names[product.id], status=labels[status],
                             unit=sales.name or unavailable, values=values))
    used = {sid for (pid, _, sid) in totals if pid in names}
    branches = [dict(id=sid, name=text) for sid, text in columns.items() if sid in used]
    if excel:
        headers = [report.env._('Product'), report.env._('Status'), report.env._('Sales Unit')]
        return inventory_workbook(headers, branches, rows, unavailable, report.env.lang.startswith('ar'))
    return dict(name=name, total=total, offset=offset, rows=rows, branches=branches,
                generated_at=fields.Datetime.to_string(fields.Datetime.now()))
