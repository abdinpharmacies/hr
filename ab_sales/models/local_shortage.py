"""Branch-owned shortage reviews. Prepare is a separate RPC from online posting."""
import math

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class LocalShortage(models.TransientModel):
    _inherit = 'ab_sales_pos_api'

    def _local_candidates(self, store):
        lines = self.env['ab_sales_line']
        if 'native_shortage_qty' not in lines._fields:
            return lines
        return lines.search([('header_id.store_id', '=', store.id), ('header_id.native_posted', '=', True),
                             ('header_id.status', 'in', ('pending', 'saved')), ('header_id.sync_state', '!=', False),
                             ('native_shortage_qty', '>', 0)], order='id')

    def _local_review(self, line, returned_qty):
        ev = line.sudo().stock_evidence_json or {}
        if ev.get('basis') not in ('snapshot', 'unknown'):
            return None
        outbox = line.header_id.sudo().sync_json or {}
        events = outbox.get('events', [])
        sale = events[0]['payload'] if events else {}
        original = next((r for r in sale.get('lines', []) if r['line'] == line.id), {})
        if not original or original.get('factor') != line.native_unit_factor:
            return None
        params = self.env['ir.config_parameter'].sudo()
        if (sale.get('origin') != params.get_param('database.uuid')
                or (outbox.get('destination') and
                    outbox['destination'] != self.env['ab_sales_inventory']._offline_destination())):
            raise ValidationError(_('Central connection details do not match this branch.'))
        factor = original['factor']
        issues = ev.get('issues', {})
        remaining = (ev['uncovered'] - returned_qty) / factor
        remaining -= sum(i['quantity'] for i in issues.values())
        identity = dict(central=ev.get('central') or self.env['ab_sales_inventory']._known_stock_central(),
                        line_key=line._shortage_line_key(sale['token']), product=original['product'],
                        unit=original['unit'], factor=factor, limit=round(ev['uncovered'] / factor, 8))
        return identity, max(0, round(remaining, 8)), ev

    def _resolve_shortage_central(self, identity, store, line):
        if not identity['central']:
            # A first-ever offline sale has no Central UUID yet. Resolve it
            # from authenticated stock for this product before offering batches.
            facts = self.env['ab_sales_inventory']._offline_fetch(line.product_id, store, allow_fallback=False, persist=False)
            identity['central'] = facts.get(line.product_id.id, {}).get('central')
            if not identity['central']:
                raise ValidationError(_('Central could not confirm the shortage request. Check its status and try again.'))

    def _returned_quantities(self, lines):
        if not lines:
            return {}
        groups = self.env['ab_sales_return_line'].sudo().with_context(active_test=False)._read_group(
            [('native_origin_line_id', 'in', lines.ids), ('header_id.native_posted', '=', True)],
            ['native_origin_line_id'], ['native_stock_qty:sum'])
        return {line.id: qty for line, qty in groups}

    def _local_shortage_page(self, store, access, cursor, direction, count_only):
        if type(cursor) is not int or cursor < 0 or direction not in ('previous', 'next', 'refresh'):
            raise ValidationError(_('Invalid shortage response.'))
        rows = []
        candidates = self._local_candidates(store)
        returns = self._returned_quantities(candidates)
        for line in candidates:
            review = self._local_review(line, returns.get(line.id, 0))
            if review and (review[1] or review[2].get('issue_pending')):
                rows.append((line, review))
        page = dict(pending_count=len(rows), shortage=False, can_confirm=access == 'receive', local=True)
        if not rows or count_only:
            return page
        if direction == 'previous':
            line, (identity, qty, ev) = next((r for r in reversed(rows) if r[0].id < cursor), rows[-1])
        else:
            line, (identity, qty, ev) = next((r for r in rows if r[0].id >= cursor + (direction == 'next')), rows[0])
        try:
            self._resolve_shortage_central(identity, store, line)
            live = self._receipt_request(store, 'pending_shortage', identity)
        except UserError as exc:
            page.update(can_confirm=False, stock_error=str(exc))
            live = dict(batches=[], request_id=False, revision=False)
        if not page.get('stock_error') and (not isinstance(live.get('batches'), list) or not live.get('revision') or not live.get('request_id')):
            raise ValidationError(_('Invalid shortage response.'))
        pending = ev.get('issue_pending')
        row = dict(id=line.id, bill=line.header_id.id, line=line.id, product=line.product_id.display_name or identity['product'],
                   unit=identity['unit'], price=line.sell_price, outstanding=qty, reason=line.unavailable_reason or '',
                   details=line.unavailable_reason_other or '', batches=live['batches'], revision=live['revision'])
        return dict(page, shortage=row, request_id=live['request_id'], pending=pending or False,
                    issues=list(ev.get('issues', {}).values()))

    def _locked_local_line(self, store, line_id):
        line = self.env['ab_sales_line'].search([('id', '=', line_id), ('header_id.store_id', '=', store.id)], limit=1)
        if not line:
            raise AccessError(_('Stock shortage access for this store is required.'))
        line.header_id.lock_for_update(allow_referencing=True)
        line.lock_for_update(allow_referencing=True)
        if ('native_posted' not in line.header_id._fields or not line.header_id.native_posted
                or line.header_id.status not in ('pending', 'saved')):
            raise ValidationError(_('Invalid shortage response.'))
        review = self._local_review(line, self._returned_quantities(line).get(line.id, 0))
        if not review:
            raise ValidationError(_('Invalid shortage response.'))
        return line, review

    @api.model
    def pos_prepare_local_shortage(self, store_id, shortage_id, request_id, revision, source_id, quantity, note):
        store, _access = self._shortage_context(store_id, approve=True)
        if not self.env['ab_sales_inventory']._offline_enabled():
            raise ValidationError(_('Invalid shortage response.'))
        line, (identity, remaining, ev) = self._locked_local_line(store, shortage_id)
        pending = dict(shortage_id=line.id, request_id=request_id, revision=revision, source_id=source_id,
                       quantity=quantity, note=note, actor=self.env.user.login)
        if ev.get('issue_pending') == pending:
            return True
        if (ev.get('issue_pending') or type(quantity) not in (int, float) or not math.isfinite(quantity)
                or not 0 < quantity <= remaining or type(source_id) is not int
                or not isinstance(note, str) or not 0 < len(note.strip()) <= 1000):
            raise ValidationError(self.env._('Invalid shortage response.'))
        self._resolve_shortage_central(identity, store, line)
        live = self._receipt_request(store, 'pending_shortage', identity)
        if (live.get('request_id') != request_id or live.get('revision') != revision
                or not any(b['id'] == source_id and quantity <= b['available'] for b in live['batches'])):
            raise ValidationError(self.env._('The shortage changed. Review it again.'))
        line._write_shortage_evidence(central=identity['central'], issue_pending=pending)
        return True

    def _local_issue_result(self, store, line_id, token, confirm=False):
        line, (identity, remaining, ev) = self._locked_local_line(store, line_id)
        issues = dict(ev.get('issues', {}))
        if token in issues:
            return dict(request_id=token, state='issued')
        pending = ev.get('issue_pending') or {}
        if pending.get('request_id') != token:
            raise ValidationError(_('Invalid shortage response.'))
        # Always ask Central first, including after a browser restart. Use only
        # the persisted selection; a retried RPC cannot change its batch/qty.
        body = dict(identity, **{k: v for k, v in pending.items() if k != 'shortage_id'})
        reply = self._receipt_request(store, 'shortage_confirmation', body)
        if reply.get('state') == 'unknown' and confirm and pending['quantity'] <= remaining:
            if pending['actor'] != self.env.user.login:
                raise AccessError(_('Stock shortage access for this store is required.'))
            reply = self._receipt_request(store, 'confirm_shortage', body)
        if reply.get('request_id') != token or reply.get('state') not in ('issued', 'unknown', 'changed', 'refused'):
            raise ValidationError(_('Invalid shortage response.'))
        if reply['state'] == 'issued':
            receipt = reply.get('receipt') or {}
            if any(receipt.get(k) != v for k, v in body.items() if k not in ('shortage_id', 'request_id')):
                raise ValidationError(_('Invalid shortage response.'))
            issues[token] = dict(pending, acknowledged_at=fields.Datetime.to_string(fields.Datetime.now()))
            line._write_shortage_evidence(issues=issues, issue_pending=False)
        elif reply['state'] in ('changed', 'refused'):
            line._write_shortage_evidence(issue_pending=False)
        return reply
