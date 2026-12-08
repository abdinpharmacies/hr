from math import isfinite

from odoo import _, fields, models
from odoo.exceptions import AccessError


_REMAPPING = object()
_SKIP = object()
_INTERNAL_FIELDS = frozenset({
    'id', 'display_name', 'create_uid', 'create_date', 'write_uid', 'write_date',
    'db_serial', 'res_id', 'header_id', 'line_ids', 'json_metadata', 'active', 'company_id',
})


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


def _many2one_value(record, field, raw):
    # Accept a portable, explicit reference, not a raw Branch ID.
    if not isinstance(raw, dict) or raw.keys() != {'xml_id'} or not isinstance(raw['xml_id'], str):
        return _SKIP
    target = record.env.ref(raw['xml_id'], raise_if_not_found=False)
    if not target or target._name != field.comodel_name or not target.has_access('read'):
        return _SKIP
    header = record.header_id if 'header_id' in record._fields else record
    store = header.store_id
    if target._name == 'ab_store' and target != store:
        return _SKIP
    scopes = [('store_id', 'ab_store', store), ('company_id', 'res.company', store.sales_company_id)]
    for key, model, allowed in scopes:
        scope = target._fields.get(key)
        if scope and scope.type == 'many2one' and scope.comodel_name == model:
            if not target._has_field_access(scope, 'read') or target[key] and target[key] != allowed:
                return _SKIP
    return target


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
