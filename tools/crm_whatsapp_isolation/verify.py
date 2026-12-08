from uuid import uuid4
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.addons.ab_crm_whatsapp_workspace.models.common import bridge_mutation


def denied(action):
    try:
        with env.cr.savepoint():
            action()
    except (AccessError, ValidationError):
        return
    raise AssertionError('Unauthorized operation was accepted')


def verify():
    module = env['ir.module.module'].search([('name', '=', 'ab_crm_whatsapp_workspace')])
    assert 'ab_whatsapp_api' not in module.dependencies_id.mapped('name')
    legacy = env['ir.module.module'].search([('name', '=', 'ab_whatsapp_api')])
    if legacy.state != 'installed':
        assert 'ab.whatsapp.message' not in env.registry
    history_model = env['ab_crm_whatsapp_history']
    assert history_model._table == 'ab_crm_whatsapp_history'
    assert history_model._fields['contact_id'].comodel_name == 'ab_crm_whatsapp_profile'
    assert env['ab_crm_message']._fields['whatsapp_template_id'].comodel_name == 'ab_crm_whatsapp_template'
    service = env['ab_crm_whatsapp_service']
    assert not hasattr(service, 'api_send_text')
    assert not hasattr(service, 'process_webhook_payload')
    denied(lambda: service._create_message('outgoing', '201001234567', 'text'))
    user = env['res.users'].create({'name': 'Isolation validation gateway', 'login': str(uuid4()),
        'group_ids': [Command.set([env.ref('base.group_user').id, env.ref('ab_crm_messaging.group_service').id])]})
    channel = env['ab_crm_channel'].create({'name': 'Isolation validation', 'code': str(uuid4()), 'provider': 'whatsapp', 'country_id': env.ref('base.eg').id})
    account = env['ab_crm_messaging_account'].create({'name': 'Isolation validation', 'code': str(uuid4()),
        'provider': 'whatsapp', 'provider_account': '998877665544', 'channel_id': channel.id,
        'service_user_id': user.id, 'enabled': True, 'outgoing_enabled': True,
        'legacy_worker_disabled': True, 'whatsapp_migrated': True, 'whatsapp_webhook_enabled': True})
    gateway = env['ab_crm_messaging_api'].with_user(user)
    event = {'id': 'wamid.' + str(uuid4()), 'sender': '201001234567', 'body': 'Isolated inbound',
        'timestamp': fields.Datetime.to_string(fields.Datetime.now()), 'unsupported': False, 'source_digest': 'b' * 64}
    first = gateway.receive_event(account.code, account.provider_account, event)
    assert first == gateway.receive_event(account.code, account.provider_account, event)
    denied(lambda: gateway.receive_event(account.code, account.provider_account, dict(event, body='Changed replay')))
    message = env['ab_crm_message'].browse(first['message_id'])
    history = message.whatsapp_history_ids
    assert len(history) == 1 and history.crm_account_id == account
    assert history.wa_id == event['sender']
    denied(lambda: history.write({'text_content': 'Spoofed'}))
    denied(lambda: history.unlink())
    denied(lambda: history.with_user(env.ref('base.public_user')).read(['text_content']))
    denied(lambda: history.with_user(user).read(['text_content']))
    components = [{'type': 'BODY', 'text': 'Hello {{1}}'}]
    template = env['ab_crm_whatsapp_template'].create({'name': 'hello', 'template_uid': str(uuid4()),
        'language': 'en', 'status': 'APPROVED', 'business_account_id': '112233', 'components_payload': components})
    with bridge_mutation():
        account.write({'whatsapp_business_account': '112233', 'whatsapp_template_ids': [Command.link(template.id)]})
        outgoing = env['ab_crm_message'].create({'conversation_id': message.conversation_id.id, 'direction': 'out',
            'body': 'Hello', 'whatsapp_template_id': template.id, 'whatsapp_template_params': ['Customer']})
    assert outgoing._whatsapp_template_payload()['components'][0]['parameters'][0]['text'] == 'Customer'
    assert service._template_required_placeholder_indexes(template) == [1]
    staff = env['res.users'].create({'name': 'Isolation validation staff', 'login': str(uuid4()),
        'group_ids': [Command.set([env.ref('base.group_user').id, env.ref('ab_crm_core.group_user').id])]})
    assert history.with_user(staff).read(['text_content'])[0]['text_content'] == event['body']
    assert template.with_user(staff).read(['name'])[0]['name'] == 'hello'
    denied(lambda: template.with_user(staff).write({'status': 'APPROVED'}))
    with bridge_mutation():
        projected = service._create_message('outgoing', event['sender'], 'template', phone_number_id=account.provider_account,
            text_content='Queued template', status='queued')
        projected.write({'crm_account_id': account.id, 'crm_message_id': outgoing.id, 'crm_timestamp': fields.Datetime.now()})
    assert outgoing.whatsapp_history_ids == projected
    with patch.object(type(service), '_settings', return_value={'waba_id': '112233', 'api_version': 'v26.0'}), \
         patch.object(type(service), '_require_token', return_value='validation-only'), \
         patch.object(type(service), '_get_graph_json', side_effect=[{'data': [{'id': account.provider_account}]},
             {'data': [{'id': template.template_uid, 'name': 'hello', 'language': 'en', 'status': 'APPROVED', 'components': components}]}]):
        assert account.action_refresh_whatsapp_templates()['ok']
    print('PASS: independent storage, ingestion/replay, immutable history, staff/service/public access, template payloads, outgoing projection, mocked template refresh')


try:
    verify()
finally:
    env.cr.rollback()
