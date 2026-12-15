#!/usr/bin/env python3
import argparse
import base64
import hashlib
import json
import secrets
import sys
import tarfile
from collections import Counter
from datetime import timedelta
from pathlib import Path


MODELS = (
    ('ab_crm_channel', ('code',)),
    ('ab_crm_messaging_account', ('code',)),
    ('ab_crm_contacts', ('phone',)),
    ('ab_crm_contact_phone', ('customer_id', 'number')),
    ('ab_crm_identity', ('channel_id', 'external_key')),
    ('ab_crm_conversation', ('channel_id', 'external_key')),
    ('ab_crm_website_customer', ('account_id', 'identity_key')),
    ('ab_crm_website_order', ('account_id', 'order_uuid')),
    ('ab_crm_website_session', ('account_id', 'session_uuid')),
    ('ab_crm_website_event', ('account_id', 'event_uuid')),
    ('ab_crm_website_chat_event', ('account_id', 'event_uuid')),
    ('ab_crm_message', ('token',)),
    ('ab_crm_message_media', ('message_id', 'provider_file_id')),
    ('ab_crm_messaging_event', ('account_id', 'event_key')),
    ('ab_crm_messaging_operation', ('token',)),
    ('ab_crm_read_receipt', ()),
    ('ab_crm_workspace_read', ('conversation_id', 'user_id', 'employee_id')),
    ('ab_crm_website_target_preference', ('account_id', 'user_id', 'employee_id', 'kind', 'target_uuid')),
    ('ab_crm_saved_reply', ('name', 'language_code')),
    ('ab_crm_whatsapp_profile', ('wa_id',)),
    ('ab_crm_whatsapp_history', ('meta_message_id',)),
    ('ab_crm_whatsapp_template', ('template_uid',)),
)

SKIP_FIELDS = {
    'id', 'create_uid', 'create_date', 'write_uid', 'write_date', '__last_update',
    'display_name', 'message_ids', 'activity_ids', 'message_follower_ids',
}

CONFLICT_FIELDS = {
    'ab_crm_channel': ('code', 'provider'),
    'ab_crm_messaging_account': ('code', 'provider', 'provider_account', 'channel_id'),
    'ab_crm_identity': ('channel_id', 'external_key'),
    'ab_crm_conversation': ('channel_id', 'external_key'),
    'ab_crm_website_customer': ('account_id', 'identity_key'),
    'ab_crm_website_order': ('account_id', 'order_uuid'),
    'ab_crm_website_session': ('account_id', 'session_uuid'),
    'ab_crm_website_event': ('account_id', 'event_uuid'),
    'ab_crm_website_chat_event': ('account_id', 'event_uuid'),
    'ab_crm_message': ('token', 'conversation_id', 'direction'),
    'ab_crm_message_media': ('message_id', 'provider_file_id'),
    'ab_crm_messaging_event': ('account_id', 'event_key'),
    'ab_crm_messaging_operation': ('token', 'account_id', 'message_id'),
    'ab_crm_read_receipt': ('account_id', 'message_id', 'token'),
    'ab_crm_whatsapp_profile': ('wa_id',),
    'ab_crm_whatsapp_history': ('meta_message_id', 'contact_id'),
    'ab_crm_whatsapp_template': ('template_uid',),
}


class RecoveryError(Exception):
    pass


def marker_name(model, source_id):
    return f'{model.replace(".", "_")}_{source_id}'


def extract(model, record):
    result = {}
    for name, field in model._fields.items():
        if name in SKIP_FIELDS or not field.store or field.compute and not field.inverse:
            continue
        if field.type in ('one2many', 'many2many', 'reference', 'properties'):
            continue
        value = record[name]
        if field.type == 'many2one':
            result[name] = value.id or False
        elif field.type == 'binary':
            result[name] = value.decode() if isinstance(value, bytes) else value or False
        elif field.type in ('date', 'datetime'):
            result[name] = value or False
        else:
            result[name] = value if value is not None else False
    return result


def identity(row, key_fields):
    if not key_fields or any(not row.get(name) for name in key_fields):
        return None
    return tuple(row[name] for name in key_fields)


