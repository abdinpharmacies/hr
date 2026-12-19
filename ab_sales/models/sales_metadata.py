import json
from math import isfinite

from odoo import _, fields, models
from odoo.exceptions import AccessError, ValidationError


_REMAPPING = object()
_SKIP = object()
_INTERNAL_FIELDS = frozenset({
    'id', 'display_name', 'create_uid', 'create_date', 'write_uid', 'write_date',
    'db_serial', 'res_id', 'header_id', 'line_ids', 'json_metadata', 'json_message', 'active', 'company_id',
})
_SECRET_FIELDS = frozenset({
    'authorization', 'api_key', 'password', 'secret', 'access_token', 'session_token', 'decryption_key',
})


def sync_metadata_input(value):
    """Validate the optional transport object, not the individual business values."""
    def valid(item, depth=0):
        if depth > 8:
            return False
        if isinstance(item, dict):
            return all(isinstance(key, str) and 0 < len(key) <= 128
                       and key.lower().replace('-', '_') not in _SECRET_FIELDS
                       and '\x00' not in key and valid(child, depth + 1) for key, child in item.items())
        if isinstance(item, list):
            return all(valid(child, depth + 1) for child in item)
        return (item is None or type(item) in (bool, int) or
                type(item) is float and isfinite(item) or isinstance(item, str) and '\x00' not in item)

    if not isinstance(value, dict) or len(value) > 64 or not valid(value):
        raise ValidationError(_('Invalid sales stock request.'))
    try:
        size = len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode())
    except (ValueError, UnicodeError):
        raise ValidationError(_('Invalid sales stock request.')) from None
    if size > 32768:
        raise ValidationError(_('Invalid sales stock request.'))
    return value


def with_sync_metadata(payload, optional):
    if not optional:
        return payload
    existing = sync_metadata_input(payload.get('json_metadata', {}))
    if existing.keys() & optional.keys():
        raise ValidationError(_('Invalid sales stock request.'))
    return dict(payload, json_metadata=sync_metadata_input({**existing, **optional}))


def sales_metadata(payload, mapped):
    """Capture extensions without interpreting them as ORM values."""
    explicit = payload.get('json_metadata', {})
    if not isinstance(explicit, dict):
        raise ValueError('Invalid metadata object')
    extra = {key: value for key, value in payload.items() if key not in mapped and key != 'json_metadata'}
    if extra.keys() & explicit.keys():
        raise ValueError('Duplicate metadata key')
    return {**extra, **explicit} or False


def is_sales_metadata_remap(records):
    return records.env.su and records.env.context.get('_sales_metadata_remap') is _REMAPPING


def _scalar_value(record, field, value):
    kind = field.type
    if kind in ('char', 'text') and isinstance(value, str) and '\\x00' not in value:
        if not field.size or len(value) <= field.size:
            return value
    if kind == 'boolean' and type(value) is bool:
        return value
    if kind == 'integer' and type(value) is int and -2**31 <= value < 2**31:
        return value
    if kind == 'float' and type(value) in (int, float) and abs(value) <= 10**12 and isfinite(value):
        return value
    if kind == 'selection' and isinstance(value, str) and value in field.get_values(record.env):
        return value
    if kind == 'json':
        return value
    if kind in ('date', 'datetime') and isinstance(value, str):
        convert = fields.Date.to_date if kind == 'date' else fields.Datetime.to_datetime
        try:
            parsed = convert(value)
            if parsed and str(parsed) == value:
                return parsed
        except (TypeError, ValueError):
            pass
    return _SKIP


def _scoped_many2one_value(env, store, field, raw):
    # Accept a portable, explicit reference, not a raw Branch ID.
    if not isinstance(raw, dict) or raw.keys() != {'xml_id'} or not isinstance(raw['xml_id'], str):
        return _SKIP
    try:
        target = env.ref(raw['xml_id'], raise_if_not_found=False)
    except ValueError:
        return _SKIP
    if not target or not target.exists() or target._name != field.comodel_name or not target.has_access('read'):
        return _SKIP
    if target._name == 'ab_store' and target != store:
        return _SKIP
    scopes = [('store_id', 'ab_store', store), ('company_id', 'res.company', store.sales_company_id)]
    for key, model, allowed in scopes:
        scope = target._fields.get(key)
        if scope and scope.type == 'many2one' and scope.comodel_name == model:
            if not target._has_field_access(scope, 'read') or target[key] and target[key] != allowed:
                return _SKIP
    return target


def _many2one_value(record, field, raw):
    header = record.header_id if 'header_id' in record._fields else record
    return _scoped_many2one_value(record.env, header.store_id, field, raw)


