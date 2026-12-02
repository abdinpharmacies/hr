import json
from uuid import UUID

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL
from odoo.addons.ab_crm_sales_workspace.models.request_cache import request_cache, cached_scope


class Summary(models.Model):
    _inherit = 'ab_crm_workspace_summary'

    website_order_id = fields.Many2one('ab_crm_website_order', ondelete='restrict')
    website_session_id = fields.Many2one('ab_crm_website_session', ondelete='restrict')


class Conversation(models.Model):
    _inherit = 'ab_crm_conversation'

    @cached_scope
    def _website_target(self, target, allow_default=False):
        if (self.channel_id.provider == 'website' and self._read_index_enabled('website')
                and isinstance(target, dict) and set(target) == {'kind', 'uuid'}
                and target.get('kind') in ('order', 'livechat')):
            try:
                valid = str(UUID(target['uuid'])) == target['uuid']
            except (ValueError, TypeError, AttributeError):
                valid = False
            if valid:
                self._workspace_scope()
                canonical = self.website_canonical_id or self
                canonical._workspace_scope()
                summary = self.env['ab_crm_workspace_summary'].search([
                    ('conversation_id', '=', canonical.id), ('company_id', '=', self.company_id.id),
                    ('branch_id', '=', self.branch_id.id),
                    ('group_key', '=', f"website:{self.messaging_account_id.id}:{target['kind']}:{target['uuid']}")], limit=1)
                record = summary.website_order_id if target['kind'] == 'order' else summary.website_session_id
                if record:
                    record.check_access('read')
                    return target['kind'], record
        return super()._website_target(target, allow_default=allow_default)

    @cached_scope
    def _website_target_domain(self, kind, record):
        if self._read_index_enabled('website'):
            field = 'website_order_id' if kind == 'order' else 'website_session_id'
            summary = self.env['ab_crm_workspace_summary'].search([
                (field, '=', record.id), ('account_id', '=', self.messaging_account_id.id),
                ('company_id', '=', self.company_id.id), ('branch_id', '=', self.branch_id.id)], limit=1)
            if summary:
                return fields.Domain(summary.message_domain)
        return super()._website_target_domain(kind, record)

    def write(self, values):
        previous = self.website_canonical_id if 'website_canonical_id' in values else self.browse()
        result = super().write(values)
        previous._queue_read_index()
        return result

    def _read_index_descriptors(self):
        ordinary = self.filtered(lambda row: row.channel_id.provider != 'website')
        result = super(Conversation, ordinary)._read_index_descriptors()
        websites = self - ordinary
        canonical = websites.mapped('website_canonical_id') | websites.filtered(lambda row: not row.website_canonical_id)
        owners = self.with_context(active_test=False).search([
            ('channel_id', 'in', canonical.channel_id.ids), ('website_canonical_id', '=', False),
            ('website_account_identity', '!=', False)])
        by_identity = {(item.messaging_account_id.id, item.website_account_identity): item for item in owners}
        affected_aliases = self.with_context(active_test=False).search([('website_canonical_id', 'in', canonical.ids)])
        affected_orders = self.env['ab_crm_website_order'].search([
            ('account_id', 'in', canonical.messaging_account_id.ids),
            ('conversation_id', 'in', (self | canonical | affected_aliases).ids)])
        for order in affected_orders:
            canonical |= by_identity.get((order.account_id.id, order.account_identity), self.browse())
        for conversation in canonical:
            scope = [('company_id', '=', conversation.company_id.id), ('branch_id', '=', conversation.branch_id.id),
                     ('account_id', '=', conversation.messaging_account_id.id)]
            aliases = self.with_context(active_test=False).search([
                ('website_canonical_id', '=', conversation.id), ('company_id', '=', conversation.company_id.id),
                ('branch_id', '=', conversation.branch_id.id), ('channel_id', '=', conversation.channel_id.id)])
            streams = conversation | aliases
            orders = self.env['ab_crm_website_order'].search(scope + [
                '|', ('conversation_id', 'in', streams.ids), ('account_identity', '=', conversation.website_account_identity or '__unbound__')])
            sessions = self.env['ab_crm_website_session'].search(scope + [('conversation_id', 'in', streams.ids)])
            events = self.env['ab_crm_website_event'].search([
                ('account_id', '=', conversation.messaging_account_id.id), ('order_uuid', 'in', orders.mapped('order_uuid'))])
            references = {}
            for event in events:
                references.setdefault(event.order_uuid, []).append(event.event_uuid)
            for kind, records in [('order', orders), ('livechat', sessions)]:
                for record in records:
                    if kind == 'order':
                        owner = by_identity.get((record.account_id.id, record.account_identity))
                        if owner and owner != conversation:
                            continue
                    uuid = record.order_uuid if kind == 'order' else record.session_uuid
                    domain = fields.Domain('conversation_id', 'in', streams.ids)
                    domain &= fields.Domain('reaction', '=', False)
                    domain &= fields.Domain('chatter_event_ids', 'not any', [('event_key', '=like', 'reaction:%')])
                    if kind == 'order':
                        domain &= (fields.Domain('website_order_id', '=', record.id)
                                   | (fields.Domain('website_order_id', '=', False)
                                      & fields.Domain('provider_reference', 'in', references.get(uuid, []))))
                    else:
                        domain &= fields.Domain('website_session_id', '=', record.id)
                    result.append({'group_key': f'website:{conversation.messaging_account_id.id}:{kind}:{uuid}',
                                   'conversation_id': conversation.id, 'company_id': conversation.company_id.id,
                                   'branch_id': conversation.branch_id.id, 'account_id': conversation.messaging_account_id.id,
                                   'provider': 'website', 'target': {'kind': kind, 'uuid': uuid},
                                   'website_order_id': record.id if kind == 'order' else False,
                                   'website_session_id': record.id if kind == 'livechat' else False,
                                   'closed': record.chat_closed if kind == 'order' else record.ended,
                                   'active': conversation.active, 'message_domain': list(domain)})
        return result

    def _read_index_activity_domain(self, summary):
        if summary.provider == 'website':
            return fields.Domain(summary.message_domain)
        return super()._read_index_activity_domain(summary)

    def _read_index_incoming_domain(self, domain):
        return super()._read_index_incoming_domain(domain) & fields.Domain('website_closure_notice', '=', False)

    def _read_index_unread(self, session):
        if self.channel_id.provider != 'website':
            return super()._read_index_unread(session)
        kind, record = self._website_target(self.env.context.get('ab_website_target'), allow_default=True)
        if not record:
            return super()._read_index_unread(session)
        preference = self._website_preference(kind, record, create=True)
        domain = (self._website_target_domain(kind, record)
                  & fields.Domain('conversation_id', 'in', self._website_timeline_streams().ids)
                  & fields.Domain('direction', '=', 'in') & fields.Domain('historical', '=', False)
                  & fields.Domain('website_closure_notice', '=', False)
                  & fields.Domain('id', '>', preference.last_message_id))
        first, count = self.env['ab_crm_message']._read_group(domain, [], ['id:min', '__count'])[0]
        return first or False, count

    def _read_index_dynamic(self):
        result = super()._read_index_dynamic()
        if self.channel_id.provider == 'website':
            kind, record = self._website_target(self.env.context.get('ab_website_target'), allow_default=True)
            if record:
                closed = record.chat_closed if kind == 'order' else record.ended
                result.update(website_target={'kind': kind, 'uuid': record.order_uuid if kind == 'order' else record.session_uuid},
                              website_target_closed=bool(closed), can_send=result['can_send'] and not closed)
                if closed:
                    result['send_reason'] = '' if self._read_index_closure_notice(kind, record) else _('This website chat has ended.')
        return result

    def _read_index_closure_notice(self, kind, record):
        domain = (self._website_target_domain(kind, record)
                  & fields.Domain('conversation_id', 'in', self._website_timeline_streams().ids)
                  & fields.Domain('website_closure_notice', '=', True))
        if self.env['ab_crm_message'].search_count(domain, limit=1):
            return True
        if kind != 'order' and (record.identity_kind != 'visitor' or record.account_identity):
            return False
        lifecycle = self.env['ab_crm_website_chat_event']
        lifecycle.check_access('read')
        target = {'kind': kind, 'uuid': record.order_uuid if kind == 'order' else record.session_uuid}
        self.env.cr.execute(SQL(
            'SELECT id FROM ab_crm_website_chat_event WHERE account_id = %s '
            'AND branch_id = %s AND company_id = %s AND envelope @> %s::jsonb ORDER BY id LIMIT 1',
            self.messaging_account_id.id, self.branch_id.id, self.company_id.id,
            json.dumps({'destination': target, 'kind': 'order_dispatched' if kind == 'order' else 'session_ended'})))
        row = self.env.cr.fetchone()
        return bool(row and lifecycle.search_count([('id', '=', row[0])], limit=1))

    def _read_index_header(self, session, stores, code, reason):
        result = super()._read_index_header(session, stores, code, reason)
        if self.channel_id.provider == 'website':
            result = self._website_detail(dict(result, messages=[]))
            result.pop('messages', None)
            result.update(self._read_index_dynamic())
            kind, record = self._website_target(self.env.context.get('ab_website_target'), allow_default=True)
            if record:
                result.update(website_header_origin_kind=kind,
                              website_header_origin=_('Support') if kind == 'livechat' else _('Orders'),
                              website_reply_order_id=record.id if kind == 'order' else False,
                              website_reply_session_id=record.id if kind == 'livechat' else False,
                              website_combined=False)
        return result

    @request_cache
    def workspace_send_website_reply_v2(self, body, attachments=None, reply_id=False,
                                      submission_uuid=False, target=None):
        self._workspace_scope()
        if not self._read_index_enabled('website') or not self._read_index_enabled('website', 'send'):
            return self.workspace_send_website_reply(body, attachments=attachments, reply_id=reply_id,
                                                     submission_uuid=submission_uuid, target=target)
        queued = self.website_action_reply(body, attachments=attachments, reply_id=reply_id,
                                          submission_uuid=submission_uuid, target=target)
        ids = queued if isinstance(queued, list) else [queued]
        scoped = self._workspace_updates_scope(target)
        code, reason = scoped._reply_eligibility()
        messages = self.env['ab_crm_message'].search(scoped._workspace_updates_domain() & fields.Domain('id', 'in', ids))
        return {'message_ids': ids, 'acknowledged': True, 'detail': dict(scoped._read_index_dynamic(),
                messages=scoped.with_context(ab_chatter_v2_serialization=True)._workspace_serialize_messages(messages, code, reason))}

    def _workspace_serialize_messages(self, messages, send_code, send_reason):
        result = super()._workspace_serialize_messages(messages, send_code, send_reason)
        if self.channel_id.provider != 'website' or not self.env.context.get('ab_chatter_v2_serialization'):
            return result
        target = self.env.context.get('ab_website_target')
        orders = messages.website_order_id
        events = self.env['ab_crm_website_event'].search([
            ('account_id', '=', self.messaging_account_id.id),
            ('event_uuid', 'in', messages.filtered(lambda m: m.direction == 'in').mapped('provider_reference'))])
        orders |= self.env['ab_crm_website_order'].search([
            ('account_id', '=', self.messaging_account_id.id), ('order_uuid', 'in', events.mapped('order_uuid'))])
        by_event = {event.event_uuid: event for event in events}
        by_uuid = {order.order_uuid: order for order in orders}
        for data, message in zip(result, messages):
            event = by_event.get(message.provider_reference)
            order = message.website_order_id or (by_uuid.get(event.order_uuid) if event else False)
            data.update(conversation_id=self.id, website_receive_only=False,
                        website_target=target, item_type='information' if message.website_closure_notice else 'message',
                        website_origin=(_('Order chat') + ' · ' + (order.public_reference or order.reference)) if order else (_('Floating chat') if message.website_session_id else ''),
                        website_origin_kind='order' if order else ('livechat' if message.website_session_id else False))
            if order:
                data.update(website_order_id=order.id, website_order_reference=order.reference)
            try:
                self._website_selected_target(message.id, for_update=False)
                data['actions']['reply'] = {'enabled': message.direction == 'in' and not send_code,
                                            'reason': send_reason or ''}
            except (AccessError, UserError, ValidationError) as error:
                data['actions']['reply'] = {'enabled': False, 'reason': str(error)}
            if event and event.envelope['kind'] == 'order' and order:
                data['website_order'] = dict(order._display_snapshot(event.envelope['payload']),
                                            revision=event.revision, backend_order_url=order._backend_order_url())
                data['body'] = _('Website Order: %s') % data['website_order']['reference']
            if message.website_closure_notice:
                data.update(body=message._website_closed_reason() or data['body'], media=[], quote=False,
                            reactions=[], can_reply=False, actions={})
        return result

    def _read_index_eligible_summaries(self, summaries):
        summaries = super()._read_index_eligible_summaries(summaries)
        orders = summaries.website_order_id
        sessions = summaries.website_session_id
        readable_orders = self.env['ab_crm_website_order'].search_fetch(
            [('id', 'in', orders.ids)], ['public_reference', 'reference', 'chat_closed', 'order_uuid', 'snapshot', 'phone'])
        readable_sessions = self.env['ab_crm_website_session'].search_fetch(
            [('id', 'in', sessions.ids)], ['session_uuid', 'ended', 'identity_kind', 'account_identity'])
        return summaries.filtered(lambda summary: summary.provider != 'website'
            or (summary.website_order_id in readable_orders if summary.website_order_id
                else summary.website_session_id in readable_sessions))

    def _read_index_unread_domains(self, summaries, session):
        ordinary = summaries.filtered(lambda row: row.provider != 'website')
        result = super()._read_index_unread_domains(ordinary, session)
        websites = summaries - ordinary
        preferences = self.env['ab_crm_website_target_preference'].sudo().search([
            ('account_id', 'in', websites.account_id.ids), ('user_id', '=', self.env.uid),
            ('employee_id', '=', session.employee_id.id), ('company_id', '=', session.company_id.id),
            ('target_uuid', 'in', [row.target['uuid'] for row in websites])])
        positions = {(row.account_id.id, row.kind, row.target_uuid): row for row in preferences}
        for summary in websites:
            target = summary.target
            position = positions.get((summary.account_id.id, target['kind'], target['uuid']))
            if not position:
                record = summary.website_order_id if target['kind'] == 'order' else summary.website_session_id
                position = summary.conversation_id._website_preference(target['kind'], record, create=True)
            result[summary.id] = (fields.Domain(summary.message_domain) & fields.Domain('direction', '=', 'in')
                                  & fields.Domain('historical', '=', False) & fields.Domain('website_closure_notice', '=', False)
                                  & fields.Domain('id', '>', position.last_message_id))
        return result

    def _read_index_row(self, summary, unread, has_incoming):
        result = super()._read_index_row(summary, unread, has_incoming)
        if summary.provider == 'website':
            record = summary.website_order_id or summary.website_session_id
            label = (record.public_reference or record.reference) if summary.website_order_id else _('Support') + ' · ' + record.session_uuid[:8]
            result.update(website_target=summary.target, website_target_label=label, website_target_closed=summary.closed,
                          channels=['website'])
            result['streams'] = [dict(result, account_id=summary.account_id.id, label=label)]
        return result


