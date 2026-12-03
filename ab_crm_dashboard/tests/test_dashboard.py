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
            'group_ids': [Command.set([cls.env.ref('base.group_user').id, cls.env.ref('ab_crm_sales_workspace.group_agent').id])],
        })
        cls.branch.user_ids = [Command.link(cls.agent.id)]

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
        self.branch.user_ids = [Command.link(service.id)]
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
        other = self.env['ab_crm_branch'].create({'name': 'Forbidden', 'code': 'dashboard-forbidden'})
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
        self.agent.group_ids = [Command.link(self.env.ref('ab_sales.group_call_center').id)]
        api = self.api.with_user(self.agent)
        with self.assertRaises(AccessError):
            api.get_overview(self.filters)

        employee = self.env['ab_hr_employee'].create({'name': 'Dashboard employee', 'user_id': self.agent.id})
        self.assertEqual(api.get_overview(self.filters)['metrics']['incoming'], 0)
        employee.active = False
        with self.assertRaises(AccessError):
            api.get_details('incoming', self.filters)
        employee.active = True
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
