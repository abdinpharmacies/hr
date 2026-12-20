import base64
import binascii
import hashlib
import io
import json
import logging
import math
import time
import zipfile
import zlib
from xml.etree import ElementTree
from functools import partial
from itertools import groupby
from datetime import datetime, timedelta
from urllib.parse import quote

import pytz

import requests
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import IllegalCharacterError

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools.misc import format_datetime
from .eta_sync import EtaRequestDeferred, eta_failure_message, eta_task_lock, eta_cron_transaction

_logger = logging.getLogger(__name__)

CATEGORIES = (
    ('received_invoice', 'Invoices received', 'invoice', 'received'),
    ('sent_invoice', 'Invoices sent', 'invoice', 'sent'),
    ('sent_receipt', 'Receipts sent', 'receipt', 'sent'),
    ('received_receipt', 'Receipts received', 'receipt', 'received'),
)
EXPORT_FORMAT_VERSION = 5
ETA_DETAIL_BATCH_SIZE = 80
ETA_DETAIL_ORDER = 'report_date desc, issued_at desc NULLS LAST, id desc'
ETA_DETAIL_ROW_ORDER = 'detail_attempt_at asc NULLS FIRST, id'


def xlsx_data_rows(content, uuid_column):
    """Count actual data rows containing the document ID, not styled empty rows."""
    count = 0
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        with archive.open('xl/worksheets/sheet1.xml') as sheet:
            for _event, row in ElementTree.iterparse(sheet, events=('end',)):
                if row.tag.rsplit('}', 1)[-1] != 'row':
                    continue
                if row.get('r') != '1':
                    for cell in row:
                        if ''.join(ch for ch in cell.get('r', '') if ch.isalpha()) == uuid_column:
                            if any(node.tag.rsplit('}', 1)[-1] in ('t', 'v') and (node.text or '').strip()
                                   for node in cell.iter()):
                                count += 1
                            break
                row.clear()
    return count

INVOICE_HEADERS = ('مسلسل', 'تفاصيل', 'نوع المستند', 'نسخة المستند', 'الحالة',
                   'تاريخ الإصدار', 'تاريخ التقديم', 'عملة الفاتورة', 'إجمالى المبيعات',
                   'قيمة الفاتورة', 'ضريبة القيمة المضافة', 'T1%', 'خصم الفاتورة',
                   'إجمالى الفاتورة', 'الرقم الداخلى', 'الرقم الإلكترونى',
                   'الرقم الضريبى للبائع', 'إسم البائع', 'عنوان البائع',
                   'الرقم الضريبى للمشترى', 'إسم المشترى', 'عنوان المشترى',
                   'مرجع طلب الشراء', 'وصف طلب الشراء', 'مرجع طلب المبيعات',
                   'وصف طلب المبيعات', 'التوقيع الإلكترونى', 'الرابط الخارجى')
PURCHASE_HEADERS = INVOICE_HEADERS[:11] + (
    'T1%', 'ضريبة الجدول النسبية', 'T2%', 'الخصم تحت حساب الضريبة', 'T4%',
    'رسوم أخرى', 'T12%', 'خصم الفاتورة', 'خصم إضافى', 'إجمالى الفاتورة',
    'الرقم الداخلى', 'الرقم الإلكترونى', 'الرقم الضريبى للبائع', 'إسم البائع',
    'عنوان البائع', 'الرقم الضريبى للمشترى', 'إسم المشترى', 'عنوان المشترى',
    'مرجع طلب الشراء', 'وصف طلب الشراء', 'مرجع طلب المبيعات',
    'وصف طلب المبيعات', 'التوقيع الإلكترونى', 'الرابط الخارجى', 'خدمة التوصيل')
RECEIPT_HEADERS = ('مسلسل', 'تفاصيل', 'نوع الإيصال', 'الحالة', 'تاريخ الإصدار',
                   'تاريخ الإستلام', 'عملة الإيصال', 'سعر الصرف', 'المبيعات',
                   'خصم تجارى', 'قيمة الإيصال', 'ضريبة القيمة المضافة',
                   'خصم الأصناف', 'إجمالى الإيصال', 'رقم الإيصال',
                   'الرقم الإلكترونى', 'سيريال نقطة البيع', 'إسم نقطة البيع',
                   'الرقم الضريبى للبائع', 'إسم البائع', 'عنوان البائع',
                   'الرقم الضريبى للمشترى', 'إسم المشترى', 'رقم المشترى')


def _address(value):
    if not isinstance(value, dict):
        return ''
    return ' '.join(str(value[key]).strip() for key in (
        'buildingNumber', 'street', 'regionCity', 'governate', 'country') if value.get(key))


def _taxes(value):
    totals = dict.fromkeys(('T1', 'T2', 'T4', 'T12'), 0)
    for item in _object_list([] if value is None else value):
        code = item.get('taxType')
        if not isinstance(code, str) or not code.strip():
            raise ValueError(_('ETA financial amount is missing or invalid.'))
        code = code.strip().upper()
        if code in totals:
            totals[code] = _financial_number(totals[code] + _financial_number(item.get('amount')))
    return totals


def _object_list(value):
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ValueError(_('ETA returned an invalid JSON response.'))
    return value


def _financial_number(value):
    if value is None or isinstance(value, bool):
        raise ValueError(_('ETA financial amount is missing or invalid.'))
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(_('ETA financial amount is missing or invalid.')) from exc
    if not math.isfinite(number):
        raise ValueError(_('ETA financial amount is not finite.'))
    return number


def _validated_detail(values):
    if (not isinstance(values, dict) or not isinstance(values.get('taxes'), dict)
            or not isinstance(values.get('rates', {}), dict)):
        raise ValueError(_('ETA returned an invalid JSON response.'))
    for name in ('sales', 'net', 'total', 'discount', 'extra_discount',
                 'commercial_discount', 'items_discount', 'exchange_rate'):
        if name == 'total' or values.get(name) is not None:
            values[name] = _financial_number(values.get(name))
    for key in ('taxes', 'rates'):
        for code, value in values.get(key, {}).items():
            if key == 'taxes' or value is not None:
                values[key][code] = _financial_number(value)
    return values


def _tax_rates(lines):
    result = {}
    for line in lines:
        taxes = line.get('taxableItems')
        for tax in _object_list([] if taxes is None else taxes):
            code = str(tax.get('taxType') or '').strip().upper()
            if code in ('T1', 'T2', 'T4', 'T12'):
                result.setdefault(code, tax.get('rate'))
    return result


def _signature_name(signatures, fallback):
    for item in signatures if isinstance(signatures, list) else []:
        if not isinstance(item, dict):
            continue
        if item.get('signerName') or item.get('name'):
            return item.get('signerName') or item.get('name')
        if not item.get('value'):
            continue
        try:
            from cryptography.hazmat.primitives.serialization import pkcs7
            from cryptography.x509.oid import NameOID
            certificates = pkcs7.load_der_pkcs7_certificates(
                base64.b64decode(item['value']))
            for certificate in certificates:
                names = certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
                if names and certificate.subject != certificate.issuer:
                    return names[0].value
        except (ImportError, ValueError, TypeError, binascii.Error):
            continue
    return fallback


_INVOICE_XML_ARRAYS = {
    'invoiceLines': 'invoiceLine',
    'taxableItems': 'taxableItem',
    'taxTotals': 'taxTotal',
    'signatures': 'signature',
    'references': 'reference',
}


