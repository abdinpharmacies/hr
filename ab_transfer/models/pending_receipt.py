"""Read-only transfer desk projections; the transfer engine owns all posting."""
from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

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
        if session_token:
            session, _permissions = self.env['ab_sales_pos_api']._branch_stock_employee(
                store.id, session_token, 'allow_transfer_screen')
            operator = session.employee_id.display_name
        return dict(store=dict(id=store.id, name=store.display_name), rights=rights,
                    operator=operator, show_cost=self._desk_show_cost(session_token))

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
        outgoing = origin & (fields.Domain('status', 'in', ['pending', 'cancel_pending']) | queued_draft)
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
    def desk_catalog(self, store_id, query='', session_token=False):
        _transfers, store, rights = self._desk_scope(store_id, session_token)
        if not rights.get('dispatch'):
            raise AccessError(self.env._('Transfer dispatch permission is required.'))
        if not isinstance(query, str) or len(query) > 120:
            raise ValidationError(self.env._('Invalid product search.'))
        query = query.strip()
        domain = fields.Domain('is_service', '=', False)
        if query:
            domain &= fields.Domain('code', 'ilike', query) | fields.Domain('name', 'ilike', query)
        products = self.env['ab_product'].search(domain, limit=24)
        available = self.env['ab_sales_inventory']._sales_local_batches(store, products)
        cost_by_batch = {}
        if available and self._desk_show_cost(session_token):
            sources = self.env['ab_product_source'].sudo().search(fields.Domain(
                'res_id', 'in', [row['source'] for row in available]))
            cost_by_batch = {source.res_id: (
                source.unit_cost * source.sales_reference_per_piece / source.uom_id.factor
            ) for source in sources if source.uom_id.factor}
        by_code = defaultdict(list)
        for row in sorted(available, key=lambda batch: (not batch['expiry'], batch['expiry'] or '', batch['source'])):
            ref = row['source']
            batch = dict(batch=ref, pieces=row['pieces'], expiry=row['expiry'] or '',
                         price=row['reference_price'] * row['reference_per_piece'])
            if ref in cost_by_batch:
                batch['cost'] = cost_by_batch[ref]
            by_code[row['product']].append(batch)
        return [dict(id=product.id, code=product.code, product=product.display_name,
                     default_price=product.default_price, uom=product.uom_id.display_name,
                     pieces=sum(batch['pieces'] for batch in by_code[product.code]),
                     batches=by_code[product.code])
                for product in products]

    @api.model
    def _receipt_headers(self, store, rows):
        codes = {line['product_code'] for row in rows for line in row['lines']}
        products = self.env['ab_product']
        if codes:
            products = products.search(fields.Domain('code', 'in', list(codes)))
        by_code = {product.code: product.id for product in products}
        result = []
        for row in rows:
            sums = {}
            for line in row['lines']:
                code = line['product_code']
                product_id = by_code.get(code, False)
                item = sums.setdefault(product_id or code, dict(
                    product_id=product_id, code=code, product=line['product'], pieces=0, rejected=0,
                ))
                item['pieces'] += line['pieces']
                item['rejected'] += line.get('rejected', 0)
            result.append(dict(
                key=row['key'], model_ref='ab_transfer_header',
                header_ref=f"transfer/{store.id}/{row['key']}", name=row['name'],
                sender=row['peer'], from_store=row.get('from'), to_store=store.code,
                status=row['status'], retry=row.get('retry'), products=list(sums.values()),
            ))
        return result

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
        return dict(enabled=page['enabled'], rights=page['rights'], next=page['next'], rows=page['receipts'])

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

    @api.model
    def _check_counted_products(self, store, row, counts):
        if row.get('to') != store.code:
            raise AccessError(self.env._('This transfer is no longer available to receive.'))
        if (not isinstance(counts, list) or not 0 < len(counts) <= 100
                or any(not isinstance(item, dict) or set(item) != {'product_id', 'pieces'}
                       or not _positive(item['product_id']) or not _positive(item['pieces']) for item in counts)):
            raise ValidationError(self.env._('Enter the counted pieces for each product.'))
        receipt = self._receipt_headers(store, [row])[0]
        expected = {item['product_id']: item['pieces'] for item in receipt['products']}
        counted = {item['product_id']: item['pieces'] for item in counts}
        if False in expected or len(counted) != len(counts) or expected != counted:
            raise ValidationError(self.env._('Counted quantities do not match. The receipt is still pending.'))
