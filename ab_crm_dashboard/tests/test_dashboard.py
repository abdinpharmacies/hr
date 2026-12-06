from uuid import uuid4

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.addons.ab_crm_core.models.core import _INTERNAL
from odoo.addons.ab_crm_messaging.models.messaging import _MUTATION


@tagged('post_install', '-at_install')
class TestDashboard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.api = cls.env['ab_crm_dashboard_api'].with_user(cls.env.ref('base.user_admin'))
        cls.branch = cls.env['ab_crm_branch'].create({'name': 'Dashboard', 'code': 'dashboard'})
        cls.scope = {'branch_id': cls.branch.id, 'company_id': cls.env.company.id}
        cls.channel = cls.env['ab_crm_channel'].create(dict(cls.scope, name='Phone', code='dashboard-phone', provider='phone'))
        cls.conversation = cls.env['ab_crm_conversation'].create(dict(cls.scope, name='Dashboard conversation', channel_id=cls.channel.id))
        cls.filters = {'range': '7', 'branch_id': cls.branch.id}
        cls.agent = cls.env['res.users'].create({
            'name': 'Dashboard agent', 'login': 'dashboard-agent',
            'group_ids': [Command.set([cls.env.ref('base.group_user').id, cls.env.ref('ab_crm_core.group_user').id])],
        })

    def message(self, direction='in', **values):
        internal, mutation = _INTERNAL.set(True), _MUTATION.set(True)
        try:
            return self.env['ab_crm_message'].create(dict(self.scope, conversation_id=self.conversation.id,
                                                        direction=direction, body='Dashboard evidence', **values))
        finally:
            _INTERNAL.reset(internal)
            _MUTATION.reset(mutation)

    def website(self):
        service = self.env['res.users'].create({
            'name': 'Dashboard service', 'login': 'dashboard-service',
            'group_ids': [Command.set([self.env.ref('base.group_user').id, self.env.ref('ab_crm_messaging.group_service').id])],
        })
        channel = self.env['ab_crm_channel'].create(dict(self.scope, name='Website', code='dashboard-web', provider='website'))
        account = self.env['ab_crm_messaging_account'].create(dict(self.scope, name='Website', code='dashboard-web',
            provider='website', provider_account=str(uuid4()), channel_id=channel.id, service_user_id=service.id))
        conversation = self.env['ab_crm_conversation'].create(dict(self.scope, name='Website', channel_id=channel.id))
        mutation = _MUTATION.set(True)
        try:
            order = self.env['ab_crm_website_order'].create(dict(self.scope, account_id=account.id,
                order_uuid=str(uuid4()), reference='WEB-1', revision=1, snapshot={'items': []}, conversation_id=conversation.id))
            session = self.env['ab_crm_website_session'].create(dict(self.scope, account_id=account.id,
                session_uuid=str(uuid4()), identity_uuid=str(uuid4()), identity_kind='visitor', conversation_id=conversation.id))
        finally:
            _MUTATION.reset(mutation)
        return account, conversation, order, session, service

    def test_counts_notes_and_pagination(self):
        self.message()
        self.message('out')
        self.message('note')
        result = self.api.get_overview(self.filters)
        self.assertEqual({key: result['metrics'][key] for key in ('active', 'incoming', 'outgoing')},
                         {'active': 1, 'incoming': 1, 'outgoing': 1})
        first = self.api.get_details('messages', self.filters, limit=1)
        second = self.api.get_details('messages', self.filters, cursor=first['next_cursor'], limit=1)
        self.assertNotEqual(first['rows'][0]['id'], second['rows'][0]['id'])
        self.assertIs(second['next_cursor'], False)
        self.assertEqual(sum(row['incoming'] + row['outgoing'] for row in result['days']), 2)

    def test_website_targets_and_repeated_events(self):
        account, conversation, order, session, service = self.website()
        self.conversation = conversation
        self.message(website_order_id=order.id)
        self.message(website_order_id=order.id)
        self.message(website_session_id=session.id)
        mutation = _MUTATION.set(True)
        try:
            order.write({'revision': 2})
        finally:
            _MUTATION.reset(mutation)
        result = self.api.get_overview(self.filters)
        self.assertEqual(result['metrics']['active'], 2)
        self.assertEqual(result['metrics']['orders'], 1)
        rows = self.api.get_details('active', self.filters)['rows']
        self.assertEqual({row['website_target']['kind'] for row in rows}, {'order', 'livechat'})
        self.assertEqual(result['orders'][0]['website_target'], {'kind': 'order', 'uuid': order.order_uuid})
        with self.assertRaises(AccessError):
            self.api.with_user(service).get_overview(self.filters)

    def test_permissions_and_company_tampering(self):
        self.message()
        self.assertEqual(self.api.with_user(self.agent).get_overview(self.filters)['metrics']['incoming'], 1)
        company = self.env['res.company'].create({'name': 'Forbidden company'})
        other = self.env['ab_crm_branch'].create({'name': 'Forbidden', 'code': 'dashboard-forbidden', 'company_id': company.id})
        with self.assertRaises(AccessError):
            self.api.with_user(self.agent).get_overview({'branch_id': other.id})
        with self.assertRaises(ValidationError):
            self.api.get_overview({'company_id': self.env.company.id})
        with self.assertRaises(AccessError):
            self.api.with_user(self.env.ref('base.public_user')).get_details('incoming', self.filters)
        manager = self.env['res.users'].create({'name': 'Dashboard manager', 'login': 'dashboard-manager',
            'group_ids': [Command.set([self.env.ref('base.group_user').id, self.env.ref('ab_crm_core.group_manager').id])]})
        self.assertEqual(self.api.with_user(manager).get_overview(self.filters)['metrics']['incoming'], 1)

    def test_invalid_parameters(self):
        for filters in ([], {'range': 'forever'}, {'branch_id': True}, {'channel_id': '1'},
                        {'range': 'custom', 'start': '2026-01-01', 'end': '2026-05-01'},
                        {'range': 'custom', 'start': '2026-01-02', 'end': '2026-01-01'}, {'day': '1900-01-01'}):
            with self.subTest(filters=filters), self.assertRaises(ValidationError):
                self.api.get_overview(filters)
        for arguments in ({'metric': []}, {'metric': 'incoming', 'cursor': -1},
                          {'metric': 'incoming', 'limit': 101}, {'metric': 'incoming', 'limit': True}):
            with self.subTest(arguments=arguments), self.assertRaises(ValidationError):
                self.api.get_details(**arguments)

    def test_employee_and_integration_account_access(self):
        api = self.api.with_user(self.agent)
        self.assertEqual(api.get_overview(self.filters)['metrics']['incoming'], 0)
        self.agent.group_ids = [Command.link(self.env.ref('ab_crm_core.group_service').id)]
        with self.assertRaises(AccessError):
            api.get_overview(self.filters)

    def test_administrator_with_legacy_service_flag(self):
        admin = self.env.ref('base.user_admin')
        admin.group_ids = [Command.link(self.env.ref('ab_crm_core.group_service').id)]
        api = self.api.with_user(admin)
        self.message()
        self.assertEqual(api.get_overview(self.filters)['metrics']['incoming'], 1)
        self.assertEqual(len(api.get_details('incoming', self.filters)['rows']), 1)
        admin.group_ids = [Command.link(self.env.ref('ab_crm_messaging.group_service').id)]
        with self.assertRaises(AccessError):
            api.get_overview(self.filters)
        with self.assertRaises(AccessError):
            api.get_details('incoming', self.filters)

    def test_company_and_channel_scope(self):
        company = self.env['res.company'].create({'name': 'Dashboard other company'})
        with self.assertRaises(AccessError):
            self.api.with_user(self.agent).with_context(allowed_company_ids=[company.id]).get_overview()
        branch = self.env['ab_crm_branch'].create({'name': 'Other dashboard branch', 'code': 'dashboard-other'})
        channel = self.env['ab_crm_channel'].create({'name': 'Other channel', 'code': 'dashboard-other',
            'provider': 'phone', 'branch_id': branch.id})
        with self.assertRaises(AccessError):
            self.api.with_user(self.agent).get_details('incoming', dict(self.filters, channel_id=channel.id))

    def test_detail_queries_do_not_grow_per_record(self):
        for index in range(30):
            self.message()
        self.api.get_details('incoming', self.filters, limit=1)
        self.env.invalidate_all()
        before = self.env.cr.sql_log_count
        self.api.get_details('incoming', self.filters, limit=1)
        small = self.env.cr.sql_log_count - before
        self.env.invalidate_all()
        before = self.env.cr.sql_log_count
        self.api.get_details('incoming', self.filters, limit=25)
        large = self.env.cr.sql_log_count - before
        self.assertLessEqual(large, small + 3)

    def test_timezone_and_detail_consistency(self):
        self.api.env.user.tz = 'Africa/Cairo'
        first = self.message()
        second = self.message()
        self.env.cr.execute('UPDATE ab_crm_message SET create_date = %s WHERE id = %s', ['2026-11-30 21:59:59', first.id])
        self.env.cr.execute('UPDATE ab_crm_message SET create_date = %s WHERE id = %s', ['2026-11-30 22:00:00', second.id])
        self.env.invalidate_all()
        filters = dict(self.filters, range='custom', start='2026-12-01', end='2026-12-01')
        result = self.api.get_overview(filters)
        self.assertEqual(result['metrics']['incoming'], 1)
        self.assertEqual(result['days'][0]['incoming'], 1)
        self.assertEqual(self.api.get_details('incoming', filters)['rows'][0]['id'], second.id)

    def test_delivery_ignores_dates_and_reads_do_not_mutate(self):
        account, conversation, order, session, service = self.website()
        self.conversation = conversation
        message = self.message('out', website_order_id=order.id)
        mutation = _MUTATION.set(True)
        try:
            operation = self.env['ab_crm_messaging_operation'].create(dict(self.scope, account_id=account.id,
                message_id=message.id, body='Dashboard evidence', destination='website', approved_by=self.env.uid,
                approved_at=fields.Datetime.now(), state='review'))
        finally:
            _MUTATION.reset(mutation)
        before = operation.write_date
        filters = dict(self.filters, range='custom', start='2020-01-01', end='2020-01-01')
        result = self.api.get_overview(filters)
        self.assertEqual(result['metrics']['outgoing'], 0)
        self.assertEqual(result['metrics']['uncertain'], 1)
        self.assertEqual(len(self.api.get_details('uncertain', filters)['rows']), 1)
        self.assertEqual(operation.write_date, before)

    def test_channel_health_manual_and_cached_scope(self):
        from unittest.mock import patch
        account, conversation, order, session, service = self.website()
        with patch.object(type(account), '_dashboard_diagnostics', return_value={
                'connection': 'online', 'sending': 'ready', 'receiving': 'ready'}) as probe:
            account.write({'service_url': 'http://127.0.0.1:5088', 'service_connection_key': 'diagnostic-test'})
            result = self.api.test_channel_connections(self.filters)
            self.assertEqual(probe.call_count, 1)
            self.assertEqual(result['accounts'][0]['connection'], 'online')
            self.assertEqual(result['accounts'][0]['sending'], 'disabled')
            cached = self.api.with_user(self.agent).get_overview(self.filters)['channel_health']
            self.assertEqual(probe.call_count, 1)
            self.assertFalse(cached['can_test'])
            self.assertNotIn('service_connection_key', str(cached))
            self.assertNotIn('diagnostic-test', str(cached))
            with self.assertRaises(AccessError):
                self.api.with_user(self.agent).test_channel_connections(self.filters)
            with self.assertRaises(AccessError):
                self.api.with_user(service).test_channel_connections(self.filters)
            self.assertEqual(probe.call_count, 1)

    def test_channel_health_diagnostics_and_failures(self):
        import json
        import requests
        from unittest.mock import MagicMock, patch
        account, conversation, order, session, service = self.website()
        account.write({'service_url': 'http://127.0.0.1:5088', 'service_connection_key': 'diagnostic-test'})
        payload = {'service': 'fastecommerce', 'accounts': {account.code: {
            'provider': 'website', 'provider_account': account.provider_account}},
            'loops': {'delivery': {'healthy': True, 'failures': 0}},
            'reception': {account.code: {'enabled': True, 'reception': 'disabled'}},
            'capabilities': {account.code: {'sending_enabled': True, 'receiving_enabled': True, 'reception': 'exchange'}}}
        response = MagicMock()
        response.status_code = 200
        response.__enter__.return_value = response
        with patch('odoo.addons.ab_crm_dashboard.models.channel_health.requests.Session') as factory:
            client = factory.return_value.__enter__.return_value
            client.get.return_value = response
            response.iter_content.side_effect = lambda size: [json.dumps(payload).encode()]
            self.assertEqual(account._dashboard_diagnostics(), {
                'connection': 'online', 'sending': 'ready', 'receiving': 'ready'})
            payload['reception'][account.code]['backlog_age_seconds'] = 259945
            self.assertEqual(account._dashboard_diagnostics()['receiving'], 'ready')
            payload['loops']['delivery']['healthy'] = False
            self.assertEqual(account._dashboard_diagnostics()['receiving'], 'attention')
            payload['loops']['delivery']['healthy'] = True
            payload['capabilities'][account.code]['receiving_enabled'] = False
            self.assertEqual(account._dashboard_diagnostics()['receiving'], 'disabled')
            payload['capabilities'][account.code]['receiving_enabled'] = True
            self.assertFalse(client.trust_env)
            self.assertFalse(client.get.call_args.kwargs['allow_redirects'])
            payload['capabilities'][account.code]['sending_enabled'] = False
            self.assertEqual(account._dashboard_diagnostics()['sending'], 'disabled')
            payload.pop('capabilities')
            self.assertEqual(account._dashboard_diagnostics()['sending'], 'unknown')
            self.assertEqual(account._dashboard_diagnostics()['receiving'], 'unknown')
            payload['accounts'][account.code]['provider_account'] = 'wrong'
            self.assertEqual(account._dashboard_diagnostics()['connection'], 'attention')
            response.status_code = 503
            self.assertEqual(account._dashboard_diagnostics()['connection'], 'offline')
            response.status_code = 403
            self.assertEqual(account._dashboard_diagnostics()['connection'], 'attention')
            response.status_code = 200
            response.iter_content.side_effect = lambda size: [b'x' * 65537]
            account._refresh_dashboard_health()
            self.assertEqual(account.dashboard_health['connection'], 'attention')
            client.get.side_effect = requests.ConnectionError('private diagnostic detail')
            account._refresh_dashboard_health()
            self.assertEqual(account.dashboard_health, {'connection': 'offline'})

    def test_channel_health_stale_and_unconfigured(self):
        from datetime import timedelta
        account, conversation, order, session, service = self.website()
        self.api.test_channel_connections(self.filters)
        self.assertEqual(account.dashboard_health, {'connection': 'unconfigured'})
        account.write({'dashboard_health': {'connection': 'online', 'sending': 'ready', 'receiving': 'ready'},
                       'dashboard_checked_at': fields.Datetime.now() - timedelta(minutes=21)})
        row = self.api.get_overview(self.filters)['channel_health']['accounts'][0]
        self.assertTrue(row['stale'])
        self.assertEqual(row['connection'], 'unknown')
        cron = self.env.ref('ab_crm_dashboard.cron_channel_health')
        self.assertEqual((cron.interval_number, cron.interval_type), (15, 'minutes'))

    def test_channel_health_rejects_foreign_scope(self):
        from unittest.mock import patch
        company = self.env['res.company'].create({'name': 'Health forbidden company'})
        branch = self.env['ab_crm_branch'].create({'name': 'Health forbidden', 'code': str(uuid4()), 'company_id': company.id})
        with patch('odoo.addons.ab_crm_dashboard.models.channel_health.requests.Session') as client:
            with self.assertRaises(AccessError):
                self.api.with_user(self.agent).test_channel_connections({'branch_id': branch.id})
            client.assert_not_called()

    def test_channel_health_cron_checks_each_company(self):
        account, conversation, order, session, service = self.website()
        company = self.env['res.company'].create({'name': 'Health second company'})
        service.company_ids = [Command.link(company.id)]
        scope = {'company_id': company.id}
        branch = self.env['ab_crm_branch'].with_company(company).create(dict(scope, name='Health second', code=str(uuid4())))
        scope['branch_id'] = branch.id
        channel = self.env['ab_crm_channel'].with_company(company).create(dict(scope, name='Health second', code=str(uuid4()), provider='website'))
        other = self.env['ab_crm_messaging_account'].with_company(company).create(dict(scope, name='Health second', code=str(uuid4()),
            provider='website', provider_account=str(uuid4()), channel_id=channel.id, service_user_id=service.id))
        self.env['ab_crm_messaging_account']._cron_dashboard_health()
        self.assertTrue(account.dashboard_checked_at)
        self.assertTrue(other.dashboard_checked_at)
        self.assertEqual(other.dashboard_health, {'connection': 'unconfigured'})

    def test_channel_health_detects_stuck_outgoing_queue(self):
        from datetime import timedelta
        account, conversation, order, session, service = self.website()
        account.write({'enabled': True, 'outgoing_enabled': True, 'legacy_worker_disabled': True,
                       'dashboard_health': {'connection': 'online', 'sending': 'ready', 'receiving': 'ready'},
                       'dashboard_checked_at': fields.Datetime.now()})
        self.conversation = conversation
        message = self.message('out', website_order_id=order.id)
        mutation = _MUTATION.set(True)
        try:
            operation = self.env['ab_crm_messaging_operation'].create(dict(self.scope, account_id=account.id,
                message_id=message.id, body='Queued health evidence', destination='website', approved_by=self.env.uid,
                approved_at=fields.Datetime.now(), state='queued'))
        finally:
            _MUTATION.reset(mutation)
        self.env.cr.execute('UPDATE ab_crm_messaging_operation SET create_date = %s WHERE id = %s',
                            [fields.Datetime.now() - timedelta(minutes=16), operation.id])
        row = self.api.get_overview(self.filters)['channel_health']['accounts'][0]
        self.assertEqual(row['sending'], 'attention')
        self.assertEqual(row['queued'], 1)
        self.assertEqual(row['receiving'], 'ready')