def service_inventory(archive_path):
    services = {}
    with tarfile.open(archive_path, 'r:gz') as archive:
        for service in ('fastelegram', 'fastwhatsapp', 'fastecommerce'):
            member = archive.extractfile(f'etc/{service}/config.json')
            if member is None:
                raise RecoveryError(f'Missing protected configuration for {service}')
            config = json.load(member)
            for code, account in config['accounts'].items():
                if code in services:
                    raise RecoveryError(f'Duplicate service account code {code}')
                services[code] = (
                    account['provider'], account['provider_account'],
                    config['diagnostics_token'],
                )
    return services


def validate_account(row, target, services):
    service = services.get(row['code'])
    if not service or service[:2] != (row['provider'], row['provider_account']):
        raise RecoveryError(f'Protected service identity mismatch for account {row["code"]}')
    row['service_connection_key'] = service[2]
    user = target['res.users'].browse(row['service_user_id'])
    if not user.exists() or not user.active or user.share:
        raise RecoveryError('Messaging service user is missing, inactive, or shared')
    if not user.has_group('ab_crm_messaging.group_service') or user.has_group('ab_crm_core.group_user') or user.has_group('base.group_system'):
        raise RecoveryError('Messaging service user groups need repair')


def external_match(source, target, field, source_id):
    source_record = source[field.comodel_name].browse(source_id)
    model = target[field.comodel_name]
    if field.comodel_name == 'res.users':
        key = 'login'
    elif field.comodel_name == 'res.company':
        key = 'name'
    elif field.comodel_name == 'res.country':
        key = 'code'
    elif field.comodel_name == 'ab_hr_employee':
        if source_record.user_id:
            user_id = external_match(source, target, source_record._fields['user_id'], source_record.user_id.id)
            matches = model.with_context(active_test=False).search([('user_id', '=', user_id)], limit=2)
        elif source_record.barcode:
            matches = model.with_context(active_test=False).search([('barcode', '=', source_record.barcode)], limit=2)
        else:
            raise RecoveryError('Employee has no stable user or badge identity')
        if len(matches) != 1:
            raise RecoveryError('Employee has no unique target match')
        return matches.id
    else:
        raise RecoveryError(f'Unmapped external relation {field.comodel_name}')
    value = source_record[key]
    matches = model.with_context(active_test=False).search([(key, '=', value)], limit=2)
    if len(matches) != 1:
        raise RecoveryError(f'External relation {field.comodel_name} has no unique match for {value!r}')
    return matches.id


def mapped_values(source, target, model_name, source_row, mapping):
    model = target[model_name]
    values = {}
    deferred = {}
    for name, value in source_row.items():
        if model_name == 'ab_crm_message' and name in ('provider_edit_content', 'provider_edit_history'):
            if value:
                raise RecoveryError('Provider edit evidence requires a separate media-aware mapping')
            continue
        if model_name == 'ab_crm_website_target_preference' and name == 'last_message_id' and value:
            if value not in mapping['ab_crm_message']:
                raise RecoveryError('Website preference points to an unrecovered message')
            value = mapping['ab_crm_message'][value]
        if name not in model._fields:
            raise RecoveryError(f'{model_name}.{name} is unavailable in target')
        field = model._fields[name]
        if field.type != 'many2one' or not value:
            values[name] = value
        elif field.comodel_name in mapping:
            matched = mapping[field.comodel_name].get(value)
            if matched:
                values[name] = matched
            elif field.required:
                raise RecoveryError(f'Required relation {model_name}.{name} is not recovered')
            else:
                deferred[name] = value
        else:
            values[name] = external_match(source, target, field, value)
    return values, deferred


def source_rows(source, model_name):
    model = source[model_name].sudo().with_context(active_test=False)
    return [(record.id, extract(model, record)) for record in model.search([], order='id')]


def resolve_marker(target, model_name, source_id):
    marker = target['ir.model.data'].sudo().search([
        ('module', '=', 'crm_recovery'), ('name', '=', marker_name(model_name, source_id))
    ], limit=2)
    if len(marker) > 1:
        raise RecoveryError(f'Duplicate recovery marker for {model_name} {source_id}')
    if marker and marker.model != model_name:
        raise RecoveryError(f'Recovery marker model conflict for {model_name} {source_id}')
    return target[model_name].browse(marker.res_id).exists() if marker else target[model_name].browse()


