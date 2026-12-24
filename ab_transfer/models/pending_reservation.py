from collections import defaultdict
from hashlib import sha256
import json

from odoo import api, fields, models, _
from odoo.addons.ab_inventory.models.ab_inventory import stock_piece_payload
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import SQL

from .inventory import RESERVATION_PREFIX
from .workflow import _int, _invalid


_BATCH_STAGE = object()
_BATCH_STAGES = {
    'to_store': ('pending_main', 'pending_store'),
    'to_main': ('pending_store', 'pending_main'),
    'save': ('pending_store', 'saved'),
}


class PendingInventory(models.Model):
    _inherit = 'ab_inventory'

    @api.model
    def _pending_batch_credits(self, store, sources):
        """Reconcile pending credits by movement, retaining their stock headers."""
        by_source = defaultdict(list)
        deficits = defaultdict(int)
        moves = self.sudo().search([
            ('store_id', '=', store.id), ('source_id', 'in', sources.ids),
            ('status', '=', 'pending_main'),
        ], order='id')
        for move in moves:
            source = move.source_id.id
            credits = by_source[source]
            if move.qty > 0:
                offset = min(move.qty, deficits[source])
                deficits[source] -= offset
                credits.append([move, move.qty - offset])
                continue
            if move.qty >= 0:
                continue
            remaining = -move.qty
            if (move.header_ref or '').startswith(RESERVATION_PREFIX):
                candidates = [pair for pair in credits if pair[0].header_ref == move.header_ref
                              and pair[0].header_id == move.header_id]
            else:
                own = [pair for pair in credits if pair[0].header_id == move.header_id]
                # Old notices have their own N... header. Apply those debits
                # to preceding credits in this store/batch, oldest first.
                candidates = own if any(pair[1] for pair in own) else credits
            for pair in candidates:
                take = min(remaining, pair[1])
                pair[1] -= take
                remaining -= take
                if not remaining:
                    break
            deficits[source] += remaining
        return {source: [(move, qty) for move, qty in credits if qty]
                for source, credits in by_source.items() if not deficits[source]}

    @api.model
    def _legacy_batch_notice_debits(self, store, sources):
        negatives = self.search([
            ('store_id', '=', store.id), ('source_id', 'in', sources.ids), ('qty', '<', 0),
            ('model_ref', '=', 'ab_purchase_notice_line'), ('status', 'in', ('pending_main', 'pending_store')),
        ])
        notices = self.env['ab_inventory_header'].sudo().search([
            ('id', 'in', negatives.mapped('header_id')), ('model_ref', '=', 'ab_purchase_notice_header'),
        ])
        return negatives.filtered(lambda move: move.header_id in notices.ids).grouped(lambda move: move.source_id.id)

    def _posted_pending_notice_debits(self):
        return self.filtered(lambda move: move.model_ref == 'ab_purchase_notice_line'
                             and move.status in ('pending_main', 'pending_store', 'saved') and move.qty < 0)

    def write(self, vals):
        if vals.get('status') == 'saved' and not self.env.su:
            pending = self.filtered(lambda row: row.status in ('pending_main', 'pending_store'))
            if self.env['ab_sales_sync_request']._branch_pending_stores(pending.store_id):
                raise AccessError(_('Confirm Branch stock in the destination store.'))
        stock_fields = {'status', 'qty', 'source_id', 'store_id', 'header_id', 'header_ref', 'model_ref', 'res_id'}
        if stock_fields.intersection(vals) and self._posted_pending_notice_debits():
            allowed = (self.env.su and self.env.context.get('_pending_batch_stage') is _BATCH_STAGE
                       and set(vals) == {'status'} and vals['status'] in ('pending_main', 'pending_store', 'saved'))
            if not allowed:
                raise ValidationError(_('Posted purchase return movements cannot be changed.'))
        return super().write(vals)

    def _stage_batch_for_movement(self, action):
        self.ensure_one()
        self.check_access('read')
        header = self.env['ab_inventory_header'].browse(self.header_id).exists()
        if not header or self.qty <= 0:
            raise ValidationError(_('Use the batch actions in Pending by Batch.'))
        key = (self.store_id.id, self.source_id.id)
        row = header._batch_stage_rows().get(key)
        if not row:
            raise ValidationError(_('Review the pending batch before moving its balance.'))
        return header.move_pending_batches(action, [dict(
            store=key[0], batch=key[1], stamp=header._batch_stage_stamp(row),
        )])

    def btn_pending_store(self):
        if self.status != 'pending_main':
            return super().btn_pending_store()
        return self._stage_batch_for_movement('to_store')

    def btn_pending_main(self):
        if self.status != 'pending_store':
            return super().btn_pending_main()
        return self._stage_batch_for_movement('to_main')

    def btn_saved_store(self):
        if self.status != 'pending_store':
            return super().btn_saved_store()
        return self._stage_batch_for_movement('save')


