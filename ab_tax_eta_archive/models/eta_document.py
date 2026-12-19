import json
from collections import defaultdict
from datetime import datetime, timezone

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


def update_eta_document(record, values):
    """Invalidate normalized details only when the upstream summary changed."""
    if (record.raw_json == values['raw_json'] and
            ('detail_json' not in values or record.detail_json == values['detail_json'])):
        # Date regrouping and precision recovery do not change the downloaded
        # document, including documents issued before their submission day.
        unchanged_source_values = {}
        if record.report_date != values['report_date']:
            unchanged_source_values['report_date'] = values['report_date']
        if record.total != float(values['total']):
            unchanged_source_values['total'] = values['total']
        if not unchanged_source_values:
            return
        values = unchanged_source_values
    old_day = record.report_date
    values = dict(values)
    if 'raw_json' in values and 'detail_json' not in values:
        values.update(detail_json=False, detail_error=False, detail_attempt_at=False)
    record.write(values)
    exports = record.env['ab_tax_eta_archive_export']
    kind = 'invoice' if record._name.endswith('invoice') else 'receipt'
    for day in {old_day, record.report_date}:
        exports._queue_generation(record.config_id, day, kind, record.direction)


def align_eta_issue_dates(records, config):
    """Correct the date grouping while preserving the source and UUID details."""
    moved = defaultdict(list)
    affected = set()
    for record in records:
        if not record.issued_at:
            continue
        day = config._local_date(record.issued_at)
        if record.report_date != day:
            moved[day].append(record.id)
            affected.update(((record.direction, record.report_date), (record.direction, day)))
    for day, ids in moved.items():
        records.browse(ids).write({'report_date': day})
    exports = records.env['ab_tax_eta_archive_export']
    kind = 'invoice' if records._name.endswith('invoice') else 'receipt'
    for direction, day in affected:
        exports._queue_generation(config, day, kind, direction)