def select_target(target, model_name, source_id, values, key_fields, allow_unkeyed_new=False):
    model = target[model_name].sudo().with_context(active_test=False)
    marked = resolve_marker(target, model_name, source_id)
    key = identity(values, key_fields)
    natural = model.browse()
    if key:
        natural = model.search([(name, '=', value) for name, value in zip(key_fields, key)], limit=2)
        if len(natural) > 1:
            raise RecoveryError(f'Ambiguous identity for {model_name} {source_id}')
    if marked and natural and marked != natural:
        raise RecoveryError(f'Marker and identity disagree for {model_name} {source_id}')
    if model_name == 'ab_crm_messaging_account':
        provider_match = model.search([
            ('provider', '=', values['provider']),
            ('provider_account', '=', values['provider_account']),
        ], limit=2)
        if len(provider_match) > 1 or provider_match and natural and provider_match != natural:
            raise RecoveryError(f'Account code and provider identity disagree for {source_id}')
        natural = natural or provider_match
    if not key and not marked and not allow_unkeyed_new and model.search_count([]):
        raise RecoveryError(f'No stable identity for {model_name} {source_id} with existing target rows')
    return marked or natural


def compare_existing(record, values, model_name, source_id):
    current = extract(record, record)
    for name in CONFLICT_FIELDS.get(model_name, ()):
        if name in values and current.get(name) != values[name]:
            raise RecoveryError(f'Conflicting {model_name} {source_id} field {name}')


def preflight(source, target, services):
    result = Counter()
    mapping = {name: {} for name, _ in MODELS}
    for name, key_fields in MODELS:
        if name not in source or name not in target:
            raise RecoveryError(f'Model unavailable: {name}; install or upgrade required separately')
        rows = source_rows(source, name)
        keys = Counter(identity(row, key_fields) for _, row in rows if identity(row, key_fields))
        allow_unkeyed_new = not target[name].sudo().with_context(active_test=False).search_count([])
        for source_id, row in rows:
            values, deferred = mapped_values(source, target, name, row, mapping)
            if name == 'ab_crm_messaging_account':
                validate_account(values, target, services)
                values['enabled'] = False
                values['outgoing_enabled'] = False
                values['service_connection_state'] = 'untested'
                values['service_checked_at'] = False
            effective_key = key_fields if keys[identity(row, key_fields)] <= 1 else ()
            match = select_target(target, name, source_id, values, effective_key, allow_unkeyed_new)
            if match:
                compare_existing(match, values, name, source_id)
                mapping[name][source_id] = match.id
                result[f'{name}:preserved'] += 1
            else:
                mapping[name][source_id] = -source_id
                result[f'{name}:create'] += 1
    result.update(verify_attachments(source))
    result.update(attachment_inventory(source, target, mapping))
    return result


def verify_attachments(source):
    result = Counter()
    model_names = [name for name, _ in MODELS]
    model = source['ir.attachment'].sudo().with_context(active_test=False, skip_res_field_check=True)
    attachments = model.search([
        ('res_model', 'in', model_names),
    ]) | model.search([('store_fname', '!=', False)])
    for attachment in attachments:
        if attachment.type == 'binary':
            raw = attachment.raw
            if raw is False or raw is None:
                raise RecoveryError(f'Attachment content is unavailable for {attachment.id}')
            if attachment.checksum and hashlib.sha1(raw).hexdigest() != attachment.checksum:
                raise RecoveryError(f'Attachment checksum mismatch for {attachment.id}')
        result['ir.attachment:verified'] += 1
    return result


def attachment_inventory(source, target, mapping):
    result = Counter()
    attachments = source['ir.attachment'].sudo().with_context(active_test=False, skip_res_field_check=True).search([
        ('res_model', 'in', list(mapping)),
    ])
    for attachment in attachments:
        target_id = mapping[attachment.res_model].get(attachment.res_id)
        if target_id is None:
            raise RecoveryError(f'Attachment parent is unavailable for {attachment.id}')
        if target_id < 0:
            result['ir.attachment:create'] += 1
            continue
        matches = target['ir.attachment'].sudo().with_context(active_test=False, skip_res_field_check=True).search([
            ('res_model', '=', attachment.res_model),
            ('res_id', '=', target_id),
            ('res_field', '=', attachment.res_field or False),
            ('name', '=', attachment.name),
        ], limit=2)
        if len(matches) > 1 or matches and (matches.checksum != attachment.checksum or matches.type != attachment.type):
            raise RecoveryError(f'Attachment conflict for {attachment.id}')
        result['ir.attachment:preserved' if matches else 'ir.attachment:create'] += 1
    return result


