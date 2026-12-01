import math
from uuid import UUID, uuid4

from odoo import fields, models, _
from odoo.exceptions import AccessError, ValidationError

from .operation import digest


class Allocation(models.Model):
    _inherit = 'ab_sales_stock_allocation'

    branch_actor = fields.Char(string='Branch Odoo user', readonly=True)
    branch_replica_id = fields.Many2one('ab_replica_db', string='Branch replica', readonly=True, ondelete='restrict')
    branch_request_hash = fields.Char(readonly=True)


class Shortage(models.Model):
    _inherit = 'ab_sales_stock_shortage'

    def _incoming_sales(self, store, origin=None):
        domain = [('store_id', '=', store.id), ('kind', '=', 'sale'), ('direction', '=', 'in'),
                  ('state', '=', 'accepted'), ('document_model', '=', 'ab_sales_header')]
        if origin:
            domain.append(('origin', '=', origin))
        return self.env['ab_central_sync_operation'].sudo().with_context(active_test=False), domain

    def _branch_sale(self, origin=None):
        self.ensure_one()
        journal, domain = self._incoming_sales(self.store_id, origin)
        return journal.search(domain + [('document_id', '=', self.sale_id.id)], limit=1)

    def _apply_resolution(self, wizard):
        if self._branch_sale():
            raise AccessError(_('Confirm this shortage from the originating branch POS.'))
        return super()._apply_resolution(wizard)

    def _branch_page(self, operation):
        self.ensure_one()
        lines = (operation.result or {}).get('lines', {})
        line = next((k for k, v in lines.items() if v == self.sale_line_id.id), None)
        if not line:
            raise ValidationError(_('The shortage has no originating branch line.'))
        rows = self.env['ab_sales_stock_allocation']._source_rows(self.store_id, self.product_id)
        batches = [{'id': r['source_id'], 'name': str(r['source_id']),
                    'expiry': str(r['expiry']) if r['expiry'] else '', 'price': r['price'] * self.unit_factor,
                    'available': r['qty'] / self.unit_factor} for r in sorted(rows, key=lambda r: r['source_id'])]
        revision = digest([self.id, self.resolved_stock_qty, batches])
        return {'id': self.id, 'bill': operation.source_document, 'line': line,
                'product': self.product_id.display_name, 'unit': self.uom_id.display_name,
                'price': self.unit_price, 'reason': dict(self._fields['reason']._description_selection(self.env))[self.reason],
                'details': self.reason_details, 'outstanding': self.outstanding_qty,
                'batches': batches, 'revision': revision}

    def _branch_request(self, action, store, replica, origin, payload):
        journal, domain = self._incoming_sales(store, origin)
        sales = journal._search(domain).subselect('document_id')
        scoped = [('store_id', '=', store.id), ('sale_id', 'in', sales)]
        if action == 'pending_shortage':
            pending = scoped + [('state', '=', 'open')]
            count = self.search_count(pending)
            if payload.get('count_only') is True:
                return {'pending_count': count}
            cursor, direction = payload.get('cursor', 0), payload.get('direction', 'next')
            if type(cursor) is not int or cursor < 0 or direction not in ('next', 'previous', 'refresh'):
                raise ValueError()
            order = 'id desc' if direction == 'previous' else 'id'
            operator = {'next': '>', 'previous': '<', 'refresh': '='}[direction]
            row = self.search(pending + [('id', operator, cursor)], order=order, limit=1)
            if not row and direction == 'refresh' and cursor:
                row = self.search(pending + [('id', '>', cursor)], order='id', limit=1)
            if not row:
                row = self.search(pending, order=order, limit=1)
            page = row._branch_page(row._branch_sale(origin)) if row else False
            return {'pending_count': count, 'shortage': page, 'request_id': str(uuid4())}

        sid = payload.get('shortage_id')
        if type(sid) is not int:
            raise ValueError()
        row = self.search(scoped + [('id', '=', sid)], limit=1)
        if not row:
            raise AccessError('Unknown shortage')
        token = str(UUID(str(payload['request_id'])))
        key = 'branch-issue:%s:%s:%s' % (origin, replica.id, token)
        actor = payload.get('actor')
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 256:
            raise ValueError()
        issue = self.env['ab_sales_stock_allocation'].search([('operation_key', '=', key)], limit=1)
        if issue and (issue.shortage_id != row or issue.branch_actor != actor):
            raise AccessError('Request identity mismatch')
        if action == 'shortage_confirmation':
            return {'request_id': token, 'state': 'issued' if issue else 'unknown'}
        qty, note, source = payload.get('quantity'), payload.get('note'), payload.get('source_id')
        if (type(qty) not in (float, int) or not math.isfinite(qty) or qty <= 0 or type(source) is not int
                or not isinstance(note, str) or not note.strip() or len(note) > 1000):
            raise ValueError()
        fingerprint = digest([sid, source, qty, note, payload['revision'], actor])
        if not issue:
            if row.state != 'open' or row._branch_page(row._branch_sale(origin))['revision'] != payload['revision']:
                return {'request_id': token, 'state': 'changed'}
            try:
                with self.env.cr.savepoint():
                    issue = row._post_reviewed_issue(source, qty, note, row.resolved_stock_qty, key,
                        {'branch_actor': actor, 'branch_replica_id': replica.id, 'branch_request_hash': fingerprint})
            except ValidationError as error:
                return {'request_id': token, 'state': 'refused', 'message': str(error)}
        if issue.branch_request_hash != fingerprint:
            raise AccessError('Request content mismatch')
        return {'request_id': token, 'state': 'issued'}


class Review(models.TransientModel):
    _inherit = 'ab_sales_shortage_review'

    branch_managed = fields.Boolean(compute='_compute_branch_managed')

    def _compute_branch_managed(self):
        for wizard in self:
            wizard.branch_managed = bool(wizard.shortage_id and wizard.shortage_id._branch_sale())