def eta_datetime(value):
    if not value:
        return False
    try:
        if not isinstance(value, str):
            raise TypeError
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValidationError(_('ETA returned a timestamp without a time zone.'))
        return parsed.astimezone(timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValidationError(_('ETA returned an invalid document timestamp.')) from exc


def eta_report_date(value, config):
    return config._local_date(eta_datetime(value))


def eta_vat_amount(detail_json):
    if not detail_json:
        return 0.0
    try:
        detail = json.loads(detail_json)
        return float((detail.get('taxes') or {}).get('T1') or 0.0)
    except (TypeError, ValueError, AttributeError):
        return 0.0


def eta_dashboard_amounts(detail_json, total, currency):
    try:
        detail = json.loads(detail_json) if detail_json else {}
        return (detail.get('total') if detail.get('total') is not None else total,
                detail.get('currency') or currency or 'EGP')
    except (TypeError, ValueError, AttributeError):
        return total, currency or 'EGP'


def compute_eta_detail_state(records):
    """Read only IDs, never prefetch large archived payloads for a status badge."""
    persisted = records.filtered(lambda record: isinstance(record.id, int))
    scope = fields.Domain('id', 'in', persisted.ids)
    has_detail = (fields.Domain('detail_json', '!=', False) &
                  fields.Domain('detail_json', '!=', ''))
    ready = set(persisted.search(scope & has_detail).ids) if persisted else set()
    failed = set(persisted.search(scope & ~has_detail &
                                 fields.Domain('detail_error', '!=', False)).ids) if persisted else set()
    for record in records:
        if isinstance(record.id, int):
            record.detail_state = 'ready' if record.id in ready else 'error' if record.id in failed else 'pending'
        else:
            record.detail_state = ('ready' if record.detail_json else
                                   'error' if record.detail_error else 'pending')


class EtaInvoice(models.Model):
    _name = 'ab_tax_eta_archive_invoice'
    _description = 'ETA Invoice'
    _order = 'report_date desc, received_at desc, id desc'
    _rec_name = 'internal_id'

    config_id = fields.Many2one('ab_tax_eta_archive_config', required=True, ondelete='restrict', readonly=True)
    uuid = fields.Char(required=True, index=True, readonly=True)
    internal_id = fields.Char(readonly=True)
    submission_uuid = fields.Char(readonly=True)
    direction = fields.Selection([('sent', 'Sent'), ('received', 'Received')], required=True, index=True, readonly=True)
    document_type = fields.Char(readonly=True)
    status = fields.Char(readonly=True)
    issuer_id = fields.Char(readonly=True)
    issuer_name = fields.Char(readonly=True)
    receiver_id = fields.Char(readonly=True)
    receiver_name = fields.Char(readonly=True)
    issued_at = fields.Datetime(readonly=True)
    received_at = fields.Datetime(required=True, index=True, readonly=True)
    report_date = fields.Date(string='Issue Date', required=True, index=True, readonly=True)
    total = fields.Float(digits=(18, 5), readonly=True)
    currency = fields.Char(readonly=True)
    raw_json = fields.Text(readonly=True, groups='ab_tax_eta_archive.group_eta_manager')
    detail_json = fields.Text(readonly=True, groups='ab_tax_eta_archive.group_eta_manager')
    detail_raw_json = fields.Text(readonly=True, groups='ab_tax_eta_archive.group_eta_manager')
    detail_error = fields.Char(readonly=True)
    detail_attempt_at = fields.Datetime(string='UUID Detail Last Attempt', readonly=True)
    detail_state = fields.Selection(
        [('pending', 'Pending'), ('ready', 'Ready'), ('error', 'Error')],
        string='UUID Detail', compute='_compute_detail_state', compute_sudo=True)
    vat_amount = fields.Float(string='VAT (T1)', digits=(18, 5),
                              compute='_compute_vat_amount', compute_sudo=True, store=True)
    detail_total = fields.Float(string='Document Amount', digits=(18, 5),
                                compute='_compute_vat_amount', compute_sudo=True, store=True)
    detail_currency = fields.Char(string='Document Currency',
                                   compute='_compute_vat_amount', compute_sudo=True, store=True)

    # Depending on detail_json would make ORM read() prefetch the entire payload
    # before invoking this nonstored compute. write_date invalidates on writes
    # without fetching that payload, including same-second updates.
    @api.depends('write_date')
    def _compute_detail_state(self):
        compute_eta_detail_state(self)

    @api.depends('detail_json', 'total', 'currency')
    def _compute_vat_amount(self):
        for record in self:
            record.vat_amount = eta_vat_amount(record.detail_json)
            record.detail_total, _source_currency = eta_dashboard_amounts(
                record.detail_json, record.total, record.currency)
            record.detail_currency = record.currency

    _unique_uuid = models.Constraint('UNIQUE(config_id, uuid, direction)', 'ETA invoice UUID must be unique per connection and direction.')
    _submission_window = models.Index('(config_id, direction, received_at)')
    _pending_details = models.Index(
        "(config_id, report_date DESC, issued_at DESC NULLS LAST, id DESC) "
        "WHERE detail_json IS NULL OR detail_json = ''")

    def _eta_values(self, item, direction, config):
        if (not isinstance(item, dict) or not isinstance(item.get('uuid'), str) or not item['uuid'].strip() or
                not item.get('dateTimeReceived') or not item.get('dateTimeIssued')):
            raise ValidationError(_('ETA returned an invoice without a UUID, issue timestamp, or received timestamp.'))
        return {
            'config_id': config.id, 'uuid': item['uuid'], 'internal_id': item.get('internalId'),
            'submission_uuid': item.get('submissionUUID'), 'direction': direction,
            'document_type': item.get('typeName'), 'status': item.get('status'),
            'issuer_id': item.get('issuerId'), 'issuer_name': item.get('issuerName'),
            'receiver_id': item.get('receiverId'), 'receiver_name': item.get('receiverName'),
            'issued_at': eta_datetime(item.get('dateTimeIssued')),
            'received_at': eta_datetime(item['dateTimeReceived']),
            'report_date': eta_report_date(item['dateTimeIssued'], config),
            'total': item.get('total') or 0.0,
            'currency': 'EGP',
            'raw_json': json.dumps(item, ensure_ascii=False, sort_keys=True),
        }


class EtaReceipt(models.Model):
    _name = 'ab_tax_eta_archive_receipt'
    _description = 'ETA Receipt'
    _order = 'report_date desc, received_at desc, id desc'
    _rec_name = 'receipt_number'

    config_id = fields.Many2one('ab_tax_eta_archive_config', required=True, ondelete='restrict', readonly=True)
    uuid = fields.Char(required=True, index=True, readonly=True)
    receipt_number = fields.Char(readonly=True)
    pos_serial_number = fields.Char(readonly=True, index=True)
    submission_uuid = fields.Char(readonly=True)
    direction = fields.Selection([('sent', 'Sent'), ('received', 'Received')], required=True, index=True, readonly=True)
    document_type = fields.Char(readonly=True)
    status = fields.Char(readonly=True)
    issuer_id = fields.Char(readonly=True)
    issuer_name = fields.Char(readonly=True)
    receiver_id = fields.Char(readonly=True)
    receiver_name = fields.Char(readonly=True)
    issued_at = fields.Datetime(readonly=True)
    received_at = fields.Datetime(required=True, index=True, readonly=True)
    report_date = fields.Date(string='Issue Date', required=True, index=True, readonly=True)
    total = fields.Float(digits=(18, 5), readonly=True)
    currency = fields.Char(readonly=True)
    raw_json = fields.Text(readonly=True, groups='ab_tax_eta_archive.group_eta_manager')
    detail_json = fields.Text(readonly=True, groups='ab_tax_eta_archive.group_eta_manager')
    detail_raw_json = fields.Text(readonly=True, groups='ab_tax_eta_archive.group_eta_manager')
    detail_error = fields.Char(readonly=True)
    detail_attempt_at = fields.Datetime(string='UUID Detail Last Attempt', readonly=True)
    detail_state = fields.Selection(
        [('pending', 'Pending'), ('ready', 'Ready'), ('error', 'Error')],
        string='UUID Detail', compute='_compute_detail_state', compute_sudo=True)
    vat_amount = fields.Float(string='VAT (T1)', digits=(18, 5),
                              compute='_compute_vat_amount', compute_sudo=True, store=True)
    detail_total = fields.Float(string='Document Amount', digits=(18, 5),
                                compute='_compute_vat_amount', compute_sudo=True, store=True)
    detail_currency = fields.Char(string='Document Currency',
                                   compute='_compute_vat_amount', compute_sudo=True, store=True)

    @api.depends('write_date')
    def _compute_detail_state(self):
        compute_eta_detail_state(self)

    @api.depends('detail_json', 'total', 'currency')
    def _compute_vat_amount(self):
        for record in self:
            record.vat_amount = eta_vat_amount(record.detail_json)
            record.detail_total, record.detail_currency = eta_dashboard_amounts(
                record.detail_json, record.total, record.currency)

    _unique_uuid = models.Constraint('UNIQUE(config_id, uuid, direction)', 'ETA receipt UUID must be unique per connection and direction.')
    _submission_window = models.Index('(config_id, direction, received_at)')
    _pending_details = models.Index(
        "(config_id, report_date DESC, issued_at DESC NULLS LAST, id DESC) "
        "WHERE detail_json IS NULL OR detail_json = ''")

    def _eta_values(self, item, direction, config):
        if (not isinstance(item, dict) or not isinstance(item.get('uuid'), str) or not item['uuid'].strip() or
                not item.get('dateTimeReceived') or not item.get('dateTimeIssued')):
            raise ValidationError(_('ETA returned a receipt without a UUID, issue timestamp, or received timestamp.'))
        remote_direction = str(item.get('direction') or '').strip().lower()
        if ((remote_direction == 'received' and direction != 'received') or
                (remote_direction in ('submitted', 'sent') and direction != 'sent')):
            raise ValidationError(_('ETA returned a receipt for the opposite direction.'))
        return {
            'config_id': config.id, 'uuid': item['uuid'], 'receipt_number': item.get('receiptNumber'),
            'pos_serial_number': item.get('posSerialNumber') or item.get('deviceSerialNumber'),
            'submission_uuid': item.get('submissionUuid'), 'direction': direction,
            'document_type': item.get('typeName'), 'status': item.get('status'),
            'issuer_id': item.get('issuerId'), 'issuer_name': item.get('issuerName'),
            'receiver_id': item.get('receiverId'), 'receiver_name': item.get('receiverName'),
            'issued_at': eta_datetime(item.get('dateTimeIssued')),
            'received_at': eta_datetime(item['dateTimeReceived']),
            'report_date': eta_report_date(item['dateTimeIssued'], config),
            'total': item.get('totalAmount') or 0.0,
            'currency': item.get('currency') or 'EGP',
            'raw_json': json.dumps(item, ensure_ascii=False, sort_keys=True),
        }