def merge_attachments(source, target, mapping):
    result = Counter()
    model_names = [name for name, _ in MODELS]
    attachments = source['ir.attachment'].sudo().with_context(active_test=False, skip_res_field_check=True).search([
        ('res_model', 'in', model_names),
    ])
    for attachment in attachments:
        target_id = mapping[attachment.res_model].get(attachment.res_id)
        if not target_id:
            raise RecoveryError(f'Attachment parent is unavailable for {attachment.id}')
        domain = [
            ('res_model', '=', attachment.res_model),
            ('res_id', '=', target_id),
            ('res_field', '=', attachment.res_field or False),
            ('name', '=', attachment.name),
        ]
        matches = target['ir.attachment'].sudo().with_context(active_test=False, skip_res_field_check=True).search(domain, limit=2)
        if len(matches) > 1 or matches and (matches.checksum != attachment.checksum or matches.type != attachment.type):
            raise RecoveryError(f'Attachment conflict for {attachment.id}')
        if matches:
            result['ir.attachment:preserved'] += 1
            continue
        values = {
            'name': attachment.name, 'res_model': attachment.res_model, 'res_id': target_id,
            'res_field': attachment.res_field or False,
            'type': attachment.type, 'mimetype': attachment.mimetype,
            'description': attachment.description, 'public': attachment.public,
        }
        if attachment.type == 'binary':
            values['datas'] = base64.b64encode(attachment.raw)
        else:
            values['url'] = attachment.url
        target['ir.attachment'].sudo().create(values)
        result['ir.attachment:created'] += 1
    return result


def apply(source, target, services):
    from odoo import fields
    from odoo.addons.ab_crm_core.models.core import _INTERNAL
    from odoo.addons.ab_crm_messaging.models.messaging import _MUTATION
    from odoo.addons.ab_crm_sales_workspace.models.workspace import _WORKSPACE
    from odoo.addons.ab_crm_sales_workspace.models.directory import _DIRECTORY_NORMALIZATION
    from odoo.addons.ab_crm_telegram.models.account import _CONTACT
    from odoo.addons.ab_crm_whatsapp_workspace.models.common import _BRIDGE
    from odoo.addons.ab_crm_website.models.targets import _PREFERENCE

    mapping = {name: {} for name, _ in MODELS}
    result = Counter()
    pending = []
    session_tokens = {}
    recovery_sessions = target['ab_crm_chatter_session'].sudo().browse()
    flags = (_INTERNAL, _MUTATION, _WORKSPACE, _DIRECTORY_NORMALIZATION, _CONTACT, _BRIDGE, _PREFERENCE)
    tokens = [(flag, flag.set(True)) for flag in flags]
    try:
        for name, key_fields in MODELS:
            rows = source_rows(source, name)
            keys = Counter(identity(row, key_fields) for _, row in rows if identity(row, key_fields))
            allow_unkeyed_new = not target[name].sudo().with_context(active_test=False).search_count([])
            for source_id, row in rows:
                values, deferred = mapped_values(source, target, name, row, mapping)
                if name == 'ab_crm_messaging_account':
                    validate_account(values, target, services)
                    values['enabled'] = False
                    values['outgoing_enabled'] = False
                    values['service_connection_state'] = 'untested'
                    values['service_checked_at'] = False
                effective_key = key_fields if keys[identity(row, key_fields)] <= 1 else ()
                match = select_target(target, name, source_id, values, effective_key, allow_unkeyed_new)
                created = not bool(match)
                if match:
                    compare_existing(match, values, name, source_id)
                    result[f'{name}:preserved'] += 1
                else:
                    model = target[name].sudo().with_context(active_test=False, tracking_disable=True)
                    if name == 'ab_crm_workspace_read':
                        user_id = values['user_id']
                        token = session_tokens.get(user_id)
                        if token is None:
                            profiles = target['ab_employee_access'].sudo().search([
                                ('employee_id', '=', values['employee_id']),
                            ], limit=2)
                            if len(profiles) != 1:
                                raise RecoveryError(f'No unique staff profile for read position {source_id}')
                            token = secrets.token_urlsafe(32)
                            session = target['ab_crm_chatter_session'].sudo().create({
                                'token_hash': hashlib.sha256(token.encode()).hexdigest(),
                                'user_id': user_id,
                                'employee_id': values['employee_id'],
                                'profile_id': profiles.id,
                                'expires_at': fields.Datetime.now() + timedelta(minutes=10),
                                'device_uid': 'crm-recovery',
                            })
                            recovery_sessions |= session
                            session_tokens[user_id] = token
                        model = model.with_user(user_id).sudo().with_context(ab_chatter_session_token=token)
                    match = model.create(values)
                    target['ir.model.data'].sudo().create({
                        'module': 'crm_recovery', 'name': marker_name(name, source_id),
                        'model': name, 'res_id': match.id, 'noupdate': True,
                    })
                    result[f'{name}:created'] += 1
                mapping[name][source_id] = match.id
                if deferred and created:
                    pending.append((name, match.id, deferred))
        for name, record_id, deferred in pending:
            values = {}
            for field_name, source_id in deferred.items():
                relation = target[name]._fields[field_name].comodel_name
                if source_id not in mapping[relation]:
                    raise RecoveryError(f'Deferred relation {name}.{field_name} is unavailable')
                values[field_name] = mapping[relation][source_id]
            target[name].sudo().browse(record_id).write(values)
        result.update(merge_attachments(source, target, mapping))
        if recovery_sessions:
            recovery_sessions.write({'state': 'closed'})
        if any(key.endswith(':created') and count for key, count in result.items()):
            target['ab_crm_conversation'].sudo().with_context(active_test=False).browse(
                list(mapping['ab_crm_conversation'].values())
            )._queue_read_index()
    finally:
        for flag, token in reversed(tokens):
            flag.reset(token)
    return result