def sync_header_values(model, store, optional, *, allowed=(), known=(), max_lengths=None):
    """Keep source values; only explicitly approved optional fields can become ORM values."""
    raw = sync_metadata_input(optional)
    vals, issues = {}, []
    for key, value in raw.items():
        if key in known:
            continue
        field = model._fields.get(key)
        if (key not in allowed or key in _INTERNAL_FIELDS or not field or field.required or not field.store
                or field.related or field.compute or field.company_dependent or field.translate
                or not model._has_field_access(field, 'write')):
            issues.append(dict(field=key, code='unsupported_optional_field'))
            continue
        if value is None or (value is False and field.type != 'boolean'):
            continue  # Leave the Central default in place.
        converted = (_scoped_many2one_value(model.env, store, field, value) if field.type == 'many2one'
                     else _scalar_value(model, field, value))
        limit = (max_lengths or {}).get(key)
        if converted is _SKIP or (limit is not None and (not value.strip() or len(value) > limit)):
            code = 'unresolved_reference' if field.type == 'many2one' else 'invalid_optional_value'
            issues.append(dict(field=key, code=code))
        else:
            vals[key] = converted.id if field.type == 'many2one' else converted
    return dict(vals, json_metadata=dict(raw) or False,
                json_message={'state': 'accepted_with_warnings', 'issues': issues} if issues else False)


def merge_sync_evidence(record, values):
    """Keep the first observed value for a field; append each warning only once."""
    previous = record.json_metadata or {}
    incoming = values['json_metadata'] or {}
    result = {}
    added = {key: value for key, value in incoming.items() if key not in previous}
    limited = False
    if added:
        try:
            sync_metadata_input({**previous, **added})
        except ValidationError:
            added = {}
            limited = True
    if added:
        result['json_metadata'] = {**previous, **added}
    message = record.json_message or {}
    issues = list(message.get('issues', []))
    candidates = list((values['json_message'] or {}).get('issues', []))
    candidates.extend(dict(field=key, code='conflicting_optional_value')
                      for key in previous.keys() & incoming.keys() if previous[key] != incoming[key])
    for issue in candidates:
        if len(issues) >= 127:
            limited = True
            break
        if issue not in issues:
            issues.append(issue)
    limit_issue = {'code': 'metadata_limit_reached'}
    if limited and limit_issue not in issues:
        issues.append(limit_issue)
    if issues != message.get('issues', []):
        result['json_message'] = dict(message, state=message.get('state', 'accepted_with_warnings'), issues=issues)
    if result:
        record.write(result)


class SalesMetadata(models.AbstractModel):
    _name = 'ab_sales_metadata'
    _description = 'Received sales metadata'

    json_metadata = fields.Json(string='JSON Metadata', readonly=True, copy=False, groups='base.group_system')

    _sales_metadata_protected = frozenset()

    def action_remap_sales_metadata(self):
        if not self.env.is_system():
            raise AccessError(_('Only system administrators can remap sales metadata.'))
        changed = self._remap_sales_metadata()
        if 'line_ids' in self._fields:
            changed += self.line_ids._remap_sales_metadata()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Remap Sales Metadata'),
                'message': _('Records updated: %s', changed),
                'type': 'success' if changed else 'info',
            },
        }

    def _remap_sales_metadata(self):
        self.check_access('read')
        fields_by_name = self._fields
        protected = _INTERNAL_FIELDS | self._sales_metadata_protected
        changed = 0
        for record in self:
            if not record.json_metadata:
                continue
            remaining = dict(record.json_metadata)
            updates = {}
            for key, raw in record.json_metadata.items():
                field = fields_by_name.get(key)
                if (
                    not field or key in protected or not field.store or field.compute or field.related
                    or field.company_dependent or field.translate
                    or not record._has_field_access(field, 'read')
                    or not record._has_field_access(field, 'write')
                ):
                    continue
                if field.type == 'many2one':
                    value = _many2one_value(record, field, raw)
                    if value is not _SKIP:
                        current = record[key]
                        if not current:
                            updates[key] = value.id
                        if not current or current == value:
                            remaining.pop(key)
                    continue
                value = _scalar_value(record, field, raw)
                if value is _SKIP:
                    continue
                current = record[key]
                # SQL NULL reads as 0/False for some types; do not overwrite an
                # explicitly stored zero or False.
                if record._cache[key] is None or current == '':
                    updates[key] = value
                elif type(current) is not type(value) or current != value:
                    continue
                remaining.pop(key)
            if remaining != record.json_metadata:
                record.sudo().with_context(_sales_metadata_remap=_REMAPPING).write({
                    **updates, 'json_metadata': remaining or False,
                })
                changed += 1
        return changed