class WebsiteOrder(models.Model):
    _inherit = 'ab_crm_website_order'

    def _read_index_related_conversations(self):
        identities = fields.Domain.OR([
            fields.Domain('channel_id', '=', record.account_id.channel_id.id)
            & fields.Domain('company_id', '=', record.company_id.id)
            & fields.Domain('branch_id', '=', record.branch_id.id)
            & fields.Domain('website_account_identity', '=', record.account_identity)
            for record in self if record.account_identity])
        owners = self.env['ab_crm_conversation'].sudo().with_context(active_test=False).search(
            identities & fields.Domain('website_canonical_id', '=', False))
        return self.conversation_id | owners

    def _queue_target_read_index(self):
        for record in self:
            record._read_index_related_conversations()._queue_read_index(
                metadata=False, target_metadata=True,
                target_keys=[f'website:{record.account_id.id}:order:{record.order_uuid}'])

    @api.model_create_multi
    def create(self, values_list):
        records = super().create(values_list)
        records._queue_target_read_index()
        return records

    def write(self, values):
        shared = bool(set(values) & {'account_id', 'account_identity', 'conversation_id', 'order_uuid'})
        previous = self._read_index_related_conversations()
        self._queue_target_read_index()
        result = super().write(values)
        self._queue_target_read_index()
        related = previous | self._read_index_related_conversations()
        if shared:
            related._queue_read_index()
        related._invalidate_workspace('metadata')
        return result


