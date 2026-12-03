from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.ab_crm_sales_workspace.models.workspace import DELIVERY_STATUS


class Http(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _get_translation_frontend_modules_name(cls):
        return [*super()._get_translation_frontend_modules_name(), 'ab_crm_dashboard']


class WebsiteOrder(models.Model):
    _inherit = 'ab_crm_website_order'

    dashboard_message_ids = fields.One2many('ab_crm_message', 'website_order_id', readonly=True)
    _dashboard_received_idx = models.Index('(company_id, branch_id, create_date)')


class WebsiteSession(models.Model):
    _inherit = 'ab_crm_website_session'

    dashboard_message_ids = fields.One2many('ab_crm_message', 'website_session_id', readonly=True)


class Message(models.Model):
    _inherit = 'ab_crm_message'

    _dashboard_received_idx = models.Index('(company_id, branch_id, create_date)')


class DashboardAPI(models.AbstractModel):
    _name = 'ab_crm_dashboard_api'
    _description = 'CRM Overview API'

    def _authorize_dashboard(self):
        user = self.env.user
        if (not user.active or user.share
                or user.has_group('ab_crm_messaging.group_service')
                or (user.has_group('ab_crm_core.group_service')
                    and not user.has_group('base.group_system'))):
            raise AccessError(self.env._('Dashboard access requires an active staff account.'))
        if user.has_group('base.group_system') or user.has_group('ab_crm_core.group_manager'):
            return
        if not user.has_group('ab_crm_sales_workspace.group_agent'):
            raise AccessError(self.env._('Sales Operations access is required.'))
        if user.has_group('ab_sales.group_call_center') and not self.env['ab_hr_employee'].sudo().search_count(
                [('user_id', '=', user.id), ('active', '=', True)], limit=1):
            raise AccessError(self.env._('Dashboard access requires an active employee.'))

    def _scope(self, filters):
        self._authorize_dashboard()
        filters = {} if filters is None else filters
        if not isinstance(filters, dict) or filters.keys() - {'range', 'start', 'end', 'branch_id', 'channel_id', 'day', 'provider'}:
            raise ValidationError(self.env._('Invalid dashboard filters.'))
        timezone = self.env.user.tz or 'UTC'
        try:
            tz = pytz.timezone(timezone)
            today = datetime.now(tz).date()
            period = filters.get('range', '7')
            if period not in ('1', '7', '30', 'custom'):
                raise ValueError()
            if period == 'custom':
                start = datetime.strptime(filters['start'], '%Y-%m-%d').date()
                end = datetime.strptime(filters['end'], '%Y-%m-%d').date()
            else:
                start, end = today - timedelta(days=int(period) - 1), today
            if not 0 <= (end - start).days < 90:
                raise ValueError()
            day = filters.get('day')
            if day:
                day = datetime.strptime(day, '%Y-%m-%d').date()
                if not start <= day <= end:
                    raise ValueError()
            provider = filters.get('provider')
            if provider and provider not in ('phone', 'telegram', 'whatsapp', 'website'):
                raise ValueError()
        except (ValueError, TypeError, KeyError, pytz.UnknownTimeZoneError):
            raise ValidationError(self.env._('Choose a valid date range of at most 90 days.')) from None
        company_id = self.env.company.id
        branches = self.env['ab_crm_branch'].with_context(active_test=False).search([('company_id', '=', company_id)])
        branch_id = filters.get('branch_id')
        channel_id = filters.get('channel_id')
        for value in (branch_id, channel_id):
            if value is not None and value is not False and (type(value) is not int or value <= 0):
                raise ValidationError(self.env._('Invalid dashboard filters.'))
        if branch_id and branch_id not in branches.ids:
            raise AccessError(self.env._('The selected company or branch is not allowed.'))
        channels = self.env['ab_crm_channel'].with_context(active_test=False).search([
            ('company_id', '=', company_id), ('branch_id', 'in', [branch_id] if branch_id else branches.ids)])
        if channel_id and channel_id not in channels.ids:
            raise AccessError(self.env._('The selected channel is not allowed.'))
        scope = [('company_id', '=', company_id), ('branch_id', 'in', [branch_id] if branch_id else branches.ids)]
        lower = tz.localize(datetime.combine(day or start, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
        upper = tz.localize(datetime.combine((day or end) + timedelta(days=1), time.min)).astimezone(pytz.UTC).replace(tzinfo=None)
        dates = [('create_date', '>=', lower), ('create_date', '<', upper)]
        normalized = dict(range=period, start=str(start), end=str(end), branch_id=branch_id or False,
                          channel_id=channel_id or False, timezone=timezone, company_id=company_id)
        return scope, dates, channels, branches, normalized, provider

    def _domains(self, filters):
        scope, dates, channels, branches, normalized, provider = self._scope(filters)
        channel_ids = [normalized['channel_id']] if normalized['channel_id'] else channels.ids
        message_scope = scope + [('conversation_id.channel_id', 'in', channel_ids)]
        order_scope = scope + [('account_id.channel_id', 'in', channel_ids)]
        if provider:
            message_scope += [('conversation_id.channel_id.provider', '=', provider)]
            order_scope += [('account_id.provider', '=', provider)]
        messages = message_scope + dates + [('direction', 'in', ['in', 'out']), ('reaction', '=', False)]
        operations = scope + [('message_id', 'any', message_scope + [('direction', '=', 'out')])]
        domains = {
            'incoming': ('ab_crm_message', messages + [('direction', '=', 'in')]),
            'outgoing': ('ab_crm_message', messages + [('direction', '=', 'out')]),
            'messages': ('ab_crm_message', messages),
            'orders': ('ab_crm_website_order', order_scope + dates),
        }
        for metric, status in [('failed', 'failed'), ('uncertain', 'uncertain')]:
            states = [state for state, value in DELIVERY_STATUS.items() if value == status]
            domains[metric] = ('ab_crm_messaging_operation', operations + [('state', 'in', states)])
        targets = [
            ('ab_crm_conversation', scope + [('channel_id.provider', '!=', 'website'), ('message_ids', 'any', messages)]),
            ('ab_crm_website_order', order_scope + [('dashboard_message_ids', 'any', messages)]),
            ('ab_crm_website_session', order_scope + [('dashboard_message_ids', 'any', messages)]),
        ]
        return domains, targets, channels, branches, normalized

    def _rows(self, records):
        result = []
        for record in records:
            model = record._name
            message = record.message_id if model == 'ab_crm_messaging_operation' else record if model == 'ab_crm_message' else False
            target = (message.website_order_id or message.website_session_id) if message else record
            conversation = message.conversation_id if message else record if model == 'ab_crm_conversation' else record.conversation_id
            website_target = False
            label = conversation.name
            if target and target._name == 'ab_crm_website_order':
                website_target = {'kind': 'order', 'uuid': target.order_uuid}
                label = target.public_reference or target.reference
            elif target and target._name == 'ab_crm_website_session':
                website_target = {'kind': 'livechat', 'uuid': target.session_uuid}
                label = self.env._('Support') + ' · ' + target.session_uuid[:8]
            result.append({
                'key': '%s:%s' % (model, record.id), 'id': record.id, 'label': label,
                'conversation_id': conversation.id, 'website_target': website_target,
                'can_open': conversation.channel_id.provider != 'website' or bool(website_target),
                'provider': conversation.channel_id.provider,
                'timestamp': fields.Datetime.to_string(record.create_date),
                'body': (message.body or '')[:240] if message else '',
                'status': DELIVERY_STATUS.get(record.state, '') if model == 'ab_crm_messaging_operation' else '',
            })
        return result

    def _details(self, metric, domains, targets, cursor, limit):
        if metric == 'active':
            rows = []
            skip = cursor
            for model, domain in targets:
                records = self.env[model].with_context(active_test=False)
                count = records.search_count(domain)
                if skip >= count:
                    skip -= count
                    continue
                rows += self._rows(records.search(domain, offset=skip, limit=limit + 1 - len(rows), order='id desc'))
                skip = 0
                if len(rows) > limit:
                    break
        else:
            model, domain = domains[metric]
            rows = self._rows(self.env[model].with_context(active_test=False).search(
                domain, offset=cursor, limit=limit + 1, order='id desc'))
        return {'rows': rows[:limit], 'next_cursor': cursor + limit if len(rows) > limit else False}

    @api.model
    def get_details(self, metric, filters=None, cursor=0, limit=25):
        domains, targets, channels, branches, normalized = self._domains(filters)
        if (not isinstance(metric, str) or metric not in {'active', *domains}
                or type(cursor) is not int or not 0 <= cursor <= 1000000
                or type(limit) is not int or not 1 <= limit <= 100):
            raise ValidationError(self.env._('Invalid dashboard pagination.'))
        return self._details(metric, domains, targets, cursor, limit)

    @api.model
    def get_overview(self, filters=None):
        domains, targets, channels, branches, normalized = self._domains(filters)
        metrics = {key: self.env[model].with_context(active_test=False).search_count(domain)
                   for key, (model, domain) in domains.items() if key != 'messages'}
        metrics['active'] = sum(self.env[model].with_context(active_test=False).search_count(domain) for model, domain in targets)
        groups = self.env['ab_crm_message'].with_context(tz=normalized['timezone'])._read_group(
            domains['messages'][1], ['create_date:day', 'conversation_id.channel_id.provider', 'direction'], ['__count'])
        days = {}
        providers = {}
        start, end = fields.Date.to_date(normalized['start']), fields.Date.to_date(normalized['end'])
        for offset in range((end - start).days + 1):
            days[str(start + timedelta(days=offset))] = {'incoming': 0, 'outgoing': 0}
        for day, provider, direction, count in groups:
            key = str(day.date())
            if key in days:
                days[key]['incoming' if direction == 'in' else 'outgoing'] += count
            providers[provider] = providers.get(provider, 0) + count
        return {
            'filters': normalized, 'updated_at': fields.Datetime.to_string(fields.Datetime.now()),
            'metrics': metrics, 'days': [{'day': day, **values} for day, values in days.items()],
            'providers': [{'provider': key, 'count': value} for key, value in sorted(providers.items())],
            'branches': [{'id': branch.id, 'name': branch.name} for branch in branches],
            'channels': [{'id': channel.id, 'name': channel.name} for channel in channels],
            'attention': self._details('failed', domains, targets, 0, 5)['rows'] + self._details('uncertain', domains, targets, 0, 5)['rows'],
            'orders': self._details('orders', domains, targets, 0, 5)['rows'],
        }