class NoticeInventory(models.AbstractModel):
    _inherit = 'ab_inventory_process'

    @api.model
    def inventory_write(self, rec, qty, store_id, inventory_line=None, status='pending_main', sign=1):
        if rec._name != 'ab_purchase_notice_line' or sign != -1 or status != 'pending_main' or inventory_line:
            return super().inventory_write(rec, qty, store_id, inventory_line=inventory_line, status=status, sign=sign)
        self._check_purchase_approval()
        rec.check_access('read')
        rec.header_id.check_access('write')
        store = rec.last_inventory_id.store_id
        if not store or store.id != store_id or rec.header_id.status != 'pending' or qty != rec.qty + rec.bonus:
            raise _invalid()
        inventory = self.env['ab_inventory'].sudo()
        if inventory.search_count([('model_ref', '=', rec._name), ('res_id', '=', rec.id)], limit=1):
            raise _invalid()
        remaining = rec._notice_stock_quantity()
        credits = inventory._pending_batch_credits(store, rec.source_id).get(rec.source_id.id, [])
        values = {}
        for credit, available in credits:
            amount = min(remaining, available)
            if amount <= 0:
                break
            values[credit.header_id] = values.get(credit.header_id, 0) + amount
            remaining -= amount
        headers = self.env['ab_inventory_header'].sudo().browse(list(values)).exists()
        if remaining or set(headers.ids) != set(values):
            raise ValidationError(_('The pending batch no longer has enough stock. Refresh the notice and try again.'))
        return inventory.create([
            dict(header_id=header.id, header_ref=f'N{rec.header_id.id}', model_ref=rec._name, res_id=rec.id,
                 source_id=rec.source_id.id, store_id=store.id, qty=-values[header.id], status='pending_main')
            for header in headers
        ])