class _InvoiceXMLTreeBuilder(ElementTree.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError('DTD is forbidden in ETA invoice XML')


def _invoice_xml_name(element):
    name = element.tag.rsplit('}', 1)[-1]
    return 'uuid' if name.lower() == 'uuid' else name[:1].lower() + name[1:]


def _invoice_xml_value(element):
    """Convert ETA's XML elements and explicit array wrappers into detail objects."""
    item_name = _INVOICE_XML_ARRAYS.get(_invoice_xml_name(element))
    if item_name or len(element):
        if (element.text or '').strip() or any((child.tail or '').strip() for child in element):
            raise ValueError('Unexpected text in ETA invoice XML container')
    if item_name:
        if any(_invoice_xml_name(child) != item_name for child in element):
            raise ValueError('Unexpected ETA invoice XML array element')
        return [_invoice_xml_value(child) for child in element]
    if not len(element):
        return element.text or ''
    result = {}
    for child in element:
        name = _invoice_xml_name(child)
        if name in result:
            raise ValueError('Duplicate ETA invoice XML element')
        result[name] = _invoice_xml_value(child)
    return result


def _invoice_xml_body(source):
    try:
        parser = ElementTree.XMLParser(target=_InvoiceXMLTreeBuilder())
        root = ElementTree.fromstring(source, parser=parser)
        if _invoice_xml_name(root) != 'document':
            raise ValueError('Unexpected ETA invoice XML root')
        return _invoice_xml_value(root)
    except (ElementTree.ParseError, ValueError, RecursionError) as exc:
        raise ValueError(_('ETA returned an invalid invoice XML document.')) from exc


def _detail_values(payload, kind, expected_uuid=None):
    if not isinstance(payload, dict):
        raise ValueError(_('ETA returned an invalid JSON response.'))
    outer_uuid = payload.get('uuid')
    key = 'document' if kind == 'invoice' else 'receipt'
    body = payload.get(key)
    if not body and isinstance(payload.get('result'), dict):
        payload = payload['result']
        body = payload.get(key)
    if isinstance(body, str):
        body = body.lstrip('\ufeff \t\r\n')
        if kind == 'invoice' and body.startswith('<'):
            body = _invoice_xml_body(body)
        else:
            try:
                body = json.loads(body)
            except ValueError as exc:
                raise ValueError(f'ETA {kind}: {key} contains invalid JSON text') from exc
    markers = (('issuer', 'receiver', 'invoiceLines') if kind == 'invoice'
               else ('seller', 'documentType', 'itemData'))
    if not body and all(marker in payload for marker in markers):
        body = payload
    if not isinstance(body, dict):
        raise ValueError(
            f'ETA {kind}: {key} object missing; body_type={type(body).__name__}; '
            f'response_keys={",".join(sorted(str(name) for name in payload)[:20])}')
    if expected_uuid and any(value != expected_uuid
                             for value in (outer_uuid, payload.get('uuid'), body.get('uuid')) if value is not None):
        raise ValueError(_('ETA detail UUID does not match the requested document.'))
    missing_fields = [marker for marker in markers if marker not in body]
    if missing_fields:
        raise ValueError(
            f'ETA {kind}: {key} missing fields={",".join(missing_fields)}; '
            f'body_keys={",".join(sorted(str(name) for name in body)[:20])}')
    issuer = body.get('issuer' if kind == 'invoice' else 'seller')
    receiver = body.get('receiver' if kind == 'invoice' else 'buyer')
    if kind == 'receipt' and receiver is None:
        receiver = {}
    lines = _object_list(body[markers[-1]])
    if not isinstance(issuer, dict) or not isinstance(receiver, dict):
        raise ValueError(_('ETA returned an invalid JSON response.'))
    if kind == 'invoice':
        signatures = body.get('signatures') or []
        signature = _signature_name(signatures, payload.get('issuerName') or issuer.get('name'))
        return _validated_detail({
            'version': payload.get('typeVersionName') or body.get('documentTypeVersion'),
            'currency': 'EGP',
            'sales': body.get('totalSalesAmount', payload.get('totalSales')),
            'net': body.get('netAmount', payload.get('netAmount')),
            'taxes': _taxes(body.get('taxTotals')),
            'rates': _tax_rates(lines),
            'discount': body.get('totalDiscountAmount', payload.get('totalDiscount')),
            'extra_discount': body.get('extraDiscountAmount'),
            'total': body.get('totalAmount', payload.get('total')),
            'issuer_address': _address(issuer.get('address')),
            'receiver_address': _address(receiver.get('address')),
            'purchase_ref': body.get('purchaseOrderReference'),
            'purchase_description': body.get('purchaseOrderDescription'),
            'sales_ref': body.get('salesOrderReference'),
            'sales_description': body.get('salesOrderDescription'),
            'signature': signature,
            'long_id': payload.get('longId'),
            'delivery': (body.get('delivery') or {}).get('approach')
                        if isinstance(body.get('delivery'), dict) else None,
        })
    document_type = body['documentType']
    if not isinstance(document_type, dict):
        raise ValueError(_('ETA returned an invalid JSON response.'))
    seller_address = issuer.get('branchAddress') or {}
    return _validated_detail({
        'type': document_type.get('receiptTypeNameAr') or document_type.get('receiptTypeName'),
        'type_code': document_type.get('receiptType'),
        'currency': body.get('currency'),
        'exchange_rate': body.get('exchangeRate'),
        'sales': body.get('totalSales'),
        'commercial_discount': body.get('totalCommercialDiscount'),
        'net': body.get('netAmount'),
        'taxes': _taxes(body.get('taxTotals')),
        'items_discount': body.get('totalItemsDiscount'),
        'total': body.get('totalAmount'),
        'seller_name': issuer.get('sellerName'),
        'seller_id': issuer.get('sellerId'),
        'seller_address': _address(seller_address),
        'pos_name': payload.get('submitterName') or issuer.get('branchNameAr') or issuer.get('branchName'),
        'pos_serial': issuer.get('deviceSerialNumber'),
        'buyer_name': receiver.get('buyerName'),
        'buyer_id': receiver.get('buyerId'),
        'buyer_number': receiver.get('mobileNumber'),
        'long_id': body.get('longId') or payload.get('longId'),
    })


def _excel_cell(value):
    text = '' if value is None or value is False else str(value)
    return "'" + text if text.lstrip().startswith(('=', '+', '-', '@')) else text


class EtaExport(models.Model):
    _name = 'ab_tax_eta_archive_export'
    _description = 'ETA Daily File'
    _order = 'report_date desc, category'

    config_id = fields.Many2one('ab_tax_eta_archive_config', required=True, ondelete='restrict')
    report_date = fields.Date(string='Issue Date', required=True, index=True)
    category = fields.Selection([(item[0], item[1]) for item in CATEGORIES], required=True)
    revision = fields.Integer(required=True, default=1, readonly=True)
    supersedes_id = fields.Many2one('ab_tax_eta_archive_export', readonly=True, ondelete='restrict')
    source_digest = fields.Char(readonly=True)
    source_updated_at = fields.Datetime(string='Source Updated At', readonly=True, copy=False)
    export_format_version = fields.Integer(readonly=True)
    filename = fields.Char(required=True, readonly=True)
    file_data = fields.Binary(attachment=True, readonly=True)
    file_size_mb = fields.Float(string='File Size (MB)', digits=(16, 2), readonly=True)
    record_count = fields.Integer(string='Exported Rows', readonly=True)
    checked_through = fields.Date(string='Submission Days Checked Through', readonly=True)
    telegram_sent_at = fields.Datetime(readonly=True)
    telegram_message_id = fields.Char(readonly=True)
    telegram_error = fields.Char(readonly=True)
    telegram_retry_at = fields.Datetime(readonly=True, index=True, copy=False)
    telegram_send_requested = fields.Boolean(string='Telegram Delivery Queued', readonly=True)
    generation_state = fields.Selection([
        ('waiting', 'Retrieval incomplete'), ('details', 'Details incomplete'),
        ('empty', 'No records'), ('error', 'File generation failed'),
        ('ready', 'File generated')], default='waiting', readonly=True)
    generation_error = fields.Text(readonly=True)
    generation_message = fields.Text(string='Generation Details', compute='_compute_generation_message')
    generation_requested = fields.Boolean(readonly=True, index=True)
    generation_retry_at = fields.Datetime(readonly=True)
    file_content_digest = fields.Char(readonly=True, copy=False)
    file_verified_rows = fields.Integer(string='File Rows', readonly=True, copy=False)
    archived_count = fields.Integer(string='Archived Documents', compute='_compute_detail_status')
    details_ready = fields.Integer(string='Details Ready', compute='_compute_detail_status')
    details_pending = fields.Integer(string='Details Pending', compute='_compute_detail_status')
    details_failed = fields.Integer(string='Detail Errors', compute='_compute_detail_status')
    last_detail_error = fields.Char(string='Last Detail Error', compute='_compute_detail_status')
    last_detail_fetch_at = fields.Datetime(string='Last Detail Attempt', readonly=True, copy=False)
    detail_fetched_rows = fields.Integer(string='Details Fetched in Last Batch', readonly=True, copy=False)
    detail_fetch_seconds = fields.Float(string='Last Batch Duration (Seconds)', readonly=True, copy=False)
    detail_rows_per_minute = fields.Float(string='Last Batch Rows per Minute', compute='_compute_detail_rate')
    detail_job_active = fields.Boolean(string='Detail Job Enabled', compute='_compute_detail_job', compute_sudo=True)
    detail_job_nextcall = fields.Datetime(string='Next Detail Run', compute='_compute_detail_job', compute_sudo=True)
    detail_job_lastcall = fields.Datetime(string='Last Scheduled Detail Run', compute='_compute_detail_job', compute_sudo=True)

    @api.depends('generation_state', 'generation_error', 'config_id', 'report_date', 'category')
    @api.depends_context('uid', 'tz', 'lang')
    def _compute_generation_message(self):
        for export in self:
            export.generation_message = export.generation_error
        waiting = self.filtered(lambda row: row.generation_state == 'waiting' and
                               row.config_id and row.report_date and row.category)
        for (config, category), exports in waiting.grouped(lambda row: (row.config_id, row.category)).items():
            direction, kind = category.split('_', 1)
            days = exports.mapped('report_date')
            received_by_day = dict(self.env['ab_tax_eta_archive_' + kind]._read_group(fields.Domain([
                ('config_id', '=', config.id), ('direction', '=', direction),
                ('report_date', 'in', days)]), ['report_date:day'], ['received_at:max']))
            cutoff = config._retrieval_cutoff()
            ends = {day: max(day, self._coverage_end(config, day, received_at=received_by_day.get(day),
                                                    cutoff=cutoff)) for day in days}
            runs = self.env['ab_tax_eta_archive_sync'].search(fields.Domain([
                ('config_id', '=', config.id), ('kind', '=', kind), ('direction', '=', direction),
                ('report_date', '>=', min(days)), ('report_date', '<=', max(ends.values()))]))
            by_day = {run.report_date: run for run in runs}
            for export in exports:
                export.generation_message = self._describe_retrieval_wait(
                    config, export.report_date, ends[export.report_date], by_day, cutoff)

    @api.depends('detail_fetched_rows', 'detail_fetch_seconds')
    def _compute_detail_rate(self):
        for export in self:
            export.detail_rows_per_minute = (60 * export.detail_fetched_rows / export.detail_fetch_seconds
                                            if export.detail_fetch_seconds > 0 else 0)

    @api.depends('category')
    def _compute_detail_job(self):
        for export in self:
            xmlid = 'cron_eta_receipt_uuid_details' if (export.category or '').endswith('receipt') else 'cron_eta_uuid_details'
            cron = self.env.ref('ab_tax_eta_archive.' + xmlid, raise_if_not_found=False) if export.category else False
            export.detail_job_active = bool(cron and cron.active)
            trigger = self.env['ir.cron.trigger'].search(fields.Domain('cron_id', '=', cron.id),
                order='call_at', limit=1) if cron and cron.active else False
            export.detail_job_nextcall = (min(cron.nextcall, trigger.call_at) if trigger else cron.nextcall
                                         ) if cron and cron.active else False
            export.detail_job_lastcall = cron.lastcall if cron else False

    @api.depends('config_id', 'report_date', 'category')
    @api.depends_context('uid')
    def _compute_detail_status(self):
        for export in self:
            export.archived_count = export.details_ready = export.details_pending = export.details_failed = 0
            export.last_detail_error = False
        for kind in ('invoice', 'receipt'):
            exports = self.filtered(lambda row: (row.category or '').endswith(kind) and row.config_id and row.report_date)
            if not exports:
                continue
            model = self.env['ab_tax_eta_archive_' + kind]
            domain = (fields.Domain('config_id', 'in', exports.config_id.ids) &
                      fields.Domain('report_date', 'in', exports.mapped('report_date')))
            if not self.env.su:
                # Keep the user's document rules when counting protected details.
                domain = fields.Domain('id', 'in', model._search(domain))
                model = model.sudo()
            missing = fields.Domain('detail_json', '=', False) | fields.Domain('detail_json', '=', '')
            keys = ['config_id', 'report_date:day', 'direction']
            totals = {(config.id, day, direction): count for config, day, direction, count in
                      model._read_group(domain, keys, ['__count'])}
            pending = {(config.id, day, direction): count for config, day, direction, count in
                       model._read_group(domain & missing, keys, ['__count'])}
            failures = {(config.id, day, direction): count for config, day, direction, count in
                        model._read_group(domain & missing & fields.Domain('detail_error', '!=', False),
                                          keys, ['__count'])}
            for export in exports:
                direction = 'sent' if export.category.startswith('sent_') else 'received'
                key = export.config_id.id, export.report_date, direction
                export.archived_count = totals.get(key, 0)
                export.details_pending = pending.get(key, 0)
                export.details_ready = export.archived_count - export.details_pending
                export.details_failed = failures.get(key, 0)
                if export.details_failed:
                    error = model.search(domain & missing & fields.Domain('detail_error', '!=', False) &
                                         fields.Domain('config_id', '=', export.config_id.id) &
                                         fields.Domain('report_date', '=', export.report_date) &
                                         fields.Domain('direction', '=', direction),
                                         order='detail_attempt_at desc NULLS LAST, id desc', limit=1)
                    export.last_detail_error = error.detail_error

    @api.model
    def _detail_task(self, kind):
        return 1 if kind == 'invoice' else 4

    def action_fetch_details(self):
        self.check_access('write')
        if any(not row.config_id.active or
               row.report_date < row.config_id._fetch_start_date(row.category.rsplit('_', 1)[1])
               for row in self):
            raise UserError(_('Choose an active ETA connection and a date on or after its start date.'))
        deadline = time.monotonic() + 25
        with requests.Session() as session:
            for export in self:
                _category, _label, kind, direction = next(row for row in CATEGORIES if row[0] == export.category)
                with eta_task_lock(self.env, self._detail_task(kind)) as acquired:
                    if acquired and time.monotonic() + 1 < deadline:
                        self.with_context(eta_force_detail_retry=True)._enrich_details(
                            export.config_id, kind, export.report_date, direction,
                            deadline=deadline, session=session)
                self._wake_detail_cron(kind)
                if time.monotonic() < deadline:
                    self._ensure_files(export.config_id, export.report_date, deadline=deadline)
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def _valid_file_content(self, expected_count):
        self.ensure_one()
        if not self.file_data:
            return False
        try:
            content = base64.b64decode(self.file_data, validate=True)
            digest = hashlib.sha256(content).hexdigest()
            if self.file_content_digest:
                return self.file_content_digest == digest and self.file_verified_rows == expected_count
            column = 'W' if self.category == 'received_invoice' else 'P'
            actual_count = xlsx_data_rows(content, column)
        except (binascii.Error, ValueError, TypeError, KeyError, zipfile.BadZipFile,
                zlib.error, EOFError, RuntimeError, ElementTree.ParseError):
            return False
        if actual_count != expected_count:
            return False
        self.write({'file_content_digest': digest, 'file_verified_rows': actual_count})
        return True

    @api.model
    def _queue_generation(self, config, report_date, kind, direction):
        if report_date < config._fetch_start_date(kind):
            return
        category = next(row[0] for row in CATEGORIES if row[2:] == (kind, direction))
        export = self.search(fields.Domain([
            ('config_id', '=', config.id), ('report_date', '=', report_date),
            ('category', '=', category)]), order='revision desc', limit=1)
        if not export:
            export = self.create({'config_id': config.id, 'report_date': report_date,
                                  'category': category,
                                  'filename': f'{category}_{report_date}_r1.xlsx'})
        # write_date has second precision. A change with the same row count in
        # the same second must still reach _prepare's content fingerprint.
        export.write({'generation_requested': True, 'generation_retry_at': False,
                      'source_updated_at': False})
        self._wake_cron('cron_eta_prepare_files')

    def action_generate_files(self):
        self.check_access('write')
        deadline = time.monotonic() + 25
        seen = set()
        for export in self:
            _category, _label, kind, direction = next(row for row in CATEGORIES if row[0] == export.category)
            self._queue_generation(export.config_id, export.report_date, kind, direction)
            key = export.config_id.id, export.report_date
            if key not in seen and time.monotonic() < deadline:
                self._ensure_files(export.config_id, export.report_date, deadline=deadline)
                seen.add(key)
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def _generation_complete(self, config, day):
        if day < config._fetch_start_date():
            return False
        latest = self._latest_day_files(config, day)
        for category, _label, kind, direction in CATEGORIES:
            if day < config._fetch_start_date(kind):
                continue
            export = latest.get(category)
            if not export or not self._day_complete(config, day, kind=kind, direction=direction):
                return False
            if export.generation_state == 'ready':
                if not export._file_source_ready():
                    return False
            elif export.generation_state != 'empty' or self.env['ab_tax_eta_archive_' + kind].search_count(fields.Domain([
                    ('config_id', '=', config.id), ('report_date', '=', day), ('direction', '=', direction)])):
                return False
        return True

    _unique_file = models.Constraint(
        'UNIQUE(config_id, report_date, category, revision)',
        'Only one ETA file revision is allowed per day and category.')

    @api.model
    def _cron_fetch_details(self, kind='invoice'):
        if kind not in ('invoice', 'receipt'):
            raise ValueError('Unsupported ETA stream')
        with eta_cron_transaction(self.env, f'{kind} UUID details'), \
                eta_task_lock(self.env, self._detail_task(kind)) as acquired:
            if not acquired:
                _logger.info('ETA detail queue already running; skipping duplicate %s task', kind)
                if self.env.context.get('cron_id'):
                    self.env['ir.cron']._commit_progress(remaining=0)
                return
            self._fetch_details_batch(kind)

    @api.model
    def _next_detail_scope(self, configs, kind, domain):
        """Choose the newest eligible issue day; rotate connections on equal dates."""
        model = self.env['ab_tax_eta_archive_' + kind]
        choices = []
        for config in configs:
            progress = (config.detail_queue_progress or {}).get(kind, {})
            scoped = domain & fields.Domain('config_id', '=', config.id)
            head = model.search(scoped, order=ETA_DETAIL_ORDER, limit=1)
            if head:
                choices.append((-head.report_date.toordinal(), progress.get('last_run') or 0,
                                config.id, head.report_date))
        if not choices:
            return None
        _date_priority, _last_run, config_id, day = min(choices)
        return config_id, day

    @api.model
    def _detail_queue_domain(self, configs, kind):
        retry_before = fields.Datetime.now() - timedelta(minutes=5)
        scopes = [fields.Domain('config_id', '=', config.id) &
                  fields.Domain('report_date', '<', config._local_date()) &
                  fields.Domain('received_at', '>=', config._day_bounds(config._fetch_start_date(kind))[0].replace(tzinfo=None)) &
                  fields.Domain('received_at', '<', config._retrieval_cutoff().replace(tzinfo=None))
                  for config in configs]
        return (fields.Domain.OR(scopes) &
                (fields.Domain('detail_json', '=', False) |
                 fields.Domain('detail_json', '=', '')) &
                (fields.Domain('detail_attempt_at', '=', False) |
                 fields.Domain('detail_error', '=', False) |
                 fields.Domain('detail_attempt_at', '<', retry_before)))

    @api.model
    def _next_detail_work(self, domain):
        candidates = []
        for kind in ('invoice', 'receipt'):
            head = self.env['ab_tax_eta_archive_' + kind].search(
                domain, order=ETA_DETAIL_ORDER, limit=1)
            if head:
                candidates.append((head.report_date, kind == 'invoice', kind))
        if not candidates:
            return None
        day, _invoice_first, kind = max(candidates)
        return kind, day

    @api.model
    def _wake_detail_cron(self, kind, at=None):
        xmlid = ('cron_eta_uuid_details' if kind == 'invoice'
                 else 'cron_eta_receipt_uuid_details')
        self._wake_cron(xmlid, at=at)

    @api.model
    def _wake_cron(self, xmlid, at=None):
        cron = self.env.ref('ab_tax_eta_archive.' + xmlid, raise_if_not_found=False)
        if not cron:
            _logger.warning('ETA scheduled job is missing: %s', xmlid)
            return
        now = fields.Datetime.now()
        at = at or now
        domain = fields.Domain('cron_id', '=', cron.id) & fields.Domain('call_at', '<=', at)
        if self.env.context.get('cron_id') == cron.id:
            # Odoo clears the current trigger in another transaction. It must
            # not suppress a future retry that this callback is scheduling.
            domain &= fields.Domain('call_at', '>', now)
        if not self.env['ir.cron.trigger'].sudo().search(domain, limit=1):
            cron._trigger(at=at)

    @api.model
    def _fetch_details_batch(self, kind):
        deadline = min(time.monotonic() + 25,
                       self.env.context.get('cron_end_time', float('inf')) - 2)
        # Do not rotate past a date or clear remaining work when this callback
        # cannot fit even the first UUID request in the current cron slice.
        if time.monotonic() + 1 >= deadline:
            if self.env.context.get('cron_id'):
                self.env['ir.cron']._commit_progress(remaining=1)
            return
        configs = self.env['ab_tax_eta_archive_config'].search([('active', '=', True)])
        domain = self._detail_queue_domain(configs, kind)
        next_work = self._next_detail_scope(configs, kind, domain)
        if not next_work:
            if self.env.context.get('cron_id'):
                self.env['ir.cron']._commit_progress(remaining=0)
            return
        config_id, work_day = next_work
        config = self.env['ab_tax_eta_archive_config'].browse(config_id)
        if not config.try_lock_for_update(allow_referencing=True):
            self._wake_detail_cron(kind, at=fields.Datetime.now() + timedelta(seconds=5))
            if self.env.context.get('cron_id'):
                self.env['ir.cron']._commit_progress(remaining=0)
            return
        config.invalidate_recordset(['detail_queue_progress'])
        progress = dict(config.detail_queue_progress or {})
        progress[kind] = {'date': fields.Date.to_string(work_day),
                          'last_run': time.time()}
        config.detail_queue_progress = progress
        if self.env.context.get('cron_id') and not self.env['ir.cron']._commit_progress(0, remaining=1):
            return
        model = self.env['ab_tax_eta_archive_' + kind]
        selected_batch = model.search(
            domain & fields.Domain('report_date', '=', work_day) & fields.Domain('config_id', '=', config_id),
            order=ETA_DETAIL_ROW_ORDER, limit=ETA_DETAIL_BATCH_SIZE)
        progress_offset = 0
        if selected_batch:
            # Group only consecutive rows; grouping every row by direction would
            # move an older sent document ahead of a newer received document.
            groups = [(key, [record.id for record in rows]) for key, rows in groupby(
                selected_batch, key=lambda record: (
                    record.config_id.id, record.report_date, record.direction))]
            _logger.info('ETA UUID detail selection: kind=%s selected=%s groups=%s',
                         kind, len(selected_batch), len(groups))
            progress_offset = 0
            auth_cache = {}
            # One connection pool and authentication per connection for the whole slice.
            with requests.Session() as session:
                try:
                    for (config_id, report_date, direction), record_ids in groups:
                        if time.monotonic() >= deadline:
                            break
                        processed = self._enrich_details(
                            self.env['ab_tax_eta_archive_config'].browse(config_id),
                            kind, report_date, direction, deadline=deadline,
                            batch_size=len(record_ids), record_ids=record_ids,
                            session=session, auth_cache=auth_cache)
                        progress_offset += processed
                        if not processed:
                            break
                finally:
                    _logger.info('ETA detail slice ended kind=%s attempted=%s selected=%s',
                                 kind, progress_offset, len(selected_batch))
        next_work = self._next_detail_scope(configs, kind, self._detail_queue_domain(configs, kind))
        if self.env.context.get('cron_id'):
            self.env['ir.cron']._commit_progress(
                remaining=int(bool(progress_offset) and bool(next_work)))

    @api.model
    def _cron_prepare_files(self):
        with eta_cron_transaction(self.env, 'file generation'):
            with eta_task_lock(self.env, 2) as acquired:
                if not acquired:
                    return
                self._prepare_files_batch()
            self._wake_cron('cron_eta_delivery')

    @api.model
    def _category_fetch_domain(self, configs):
        return fields.Domain.OR([
            fields.Domain('config_id', '=', config.id) &
            fields.Domain('category', 'in', [f'sent_{kind}', f'received_{kind}']) &
            fields.Domain('report_date', '>=', config._fetch_start_date(kind))
            for config in configs for kind in ('invoice', 'receipt')
        ])

    @api.model
    def _prepare_files_batch(self):
        self = self.with_context(eta_generation_scheduled=True)
        cron = self.env['ir.cron'] if self.env.context.get('cron_id') else None
        deadline = min(time.monotonic() + 25,
                       self.env.context.get('cron_end_time', float('inf')) - 2)
        configs = self.env['ab_tax_eta_archive_config'].search([('active', '=', True)], order='write_date, id')
        local_days = {config.id: config._local_date() for config in configs}
        eligible_days = fields.Domain.OR([fields.Domain('config_id', '=', config.id) &
                                           fields.Domain('report_date', '<', local_days[config.id])
                                           for config in configs])
        # New details and completed retrievals nominate their own issue dates.
        # A scan cursor on an older date must not delay an already-ready file.
        candidates = (fields.Domain('generation_requested', '=', True) |
                      fields.Domain('generation_state', 'in', ['waiting', 'details', 'error']) |
                      (fields.Domain('generation_state', '=', 'ready') &
                       fields.Domain('file_content_digest', '=', False)))
        requested = self.search(candidates & self._category_fetch_domain(configs) & eligible_days &
            (fields.Domain('generation_retry_at', '=', False) |
             fields.Domain('generation_retry_at', '<=', fields.Datetime.now())),
            order='write_date, report_date, config_id, category', limit=200)
        handled = set()
        scan_reserve = time.monotonic() + max(0, (deadline - time.monotonic()) / 2)
        for export in requested:
            if time.monotonic() >= scan_reserve:
                break
            key = export.config_id.id, export.report_date
            if key in handled:
                continue
            self._ensure_files(export.config_id, export.report_date, deadline=deadline)
            handled.add(key)
        for config in configs:
            cutoff = local_days[config.id] - timedelta(days=1)
            start_date = config._fetch_start_date()
            scan_date = config.file_scan_date
            day = scan_date if scan_date and start_date <= scan_date <= cutoff else cutoff
            if day >= start_date:
                if time.monotonic() >= deadline:
                    return
                self._ensure_files(config, day, deadline=deadline)
                if time.monotonic() >= deadline:
                    return
                # The lookup and workbook generation may have taken long enough
                # for a parallel UUID worker to update this configuration. Take a
                # fresh snapshot before advancing the scan cursor, and do not hold
                # the configuration write lock while building files.
                if cron is not None and not cron._commit_progress(0, remaining=1):
                    return
                locked_config = config.try_lock_for_update(allow_referencing=True)
                if not locked_config:
                    continue
                if (locked_config._fetch_start_date() != start_date or
                        locked_config._local_date() - timedelta(days=1) != cutoff):
                    continue
                # Advance even when a stream is blocked or has no activity. The next
                # sweep retries it, while older gaps retain a chance to be processed.
                locked_config.file_scan_date = day - timedelta(days=1) if day > start_date else cutoff
                if cron is not None and not cron._commit_progress(
                        1, remaining=(day - start_date).days):
                    return

    @api.model
    def _cron_export_and_send(self):
        with eta_task_lock(self.env, 3) as acquired:
            if acquired:
                self._deliver_files_batch()

    @api.model
    def _deliver_files_batch(self):
        deadline = min(time.monotonic() + 25,
                       self.env.context.get('cron_end_time', float('inf')) - 2)
        domains = []
        configs = self.env['ab_tax_eta_archive_config'].search([('active', '=', True)])
        for config in configs:
            today = config._local_date()
            cutoff = today - timedelta(days=4)
            delivery_start = config.telegram_start_date or config._fetch_start_date()
            domain = (fields.Domain('config_id', '=', config.id) &
                      fields.Domain('report_date', '<', today) &
                      ((fields.Domain('report_date', '>=', delivery_start) &
                        fields.Domain('report_date', '<=', cutoff)) |
                       fields.Domain('telegram_send_requested', '=', True)))
            domains.append(domain)
        if not domains:
            return
        domain = (fields.Domain.OR(domains) & self._category_fetch_domain(configs) &
                  fields.Domain('telegram_sent_at', '=', False) &
                  fields.Domain('generation_state', '=', 'ready') &
                  fields.Domain('generation_requested', '=', False) &
                  fields.Domain('file_data', '!=', False) &
                  (fields.Domain('telegram_retry_at', '=', False) |
                   fields.Domain('telegram_retry_at', '<=', fields.Datetime.now())))
        for export in self.search(domain, order='write_date, report_date, config_id, category, revision desc'):
            if time.monotonic() >= deadline:
                return
            if self._latest_day_files(export.config_id, export.report_date).get(export.category) != export:
                continue
            if not export._file_source_ready():
                _category, _label, kind, direction = next(row for row in CATEGORIES if row[0] == export.category)
                self._queue_generation(export.config_id, export.report_date, kind, direction)
                continue
            export._send_telegram(checked_through=export.checked_through)
            if (self.env.context.get('cron_id') and
                    not self.env['ir.cron']._commit_progress(1, remaining=1)):
                return

    def _file_source_ready(self):
        self.ensure_one()
        if self.generation_state != 'ready' or self.generation_requested:
            return False
        _category, _label, kind, direction = next(row for row in CATEGORIES if row[0] == self.category)
        if not self._day_complete(self.config_id, self.report_date, kind=kind, direction=direction):
            return False
        model = self.env['ab_tax_eta_archive_' + kind]
        domain = (fields.Domain('config_id', '=', self.config_id.id) &
                  fields.Domain('report_date', '=', self.report_date) &
                  fields.Domain('direction', '=', direction))
        [(count, updated_at)] = model._read_group(domain, [], ['__count', 'write_date:max'])
        ready = (count > 0 and count == self.record_count and
                self.source_updated_at == updated_at and
                self.export_format_version == EXPORT_FORMAT_VERSION and
                self._valid_file_content(count) and not model.search_count(domain & (
                    fields.Domain('detail_json', '=', False) | fields.Domain('detail_json', '=', ''))))
        if ready:
            checked_through = self._coverage_end(self.config_id, self.report_date, kind, direction)
            if self.checked_through != checked_through:
                self.checked_through = checked_through
        return ready

    @api.model
    def _latest_day_files(self, config, day):
        exports = self.search([('config_id', '=', config.id),
                               ('report_date', '=', day)], order='revision desc')
        latest = {}
        for export in exports:
            latest.setdefault(export.category, export)
        return latest

    @api.model
    def _ensure_files(self, config, report_date, deadline=None):
        with eta_task_lock(self.env, 200000000 + config.id) as acquired:
            if not acquired:
                return set()
            return self._ensure_category_files(config, report_date, deadline=deadline)

    def _ensure_category_files(self, config, report_date, deadline=None):
        prepared = set()
        cron = self.env['ir.cron'] if self.env.context.get('cron_id') else None
        for category, _label, kind, direction in CATEGORIES:
            if report_date < config._fetch_start_date(kind):
                continue
            if deadline is not None and time.monotonic() >= deadline:
                break
            export = self.search([
                ('config_id', '=', config.id), ('report_date', '=', report_date),
                ('category', '=', category),
            ], order='revision desc', limit=1)
            if export:
                # Retrieval, UUID details and delivery may be updating the same
                # file. Lock its current revision before reading or writing it.
                export = export.try_lock_for_update(allow_referencing=True)
                if not export:
                    continue
                export.invalidate_recordset()
            else:
                export = self.create({'config_id': config.id, 'report_date': report_date,
                                      'category': category,
                                      'filename': f'{category}_{report_date}_r1.xlsx'})
            ready = self._ensure_file_category(export, kind, direction, deadline=deadline)
            if ready:
                prepared.add(category)
            # Release this category's row lock, even if it is waiting for data.
            # The next category starts with a fresh repeatable-read snapshot.
            if cron is not None and not cron._commit_progress(int(ready), remaining=1):
                break
        return prepared

    def _ensure_file_category(self, export, kind, direction, deadline=None):
        config, report_date, category = export.config_id, export.report_date, export.category
        if not self._day_complete(config, report_date, kind=kind, direction=direction):
            export.write({'generation_state': 'waiting', 'generation_requested': False,
                          'generation_error': self._retrieval_reason(config, report_date, kind, direction),
                          'generation_retry_at': fields.Datetime.now() + timedelta(hours=1)})
            _logger.info('ETA file waiting for retrieval: connection=%s day=%s category=%s',
                         config.id, report_date, category)
            return False
        model = self.env['ab_tax_eta_archive_' + kind]
        document_domain = [
            ('config_id', '=', config.id), ('report_date', '=', report_date),
            ('direction', '=', direction),
        ]
        [(count, updated_at)] = model._read_group(document_domain, [], ['__count', 'write_date:max'])
        checked_through = self._coverage_end(config, report_date, kind, direction)
        if not count:
            if (export.generation_state != 'empty' or export.generation_error or
                    export.checked_through != checked_through or export.generation_requested or
                    export.generation_retry_at):
                export.write({'generation_state': 'empty', 'generation_error': False,
                              'checked_through': checked_through, 'generation_requested': False,
                              'generation_retry_at': False})
            return True
        if (not export.generation_requested and count == export.record_count and
                export.source_updated_at == updated_at and
                export.export_format_version == EXPORT_FORMAT_VERSION and
                not export.details_pending and export._valid_file_content(count)):
            if (export.generation_state != 'ready' or export.generation_error or
                    export.checked_through != checked_through or export.generation_retry_at):
                export.write({'generation_state': 'ready', 'generation_error': False,
                              'checked_through': checked_through, 'generation_requested': False,
                              'generation_retry_at': False})
            return True
        if (self.env.context.get('eta_generation_scheduled') and export.generation_retry_at
                and export.generation_retry_at > fields.Datetime.now()):
            return False
        pending_details = model.search_count(document_domain + [
            '|', ('detail_json', '=', False), ('detail_json', '=', '')])
        if pending_details:
            export.write({'generation_state': 'details', 'generation_requested': False,
                          'generation_error': export.last_detail_error or _('Details incomplete'),
                          'generation_retry_at': fields.Datetime.now() + timedelta(hours=1)})
            _logger.info('ETA file waiting for UUID details: connection=%s day=%s category=%s pending=%s',
                         config.id, report_date, category, pending_details)
            return False
        if deadline is not None and time.monotonic() >= deadline:
            return False
        try:
            with self.env.cr.savepoint():
                current = self._prepare(config, report_date, category, kind, direction, export=export)
        except (ValueError, TypeError, KeyError, UserError, OSError, IllegalCharacterError) as exc:
            export.write({'generation_state': 'error', 'generation_error': type(exc).__name__,
                          'generation_requested': True,
                          'generation_retry_at': fields.Datetime.now() + timedelta(minutes=5)})
            _logger.warning('ETA file generation failed: connection=%s day=%s category=%s error_type=%s',
                            config.id, report_date, category, type(exc).__name__)
            return False
        if not current:
            return False
        current.write({'generation_state': 'ready', 'generation_error': False,
                       'generation_requested': False, 'generation_retry_at': False})
        if current.checked_through != checked_through:
            current.checked_through = checked_through
        return True

    @api.model
    def _retrieval_reason(self, config, day, kind, direction):
        cutoff = config._retrieval_cutoff()
        end = max(day, self._coverage_end(config, day, kind, direction, cutoff=cutoff))
        runs = self.env['ab_tax_eta_archive_sync'].search([
            ('config_id', '=', config.id), ('kind', '=', kind), ('direction', '=', direction),
            ('report_date', '>=', day), ('report_date', '<=', end)])
        by_day = {run.report_date: run for run in runs}
        return self._describe_retrieval_wait(config, day, end, by_day, cutoff)

    @api.model
    def _describe_retrieval_wait(self, config, day, end, by_day, cutoff):
        sync = self.env['ab_tax_eta_archive_sync']
        labels = dict(sync._fields['state']._description_selection(self.env))
        now = fields.Datetime.now()
        tz = self.env.context.get('tz') or self.env.user.tz or config.archive_timezone
        while day <= end:
            run = by_day.get(day)
            _start, day_end = config._day_bounds(day)
            safety_message = ''
            if day_end > cutoff:
                eligible_at = (day_end + timedelta(hours=config.safety_delay_hours)).replace(tzinfo=None)
                safety_message = _('Full submission day eligible at %(time)s.',
                                   time=format_datetime(self.env, eligible_at, tz=tz))
            if not run:
                return ' '.join(filter(None, [
                    _('Retrieval not started for %(date)s; awaiting the retrieval job.', date=day),
                    safety_message]))
            if not run._has_current_coverage() and run.state == 'done':
                return _('Waiting for submission coverage in the archive timezone on %(date)s.', date=day)
            if run.state != 'done':
                messages = [_('Retrieval %(date)s: %(state)s. Saved submissions: %(count)s.',
                              date=day, state=labels[run.state], count=run.item_count)]
                retry = run.next_attempt_at or (run.error_message and run.last_run_at and
                                                run.last_run_at + timedelta(minutes=5))
                if retry:
                    retry_text = format_datetime(self.env, retry, tz=tz)
                    messages.append(_('Next retry: %(retry)s.', retry=retry_text) if retry > now else
                                    _('Retry due since %(retry)s.', retry=retry_text))
                if safety_message:
                    messages.append(safety_message)
                if run.error_message:
                    messages.append(run.error_message)
                return ' '.join(messages)
            if safety_message:
                return safety_message
            day += timedelta(days=1)
        return _('Retrieval complete. Waiting for the file generation job.')

    @api.model
    def _coverage_end(self, config, report_date, kind=None, direction=None, *, received_at=None, cutoff=None):
        # Coverage at delivery includes the four-day holding period. This is a
        # bounded snapshot, never a guarantee against future late submissions.
        latest = config._local_date(cutoff or config._retrieval_cutoff()) - timedelta(days=1)
        end = min(report_date + timedelta(days=3), latest)
        if kind:
            [(received_at,)] = self.env['ab_tax_eta_archive_' + kind]._read_group(
                [('config_id', '=', config.id), ('report_date', '=', report_date),
                 ('direction', '=', direction)], [], ['received_at:max'])
        if received_at:
            # A late row from a partially imported submission day must not
            # turn an otherwise complete old file into a partial correction.
            end = max(end, config._local_date(received_at))
        return end

    @api.model
    def _day_complete(self, config, report_date, kind=None, direction=None):
        today = config._local_date()
        kinds = [stream for stream in ([kind] if kind else ['invoice', 'receipt'])
                 if report_date >= config._fetch_start_date(stream)]
        if not kinds or report_date >= today:
            return False
        if config._day_bounds(report_date)[1] > config._retrieval_cutoff():
            return False
        checked_through = self._coverage_end(config, report_date, kind, direction)
        domain = [
            ('config_id', '=', config.id),
            ('report_date', '>=', report_date),
            ('report_date', '<=', checked_through),
            ('state', '=', 'done'),
        ]
        domain.append(('kind', 'in', kinds))
        if direction:
            domain.append(('direction', '=', direction))
        sync = self.env['ab_tax_eta_archive_sync']
        return sync.search_count(fields.Domain(domain) & sync._coverage_domain(config)) == (
            len(kinds) * (1 if direction else 2) *
            ((checked_through - report_date).days + 1))

    def action_send_telegram(self):
        self.check_access('write')
        unsent = self.filtered(lambda export: not export.telegram_sent_at)
        for export in unsent:
            if not export.record_count:
                raise UserError(_('An empty ETA file cannot be sent. Wait for saved transactions.'))
            if not export.config_id.active or not export._file_source_ready():
                raise UserError(_(
                    'Generate a current, complete ETA file on an active connection before sending.'))
        for export in unsent:
            export = export.try_lock_for_update().filtered_domain([
                ('telegram_sent_at', '=', False),
            ])
            if not export:
                continue
            latest = self.search([
                ('config_id', '=', export.config_id.id),
                ('report_date', '=', export.report_date),
                ('category', '=', export.category),
            ], order='revision desc', limit=1)
            if latest != export:
                continue
            export.write({'telegram_send_requested': True, 'telegram_error': False,
                          'telegram_retry_at': False})
            self._wake_cron('cron_eta_delivery')
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    @api.model
    def _detail_headers(self, config, kind, session=None):
        return config._eta_auth_headers(kind, session=session)

    @api.model
    def _enrich_details(self, config, kind, report_date, direction, deadline=None,
                        batch_size=80, record_ids=None, session=None, auth_cache=None):
        if session is None:
            with requests.Session() as owned_session:
                return self._enrich_details(
                    config, kind, report_date, direction, deadline=deadline,
                    batch_size=batch_size, record_ids=record_ids,
                    session=owned_session, auth_cache=auth_cache)
        auth_cache = auth_cache if auth_cache is not None else {}
        model = self.env['ab_tax_eta_archive_invoice' if kind == 'invoice' else 'ab_tax_eta_archive_receipt']
        base_domain = [
            ('config_id', '=', config.id), ('report_date', '=', report_date),
            ('direction', '=', direction),
            '|', ('detail_json', '=', False), ('detail_json', '=', ''),
        ]
        retry_before = fields.Datetime.now() - timedelta(minutes=5)
        missing_domain = base_domain + [
            '|', '|', ('detail_attempt_at', '=', False),
            ('detail_error', '=', False),
            ('detail_attempt_at', '<', retry_before),
        ]
        if self.env.context.get('eta_force_detail_retry'):
            missing_domain = list(base_domain)
        missing_domain += [
            ('report_date', '<', config._local_date()),
            ('received_at', '>=', config._day_bounds(config._fetch_start_date(kind))[0].replace(tzinfo=None)),
            ('received_at', '<', config._retrieval_cutoff().replace(tzinfo=None)),
        ]
        if record_ids is not None:
            missing_domain.append(('id', 'in', record_ids))
        missing = model.search_fetch(
            missing_domain, ['uuid', 'detail_json'],
            order=ETA_DETAIL_ROW_ORDER, limit=batch_size)
        if not missing:
            return 0
        if deadline is not None and time.monotonic() >= deadline:
            _logger.warning('ETA UUID detail batch search used the cron time budget '
                            'before fetching details for %s', report_date)
            return 0
        batch_started_at = time.monotonic()
        _logger.info('ETA UUID detail batch starting: connection=%s kind=%s direction=%s '
                     'day=%s selected=%s', config.id, kind, direction, report_date, len(missing))
        try:
            key = (config.id, kind)
            if key not in auth_cache:
                auth_cache[key] = self._detail_headers(config, kind, session=session)
            api_url, headers = auth_cache[key]
        except EtaRequestDeferred as exc:
            self._wake_detail_cron(kind, at=fields.Datetime.now() + timedelta(seconds=max(1, exc.delay)))
            return 0
        except (UserError, ValueError, requests.RequestException) as exc:
            attempted_at = fields.Datetime.now()
            missing.write({'detail_error': eta_failure_message(exc)[:500],
                           'detail_attempt_at': attempted_at})
            _logger.warning('ETA UUID detail authentication failed for %s %s: %s',
                            kind, report_date, type(exc).__name__)
            self._record_detail_batch(config, report_date, kind, direction,
                                      ready=0, elapsed=time.monotonic() - batch_started_at)
            if self.env.context.get('cron_id'):
                self.env['ir.cron']._commit_progress(len(missing), remaining=1)
            return 0
        rate_config = config._detail_rate_owner(kind)

        def refresh_auth():
            auth_cache[key] = config._eta_auth_headers(
                kind, session=session, force_refresh=True,
                rejected_authorization=headers.get('Authorization'))
            return auth_cache[key][1]

        request = partial(self.env['ab_tax_eta_archive_sync']._request,
                          request_session=session, request_attempts=1, timeout=(5, 10),
                          rate_config=rate_config, deadline=deadline, refresh_auth=refresh_auth)
        processed = 0
        ready = 0
        shape_logged = False
        # Batch counts and timing are recorded on the daily file.
        for record_id in missing.ids:
            # Keep each request's field prefetch bounded after progress commits.
            record = model.browse(record_id)
            if deadline is not None and time.monotonic() + 1 >= deadline:
                break
            record.fetch(['uuid', 'detail_json'])
            if record.detail_json:
                continue
            path = ('api/v1.0/documents' if kind == 'invoice' else 'api/v1/receipts')
            payload = None
            try:
                detail_url = f'{api_url}/{path}/{quote(record.uuid, safe="")}/raw'
                payload = request('GET', detail_url, headers=headers)
                if not isinstance(payload, dict):
                    raise ValueError('ETA detail response is not an object')
                values = _detail_values(payload, kind, expected_uuid=record.uuid)
                record.write({'detail_json': json.dumps(values, ensure_ascii=False,
                                                        sort_keys=True), 'detail_error': False,
                              'detail_raw_json': json.dumps(payload, ensure_ascii=False),
                              'detail_attempt_at': fields.Datetime.now()})
                ready += 1
            except EtaRequestDeferred as exc:
                resume_at = max(time.time() + max(5, exc.delay),
                                rate_config._next_request_at(kind + '_raw'))
                self._wake_detail_cron(kind, at=datetime.fromtimestamp(resume_at, pytz.utc).replace(tzinfo=None))
                break
            except (UserError, ValueError, requests.RequestException) as exc:
                record.write({'detail_error': eta_failure_message(exc)[:500],
                              'detail_attempt_at': fields.Datetime.now()})
                if isinstance(payload, dict) and isinstance(exc, ValueError) and not shape_logged:
                    result = payload.get('result')
                    _logger.warning('ETA UUID detail response shape: kind=%s keys=%s '
                                    'result_keys=%s body_type=%s', kind,
                                    sorted(str(key) for key in payload)[:30],
                                    sorted(str(key) for key in result)[:30]
                                    if isinstance(result, dict) else [],
                                    type(payload.get('document' if kind == 'invoice'
                                                     else 'receipt')).__name__)
                    shape_logged = True
                _logger.warning('ETA detail failed config=%s kind=%s record=%s error_type=%s',
                                config.id, kind, record.id, type(exc).__name__)
            processed += 1
            if (self.env.context.get('cron_id') and
                    not self.env['ir.cron']._commit_progress(1, remaining=1)):
                break
        _logger.info('ETA UUID detail batch: connection=%s kind=%s direction=%s day=%s '
                     'selected=%s attempted=%s ready=%s errors=%s unattempted=%s elapsed=%.2fs',
                     config.id, kind, direction, report_date, len(missing), processed,
                     ready, processed - ready, len(missing) - processed,
                     time.monotonic() - batch_started_at)
        self._record_detail_batch(config, report_date, kind, direction,
                                  ready=ready, elapsed=time.monotonic() - batch_started_at)
        if ready:
            self._queue_generation(config, report_date, kind, direction)
        return processed

    @api.model
    def _record_detail_batch(self, config, day, kind, direction, ready, elapsed):
        if day < config._fetch_start_date(kind):
            return
        category = next(row[0] for row in CATEGORIES if row[2:] == (kind, direction))
        export = self.search(fields.Domain([
            ('config_id', '=', config.id), ('report_date', '=', day),
            ('category', '=', category)]), order='revision desc', limit=1)
        if not export:
            export = self.create({'config_id': config.id, 'report_date': day, 'category': category,
                                  'filename': f'{category}_{day}_r1.xlsx'})
        export.write({'last_detail_fetch_at': fields.Datetime.now(),
                      'detail_fetched_rows': ready, 'detail_fetch_seconds': max(elapsed, 0)})
        export.invalidate_recordset(['archived_count', 'details_ready', 'details_pending',
                                     'details_failed', 'last_detail_error'])

    @api.model
    def _prepare(self, config, report_date, category, kind, direction, export=None):
        if export:
            export = export.try_lock_for_update()
            if not export:
                return False
            export.invalidate_recordset()
        model = self.env['ab_tax_eta_archive_invoice' if kind == 'invoice' else 'ab_tax_eta_archive_receipt']
        if model.search_count([
                ('config_id', '=', config.id), ('report_date', '=', report_date),
                ('direction', '=', direction),
                '|', ('detail_json', '=', False), ('detail_json', '=', '')]):
            return False
        records = model.search([('config_id', '=', config.id), ('report_date', '=', report_date),
                                ('direction', '=', direction)],
                               order=('issued_at desc, uuid' if direction == 'sent' else
                                      'issued_at, uuid'))
        if not records:
            return False
        source_updated_at = max(filter(None, records.mapped('write_date')), default=False)
        headers = (RECEIPT_HEADERS if kind == 'receipt' else
                   PURCHASE_HEADERS if direction == 'received' else INVOICE_HEADERS)

        def cached_detail(record):
            detail = _validated_detail(json.loads(record.detail_json))
            if ((kind == 'invoice' and 'rates' not in detail) or
                    not isinstance(detail.get('type_code') or '', str)):
                raise ValueError(_('ETA returned an invalid JSON response.'))
            return detail

        def export_cells(record, serial, detail):
            summary = json.loads(record.raw_json or '{}')
            if not isinstance(summary, dict):
                raise ValueError(_('ETA returned an invalid JSON response.'))
            issued_at = config._local_datetime(record.issued_at).replace(tzinfo=None) if record.issued_at else None
            received_at = config._local_datetime(record.received_at).replace(tzinfo=None) if record.received_at else None
            long_id = detail.get('long_id')
            link = (f'https://invoicing.eta.gov.eg/documents/{quote(record.uuid, safe="")}/share/{quote(str(long_id), safe="")}'
                    if long_id and kind == 'invoice' else '')
            if kind == 'receipt':
                receipt_type = {'s': 'ايصال بيع', 'r': 'ايصال مرتجع'}.get(
                    (detail.get('type_code') or '').lower(),
                    detail.get('type') or record.document_type)
                return [serial, 'عرض', receipt_type,
                        record.status, issued_at, received_at,
                        detail.get('currency') or record.currency, detail.get('exchange_rate'),
                        detail.get('sales'), detail.get('commercial_discount'),
                        detail.get('net'), detail['taxes'].get('T1'),
                        detail.get('items_discount'), detail.get('total'),
                        record.receipt_number, record.uuid,
                        detail.get('pos_serial') or record.pos_serial_number,
                        detail.get('pos_name') or summary.get('submitterName'),
                        detail.get('seller_id') or record.issuer_id,
                        detail.get('seller_name') or record.issuer_name,
                        detail.get('seller_address'), detail.get('buyer_id') or record.receiver_id,
                        detail.get('buyer_name') or record.receiver_name,
                        detail.get('buyer_number')]
            document_type = {'i': 'فاتورة', 'c': 'اشعار دائن',
                             'd': 'اشعار مدين'}.get(record.document_type,
                                                    summary.get('documentTypeNamePrimaryLanguage') or
                                                    record.document_type)
            common = [serial, 'عرض', document_type, detail.get('version'), record.status,
                      issued_at, received_at,
                      record.currency,
                      detail.get('sales'), detail.get('net'), detail['taxes'].get('T1'),
                      detail['rates'].get('T1')]
            suffix = [detail.get('total'), record.internal_id, record.uuid,
                      record.issuer_id, record.issuer_name, detail.get('issuer_address'),
                      record.receiver_id, record.receiver_name, detail.get('receiver_address'),
                      detail.get('purchase_ref'), detail.get('purchase_description'),
                      detail.get('sales_ref'), detail.get('sales_description'),
                      detail.get('signature'), link]
            if direction == 'received':
                return common + [detail['taxes'].get('T2'), detail['rates'].get('T2'),
                                 detail['taxes'].get('T4'), detail['rates'].get('T4'),
                                 detail['taxes'].get('T12'), detail['rates'].get('T12'),
                                 detail.get('discount'), detail.get('extra_discount')] + suffix + [detail.get('delivery')]
            return common + [detail.get('discount')] + suffix

        digest = hashlib.sha256()
        invalid_ids = []
        for serial, record in enumerate(records, start=1):
            try:
                detail = cached_detail(record)
            except (ValueError, TypeError):
                invalid_ids.append(record.id)
                continue
            digest.update(json.dumps(export_cells(record, serial, detail), ensure_ascii=False,
                                     default=str).encode('utf-8'))
            digest.update(b'\n')
        if invalid_ids:
            # Older downloads could be marked ready despite a missing total.
            # Invalidate only the derived cache. Retain the summary and raw
            # response until the detail worker obtains a validated replacement.
            model.browse(invalid_ids).write({'detail_json': False, 'detail_attempt_at': False,
                                             'detail_error': _('ETA returned an invalid JSON response.')})
            if export:
                export.write({'generation_state': 'details', 'generation_requested': False,
                              'generation_error': _('Details incomplete'),
                              'generation_retry_at': fields.Datetime.now() + timedelta(minutes=5)})
                export.invalidate_recordset(['archived_count', 'details_ready', 'details_pending',
                                             'details_failed', 'last_detail_error'])
            self._wake_detail_cron(kind)
            return False
        source_digest = digest.hexdigest()
        if (export and export.source_digest == source_digest and export.file_data and
                export.export_format_version == EXPORT_FORMAT_VERSION and
                export._valid_file_content(len(records))):
            export.source_updated_at = source_updated_at
            return export

        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet(title='الايصالات' if kind == 'receipt' else
                                     'المشتريات' if direction == 'received' else 'الفواتير')
        sheet.sheet_view.rightToLeft = True
        widths = ([6.55, 6.44, 9.33, 5.55, 11, 11.11, 10.44, 9.44,
                   7.33, 10.11, 10.11, 16.33, 11.66, 11.55, 9.33, 67.89,
                   13.55, 15.33, 14.44, 16.66, 38.11, 16.55, 10.11, 9.66]
                  if kind == 'receipt' else
                  [6.55, 6.44, 9.33, 11.33, 5.55, 11, 10.66, 10,
                   12.44, 11, 16.33, 4.55, 16.44, 4.55, 21.89, 4.55,
                   8.89, 5.55, 10.55, 9.55, 11.11, 17, 31.66, 14.44,
                   26.89, 64.66, 16.55, 21, 57.33, 18, 14.11, 16,
                   16.33, 25.89, 125, 11.33] if direction == 'received' else
                  [6.55, 6.44, 9.33, 11.33, 5.55, 11, 10.66, 10,
                   14, 11.11, 17.89, 6, 12, 12.55, 10, 32.66,
                   14.44, 16.66, 50.55, 16.55, 17.33, 42.89,
                   13.89, 14.11, 16, 16.33, 50, 125.89])
        date_columns = (5, 6) if kind == 'receipt' else (6, 7)
        for column, width in enumerate(widths[:len(headers)], start=1):
            if column in date_columns:
                width = 26
            sheet.column_dimensions[get_column_letter(column)].width = width
        thin = Side(style='thin', color='000000')
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        normal_font = Font(name='Calibri', size=11)
        header_font = Font(name='Calibri', size=11)
        detail_font = Font(name='Comic Sans MS', size=12, bold=True, underline='single')
        centered = Alignment(horizontal='center')
        header_cells = [WriteOnlyCell(sheet, value=value) for value in headers]
        for cell in header_cells:
            cell.font = header_font
            cell.border = border
            cell.alignment = centered
        sheet.append(header_cells)
        for serial, record in enumerate(records, start=1):
            cells = export_cells(record, serial, cached_detail(record))
            cells = [_excel_cell(value) if isinstance(value, str) else value for value in cells]
            row = []
            for index, value in enumerate(cells):
                cell = WriteOnlyCell(sheet, value=value)
                cell.font = normal_font
                cell.border = border
                cell.alignment = centered
                if index + 1 in date_columns:
                    cell.number_format = 'yyyy-mm-dd hh:mm:ss'
                if index == 1:
                    cell.font = detail_font
                    if kind == 'invoice' and cells[-1 if direction == 'sent' else -2]:
                        cell.hyperlink = cells[-1 if direction == 'sent' else -2]
                if kind == 'invoice' and index == len(cells) - (1 if direction == 'sent' else 2) and value:
                    cell.hyperlink = value
                row.append(cell)
            sheet.append(row)
        output = io.BytesIO()
        workbook.save(output)
        if xlsx_data_rows(output.getvalue(), 'W' if category == 'received_invoice' else 'P') != len(records):
            raise ValueError('Generated workbook row count does not match archived records')
        revision = export.revision + 1 if export and export.telegram_sent_at else (export.revision if export else 1)
        filename = f'{category}_{report_date}_r{revision}.xlsx'
        values = {
            'config_id': config.id, 'report_date': report_date,
            'category': category, 'revision': revision, 'filename': filename,
            'file_data': base64.b64encode(output.getbuffer()),
            'file_size_mb': round(output.tell() / (1024 * 1024), 2),
            'record_count': len(records), 'source_digest': source_digest,
            'source_updated_at': source_updated_at,
            'export_format_version': EXPORT_FORMAT_VERSION,
            'file_content_digest': hashlib.sha256(output.getbuffer()).hexdigest(),
            'file_verified_rows': len(records),
        }
        if export and not export.telegram_sent_at:
            export.write(values)
            return export
        if export:
            values['supersedes_id'] = export.id
            # The sent revision remains an immutable file, never outstanding work.
            export.write({'generation_state': 'ready', 'generation_error': False,
                          'generation_requested': False, 'generation_retry_at': False})
        return self.create(values)

    def _send_telegram(self, checked_through=None):
        self.ensure_one()
        locked = self.try_lock_for_update().filtered_domain([('telegram_sent_at', '=', False)])
        if not locked:
            return
        self = locked
        # Every failure leaves a persisted retry time. A rejected destination
        # cannot consume every slice ahead of other ready categories.
        self.telegram_retry_at = fields.Datetime.now() + timedelta(minutes=5)
        config = self.config_id
        if not (config.telegram_bot_token or '').strip() or not (config.telegram_chat_id or '').strip():
            self.telegram_error = _('Configure the Telegram bot token and group chat ID.')
            return
        chat_id = config.telegram_chat_id.strip()
        if (chat_id.startswith(('+', 't.me/', 'http://t.me/', 'https://t.me/',
                                'telegram.me/', 'https://telegram.me/'))):
            self.telegram_error = _(
                'Use the numeric Telegram group chat ID or public @username, not an invite link.')
            return
        if not (chat_id.startswith('@') or
                (chat_id.startswith('-') and chat_id[1:].isdigit())):
            self.telegram_error = _(
                'Use a negative Telegram group chat ID or public @username for delivery.')
            return
        label = next(row[1] for row in CATEGORIES if row[0] == self.category)
        caption = f'{_(label)} - {self.report_date}'
        if self.revision > 1:
            caption += ' - ' + _('Revision %(number)s', number=self.revision)
        if not self.file_data:
            self.telegram_error = _('The ETA file has no content to send.')
            return
        try:
            document = base64.b64decode(self.file_data)
        except (binascii.Error, ValueError):
            self.telegram_error = _('The ETA file content is invalid.')
            return
        if len(document) > 50 * 1024 * 1024:
            self.telegram_error = _(
                'The ETA file is %(size)s MB and exceeds the Telegram upload limit of 50 MB.',
                size=f'{len(document) / (1024 * 1024):.1f}')
            return
        try:
            for attempt in range(3):
                response = requests.post(
                    f'https://api.telegram.org/bot{config.telegram_bot_token.strip()}/sendDocument',
                    data={'chat_id': chat_id, 'caption': caption},
                    files={'document': (
                        self.filename, document,
                        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')},
                    timeout=60,
                )
                try:
                    payload = response.json()
                except ValueError:
                    payload = {}
                response.close()
                result = payload.get('result') if isinstance(payload, dict) else None
                if (response.ok and isinstance(result, dict) and payload.get('ok') is True
                        and type(result.get('message_id')) is int):
                    break
                detail = payload.get('description') if isinstance(payload, dict) else None
                detail = ' '.join(str(detail or response.reason or response.status_code).split())[:300]
                detail = detail.replace(config.telegram_bot_token.strip(), '***')
                parameters = payload.get('parameters') if isinstance(payload, dict) else None
                retry_after = parameters.get('retry_after') if isinstance(parameters, dict) else None
                if response.status_code == 429:
                    try:
                        delay = int(retry_after)
                    except (TypeError, ValueError):
                        delay = 2 ** attempt
                    self.telegram_retry_at = fields.Datetime.now() + timedelta(seconds=max(delay, 1))
                    if delay <= 5 and attempt < 2:
                        time.sleep(max(delay, 1))
                        continue
                self.telegram_error = _(
                    'Telegram HTTP %(status)s: %(detail)s',
                    status=response.status_code, detail=detail)
                _logger.warning('ETA Telegram delivery failed for %s: HTTP %s: %s',
                                self.filename, response.status_code, detail)
                return
        except requests.Timeout:
            self.telegram_error = _('Telegram request timed out; check the chat before retrying.')
            _logger.warning('ETA Telegram delivery timed out for %s', self.filename)
            return
        except requests.RequestException as exc:
            self.telegram_error = _(
                'Telegram connection failed: %(reason)s', reason=type(exc).__name__)
            _logger.warning('ETA Telegram connection failed for %s: %s',
                            self.filename, type(exc).__name__)
            return
        values = {'telegram_sent_at': fields.Datetime.now(),
                  'telegram_message_id': str(result['message_id']),
                  'telegram_error': False, 'telegram_send_requested': False,
                  'telegram_retry_at': False}
        if checked_through:
            values['checked_through'] = checked_through
        self.write(values)