def main():
    parser = argparse.ArgumentParser(description='Compare and merge an isolated CRM restore into a local target')
    parser.add_argument('--config', required=True)
    parser.add_argument('--odoo-root', default='/opt/odoo19/server')
    parser.add_argument('--service-config-archive', required=True)
    parser.add_argument('--source-db', required=True)
    parser.add_argument('--target-db', required=True)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--production-target', action='store_true')
    args = parser.parse_args()
    if args.source_db == args.target_db:
        parser.error('Source and target must differ')
    if args.production_target:
        if args.source_db != 'crm_recovery_source' or args.target_db != 'crm19':
            parser.error('Production mode requires crm_recovery_source and crm19 exactly')
    elif not args.target_db.startswith('crm_recovery_'):
        parser.error('Target must be an isolated crm_recovery_ database')
    if not Path(args.config).is_file():
        parser.error('Odoo config is unavailable')
    if not Path(args.service_config_archive).is_file():
        parser.error('Protected service configuration archive is unavailable')
    if not (Path(args.odoo_root) / 'odoo' / '__main__.py').is_file():
        parser.error('Odoo source root is unavailable')
    sys.path.insert(0, args.odoo_root)
    import odoo
    from odoo import api, SUPERUSER_ID
    from odoo.modules.registry import Registry
    odoo.tools.config.parse_config(['-c', args.config])
    services = service_inventory(args.service_config_archive)
    with Registry(args.source_db).cursor() as source_cr, Registry(args.target_db).cursor() as target_cr:
        source = api.Environment(source_cr, SUPERUSER_ID, {})
        target = api.Environment(target_cr, SUPERUSER_ID, {})
        inventory = preflight(source, target, services)
        if args.apply:
            accounts = target['ab_crm_messaging_account'].sudo().with_context(active_test=False)
            if accounts.search_count([('enabled', '=', True)]) or accounts.search_count([('outgoing_enabled', '=', True)]):
                raise RecoveryError('Disable target account traffic before applying recovery')
            changes = apply(source, target, services)
            target_cr.commit()
            print(json.dumps({'inventory': inventory, 'result': changes}, sort_keys=True))
        else:
            print(json.dumps({'inventory': inventory}, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except RecoveryError as error:
        print(f'Recovery stopped: {error}', file=sys.stderr)
        sys.exit(2)
    except Exception as error:
        print(f'Recovery stopped: {type(error).__name__}; transaction not committed', file=sys.stderr)
        sys.exit(1)