class PendingHeader(models.Model):
    _inherit = 'ab_inventory_header'

    pending_batch_status = fields.Selection(
        [('empty', 'No stock pending'), ('pending', 'Stock pending'), ('review', 'Review needed')],
        compute='_compute_pending_batch_status', search='_search_pending_batch_status',
    )

    def _compute_pending_batch_status(self):
        statuses = self.pending_batch_statuses()
        for header in self:
            header.pending_batch_status = statuses.get(header.id, 'empty')

    def _batch_stage_domain(self):
        return (
            fields.Domain('source_id', '!=', False)
            & fields.Domain('model_ref', '!=', 'ab_transfer_line')
            & fields.Domain('status', 'in', ('pending_main', 'pending_store'))
        )

    def _batch_stage_movements(self):
        return self.env['ab_inventory'].search(
            self._batch_stage_domain() & fields.Domain('header_id', 'in', self.ids)
        )

    def _search_pending_batch_status(self, operator, value):
        if operator not in ('in', 'not in'):
            return NotImplemented

        codes = {'empty': 0, 'pending': 1, 'review': 2}
        requested = {status for status in value if status in codes}
        if operator == 'not in':
            requested = codes.keys() - requested
        if not requested:
            return fields.Domain.FALSE
        if len(requested) == len(codes):
            return fields.Domain.TRUE

        # A pending status requires a positive movement with a usable conversion.
        inventory = self.env['ab_inventory']
        valid_credits = self._batch_stage_domain() & fields.Domain('qty', '>', 0)
        for field in ('basis_box_factor', 'basis_physical_per_box', 'basis_unit_factor'):
            valid_credits &= fields.Domain(f'source_id.{field}', '>', 0)
        candidate_limit = 1001
        candidates = inventory.search_fetch(valid_credits, ['header_id'], limit=candidate_limit)
        pending = None
        if len(candidates) < candidate_limit:
            possible = self.browse(candidates.mapped('header_id'))._filtered_access('read').exists()
            pending = [header_id for header_id, status in possible.pending_batch_statuses().items()
                       if status == 'pending']
            if requested == {'pending'}:
                return fields.Domain('id', 'in', pending)
            if requested == {'empty', 'review'}:
                return fields.Domain('id', 'not in', pending)

        # Reservation credits use FIFO reconciliation. Keep those headers on the
        # existing projection, while PostgreSQL filters ordinary headers in place.
        reservations = self.env['ab_inventory'].search_fetch(
            self._batch_stage_domain() & fields.Domain('header_ref', '=like', RESERVATION_PREFIX + '%'),
            ['header_id'],
        )
        exceptional = self.browse(reservations.mapped('header_id'))._filtered_access('read').exists()
        exceptions = exceptional.pending_batch_statuses()
        matching = [header_id for header_id, status in exceptions.items() if status in requested]
        wanted = tuple(codes[status] for status in sorted(requested))

        def to_sql(model, alias, query):
            status_alias = query.make_alias(alias, 'pending_batch_status')
            header_id = SQL.identifier(alias, 'id')
            query.add_join(
                'LEFT JOIN', status_alias, model._ordinary_pending_batch_status_sql(include_review=pending is None),
                SQL("%s = %s", SQL.identifier(status_alias, 'header_id'), header_id),
            )
            status = SQL.identifier(status_alias, 'status')
            if pending is not None:
                status = SQL("CASE WHEN %s = ANY(%s) THEN 1 WHEN %s IS NOT NULL THEN 2 END",
                             header_id, pending, status)
            ordinary = SQL("COALESCE(%s, 0) IN %s", status, wanted)
            if not exceptions:
                return ordinary
            return SQL(
                "CASE WHEN %s IN %s THEN %s = ANY(%s) ELSE %s END",
                header_id, tuple(exceptions), header_id, matching, ordinary,
            )

        return fields.Domain.custom(to_sql=to_sql)

    @api.model
    @api.readonly
    def web_search_read(self, domain, specification, offset=0, limit=None, order=None, count_limit=None):
        if not any(leaf.field_expr == 'pending_batch_status' for leaf in fields.Domain(domain).iter_conditions()):
            return super().web_search_read(
                domain, specification, offset=offset, limit=limit, order=order, count_limit=count_limit,
            )

        # Collect the pager count with the same stock aggregation as the page.
        query = self._search(domain, offset=offset, limit=limit, order=order or self._order)
        found = self.env.execute_query(
            query.select(SQL.identifier(query.table, 'id'), SQL("COUNT(*) OVER ()"))
        )
        if not found:
            return {'length': 0, 'records': []}
        ids, _counts = zip(*found)
        current_length = offset + len(ids)
        total = found[0][1]
        if count_limit:
            total = max(current_length, min(total, count_limit))
        return {'length': total, 'records': self.browse(ids).web_read(specification)}

    def _ordinary_pending_batch_status_sql(self, *, include_review=True):
        """Project ordinary movements by header and batch for the inventory search."""
        inventory = self.env['ab_inventory']
        stage = fields.Domain('status', 'in', ('pending_main', 'pending_store'))

        def movement_sql(domain, *columns):
            query = inventory._search(domain)
            return query.select(*(SQL.identifier(query.table, column) for column in columns))

        movements = movement_sql(
            self._batch_stage_domain() & fields.Domain('qty', '!=', 0),
            'header_id', 'store_id', 'source_id', 'status', 'qty', 'model_ref',
        )
        origins = movement_sql(
            stage & fields.Domain('source_id', '!=', False) & fields.Domain('qty', '>', 0)
            & fields.Domain('header_ref', 'not like', RESERVATION_PREFIX + '%'),
            'header_id', 'store_id', 'source_id',
        )
        status_query = SQL("""
            SELECT balance.header_id, MAX(CASE
                WHEN balance.review OR LEAST(COALESCE(source.basis_box_factor, 0),
                    COALESCE(source.basis_physical_per_box, 0), COALESCE(source.basis_unit_factor, 0)) <= 0 THEN 2
                ELSE 1
            END) AS status
              FROM nonzero_balances AS balance
              JOIN ab_product_source AS source ON source.id = balance.source_id
             GROUP BY balance.header_id
        """) if include_review else SQL("SELECT DISTINCT header_id, 1 AS status FROM nonzero_balances")
        return SQL("""
            (WITH movements AS MATERIALIZED (%(movements)s),
            signed_batches AS (
                SELECT DISTINCT COALESCE(store_id, 0) AS store_id, source_id
                  FROM movements WHERE qty < 0
            ),
            legacy_by_header AS (
                SELECT notice.header_id, COALESCE(notice.store_id, 0) AS store_id, notice.source_id,
                       SUM(notice.qty) FILTER (WHERE notice.status = 'pending_main') AS main_qty,
                       SUM(notice.qty) FILTER (WHERE notice.status = 'pending_store') AS store_qty
                  FROM movements AS notice
                  JOIN ab_inventory_header AS header ON header.id = notice.header_id
                 WHERE notice.model_ref = 'ab_purchase_notice_line' AND notice.qty < 0
                   AND header.model_ref = 'ab_purchase_notice_header'
                 GROUP BY notice.header_id, COALESCE(notice.store_id, 0), notice.source_id
            ),
            legacy_by_batch AS (
                SELECT store_id, source_id, SUM(main_qty) AS main_qty, SUM(store_qty) AS store_qty
                  FROM legacy_by_header
                 GROUP BY store_id, source_id
            ),
            ownership AS (
                SELECT COALESCE(origin.store_id, 0) AS store_id, origin.source_id,
                       CASE WHEN COUNT(origin.header_id) = COUNT(*)
                                 AND MIN(origin.header_id) = MAX(origin.header_id)
                            THEN MIN(origin.header_id) END AS header_id
                  FROM (%(origins)s) AS origin
                  JOIN legacy_by_batch AS legacy ON legacy.source_id = origin.source_id
                       AND legacy.store_id = COALESCE(origin.store_id, 0)
                 GROUP BY COALESCE(origin.store_id, 0), origin.source_id
            ),
            batches AS (
                SELECT movement.header_id, signed.store_id, movement.source_id,
                       COALESCE(SUM(movement.qty) FILTER (WHERE movement.status = 'pending_main'), 0) AS main_qty,
                       COALESCE(SUM(movement.qty) FILTER (WHERE movement.status = 'pending_store'), 0) AS store_qty,
                       BOOL_OR(movement.status = 'pending_main' AND movement.qty > 0) AS main_positive,
                       BOOL_OR(movement.status = 'pending_store' AND movement.qty > 0) AS store_positive
                  FROM movements AS movement
                  JOIN signed_batches AS signed ON signed.source_id = movement.source_id
                       AND signed.store_id = COALESCE(movement.store_id, 0)
                 WHERE movement.header_id IS NOT NULL
                 GROUP BY movement.header_id, signed.store_id, movement.source_id
            ),
            balances AS (
                SELECT batch.header_id, batch.source_id,
                       batch.main_qty + CASE WHEN batch.main_positive AND owner.header_id = batch.header_id
                           THEN COALESCE(legacy.main_qty, 0) - COALESCE(own_legacy.main_qty, 0)
                           ELSE 0 END AS main_net,
                       batch.store_qty + CASE WHEN batch.store_positive AND owner.header_id = batch.header_id
                           THEN COALESCE(legacy.store_qty, 0) - COALESCE(own_legacy.store_qty, 0)
                           ELSE 0 END AS store_net,
                       owner.header_id IS DISTINCT FROM batch.header_id AND (
                           (batch.main_positive AND legacy.main_qty IS NOT NULL)
                           OR (batch.store_positive AND legacy.store_qty IS NOT NULL)
                       ) AS conflict
                  FROM batches AS batch
                  LEFT JOIN legacy_by_batch AS legacy ON legacy.source_id = batch.source_id
                       AND legacy.store_id = batch.store_id
                  LEFT JOIN legacy_by_header AS own_legacy ON own_legacy.source_id = batch.source_id
                       AND own_legacy.store_id = batch.store_id AND own_legacy.header_id = batch.header_id
                  LEFT JOIN ownership AS owner ON owner.source_id = batch.source_id
                       AND owner.store_id = batch.store_id
            ),
            nonzero_balances AS (
                SELECT balance.header_id, balance.source_id,
                       balance.main_net < 0 OR balance.store_net < 0 OR balance.conflict AS review
                  FROM balances AS balance
                 WHERE balance.main_net != 0 OR balance.store_net != 0 OR balance.conflict
                UNION ALL
                SELECT movement.header_id, movement.source_id, FALSE
                  FROM movements AS movement
                 WHERE movement.header_id IS NOT NULL AND movement.qty > 0
                   AND NOT EXISTS (
                       SELECT 1 FROM signed_batches AS signed
                        WHERE signed.source_id = movement.source_id
                          AND signed.store_id = COALESCE(movement.store_id, 0)
                   )
            )
            %(status_query)s)
            """, movements=movements, origins=origins, status_query=status_query)

    def _batch_stage_rows(self, selected=None, *, include_branch_receipt=True):
        self.ensure_one()
        inventory = self.env['ab_inventory']
        if selected is None:
            selected = self._batch_stage_movements()
        rows = {}
        for store, movements in selected.grouped('store_id').items():
            sources = movements.source_id
            by_source = movements.grouped('source_id')
            credits = inventory._pending_batch_credits(store, sources)
            legacy = inventory._legacy_batch_notice_debits(store, sources)
            normal_origins = inventory.search([
                ('store_id', '=', store.id), ('source_id', 'in', sources.ids),
                ('status', 'in', ('pending_main', 'pending_store')), ('qty', '>', 0),
                ('header_ref', 'not like', RESERVATION_PREFIX + '%'),
            ]).grouped('source_id')
            for source, batch in by_source.items():
                source_id = source.id
                reservation = batch.filtered(lambda move: (move.header_ref or '').startswith(RESERVATION_PREFIX))
                main_refs, store_refs = defaultdict(int), defaultdict(int)
                visible = set(reservation.ids)
                for move, qty in credits.get(source_id, []):
                    if move.id in visible:
                        main_refs[move.header_ref] += qty
                for move in reservation.filtered(lambda row: row.status == 'pending_store'):
                    store_refs[move.header_ref] += move.qty

                ordinary = batch - reservation
                normal_main = ordinary.filtered(lambda move: move.status == 'pending_main')
                normal_store = ordinary.filtered(lambda move: move.status == 'pending_store')
                historical = legacy.get(source_id, inventory)
                main_historical = historical.filtered(lambda move: move.status == 'pending_main')
                store_historical = historical.filtered(lambda move: move.status == 'pending_store')
                main_positive = normal_main.filtered(lambda move: move.qty > 0)
                store_positive = normal_store.filtered(lambda move: move.qty > 0)
                owned = normal_origins.get(source, inventory)
                is_unique = {move.header_id for move in owned} == {self.id}
                # An old notice can be staged with a normal receipt only
                # when its entire debit belongs to that one stock header.
                main_conflict = bool(main_positive and (
                    (any(move.status == 'pending_main' and move.qty > 0 for move in reservation)
                     and (main_historical or any(move.qty < 0 for move in normal_main)))
                    or (main_historical and not is_unique)
                ))
                store_conflict = bool(store_positive and store_historical and not is_unique)
                if main_positive and is_unique and not main_conflict:
                    normal_main |= main_historical
                if store_positive and is_unique:
                    normal_store |= store_historical
                if reservation and not main_positive:
                    # The signed debit is already reflected in the FIFO
                    # reservation projection. Leave its original audit row.
                    normal_main = inventory
                if reservation and not store_positive:
                    normal_store = inventory
                main_net = sum(normal_main.mapped('qty')) + sum(main_refs.values())
                store_net = sum(normal_store.mapped('qty')) + sum(store_refs.values())
                if (not main_net and not store_net and not main_conflict and not store_conflict
                        and not any(qty < 0 for qty in store_refs.values())):
                    continue
                primary = normal_store.filtered(lambda move: move.qty > 0 and move.model_ref == 'ab_purchase_line')
                # A released ordinary invoice keeps its existing Branch
                # receive action. Do not locally Save one and strand Branch.
                purchase = False
                if include_branch_receipt and primary and self.model_ref == 'ab_purchase_header':
                    purchase = self.env['ab_purchase_header'].sudo().browse(self.res_id)
                branch_receipt = bool(primary and purchase and purchase.status == 'pending' and
                                      self.env['ab_replica_db'].sudo().search_count([
                                          ('active', '=', True), ('receive_branch_sales', '=', True),
                                          ('sales_api_user_id', '!=', False), ('allowed_sales_store_ids', 'in', store.ids),
                                      ], limit=1))
                rows[(store.id, source_id)] = {
                    'store': store, 'source': source, 'selected': batch | historical,
                    'main': normal_main, 'at_store': normal_store,
                    'main_refs': dict(main_refs), 'store_refs': dict(store_refs),
                    'main_net': main_net, 'store_net': store_net,
                    'main_conflict': main_conflict or main_net < 0,
                    'store_conflict': store_conflict or store_net < 0 or any(qty < 0 for qty in store_refs.values()),
                    'branch_receipt': branch_receipt,
                }
        return rows

    def _batch_stage_stamp(self, row):
        values = [(move.id, move.qty, move.status, move.write_date.isoformat() if move.write_date else '')
                  for move in row['selected'].sorted('id')]
        values += [row['main_net'], row['store_net'], sorted(row['main_refs'].items()), sorted(row['store_refs'].items())]
        return sha256(json.dumps(values).encode()).hexdigest()

    def _batch_stage_roles(self):
        system = self.env.su or self.env.user.has_group('base.group_system')
        approve = system or self.env.user.has_group('ab_purchase.group_ab_purchase_approval')
        return system, approve

    def _batch_can_send(self, row, system, approve):
        return approve and (system or all(move.model_ref in ('ab_purchase_line', 'ab_purchase_notice_line')
                                          for move in row['main']))

    def pending_batch_statuses(self):
        headers = self.exists()
        headers.check_access('read')
        inventory = self.env['ab_inventory']
        movements_by_header = headers._batch_stage_movements().grouped('header_id')
        statuses = {}
        for header in headers:
            rows = header._batch_stage_rows(
                movements_by_header.get(header.id, inventory), include_branch_receipt=False,
            )
            status = 'pending' if rows else 'empty'
            for row in rows.values():
                source = row['source']
                if (row['main_conflict'] or row['store_conflict']
                        or min(source.basis_box_factor, source.basis_physical_per_box,
                               source.basis_unit_factor) <= 0):
                    status = 'review'
                    break
            statuses[header.id] = status
        return statuses

    def reservation_batch_balances(self):
        self.ensure_one()
        self.check_access('read')
        system, approve = self._batch_stage_roles()
        projection = self._batch_stage_rows()
        branch_ids = set(self.env['ab_sales_sync_request']._branch_pending_stores(
            self.env['ab_store'].browse(sorted({store_id for store_id, _ in projection})),
        ).ids)
        rows = []
        for (store_id, source_id), row in projection.items():
            source = row['source']
            rows.append(dict(
                store=store_id, store_name=row['store'].display_name, batch=source_id,
                product=source.product_id.display_name, uom=source.uom_id.display_name,
                main_qty=source._from_physical(row['main_net']),
                store_qty=source._from_physical(row['store_net']),
                can_send=bool(row['main_net'] > 0 and not row['main_conflict']
                              and self._batch_can_send(row, system, approve)),
                can_recall=bool(system and row['store_net'] > 0 and not row['store_conflict']),
                can_save=bool(system and row['store_net'] > 0 and not row['store_conflict']
                              and store_id not in branch_ids and not row['branch_receipt']),
                branch_receipt=(store_id in branch_ids or row['branch_receipt']) and row['store_net'] > 0,
                review=row['main_conflict'] or row['store_conflict'],
                stamp=self._batch_stage_stamp(row),
            ))
        return dict(rows=sorted(rows, key=lambda row: (row['store'], row['product'], row['batch'])))

    def move_pending_batches(self, action, selections):
        self.ensure_one()
        self.check_access('read')
        if action not in _BATCH_STAGES or not isinstance(selections, list) or not selections:
            raise _invalid()
        system, approve = self._batch_stage_roles()
        if (action == 'to_store' and not approve) or (action != 'to_store' and not system):
            raise AccessError(_('You are not allowed to move these pending batch balances.'))
        requested = {}
        for item in selections:
            if not isinstance(item, dict) or set(item) != {'store', 'batch', 'stamp'}:
                raise _invalid()
            key = (_int(item['store']), _int(item['batch']))
            if key in requested or not isinstance(item['stamp'], str) or len(item['stamp']) != 64:
                raise _invalid()
            requested[key] = item['stamp']
        rows = self._batch_stage_rows()
        if not requested.keys() <= rows.keys():
            raise ValidationError(_('The pending quantity changed. Refresh the batch balances and try again.'))
        stores = self.env['ab_store'].browse(sorted({store for store, _ in requested}))
        stores.check_access('read')
        if action == 'save' and self.env['ab_sales_sync_request']._branch_pending_stores(stores):
            raise AccessError(_('Confirm Branch stock in the destination store.'))
        for store in stores.sudo():
            store._advance_sales_stock_revision()
        source_model = self.env['ab_product_source']
        self.env['ab_purchase_notice_header']._lock_submission_rows(source_model.sudo().browse(sorted({
            source for _, source in requested
        })))
        # Existing purchase receipt confirmation locks the positive moves.
        # Lock the same records before changing their signed batch state.
        moves = self.env['ab_inventory']
        for key in requested:
            moves |= rows[key]['selected']
        moves.lock_for_update(allow_referencing=True)
        moves.invalidate_recordset()
        rows = self._batch_stage_rows()
        origin, target = _BATCH_STAGES[action]
        receiver = self.env['ab_sales_sync_request']
        ordinary = self.env['ab_inventory']
        postings = []
        for (store_id, batch_id), stamp in requested.items():
            row = rows.get((store_id, batch_id))
            if not row or self._batch_stage_stamp(row) != stamp:
                raise ValidationError(_('The pending quantity changed. Refresh the batch balances and try again.'))
            main = origin == 'pending_main'
            if (row['main_conflict' if main else 'store_conflict']
                    or row['main_net' if main else 'store_net'] <= 0):
                raise ValidationError(_('Review the pending batch before moving its balance.'))
            if main and not self._batch_can_send(row, system, approve):
                raise AccessError(_('You are not allowed to move these pending batch balances.'))
            if action == 'save' and row['branch_receipt']:
                raise ValidationError(_('Confirm the purchase receipt at Branch before saving this batch.'))
            ordinary |= row['main' if main else 'at_store']
            refs = row['main_refs' if main else 'store_refs']
            if refs:
                replica = receiver._transfer_enrollments(row['store'])
                prefix = f'{RESERVATION_PREFIX}{replica.id}/{store_id}/' if len(replica) == 1 else None
                if not prefix or any(not ref.startswith(prefix) for ref in refs):
                    raise AccessError(_('This reservation is not available to this store.'))
                if any(qty < 0 for qty in refs.values()):
                    raise _invalid()
                postings.extend(
                    dict(header_id=self.id, header_ref=ref, res_id=self.id, store_id=store_id, source_id=batch_id,
                         qty=qty * sign, status=status)
                    for ref, qty in refs.items() if qty for sign, status in ((-1, origin), (1, target))
                )
        if ordinary:
            ordinary.sudo().with_context(_pending_batch_stage=_BATCH_STAGE).write({'status': target})
        if postings:
            receiver._transfer_engine('ab_inventory').create(postings)
        return True

    def release_reservation_batch(self, store_id, batch_id, pieces, token):
        # Do not let an older open web page skip the new pending-store step.
        raise ValidationError(_('Refresh the inventory screen to use the batch actions.'))

    def btn_all_to_store(self):
        self.check_access('read')
        self._check_purchase_approval()
        for header in self:
            projection = header.reservation_batch_balances()['rows']
            if any(row['review'] or (row['main_qty'] > 0 and not row['can_send']) for row in projection):
                raise ValidationError(_('Review the pending batch before moving its balance.'))
            choices = [{key: row[key] for key in ('store', 'batch', 'stamp')} for row in projection if row['can_send']]
            if choices:
                header.move_pending_batches('to_store', choices)
        return True


