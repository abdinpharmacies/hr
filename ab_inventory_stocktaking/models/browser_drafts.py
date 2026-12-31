from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError, UserError

from ..allocation import digest, number
from ..remote_protocol import identity, validate
from .stocktaking import engine


class BrowserStocktakingSession(models.Model):
    _inherit = 'ab_stocktaking_session'

    @api.model
    def _browser_groups(self, store, issues=None, products=None, group_keys=None):
        if products is not None and not products:
            return []
        temporary = self.env['ab_stocktaking_document'].new(dict(
            session_id=self.new(dict(store_id=store.id, company_id=store.company_id.id))))
        groups = temporary._catalog_groups(previous=self.env['ab_stocktaking_document'], issues=issues,
                                           products=products, group_keys=group_keys)
        products = self.env['ab_product'].browse(list({row['product_id'] for row in groups}))
        prices = temporary._price_groups(products)
        return [dict({key: value for key, value in row.items() if key != 'baseline'},
                     stock_revision=digest(row['baseline']), prices=prices.get(row['product_id'], []))
                for row in groups]

    @api.model
    def _browser_cached_totals(self, store, products):
        if not store or not products:
            return {}
        products.check_access('read')
        totals = {}
        product_ids = products.ids
        for offset in range(0, len(product_ids), 200):
            try:
                totals.update(self.env['ab_sales_pos_api'].pos_local_store_totals(product_ids[offset:offset + 200], store.id))
            except (AccessError, UserError):
                break
        result = {}
        for product in products:
            balance = totals.get(product.id)
            factor = product.uom_id.factor
            reference = (balance * factor if balance is not None
                and isfinite(balance) and isfinite(factor) and factor > 0 else None)
            result[product.id] = reference if reference is not None and isfinite(reference) else None
        return result

    @api.model
    def _browser_products(self, groups, store=None, products=None, totals=True):
        if products is None:
            products = self.env['ab_product'].browse(list({row['product_id'] for row in groups}))
        products.check_access('read')
        available = products.fields_get(attributes=['type', 'string', 'selection'])
        wanted = ['id', 'name', 'code', 'default_price', 'is_medicine', 'is_priced', 'location',
                  'company_id', 'origin_id', 'origin', 'groups_ids', 'scientific_groups_ids',
                  'tag_ids', 'uom_id', 'uom_category_id']
        names = [name for name in wanted if name in available]
        rows = products.read(names)
        balances = self._browser_cached_totals(store, products) if totals else {}
        factors = {product.id: product.uom_id.factor for product in products}
        for row in rows:
            row['cached_reference_balance'] = balances.get(row['id'])
            row['cached_uom_factor'] = factors[row['id']]
        metadata = {name: dict(type=available[name]['type'], label=available[name]['string'],
                               values=[list(item) for item in available[name].get('selection') or []]) for name in names if name != 'id'}
        for name in names:
            field = products._fields[name]
            if field.type == 'many2one':
                metadata[name]['values'] = [list(item) for item in sorted({tuple(row[name]) for row in rows if row[name]})]
                for row in rows:
                    row[name] = row[name][0] if row[name] else False
            elif field.type == 'many2many':
                related = self.env[field.comodel_name].browse(list({item for row in rows for item in row[name]}))
                try:
                    related.check_access('read')
                    metadata[name]['values'] = [[item.id, item.display_name] for item in related]
                except AccessError:
                    metadata.pop(name, None)
                    for row in rows:
                        row.pop(name, None)
        by_product = {product.id: product.barcode_ids.mapped('name') for product in products}
        temporary = self.env['ab_product_barcode_temp']
        try:
            temporary.check_access('read')
            for barcode in temporary.search(fields.Domain('product_ids', 'in', products.ids)):
                for product in barcode.product_ids & products:
                    by_product[product.id].append(barcode.name)
        except AccessError:
            pass
        for group in groups:
            group['barcodes'] = by_product[group['product_id']]
        return rows, metadata

    @api.model
    def _browser_barcode_products(self, groups, store=None):
        products = self.env['ab_product'].search(fields.Domain(
            'id', 'not in', list({row['product_id'] for row in groups})))
        rows = products.read(['name', 'code', 'barcode_ids'])
        barcodes = products.barcode_ids.read(['name'])
        names = {row['id']: row['name'] for row in barcodes}
        by_product = {row['id']: [names[item] for item in row['barcode_ids'] if names.get(item)] for row in rows}
        temporary = self.env['ab_product_barcode_temp']
        try:
            temporary.check_access('read')
            for barcode in temporary.search(fields.Domain('product_ids', 'in', products.ids)):
                for product in barcode.product_ids & products:
                    by_product[product.id].append(barcode.name)
        except AccessError:
            pass
        barcoded = products.browse([row['id'] for row in rows if by_product[row['id']]])
        totals = self._browser_cached_totals(store, barcoded)
        factors = {product.id: product.uom_id.factor for product in barcoded}
        return [dict(id=row['id'], name=row['name'], code=row['code'], barcodes=list(set(by_product[row['id']])),
                     cached_reference_balance=totals.get(row['id']), uom_factor=factors[row['id']])
                for row in rows if by_product[row['id']]]

    @api.model
    def _browser_scope_packet(self, store):
        return dict(partial=True, owner_uuid=self.env['ir.config_parameter'].sudo().get_param('database.uuid'),
                    store_id=store.id, store_code=store.code, company_id=store.company_id.id,
                    sessions=[], groups=[], issues=[], products=[], product_fields={}, barcode_products=[],
                    loaded_at=fields.Datetime.to_string(fields.Datetime.now()))

    @api.model
    @api.readonly
    def browser_open(self, store_id):
        store = self._store(store_id, posting=True)
        result = self._browser_scope_packet(store)
        _products, metadata = self._browser_products([], store, totals=False)
        result.update(product_fields=metadata,
                      pending_browser=self.env['ab_stocktaking_remote_operation']._browser_pending(store.id))
        return result

    @api.model
    @api.readonly
    def browser_catalog(self, store_id, query='', offset=0, limit=24, barcode=False, domain=None, in_stock=False,
                        product_ids=None):
        store = self._store(store_id, posting=True)
        if (not isinstance(query, str) or len(query) > 200 or type(offset) is not int or not 0 <= offset <= 20000
                or type(limit) is not int or not 1 <= limit <= 24 or type(barcode) is not bool
                or type(in_stock) is not bool or not isinstance(domain, (list, type(None)))):
            raise ValidationError(_('Invalid product search.'))
        result = self._browser_scope_packet(store)
        query = query.strip()
        if product_ids is not None and (not isinstance(product_ids, list) or not 0 < len(product_ids) <= 24
                or any(type(item) is not int or not 0 < item < 2**31 for item in product_ids) or offset):
            raise ValidationError(_('Invalid product search.'))
        if not query and product_ids is None:
            return dict(result, more=False, product_ids=[], next_offset=0)
        products = self.env['ab_product']
        _products, available = self._browser_products([], store, totals=False)
        allowed = set(available)
        extra = fields.Domain.TRUE
        for row in domain or []:
            if (not isinstance(row, (list, tuple)) or len(row) != 3 or not isinstance(row[0], str)
                    or row[0] not in allowed or row[1] not in ('=', '!=', 'in', 'not in', '>=', '<=', 'ilike')):
                raise ValidationError(_('Invalid product search.'))
            try:
                extra &= fields.Domain(*row)
            except (TypeError, ValueError):
                raise ValidationError(_('Invalid product search.')) from None
        base = fields.Domain('active', '=', True)
        if barcode:
            matches = fields.Domain('barcode_ids.name', '=', query) | fields.Domain('code', '=', query)
            try:
                temporary = self.env['ab_product_barcode_temp']
                temporary.check_access('read')
                matches |= fields.Domain('id', 'in', temporary.search(fields.Domain('name', '=', query)).product_ids.ids)
            except AccessError:
                pass
        else:
            matches = (fields.Domain('name', 'ilike', query) | fields.Domain('code', '=', query)
                       | fields.Domain('barcode_ids.name', '=', query))
        if product_ids is not None:
            candidates = products.browse(list(dict.fromkeys(product_ids))).exists()
            candidates.check_access('read')
            if set(candidates.ids) != set(product_ids):
                raise AccessError(_('Select authorized products for this counting document.'))
        else:
            selected = base & matches & (fields.Domain.TRUE if barcode else extra)
            exact = products.search(selected & fields.Domain('code', '=', query), limit=1) if not barcode else products.browse()
            candidates = exact if offset == 0 else products.browse()
            candidates |= products.search(selected & fields.Domain('id', 'not in', exact.ids),
                                          offset=max(0, offset - len(exact)), limit=limit + 1 - len(candidates), order='id')
        more = len(candidates) > limit
        candidates = candidates[:limit]
        issues = []
        groups = self._browser_groups(store, issues, candidates)
        rows, metadata = self._browser_products(groups, store, candidates, totals=False)
        with_groups = {row['product_id'] for row in groups}
        catalog = [dict(id=product.id, name=product.display_name, code=product.code,
                        barcodes=product.barcode_ids.mapped('name') + ([query] if barcode else []),
                        cached_reference_balance=None, uom_factor=product.uom_id.factor)
                   for product in candidates if barcode and product.id not in with_groups]
        result.update(groups=groups, issues=issues, products=rows, product_fields=metadata,
                      barcode_products=catalog, product_ids=candidates.ids, more=more,
                      next_offset=offset + len(candidates))
        return result

    @api.model
    @api.readonly
    def browser_documents(self, store_id, query='', state='all', offset=0):
        store = self._store(store_id, posting=True)
        if (not isinstance(query, str) or len(query) > 200 or state not in ('all', 'draft', 'ready', 'posted')
                or type(offset) is not int or not 0 <= offset <= 20000):
            raise ValidationError(_('Invalid product search.'))
        domain = fields.Domain('store_id', '=', store.id)
        if state != 'all':
            domain &= fields.Domain('state', '=', state)
        if query.strip():
            domain &= (fields.Domain('name', 'ilike', query.strip())
                       | fields.Domain('session_id.name', 'ilike', query.strip())
                       | fields.Domain('line_ids.product_id.name', 'ilike', query.strip())
                       | fields.Domain('line_ids.product_id.code', '=', query.strip()))
        documents = self.env['ab_stocktaking_document'].search(domain, order='id desc', offset=offset, limit=21)
        more = len(documents) > 20
        documents = documents[:20]
        lines = self.env['ab_stocktaking_line']
        scoped = fields.Domain('document_id', 'in', documents.ids)
        totals = {doc.id: count for doc, count in lines._read_group(scoped, ['document_id'], ['__count'])}
        counted = {doc.id: count for doc, count in lines._read_group(
            scoped & fields.Domain('is_counted', '=', True), ['document_id'], ['__count'])}
        return dict(items=[dict(id=doc.id, session_id=doc.session_id.id, session=doc.session_id.name,
                                name=doc.name, state=doc.state, sync_state=doc.sync_state,
                                groups=totals.get(doc.id, 0), counted=counted.get(doc.id, 0)) for doc in documents],
                    more=more, next_offset=offset + len(documents))

    @api.model
    @api.readonly
    def browser_document(self, store_id, document_id):
        store = self._store(store_id, posting=True)
        if type(document_id) is not int or document_id <= 0:
            raise ValidationError(_('Invalid local counting document.'))
        document = self.env['ab_stocktaking_document'].browse(document_id).exists()
        document.check_access('read')
        if len(document) != 1 or document.store_id != store:
            raise AccessError(_('Select an authorized counting document.'))
        documents = (document | document.session_id.document_ids.filtered(lambda row: row.state == 'ready')).sorted('id')
        documents.check_access('read')
        products = documents.line_ids.product_id
        products.check_access('read')
        issues = []
        groups = self._browser_groups(store, issues, products)
        by_key = {row['key']: row for row in groups}
        values = []
        for selected in documents:
            value = selected._payload(include_prices=False)
            for line in value['lines']:
                group = by_key.get(line['key'], {})
                line['stock_revision'] = group.get('stock_revision')
                line['prices'] = group.get('prices', [])
            values.append(value)
        result = self._browser_scope_packet(store)
        rows, metadata = self._browser_products(groups, store, products, totals=False)
        result.update(groups=groups, issues=issues, products=rows, product_fields=metadata,
                      product_ids=products.ids, sessions=[dict(id=document.session_id.id,
                          name=document.session_id.name, revision=document.session_id._remote_revision(), documents=values)])
        return result

    @api.model
    @api.readonly
    def browser_snapshot(self, store_id):
        store = self._store(store_id, posting=True)
        sessions = self.search(fields.Domain('store_id', '=', store.id), order='id desc', limit=100)
        issues = []
        groups = self._browser_groups(store, issues)
        self.env['ab_product'].browse(list({row['product_id'] for row in issues})).check_access('read')
        products, product_fields = self._browser_products(groups, store)
        by_key = {row['key']: row for row in groups}
        by_product = {row['product_id']: row['prices'] for row in groups}
        values = []
        for session in sessions.sorted('id'):
            documents = []
            for document in session.document_ids.sorted('id'):
                value = document._payload(include_prices=False)
                for line in value['lines']:
                    line['stock_revision'] = by_key.get(line['key'], {}).get('stock_revision')
                    line['prices'] = by_product.get(line['product_id'], [])
                documents.append(value)
            values.append(dict(id=session.id, name=session.name, revision=session._remote_revision(), documents=documents))
        pending = self.env['ab_stocktaking_remote_operation']._browser_pending(store.id)
        return dict(pending_browser=pending, owner_uuid=self.env['ir.config_parameter'].sudo().get_param('database.uuid'),
                    store_id=store.id, store_code=store.code, company_id=store.company_id.id,
                    sessions=values, groups=groups, issues=issues, products=products, product_fields=product_fields,
                    barcode_products=self._browser_barcode_products([*groups, *issues], store), loaded_at=fields.Datetime.to_string(fields.Datetime.now()))

    @api.model
    def _browser_submission_snapshot(self, store, documents, products, group_keys):
        issues = []
        groups = self._browser_groups(store, issues, products, group_keys)
        by_key = {row['key']: row for row in groups}
        by_product = {row['product_id']: row['prices'] for row in groups}
        sessions = []
        for session in documents.session_id.sorted('id'):
            values = []
            for document in documents.filtered(lambda row: row.session_id == session).sorted('id'):
                value = document._payload(include_prices=False)
                for line in value['lines']:
                    line['stock_revision'] = by_key.get(line['key'], {}).get('stock_revision')
                    line['prices'] = by_product.get(line['product_id'], [])
                values.append(value)
            sessions.append(dict(id=session.id, name=session.name, revision=session._remote_revision(), documents=values))
        rows, metadata = self._browser_products(groups, store, products, totals=False)
        result = self._browser_scope_packet(store)
        result.update(groups=groups, issues=issues, products=rows, product_fields=metadata,
                      product_ids=products.ids, group_keys=sorted(group_keys), sessions=sessions)
        return result

    @api.model
    def _apply_browser(self, store_id, payload):
        try:
            validate('commit_browser', payload)
        except (ValueError, TypeError, KeyError):
            raise ValidationError(_('Invalid local stocktaking submission.')) from None
        store = self._store(store_id, posting=True)
        if (payload['owner_uuid'] != self.env['ir.config_parameter'].sudo().get_param('database.uuid')
                or payload['store_code'] != store.code or payload['company_id'] != store.company_id.id):
            raise AccessError(_('The stocktaking owner changed. Reopen the workspace before submitting.'))
        submitted_lines = [line for packet in payload['sessions'] for document in packet['documents']
                           for line in document['lines']]
        product_ids = {line['product_id'] for line in submitted_lines}
        products = self.env['ab_product'].browse(sorted(product_ids)).exists()
        products.check_access('read')
        if set(products.ids) != product_ids:
            raise AccessError(_('Select authorized products for this counting document.'))
        group_keys = {line['key'] for line in submitted_lines}
        store._sales_ledger_lock()
        groups = {row['key']: row for row in self._browser_groups(
            store, issues=[], products=products, group_keys=group_keys)}
        documents, mapping = self.env['ab_stocktaking_document'], []
        with self.env.cr.savepoint():
            for packet in payload['sessions']:
                session = self.browse(packet['server_id']).exists() if packet['server_id'] else self.browse()
                if packet['server_id']:
                    session.check_access('read')
                    if len(session) != 1 or session.store_id != store:
                        raise AccessError(_('Select an authorized store.'))
                    if session._remote_revision() != packet['revision']:
                        raise ValidationError(_('The counting session changed. Reopen the workspace before submitting.'))
                else:
                    session = engine(self).create(dict(name=fields.Datetime.to_string(fields.Datetime.now()),
                                                      store_id=store.id, company_id=store.company_id.id)).with_user(self.env.user)
                for draft in packet['documents']:
                    document = self.env['ab_stocktaking_document'].browse(draft['server_id']).exists() if draft['server_id'] else self.env['ab_stocktaking_document']
                    if draft['server_id']:
                        document.check_access('read')
                        if (len(document) != 1 or document.session_id != session
                                or document.name != draft['identity']
                                or document.correction_id.id != draft['correction_id']):
                            raise AccessError(_('Select an authorized counting document.'))
                        if document._payload(include_prices=False)['revision'] != draft['revision'] or document.state == 'posted':
                            raise ValidationError(_('The counting document changed. Reopen the workspace before submitting.'))
                    else:
                        if self.env['ab_stocktaking_document'].sudo().search_count(fields.Domain('name', '=', draft['identity'])):
                            raise ValidationError(_('This local document identity has already been used. Retry its original request.'))
                        correction = self.env['ab_stocktaking_document'].browse(draft['correction_id']).exists() if draft['correction_id'] else self.env['ab_stocktaking_document']
                        if draft['correction_id']:
                            correction.check_access('read')
                            if len(correction) != 1 or correction.store_id != store or correction.state != 'posted':
                                raise AccessError(_('Select a posted document from this store.'))
                        document = engine(self.env['ab_stocktaking_document']).create(dict(
                            session_id=session.id, name=draft['identity'], correction_id=correction.id)).with_user(self.env.user)
                    for row in draft['lines']:
                        group = groups.get(row['key'])
                        if (not group or group['product_id'] != row['product_id']
                                or group['stock_revision'] != row['stock_revision']):
                            raise ValidationError(_('Stock changed since the local draft was prepared. Reopen the workspace, then recount the affected groups.'))
                    known = {line.group_key: line for line in document.line_ids}
                    unchanged_ready = (document.state == 'ready' and draft['state'] == 'ready'
                        and len(document.line_ids) == len(draft['lines'])
                        and all(row['key'] in known and known[row['key']].product_id.id == row['product_id']
                                and known[row['key']].is_counted
                                and number(known[row['key']].counted) == number(row['counted'])
                                and number(known[row['key']].expected) == number(row['expected'])
                                for row in draft['lines']))
                    if document.state == 'ready' and not unchanged_ready:
                        document.reopen_for_recount()
                    if not unchanged_ready:
                        by_key = {line.group_key: line for line in document.line_ids}
                        if set(by_key) - {row['key'] for row in draft['lines']}:
                            raise ValidationError(_('A stored draft cannot drop its existing stock groups.'))
                        additions = [row for row in draft['lines'] if row['key'] not in by_key]
                        if additions:
                            addition_products = products.browse(sorted({row['product_id'] for row in additions}))
                            catalog = {row['key']: row for row in document._catalog_groups(
                                issues=[], products=addition_products, group_keys={row['key'] for row in additions})}
                            values = []
                            for row in additions:
                                group = catalog.get(row['key'])
                                if not group or group['product_id'] != row['product_id']:
                                    raise ValidationError(_('No verified eligible batch exists; review this group.'))
                                values.append(dict(document_id=document.id, product_id=row['product_id'], group_key=row['key'],
                                                   price=group['price'], expiry=group['expiry'], expected=group['expected'], baseline=group['baseline']))
                            engine(self.env['ab_stocktaking_line']).create(values)
                            by_key = {line.group_key: line for line in document.line_ids}
                        counts = []
                        added_keys = {row['key'] for row in additions}
                        for row in draft['lines']:
                            line = by_key[row['key']]
                            if row['recount'] and row['key'] not in added_keys:
                                document.recount_group(line.id)
                            if number(line.expected) != number(row['expected']):
                                raise ValidationError(_('The projected stock changed. Reopen and recount this document.'))
                            counts.append(dict(id=line.id, counted=row['counted']))
                        document.save_draft(counts)
                        if draft['state'] == 'ready':
                            document.mark_ready()
                    documents |= document
                    mapping.append(dict(session_key=packet['key'], identity=draft['identity'], document_id=document.id, session_id=session.id))
            if payload['post']:
                for document in documents.sorted('id'):
                    document.save_to_store()
            return dict(mapping=mapping, snapshot=self._browser_submission_snapshot(store, documents, products, group_keys))


