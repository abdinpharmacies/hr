import base64
import json
from hashlib import sha256
from contextvars import ContextVar
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ConcurrencyError, UserError, ValidationError
from psycopg2.errors import UniqueViolation
from odoo.tools import SQL

from .request_cache import request_cache
from .workspace import display_phone

_DERIVED = ContextVar('ab_chatter_derived', default=False)


def encode_cursor(value):
    return base64.urlsafe_b64encode(json.dumps(value, separators=(',', ':')).encode()).decode()


def decode_cursor(value):
    try:
        if not isinstance(value, str) or len(value) > 2048:
            raise ValueError()
        return json.loads(base64.b64decode(value, altchars=b'-_', validate=True))
    except (ValueError, TypeError, UnicodeError):
        raise ValidationError(_('Invalid conversation search.')) from None


class Summary(models.Model):
    _name = 'ab_crm_workspace_summary'
    _description = 'Chatter Read Summary'
    _order = 'activity_at desc, activity_id desc, group_key desc'

    group_key = fields.Char(required=True)
    conversation_id = fields.Many2one('ab_crm_conversation', required=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', required=True)
    branch_id = fields.Many2one('ab_crm_branch', required=True)
    account_id = fields.Many2one('ab_crm_messaging_account', required=True)
    provider = fields.Char(required=True)
    target = fields.Json()
    message_domain = fields.Json(required=True)
    activity_at = fields.Datetime(required=True)
    activity_id = fields.Integer(default=0)
    preview_id = fields.Many2one('ab_crm_message', ondelete='set null')
    closed = fields.Boolean()
    active = fields.Boolean(default=True)
    revision = fields.Integer(default=0)
    retention_floor = fields.Integer(default=0)
    _target_unique = models.Constraint('UNIQUE(group_key)', 'Invalid conversation search.')

    @api.model_create_multi
    def create(self, values_list):
        if not _DERIVED.get():
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        return super().create(values_list)

    def write(self, values):
        if not _DERIVED.get():
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        return super().write(values)

    def unlink(self):
        raise AccessError(_('Use the workspace to confirm customer identity.'))

    def _refresh(self, changed_ids=None, metadata=True, status_ids=None, activity=True):
        token = _DERIVED.set(True)
        try:
            self.flush_recordset()
            if self:
                self.env.cr.execute(SQL('SELECT id FROM ab_crm_workspace_summary WHERE id IN %s ORDER BY id FOR UPDATE', tuple(self.ids)))
                self.invalidate_recordset()
            for summary in self.sorted('id'):
                revision = summary.revision + 1
                values = {'revision': revision}
                if activity:
                    domain = fields.Domain(summary.message_domain)
                    messages = self.env['ab_crm_message'].sudo()
                    incoming = summary.conversation_id._read_index_activity_domain(summary) & fields.Domain('direction', '=', 'in') & fields.Domain('historical', '=', False)
                    incoming = summary.conversation_id._read_index_incoming_domain(incoming)
                    latest = messages._read_group(incoming, [], ['create_date:max', 'id:max'])[0]
                    preview = messages.search(summary.conversation_id._read_index_incoming_domain(domain), order='timeline_at desc, id desc', limit=1)
                    values.update(activity_at=latest[0] or '1970-01-01 00:00:00',
                                  activity_id=latest[1] or 0, preview_id=preview.id)
                summary.write(values)
                self.env['ab_crm_workspace_change'].sudo().create({
                    'summary_id': summary.id, 'revision': revision,
                    'company_id': summary.company_id.id, 'branch_id': summary.branch_id.id,
                    'message_ids': sorted(set(changed_ids or [])), 'status_ids': sorted(set(status_ids or [])), 'metadata': metadata})
        finally:
            _DERIVED.reset(token)

    @api.autovacuum
    def _expire_changes(self):
        changes = self.env['ab_crm_workspace_change'].sudo()
        cutoff = fields.Datetime.now() - timedelta(days=7)
        changes.flush_model()
        self.flush_model()
        self.env.cr.execute(SQL(
            'SELECT s.id FROM ab_crm_workspace_summary s WHERE EXISTS ('
            'SELECT 1 FROM ab_crm_workspace_change c WHERE c.summary_id = s.id '
            'AND c.revision = s.retention_floor + 1 AND c.create_date < %s) '
            'ORDER BY s.id LIMIT 100', cutoff))
        summaries = self.sudo().browse([row[0] for row in self.env.cr.fetchall()])
        token = _DERIVED.set(True)
        try:
            for summary in summaries:
                self.env.cr.execute(SQL('SELECT id FROM ab_crm_workspace_summary WHERE id = %s FOR UPDATE', summary.id))
                summary.invalidate_recordset()
                prefix = changes.search([
                    ('summary_id', '=', summary.id), ('revision', '>', summary.retention_floor)],
                    order='revision', limit=1000)
                floor = summary.retention_floor
                expired = changes.browse()
                for change in prefix:
                    if change.revision != floor + 1 or change.create_date >= cutoff:
                        break
                    expired |= change
                    floor = change.revision
                if expired:
                    expired.unlink()
                    summary.write({'retention_floor': floor})
            self.flush_model(['retention_floor'])
            self.env.cr.execute(SQL(
                'SELECT 1 FROM ab_crm_workspace_summary s WHERE EXISTS ('
                'SELECT 1 FROM ab_crm_workspace_change c WHERE c.summary_id = s.id '
                'AND c.revision = s.retention_floor + 1 AND c.create_date < %s) LIMIT 1', cutoff))
            if self.env.cr.fetchone():
                self.env.ref('ab_crm_sales_workspace.ir_cron_chatter_change_cleanup')._trigger()
        finally:
            _DERIVED.reset(token)


class Change(models.Model):
    _name = 'ab_crm_workspace_change'
    _description = 'Chatter Target Change'
    _order = 'revision, id'

    summary_id = fields.Many2one('ab_crm_workspace_summary', required=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', required=True)
    branch_id = fields.Many2one('ab_crm_branch', required=True)
    revision = fields.Integer(required=True)
    message_ids = fields.Json()
    status_ids = fields.Json()
    metadata = fields.Boolean()
    _revision_unique = models.Constraint('UNIQUE(summary_id, revision)', 'Invalid conversation search.')

    @api.model_create_multi
    def create(self, values_list):
        if not _DERIVED.get():
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        return super().create(values_list)

    def write(self, values):
        raise AccessError(_('Use the workspace to confirm customer identity.'))

    def unlink(self):
        if not _DERIVED.get():
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        return super().unlink()


class Conversation(models.Model):
    _inherit = 'ab_crm_conversation'

    def _read_index_descriptors(self):
        return [{'group_key': f'conversation:{record.id}', 'conversation_id': record.id,
                 'company_id': record.company_id.id, 'branch_id': record.branch_id.id,
                 'account_id': record.messaging_account_id.id, 'provider': record.channel_id.provider,
                 'target': False, 'closed': False, 'active': record.active,
                 'message_domain': [('conversation_id', '=', record.id)] + record._workspace_visible_domain()}
                for record in self if record.messaging_account_id]

    def _read_index_activity_domain(self, summary):
        return fields.Domain('conversation_id', '=', self.id)

    def _read_index_incoming_domain(self, domain):
        return domain

    def _queue_read_index(self, message_ids=None, metadata=True, status_only=False,
                          activity=True, target_keys=None, target_metadata=False):
        pending = self.env.cr.precommit.data.get('ab_chatter_read_index')
        if pending is None:
            pending = self.env.cr.precommit.data['ab_chatter_read_index'] = {}
            self.env.cr.precommit.add(self._flush_read_index)
        for record in self:
            entry = pending.setdefault(record.id, {'metadata': False, 'targets': {}})
            entry['metadata'] |= metadata
            for key in ([f'conversation:{record.id}'] if target_keys is None else target_keys):
                target = entry['targets'].setdefault(key, {'ids': set(), 'statuses': set(), 'activity': False, 'metadata': False})
                target['metadata'] |= target_metadata
                target['statuses' if status_only else 'ids'].update(message_ids or [])
                target['activity'] |= activity and not status_only

    def _flush_read_index(self):
        pending = self.env.cr.precommit.data.pop('ab_chatter_read_index', {})
        if not pending:
            return
        conversations = self.sudo().with_context(active_test=False).browse(sorted(pending)).exists()
        summaries = self.env['ab_crm_workspace_summary'].sudo().with_context(active_test=False)
        keys = {key for entry in pending.values() for key in entry['targets']}
        selected = summaries.search([('group_key', 'in', sorted(keys))])
        existing_keys = set(selected.mapped('group_key'))
        broad = conversations.filtered(lambda record: pending[record.id]['metadata'])
        rebuild = conversations.filtered(lambda record: record not in broad and (
            bool(set(pending[record.id]['targets']) - existing_keys)
            or any(target['metadata'] for target in pending[record.id]['targets'].values())))
        descriptors = broad._read_index_descriptors() if broad else []
        broad_keys = {values['group_key'] for values in descriptors}
        if rebuild:
            descriptors += [values for values in rebuild._read_index_descriptors()
                            if values['group_key'] in keys and values['group_key'] not in broad_keys]
        token = _DERIVED.set(True)
        try:
            rebuilt = summaries.browse()
            for values in sorted(descriptors, key=lambda item: item['group_key']):
                summary = summaries.search([('group_key', '=', values['group_key'])], limit=1)
                if not summary:
                    try:
                        with self.env.cr.savepoint():
                            summary = summaries.create(dict(values, activity_at='1970-01-01 00:00:00'))
                    except UniqueViolation:
                        raise ConcurrencyError('Concurrent chatter summary initialization') from None
                rebuilt |= summary
            selected |= rebuilt
            stale = summaries.search([('conversation_id', 'in', broad.ids),
                                      ('id', 'not in', rebuilt.ids), ('active', '=', True)]) if broad else summaries.browse()
            locked = selected | stale
            locked.flush_recordset()
            if locked:
                self.env.cr.execute(SQL('SELECT id FROM ab_crm_workspace_summary WHERE id IN %s ORDER BY id FOR UPDATE', tuple(locked.ids)))
                locked.invalidate_recordset()
            by_key = {item.group_key: item for item in selected}
            for values in descriptors:
                by_key[values['group_key']].write(values)
            by_target = {}
            for entry in pending.values():
                for key, change in entry['targets'].items():
                    target = by_target.setdefault(key, {'ids': set(), 'statuses': set(), 'activity': False})
                    target['ids'].update(change['ids'])
                    target['statuses'].update(change['statuses'])
                    target['activity'] |= change['activity']
            for summary in selected.sorted('id'):
                change = by_target.get(summary.group_key, {'ids': set(), 'statuses': set(), 'activity': False})
                metadata = summary in rebuilt
                summary._refresh(change['ids'], metadata, change['statuses'] - change['ids'],
                                 activity=metadata or change['activity'])
            stale.write({'active': False})
            stale._refresh(metadata=True)
        finally:
            _DERIVED.reset(token)

    def _backfill_read_index(self, after_id=0, limit=100, upper_id=None):
        if not self.env.su:
            raise AccessError(_('Use the workspace to confirm customer identity.'))
        if (type(after_id) is not int or after_id < 0 or type(limit) is not int or not 1 <= limit <= 100
                or (upper_id is not None and (type(upper_id) is not int or upper_id < after_id))):
            raise ValidationError(_('Invalid conversation search.'))
        model = self.with_context(active_test=False)
        if upper_id is None:
            upper_id = max(after_id, model.search([], order='id desc', limit=1).id or 0)
        records = model.search([('id', '>', after_id), ('id', '<=', upper_id)], order='id', limit=limit)
        records._queue_read_index()
        self._flush_read_index()
        after_id = max(records.ids, default=after_id)
        return {'after_id': after_id, 'upper_id': upper_id,
                'has_more': bool(model.search_count([('id', '>', after_id), ('id', '<=', upper_id)], limit=1))}

    def _read_index_enabled(self, provider, kind='read'):
        return self.env['ir.config_parameter'].sudo().get_param(
            f'ab_chatter.v2.{kind}.{self.env.company.id}.{provider}', '0') == '1'

    def _read_index_summary(self, target=None):
        scoped = self._workspace_updates_scope(target)
        scoped._workspace_scope()
        domain = [('conversation_id', '=', scoped.id), ('company_id', '=', scoped.company_id.id),
                  ('branch_id', '=', scoped.branch_id.id)]
        selected = scoped.env.context.get('ab_website_target') or False
        key = (f"website:{scoped.messaging_account_id.id}:{selected['kind']}:{selected['uuid']}"
               if selected else f'conversation:{scoped.id}')
        summary = self.env['ab_crm_workspace_summary'].search(domain + [('group_key', '=', key)], limit=1)
        return scoped, summary

    @api.model
    @request_cache
    def workspace_inbox_v2(self, query='', cursor=None, conversation_ids=None, offset=0, limit=50):
        session = self._workspace_actor()
        if limit != 50 or offset != 0:
            return self.workspace_customer_inbox(query=query, cursor=None, conversation_ids=conversation_ids, offset=offset, limit=limit)
        accounts = self.env['ab_crm_messaging_account'].search([
            ('company_id', '=', session.company_id.id),
            ('branch_id', 'in', self.env['ab_crm_chatter_api']._directory_branches(session).ids)])
        providers = accounts.mapped('provider')
        if not providers or not all(self._read_index_enabled(provider) for provider in providers):
            anchor = decode_cursor(cursor) if cursor else {}
            if not isinstance(anchor, dict):
                raise ValidationError(_('Invalid conversation search.'))
            if cursor and 'legacy' not in anchor:
                return {'items': [], 'has_more': False, 'resync_required': True, 'next_cursor': None}
            legacy_cursor = anchor.get('legacy')
            result = self.workspace_customer_inbox(query=query, cursor=legacy_cursor, conversation_ids=conversation_ids)
            result['next_cursor'] = encode_cursor({'legacy': result['next_cursor']}) if result['next_cursor'] else None
            return result
        domain = fields.Domain('conversation_id', 'any', self._workspace_inbox_domain(query))
        domain &= fields.Domain('conversation_id.channel_id.active', '=', True)
        domain &= fields.Domain('account_id', 'in', accounts.ids)
        if conversation_ids is not None:
            if not isinstance(conversation_ids, list) or len(conversation_ids) > 50 or any(type(i) is not int or i <= 0 for i in conversation_ids):
                raise ValidationError(_('Invalid conversation search.'))
            domain &= fields.Domain('conversation_id', 'in', conversation_ids)
        if cursor:
            anchor = decode_cursor(cursor)
            if not isinstance(anchor, dict) or anchor.get('query') != query or anchor.get('company') != session.company_id.id or not isinstance(anchor.get('key'), list) or len(anchor['key']) != 3:
                return {'items': [], 'has_more': False, 'resync_required': True, 'next_cursor': None}
            at, mid, key = anchor['key']
            if not isinstance(at, str) or type(mid) is not int or not isinstance(key, str):
                raise ValidationError(_('Invalid conversation search.'))
            domain &= (fields.Domain('activity_at', '<', at)
                       | (fields.Domain('activity_at', '=', at) & fields.Domain('activity_id', '<', mid))
                       | (fields.Domain('activity_at', '=', at) & fields.Domain('activity_id', '=', mid) & fields.Domain('group_key', '<', key)))
        eligible = self.env['ab_crm_workspace_summary']
        scan = domain
        while len(eligible) < 51:
            batch = self.env['ab_crm_workspace_summary'].search(scan, limit=51)
            if not batch:
                break
            allowed = self._read_index_eligible_summaries(batch)
            eligible |= allowed[:51 - len(eligible)]
            last = batch[-1]
            scan &= (fields.Domain('activity_at', '<', last.activity_at)
                     | (fields.Domain('activity_at', '=', last.activity_at) & fields.Domain('activity_id', '<', last.activity_id))
                     | (fields.Domain('activity_at', '=', last.activity_at) & fields.Domain('activity_id', '=', last.activity_id) & fields.Domain('group_key', '<', last.group_key)))
        page = eligible[:50]
        candidates = [{'id': item.conversation_id.id, 'group_key': item.group_key,
                       'activity_cursor': [fields.Datetime.to_string(item.activity_at), item.activity_id, item.group_key],
                       **({'website_target': item.target} if item.target else {})} for item in page]
        domains = self._read_index_unread_domains(page, session)
        queries = []
        for summary in page:
            unread_query = self.env['ab_crm_message']._search(domains[summary.id])
            queries.append(unread_query.select(SQL('%s AS summary_id', summary.id), SQL('COUNT(*) AS unread')))
        counts = dict(self.env.execute_query(SQL(' UNION ALL ').join(queries))) if queries else {}
        ordinary = page.filtered(lambda item: item.provider != 'website').conversation_id
        incoming = self.env['ab_crm_message']._read_group(
            fields.Domain('conversation_id', 'in', ordinary.ids) & fields.Domain('direction', '=', 'in')
            & fields.Domain('historical', '=', False) & fields.Domain(ordinary._workspace_visible_domain()),
            ['conversation_id'], ['__count']) if ordinary else []
        incoming_ids = {record.id for record, count in incoming}
        result = [summary.conversation_id._read_index_row(summary, counts.get(summary.id, 0),
                  summary.provider == 'website' or summary.conversation_id.id in incoming_ids) for summary in page]
        key = candidates[-1]['activity_cursor'] if candidates else None
        return {'items': result, 'has_more': len(eligible) > 50, 'next_offset': 50,
                'next_cursor': encode_cursor({'key': key, 'query': query, 'company': session.company_id.id}) if key else None}

    def _read_index_eligible_summaries(self, summaries):
        conversations = summaries.conversation_id
        try:
            conversations._authorize('read')
        except (AccessError, UserError):
            allowed = conversations.browse()
            for conversation in conversations:
                try:
                    conversation._authorize('read')
                except (AccessError, UserError):
                    continue
                allowed |= conversation
            conversations = allowed
        allowed = conversations.browse()
        for branch in conversations.branch_id:
            try:
                self._workspace_branch_scope(branch)
            except (AccessError, UserError):
                continue
            allowed |= conversations.filtered(lambda record: record.branch_id == branch)
        return summaries.filtered(lambda summary: summary.conversation_id in allowed)

    def _read_index_unread_domains(self, summaries, session):
        domain = summaries.conversation_id._workspace_unread_domain(session)
        return {summary.id: domain & fields.Domain(summary.message_domain) for summary in summaries}

    def _read_index_row(self, summary, unread, has_incoming):
        row = {'id': self.id, 'customer_id': self.customer_id.id, 'destination': self.external_key,
               'display_destination': self._display_destination(), 'name': self._customer_display_name(),
               'provider': summary.provider, 'channels': [summary.provider] if has_incoming else [],
               'preview': summary.preview_id.body or '', 'unread': unread, 'group_key': summary.group_key,
               'activity_cursor': [fields.Datetime.to_string(summary.activity_at), summary.activity_id, summary.group_key]}
        row['streams'] = [dict(row, account_id=summary.account_id.id, label=summary.account_id.name)]
        return row

    def _read_index_cursor(self, summary, session, dynamic=None):
        return encode_cursor({'v': 2, 'summary': summary.id, 'revision': summary.revision,
                              'company': session.company_id.id, 'user': self.env.uid,
                              'employee': session.employee_id.id, 'eligibility': self._read_index_eligibility(dynamic or {})})

    def _read_index_eligibility(self, dynamic):
        return sha256(json.dumps([dynamic.get('can_send'), dynamic.get('send_reason_code'),
                                  dynamic.get('send_reason')], ensure_ascii=True).encode()).hexdigest()

    def _read_index_visible_permissions(self, summary, visible_ids, dynamic):
        return []

    def _read_index_header(self, session, stores, code, reason):
        result = self._workspace_header(session, stores, code, reason)
        result.update(display_phone=display_phone(result['phone'] or self._verified_sender_phone(), self.company_id.country_id.code),
                      link_suggestions=[], link_review=False)
        return result

    @request_cache
    def workspace_send_reply_v2(self, body, attachments=None, reply_id=False):
        self._workspace_scope()
        if (not self._read_index_enabled(self.channel_id.provider)
                or not self._read_index_enabled(self.channel_id.provider, 'send')):
            return self.workspace_send_reply(body, attachments=attachments, reply_id=reply_id)
        queued = self.action_reply(body, attachments=attachments, reply_id=reply_id)
        ids = queued if isinstance(queued, list) else [queued]
        code, reason = self._reply_eligibility()
        messages = self.env['ab_crm_message'].search(self._workspace_updates_domain() & fields.Domain('id', 'in', ids))
        return {'message_ids': ids, 'acknowledged': True, 'detail': dict(self._read_index_dynamic(),
                messages=self.with_context(ab_chatter_v2_serialization=True)._workspace_serialize_messages(messages, code, reason))}

    def _read_index_unread(self, session):
        return self._workspace_unread_metadata(session)

    def _read_index_dynamic(self):
        session, stores = self._workspace_scope()
        code, reason = self._reply_eligibility()
        first, count = self._read_index_unread(session)
        return {'id': self.id, 'owned': True, 'can_send': not code,
                'send_reason_code': code or '', 'send_reason': reason or '',
                'sending_enabled': self.messaging_account_id.outgoing_enabled,
                'first_unread_message_id': first, 'unread_count': count}

    @request_cache
    def workspace_open_v2(self, target=None, combine=False):
        self.ensure_one()
        scoped, summary = self._read_index_summary(target)
        options = {'target': target, 'combine': combine} if scoped.channel_id.provider == 'website' else {}
        result = scoped.workspace_detail(**options)
        session, stores = scoped._workspace_scope()
        if type(combine) is not bool:
            raise ValidationError(_('Invalid conversation search.'))
        if summary and scoped._read_index_enabled(scoped.channel_id.provider):
            result['revision_cursor'] = scoped._read_index_cursor(summary, session, result)
            result['api_version'] = 2
        return result

    @request_cache
    def workspace_channel(self, conversation_id):
        result = super().workspace_channel(conversation_id)
        record = self.browse(result['id'])
        scoped, summary = record._read_index_summary(result.get('website_target'))
        if summary and scoped._read_index_enabled(scoped.channel_id.provider):
            session, stores = scoped._workspace_scope()
            result.update(api_version=2, revision_cursor=scoped._read_index_cursor(summary, session, result))
        return result

    @request_cache
    def workspace_history_v2(self, before_id, target=None, combine=False):
        scoped, summary = self._read_index_summary(target)
        if type(combine) is not bool or type(before_id) is not int or before_id <= 0:
            raise ValidationError(_('Invalid conversation search.'))
        if not scoped._read_index_enabled(scoped.channel_id.provider):
            options = {'target': target, 'combine': combine} if scoped.channel_id.provider == 'website' else {}
            return scoped.workspace_detail(before_id=before_id, **options)
        domain = fields.Domain(summary.message_domain) if summary else scoped._workspace_updates_domain()
        messages = self.env['ab_crm_message']
        anchor = messages.search(domain & fields.Domain('id', '=', before_id), limit=1)
        if not anchor:
            raise AccessError(_('Invalid conversation search.'))
        older = domain & (fields.Domain('timeline_at', '<', anchor.timeline_at)
                         | (fields.Domain('timeline_at', '=', anchor.timeline_at) & fields.Domain('id', '<', anchor.id)))
        page = messages.search(older, order='timeline_at desc, id desc', limit=51)
        code, reason = scoped._reply_eligibility()
        return dict(scoped._read_index_dynamic(),
                    messages=scoped.with_context(ab_chatter_v2_serialization=True)._workspace_serialize_messages(page[:50].sorted(lambda m: (m.timeline_at, m.id)), code, reason),
                    has_older=len(page) > 50)

    @request_cache
    def workspace_changes_v2(self, cursor=None, visible_ids=None, target=None, combine=False):
        if type(combine) is not bool or not isinstance(visible_ids, list) or len(visible_ids) > 50 or any(type(i) is not int or i <= 0 for i in visible_ids):
            raise ValidationError(_('Invalid conversation search.'))
        scoped, summary = self._read_index_summary(target)
        session, stores = scoped._workspace_scope()
        dynamic = scoped._read_index_dynamic()
        if not summary or not scoped._read_index_enabled(scoped.channel_id.provider):
            return dict(dynamic, resync_required=True, has_more=False)
        previous = decode_cursor(cursor) if cursor else {}
        permissions = scoped._read_index_visible_permissions(summary, visible_ids, dynamic)
        permission_digest = sha256(json.dumps(permissions, sort_keys=True).encode()).hexdigest()
        identity = {'v': 2, 'summary': summary.id, 'company': session.company_id.id,
                    'user': self.env.uid, 'employee': session.employee_id.id}
        revision = previous.get('revision') if isinstance(previous, dict) else None
        if (not isinstance(previous, dict) or any(previous.get(k) != v for k, v in identity.items())
                or type(revision) is not int or not summary.retention_floor <= revision <= summary.revision):
            return dict(dynamic, resync_required=True, has_more=False)
        changes = self.env['ab_crm_workspace_change'].search([
            ('summary_id', '=', summary.id), ('revision', '>', revision)], limit=51)
        if len(changes) > 50 or (revision < summary.revision and (not changes or [row.revision for row in changes] != list(range(revision + 1, summary.revision + 1)))):
            return dict(dynamic, resync_required=True, has_more=False)
        ids = set().union(*(set(change.message_ids or []) for change in changes)) if changes else set()
        eligibility_changed = (previous.get('eligibility') != scoped._read_index_eligibility(dynamic)
                               or any(changes.mapped('metadata')))
        if eligibility_changed:
            ids.update(visible_ids)
        status_ids = set().union(*(set(change.status_ids or []) for change in changes)) - ids if changes else set()
        if len(ids | status_ids) > 50:
            return dict(dynamic, resync_required=True, has_more=False)
        result = dict(dynamic, has_more=False, resync_required=False,
                      revision_cursor=scoped._read_index_cursor(summary, session, dynamic))
        next_cursor = decode_cursor(result['revision_cursor'])
        next_cursor['permissions'] = permission_digest
        result['revision_cursor'] = encode_cursor(next_cursor)
        if permissions and previous.get('permissions') != permission_digest:
            result['message_permissions'] = permissions
        if status_ids:
            statuses = self.env['ab_crm_message'].search(fields.Domain(summary.message_domain) & fields.Domain('id', 'in', list(status_ids)))
            result['status_changes'] = [dict(id=message.id, **message._display_status()) for message in statuses]
        if ids:
            domain = fields.Domain(summary.message_domain)
            messages = self.env['ab_crm_message'].search(domain & fields.Domain('id', 'in', list(ids)))
            code, reason = scoped._reply_eligibility()
            result['messages'] = scoped.with_context(ab_chatter_v2_serialization=True)._workspace_serialize_messages(messages.sorted(lambda m: (m.timeline_at, m.id)), code, reason)
            result['removed_ids'] = sorted(ids - set(messages.ids))
        if any(changes.mapped('metadata')):
            code, reason = scoped._reply_eligibility()
            result.update(scoped._read_index_header(session, stores, code, reason))
            result.update(dynamic)
        return result

    @api.model_create_multi
    def create(self, values_list):
        records = super().create(values_list)
        records._queue_read_index()
        return records

    def write(self, values):
        result = super().write(values)
        if values:
            self._queue_read_index()
        return result


class Message(models.Model):
    _inherit = 'ab_crm_message'

    def _read_index_target_keys(self):
        return {message.id: [f'conversation:{message.conversation_id.id}'] for message in self}

    def _queue_message_read_index(self, status_only=False, activity=False):
        for conversation in self.conversation_id:
            messages = self.filtered(lambda item: item.conversation_id == conversation)
            if status_only:
                affected = messages
            else:
                references = messages.mapped('reply_reference')
                originals = self.search([('conversation_id', '=', conversation.id),
                                         ('provider_reference', 'in', references)]) if references else self.browse()
                quoted = self.search([('conversation_id', '=', conversation.id),
                                      ('reply_reference', 'in', messages.mapped('provider_reference')),
                                      ('reply_reference', '!=', False)])
                affected = messages | originals | quoted
            targets = affected._read_index_target_keys()
            for message in affected:
                conversation._queue_read_index([message.id], metadata=False, status_only=status_only,
                                               activity=activity, target_keys=targets[message.id])

    @api.model_create_multi
    def create(self, values_list):
        records = super().create(values_list)
        records._queue_message_read_index(activity=True)
        return records

    def write(self, values):
        status_only = bool(values) and set(values) <= {'delivery_state'}
        activity = bool(set(values) & {'conversation_id', 'direction', 'historical', 'create_date',
                                     'timeline_at', 'original_timestamp', 'provider_reference', 'reaction', 'reply_reference',
                                     'website_order_id', 'website_session_id', 'website_closure_notice'})
        self._queue_message_read_index(status_only=status_only, activity=activity)
        result = super().write(values)
        self._queue_message_read_index(status_only=status_only, activity=activity)
        return result

    def unlink(self):
        self._queue_message_read_index(activity=True)
        return super().unlink()


class Operation(models.Model):
    _inherit = 'ab_crm_messaging_operation'

    @api.model_create_multi
    def create(self, values_list):
        records = super().create(values_list)
        records.message_id._queue_message_read_index(status_only=True)
        return records

    def write(self, values):
        result = super().write(values)
        self.message_id._queue_message_read_index(status_only=True)
        return result


class Media(models.Model):
    _inherit = 'ab_crm_message_media'

    @api.model_create_multi
    def create(self, values_list):
        records = super().create(values_list)
        records.message_id._queue_message_read_index()
        return records

    def write(self, values):
        self.message_id._queue_message_read_index()
        result = super().write(values)
        self.message_id._queue_message_read_index()
        self.message_id.conversation_id._invalidate_workspace()
        return result


class Account(models.Model):
    _inherit = 'ab_crm_messaging_account'

    def write(self, values):
        result = super().write(values)
        conversations = self.env['ab_crm_conversation'].sudo().search([('channel_id', 'in', self.channel_id.ids)])
        conversations._queue_read_index()
        conversations._invalidate_workspace('metadata')
        return result


class Customer(models.Model):
    _inherit = 'ab_crm_customer'

    def write(self, values):
        result = super().write(values)
        conversations = self.env['ab_crm_conversation'].sudo().search([('customer_id', 'in', self.ids)])
        conversations._queue_read_index()
        conversations._invalidate_workspace('contacts')
        return result


class Phone(models.Model):
    _inherit = 'ab_crm_contact_phone'

    @api.model_create_multi
    def create(self, values_list):
        records = super().create(values_list)
        conversations = self.env['ab_crm_conversation'].sudo().search([('customer_id', 'in', records.customer_id.ids)])
        conversations._queue_read_index()
        conversations._invalidate_workspace('contacts')
        return records

    def write(self, values):
        customers = self.customer_id
        result = super().write(values)
        conversations = self.env['ab_crm_conversation'].sudo().search([('customer_id', 'in', (customers | self.customer_id).ids)])
        conversations._queue_read_index()
        conversations._invalidate_workspace('contacts')
        return result