class NetPurchaseHeader(models.Model):
    _inherit = 'ab_purchase_header'

    def btn_to_store(self):
        self._check_purchase_approval()
        self.check_access('write')
        stores = {purchase.id: purchase.store_id for purchase in self}
        headers = self.env['ab_inventory_header'].search([
            ('model_ref', '=', self._name), ('res_id', 'in', self.ids),
        ]).filtered(lambda header: not header.store_id or header.store_id == stores.get(header.res_id))
        if not headers:
            return super().btn_to_store()
        return headers.btn_all_to_store()


class NetPurchaseReceipt(models.Model):
    _inherit = 'ab_sales_sync_request'

    @api.model
    def _purchase_snapshot(self, purchase, moves):
        item, revision, released = super()._purchase_snapshot(purchase, moves)
        inventory = self.env['ab_inventory']
        debits = inventory.search([
            ('source_id', 'in', released.source_id.ids), ('store_id', '=', purchase.store_id.id),
            ('model_ref', '=', 'ab_purchase_notice_line'), ('qty', '<', 0), ('status', '=', 'pending_store'),
        ])
        if not debits:
            return item, revision, released
        by_source = debits.grouped('source_id')
        legacy = inventory._legacy_batch_notice_debits(purchase.store_id, released.source_id)
        by_line = {move.res_id: move for move in released}
        purchase_postings = released.source_id.sudo()._purchase_postings_by_source()
        all_paired = inventory.browse()
        notice_rows = self.env['ab_purchase_notice_line'].sudo().browse(debits.mapped('res_id')).exists()
        by_notice = {line.id: line for line in notice_rows}
        for row in item['lines']:
            move = by_line[row['line_ref']]
            paired = by_source.get(move.source_id, inventory).filtered(
                lambda debit: debit.header_id == move.header_id or debit in legacy.get(move.source_id.id, inventory),
            )
            if not paired:
                continue
            if paired & all_paired:
                raise _invalid()
            qty, bonus = row['qty'], row['bonus']
            for debit in paired:
                notice = by_notice.get(debit.res_id)
                if (not notice or notice.source_id != move.source_id
                        or notice._notice_stock_quantity(purchase_postings) != -debit.qty):
                    raise ValidationError(_('Review the purchase return quantities before receiving this batch.'))
                qty -= notice._notice_billed_quantity(purchase_postings)
                bonus -= notice.bonus
            pieces = row['pieces'] + sum(paired.mapped('qty'))
            if (qty < 0 or bonus < 0 or pieces <= 0 or
                    (move.source_id._posted_purchase_alias_paid_pieces(move.qty) is None
                     and move.source_id._to_physical(round(qty, 8) + bonus) != pieces)):
                raise ValidationError(_('Review the purchase return quantities before receiving this batch.'))
            row.update(qty=round(qty, 8), bonus=bonus, pieces=stock_piece_payload(pieces))
            all_paired |= paired
        if not all_paired:
            return item, revision, released
        revision = sha256(json.dumps(item, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        return item, revision, (released | all_paired).with_context(_pending_batch_stage=_BATCH_STAGE)
