"""Read-only transfer desk projections; the transfer engine owns all posting."""
from collections import defaultdict
from datetime import datetime, time, timedelta
from hashlib import sha256
import json
from math import isfinite

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import escape_psql

from .workflow import _positive


class PendingReceipt(models.AbstractModel):
    _name = 'ab_transfer_pending_receipt'
    _description = 'Pending Transfer Receipt'

    @api.model
    def _desk_scope(self, store_id, session_token):
        transfers = self.env['ab_transfer_header']
        store, rights = transfers._transfer_scope(store_id, session_token)
        if not rights.get('transfer'):
            raise AccessError(self.env._('Transfer access is required.'))
        return transfers, store, rights

    @api.model
    def desk_access(self, store_id, session_token=False):
        _transfers, store, rights = self._desk_scope(store_id, session_token)
        operator = self.env.user.display_name
        owner = f'user-{self.env.uid}'
        if session_token:
            session, _permissions = self.env['ab_sales_pos_api']._branch_stock_employee(
                store.id, session_token, 'allow_transfer_screen')
            operator = session.employee_id.display_name
            owner += f'-employee-{session.employee_id.id}'
        return dict(store=dict(id=store.id, name=store.display_name), rights=rights,
                    operator=operator, draft_owner=owner if rights.get('dispatch') else False,
                    show_cost=self._desk_show_cost(session_token))

    @api.model
    def _desk_show_cost(self, session_token):
        # The employee dispatch permission alone does not grant inventory cost access.
        return not session_token and self.env.user.has_group('ab_transfer.group_transfer_manager')

    @api.model
    @api.readonly
    def desk_dashboard(self, store_id):
        transfers, store, rights = self._desk_scope(store_id, False)
        origin = (fields.Domain('from_store_id', '=', store.id)
                  & fields.Domain('company_id', '=', store.company_id.id)
                  & fields.Domain('is_incoming_copy', '=', False))
        # The outbox has no user ACL. Read only transfer references at the
        # authorized origin; the transfer document queries retain record rules.
        queued = self.env['ab_inventory_header'].sudo().search_fetch(
            fields.Domain('store_id', '=', store.id)
            & fields.Domain('model_ref', '=', transfers._name)
            & fields.Domain('transfer_queued', '=', True), ['res_id'],
        ).mapped('res_id')
        draft = fields.Domain('status', '=', 'draft')
        queued_draft = draft & fields.Domain('id', 'in', queued)
        outgoing = origin & (fields.Domain('status', '=', 'pending') | queued_draft)
        drafts = (transfers.search_count(origin & draft & fields.Domain('id', 'not in', queued)
                                        & fields.Domain('create_uid', '=', self.env.uid))
                  if rights['dispatch'] else None)
        zone = pytz.timezone(self.env.user.tz or 'UTC')
        day = datetime.now(zone).date()
        start, end = (
            zone.localize(datetime.combine(date, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
            for date in (day, day + timedelta(days=1))
        )
        dispatched = transfers.search_count(origin & fields.Domain('dispatched_at', '>=', start)
                                            & fields.Domain('dispatched_at', '<', end))
        outgoing_rows = [
            dict(key=doc.transfer_uuid, name=doc.name, counterpart=doc.to_store_id.display_name,
                 status='queued' if doc.status == 'draft' else doc.status)
            for doc in transfers.search(outgoing, order='id desc', limit=5)
        ]
        incoming = self._dashboard_incoming(transfers, store)
        return dict(can_dispatch=rights['dispatch'], drafts=drafts, outgoing_count=transfers.search_count(outgoing),
                    dispatched_today=dispatched, outgoing=outgoing_rows, incoming=incoming)

    @api.model
    def _dashboard_incoming(self, transfers, store):
        # Do not call pending_stock_page: it can reconcile outgoing stock.
        cursor = 0
        seen = set()
        preview = []
        try:
            # Bound the network work for a dashboard refresh. Report a lower
            # bound if the Central queue extends beyond these pages.
            for _page in range(20):
                page = transfers._transfer_rpc('pending_stock_transfers', store, after=cursor)
                for row in page['rows']:
                    if row['direction'] != 'incoming' or row['status'] != 'pending' or row['key'] in seen:
                        continue
                    seen.add(row['key'])
                    if len(preview) < 5:
                        preview.append(dict(key=row['key'], name=row['name'], counterpart=row['peer'], status='pending'))
                next_cursor = page['next']
                if not next_cursor:
                    return dict(count=len(seen), complete=True, rows=preview)
                if not _positive(next_cursor) or next_cursor <= cursor:
                    break
                cursor = next_cursor
            else:
                return dict(count=len(seen), complete=False, rows=preview)
        except (AccessError, UserError):
            pass
        return dict(count=None, complete=False, rows=[])

    @api.model
    def desk_destinations(self, store_id, session_token=False):
        transfers, store, _rights = self._desk_scope(store_id, session_token)
        result = transfers.transfer_options(store.id, session_token=session_token)
        destinations = self.env['ab_store'].search(
            fields.Domain('code', 'in', [row['code'] for row in result['rows']])
            & fields.Domain('company_id', '=', store.company_id.id)
            & fields.Domain('allow_transfer', '=', True))
        return [dict(id=record.id, code=record.code, display_name=record.display_name) for record in destinations]

    @api.model
    @api.readonly
    def desk_catalog(self, store_id, query='', session_token=False, filters=None, codes=None):
        _transfers, store, rights = self._desk_scope(store_id, session_token)
        if not rights.get('dispatch'):
            raise AccessError(self.env._('Transfer dispatch permission is required.'))
        if filters is None:
            filters = {}
        if (not isinstance(query, str) or len(query) > 120 or not isinstance(filters, dict)
                or set(filters) - {'item_type', 'in_stock', 'price_from', 'price_to', 'barcode', 'custom_domain'}
                or filters.get('item_type', 'all') not in ('all', 'medicine', 'non_medicine')
                or any(type(filters.get(flag, False)) is not bool for flag in ('in_stock', 'barcode'))
                or (codes is not None and (not isinstance(codes, list) or len(codes) > 100
                    or any(not isinstance(code, str) or not code or len(code) > 120 for code in codes)))):
            raise ValidationError(self.env._('Invalid product search.'))
        query = query.strip()
        catalog = self.env['ab_product']
        inventory = self.env['ab_sales_inventory']
        domain = fields.Domain('is_service', '=', False) & fields.Domain('active', '=', True)
        exact = catalog.browse()
        if codes is not None:
            domain &= fields.Domain('code', 'in', codes)
        elif filters.get('barcode'):
            barcode_domain = fields.Domain('name', '=', query)
            linked = (self.env['ab_product_barcode'].search(barcode_domain).product_ids
                      | self.env['ab_product_barcode_temp'].search(barcode_domain).product_ids)
            domain &= fields.Domain('id', 'in', linked.ids) | fields.Domain('code', '=', query)
        elif query:
            term = escape_psql(query)
            domain &= fields.Domain('code', 'ilike', term) | fields.Domain('name', 'ilike', term)
        for key, operator in (('price_from', '>='), ('price_to', '<=')):
            amount = filters.get(key)
            if amount is not None:
                if type(amount) not in (int, float) or not 0 <= amount < 1e12 or not isfinite(amount):
                    raise ValidationError(self.env._('Invalid product search.'))
                domain &= fields.Domain('default_price', operator, amount)
        item_type = filters.get('item_type', 'all')
        if item_type != 'all':
            domain &= fields.Domain('is_medicine', '=', item_type == 'medicine')
        custom_domain = filters.get('custom_domain', [])
        try:
            if not isinstance(custom_domain, list) or len(json.dumps(custom_domain)) > 8192:
                raise ValueError
            domain &= fields.Domain(custom_domain)
        except (TypeError, ValueError, RecursionError):
            raise ValidationError(self.env._('Invalid product search.')) from None
        if filters.get('in_stock'):
            narrowed = bool(query or custom_domain or codes is not None or item_type != 'all'
                            or any(filters.get(key) is not None for key in ('price_from', 'price_to')))
            candidates = catalog.search(domain) if narrowed else catalog.browse()
            balances = inventory._sales_local_sellable_balances(store, candidates, all_products=not narrowed)
            domain &= fields.Domain('id', 'in', [product_id for product_id, qty in balances.items() if qty > 0])
        if query and codes is None and not filters.get('barcode'):
            exact = catalog.search(domain & fields.Domain('code', '=', query), limit=1)
        products = exact + catalog.search(domain & fields.Domain('id', 'not in', exact.ids),
                                          limit=None if codes is not None else 24 - len(exact))
        show_cost = self._desk_show_cost(session_token)
        today = fields.Date.context_today(self)
        by_code = defaultdict(list)
        for ref, (source, quantity) in inventory._sales_local_sources(store, products).items():
            terms = source._stock_batch_revision(store)
            if (quantity <= 0 or terms['reference_per_piece'] <= 0 or not terms['unit_factor']
                    or source.exp_date and source.exp_date < today):
                continue
            stock_reference = terms.get('stock_reference_per_piece')
            if stock_reference:
                if not source._stock_package_available(terms):
                    continue
                units = _transfers._transfer_recount_units(terms)
            else:
                units = _transfers._return_source_units(source)
            if not units['units']:
                continue
            rate = (stock_reference or terms['reference_per_piece']) / terms.get('batch_sales_factor', terms['unit_factor'])
            sales_unit = source.uom_sales_id or source.product_id.uom_id
            batch = dict(batch=ref, pieces=int(quantity), stock_pieces=float(quantity),
                         expiry=fields.Date.to_string(source.exp_date),
                         price=terms['price'] * rate, reference_per_piece=terms['reference_per_piece'],
                         sales_unit_id=units.get('recount_sales_unit_id') or sales_unit.id, **units)
            if show_cost:
                batch['cost'] = terms['unit_cost'] * rate
            by_code[source.product_id.code].append(batch)
        rows = []
        for product in products:
            batches = by_code[product.code]
            # A corrected package cannot contribute a count of loose strips.
            # Use the original sales-package equivalent for the mixed total.
            sales_unit = product.uom_id
            if not sales_unit:
                batch_units = {batch['sales_unit_id'] for batch in batches}
                if len(batch_units) == 1:
                    sales_unit = self.env['ab_product_uom'].browse(list(batch_units - {False}))
            stock_unit = (sales_unit if any('recount_sales_unit_id' in batch for batch in batches)
                          else product.unit_l_id or sales_unit)
            rows.append(dict(
                id=product.id, code=product.code, product=product.display_name,
                default_price=product.default_price, uom=sales_unit.display_name,
                sales_unit_id=sales_unit.id,
                stock_uom=stock_unit.display_name,
                cached_uom_ratio=sales_unit.factor / stock_unit.factor if stock_unit.factor else 0,
                current_stock=sum(batch['stock_pieces'] * batch['reference_per_piece']
                                  / batch.get('batch_sales_factor', stock_unit.factor) for batch in batches) if stock_unit.factor else None,
                batches=sorted(batches, key=lambda b: (not b['expiry'], b['expiry'], b['batch'])),
            ))
        return rows

    @api.model
    def _transfer_receipt_revision(self, row):
        snapshot = [row['key'], row.get('to'), row['status'], row['lines']]
        return sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()

    @api.model
    def _check_transfer_receipt_revision(self, store, row, revision):
        if row.get('to') != store.code:
            raise AccessError(self.env._('This transfer is no longer available to receive.'))
        if revision != self._transfer_receipt_revision(row):
            raise ValidationError(self.env._('The receipt changed. Review the refreshed document.'))

    @api.model
    def _receipt_headers(self, store, rows):
        codes = {line['product_code'] for row in rows for line in row['lines']}
        products = self.env['ab_product']
        available = set(products.search(fields.Domain('code', 'in', list(codes))).mapped('code')) if codes else set()
        return [dict(
            key=row['key'], model_ref='ab_transfer_header', header_ref=f"transfer/{store.id}/{row['key']}",
            name=row['name'], sender=row['peer'], from_store=row.get('from'), to_store=store.code,
            status=row['status'], retry=row.get('retry'), revision=self._transfer_receipt_revision(row),
            return_receipt=row.get('return_receipt', False),
            missing_products=any(line['product_code'] not in available for line in row['lines']),
            lines=[dict(key=line['line'], code=line['product_code'], product=line['product'],
                        batch=line['batch'], expiry=line.get('expiry'), pieces=line['pieces'],
                        rejected=line.get('rejected', 0)) for line in row['lines']],
        ) for row in rows]

    @api.model
    def desk_page(self, store_id, after=0, session_token=False):
        transfers, store, _rights = self._desk_scope(store_id, session_token)
        page = transfers.pending_stock_page(store.id, 'transfer', after=after, session_token=session_token)
        return dict(
            enabled=page['enabled'], rights=page['rights'], next=page['next'],
            outgoing=[row for row in page['rows'] if row['direction'] == 'outgoing'],
            receipts=self._receipt_headers(store, [row for row in page['rows'] if row['direction'] == 'incoming']),
        )

    @api.model
    def pending_receipts_page(self, store_id, after=0, session_token=False):
        page = self.desk_page(store_id, after=after, session_token=session_token)
        store = self.env['ab_store'].browse(store_id)
        rows = self.env['ab_transfer_header']._pending_display_prices(store, 'transfer', page['receipts'])
        return dict(enabled=page['enabled'], rights=page['rights'], next=page['next'], rows=rows)

    @api.model
    def desk_history(self, store_id, before=0, session_token=False):
        transfers, store, _rights = self._desk_scope(store_id, session_token)
        if before != 0 and not _positive(before):
            raise ValidationError(self.env._('Invalid pending stock request.'))
        domain = (
            fields.Domain('company_id', '=', store.company_id.id)
            & (fields.Domain('from_store_id', '=', store.id) | fields.Domain('to_store_id', '=', store.id))
            & fields.Domain('status', 'in', ['saved', 'cancelled', 'rejected'])
        )
        if before:
            domain &= fields.Domain('id', '<', before)
        documents = transfers._transfer_local(transfers._name).search(domain, order='id desc', limit=51)
        return dict(
            rows=[dict(key=doc.transfer_uuid, name=doc.name, sender=doc.from_store_id.display_name,
                       destination=doc.to_store_id.display_name, status=doc.status, products=doc.product_count)
                  for doc in documents[:50]],
            next=documents[49].id if len(documents) > 50 else 0,
        )