class BrowserStocktakingOperation(models.Model):
    _inherit = 'ab_stocktaking_remote_operation'

    @api.model
    def _browser_pending(self, store_id):
        self.env['ab_stocktaking_session']._store(store_id)
        source_uuid = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        records = engine(self).search(fields.Domain('direction', '=', 'in') & fields.Domain('source_uuid', '=', source_uuid)
            & fields.Domain('actor_id', '=', self.env.uid) & fields.Domain('store_id', '=', store_id)
            & fields.Domain('action', '=', 'commit_browser') & fields.Domain('state', '=', 'done')
            & fields.Domain('acknowledged_at', '=', False), order='id')
        record = records.filtered(lambda row: set(row.envelope) == {'owner_uuid', 'store_code', 'company_id', 'post', 'sessions'})[:1]
        return dict(identity=record.name, payload=record.envelope, post=record.envelope['post']) if record else False

    @api.model
    def acknowledge_browser(self, store_id, request_identity):
        self.env['ab_stocktaking_session']._store(store_id)
        try:
            identity(request_identity)
        except (ValueError, TypeError):
            raise AccessError(_('Select your original local stocktaking request.')) from None
        source_uuid = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        record = engine(self).search(fields.Domain('direction', '=', 'in') & fields.Domain('source_uuid', '=', source_uuid)
            & fields.Domain('name', '=', request_identity), limit=1)
        if (not record or record.actor_id.id != self.env.uid or record.store_id.id != store_id
                or record.action != 'commit_browser' or record.state not in ('done', 'rejected')
                or set(record.envelope) != {'owner_uuid', 'store_code', 'company_id', 'post', 'sessions'}):
            raise AccessError(_('Select your original local stocktaking request.'))
        record.lock_for_update()
        record.invalidate_recordset(['acknowledged_at'])
        if not record.acknowledged_at:
            record.write(dict(acknowledged_at=fields.Datetime.now()))
        return True

    @api.model
    def commit_browser(self, store_id, payload, request_identity):
        self.env['ab_stocktaking_session']._store(store_id)
        try:
            identity(request_identity)
            fingerprint = validate('commit_browser', payload)
        except (ValueError, TypeError, KeyError):
            raise ValidationError(_('Invalid local stocktaking submission.')) from None
        self.env.user.lock_for_update()
        source_uuid = self.env['ir.config_parameter'].sudo().get_param('database.uuid')
        records = engine(self)
        existing = records.search(fields.Domain('direction', '=', 'in') & fields.Domain('source_uuid', '=', source_uuid)
                                  & fields.Domain('name', '=', request_identity), limit=1)
        if existing:
            if (existing.actor_id.id != self.env.uid or existing.store_id.id != store_id
                    or existing.action != 'commit_browser' or existing.fingerprint != fingerprint):
                raise ValidationError(_('The original local stocktaking request was changed.'))
            return existing.result
        pending = self._browser_pending(store_id)
        if pending:
            return dict(state='blocked', pending=pending)
        store = self.env['ab_stocktaking_session']._store(store_id, posting=True)
        serial = self.env['ab_sales_inventory']._offline_replica().db_serial
        with self.env.cr.savepoint():
            record = records.create(dict(name=request_identity, direction='in', source_uuid=source_uuid,
                source_serial=serial, target_serial=serial, store_id=store.id, actor_id=self.env.uid,
                origin_actor=self.env.uid, origin_actor_name=self.env.user.name, action='commit_browser',
                fingerprint=fingerprint, envelope=payload))
            try:
                with self.env.cr.savepoint():
                    value = self.env['ab_stocktaking_session']._apply_browser(store.id, payload)
            except UserError as error:
                result = dict(state='rejected', error=str(error), error_type=type(error).__name__)
                record.write(dict(state='rejected', result=result, error=str(error), finished_at=fields.Datetime.now()))
                return result
            result = dict(state='done', value=value)
            record.write(dict(state='done', result=result, finished_at=fields.Datetime.now(),
                              document_id=value['mapping'][-1]['document_id']))
            return result