class WebsiteSession(models.Model):
    _inherit = 'ab_crm_website_session'

    def _queue_target_read_index(self):
        for record in self:
            record.conversation_id._queue_read_index(
                metadata=False, target_metadata=True,
                target_keys=[f'website:{record.account_id.id}:livechat:{record.session_uuid}'])

    @api.model_create_multi
    def create(self, values_list):
        records = super().create(values_list)
        records._queue_target_read_index()
        return records

    def write(self, values):
        previous = self.conversation_id
        self._queue_target_read_index()
        result = super().write(values)
        self._queue_target_read_index()
        related = previous | self.conversation_id
        if set(values) & {'account_id', 'conversation_id', 'session_uuid', 'account_identity', 'identity_kind'}:
            related._queue_read_index()
        related._invalidate_workspace('metadata')
        return result


class WebsiteEvent(models.Model):
    _inherit = 'ab_crm_website_event'

    @api.model_create_multi
    def create(self, values_list):
        records = super().create(values_list)
        orders = self.env['ab_crm_website_order'].sudo().search([
            ('account_id', 'in', records.account_id.ids), ('order_uuid', 'in', records.mapped('order_uuid'))])
        orders._queue_target_read_index()
        return records


class Message(models.Model):
    _inherit = 'ab_crm_message'

    def _read_index_target_keys(self):
        result = super()._read_index_target_keys()
        websites = self.filtered(lambda message: message.conversation_id.channel_id.provider == 'website')
        legacy = websites.filtered(lambda message: not message.website_order_id and message.provider_reference)
        events = self.env['ab_crm_website_event'].sudo().search([
            ('account_id', 'in', legacy.conversation_id.messaging_account_id.ids),
            ('event_uuid', 'in', legacy.mapped('provider_reference'))]) if legacy else self.env['ab_crm_website_event']
        by_reference = {(event.account_id.id, event.event_uuid): event.order_uuid for event in events}
        for message in websites:
            account_id = message.conversation_id.messaging_account_id.id
            order_uuid = message.website_order_id.order_uuid or by_reference.get((account_id, message.provider_reference))
            keys = []
            if order_uuid:
                keys.append(f'website:{account_id}:order:{order_uuid}')
            if message.website_session_id:
                keys.append(f'website:{account_id}:livechat:{message.website_session_id.session_uuid}')
            result[message.id] = keys
        return result
