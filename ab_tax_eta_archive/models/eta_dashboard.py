from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from .eta_policy import latest_submission_day


class EtaDashboard(models.Model):
    _inherit = 'ab_tax_eta_archive_sync'

    @api.model
    def get_dashboard_data(self, date_from=None, date_to=None, config_id=None):
        if not self.env.user.has_group('ab_tax_eta_archive.group_eta_user'):
            raise AccessError(_('You are not allowed to view the ETA dashboard.'))

        today = fields.Date.context_today(self)
        try:
            start = fields.Date.to_date(date_from) if date_from else today - timedelta(days=29)
            end = fields.Date.to_date(date_to) if date_to else today - timedelta(days=1)
        except (TypeError, ValueError) as exc:
            raise ValidationError(_('Choose a valid dashboard period of up to 366 days.')) from exc
        if not start or not end or end < start or (end - start).days > 365:
            raise ValidationError(_('Choose a valid dashboard period of up to 366 days.'))

        config_domain = []
        if config_id:
            try:
                selected_id = int(config_id)
            except (TypeError, ValueError) as exc:
                raise ValidationError(_('Choose a valid ETA connection.')) from exc
            if not self.env['ab_tax_eta_archive_config'].search([('id', '=', selected_id)], limit=1):
                raise ValidationError(_('Choose a valid ETA connection.'))
            config_domain = [('config_id', '=', selected_id)]

        categories = {
            'sent_invoice': {'count': 0},
            'received_invoice': {'count': 0},
            'sent_receipt': {'count': 0},
            'received_receipt': {'count': 0},
        }
        chart_start = max(start, end - timedelta(days=13))
        daily = {}
        day = chart_start
        while day <= end:
            daily[fields.Date.to_string(day)] = {'date': fields.Date.to_string(day),
                                                  'invoices': 0, 'receipts': 0}
            day += timedelta(days=1)

        issue_domain = config_domain + [('report_date', '>=', start),
                                        ('report_date', '<=', end)]
        amounts = []
        for kind, model_name in (
            ('invoice', 'ab_tax_eta_archive_invoice'),
            ('receipt', 'ab_tax_eta_archive_receipt'),
        ):
            model = self.env[model_name]
            # Build the scope with the caller's ACLs and record rules, then
            # aggregate protected-field presence without returning its contents
            # or materializing every document ID/payload in Python.
            visible = model._search(issue_domain)
            ready_domain = (fields.Domain('id', 'in', visible) &
                            fields.Domain('detail_json', '!=', False) &
                            fields.Domain('detail_json', '!=', ''))
            currency_field = 'currency' if kind == 'invoice' else 'detail_currency'
            ready = {(direction, currency): count for direction, currency, count in model.sudo()._read_group(
                ready_domain, ['direction', currency_field], ['__count'])}
            for direction, currency, count, total, vat in model._read_group(
                    issue_domain, ['direction', currency_field],
                    ['__count', 'detail_total:sum', 'vat_amount:sum']):
                amounts.append({'key': f'{kind}:{direction}:{currency}', 'kind': kind,
                                'direction': direction, 'currency': currency or 'EGP',
                                'count': count, 'ready': ready.get((direction, currency), 0),
                                'total': total, 'vat': vat})
            groups = self.env[model_name]._read_group(
                issue_domain, ['report_date:day', 'direction'], ['__count'])
            for issue_date, direction, count in groups:
                category = f'{direction}_{kind}'
                categories[category]['count'] += count
                date_key = fields.Date.to_string(issue_date)
                if date_key in daily:
                    daily[date_key]['invoices' if kind == 'invoice' else 'receipts'] += count

        pos_groups = self.env['ab_tax_eta_archive_receipt']._read_group(
            issue_domain, ['pos_serial_number'], ['uuid:count_distinct'])
        pos_devices = sorted(
            [{'serial': serial or False, 'count': count} for serial, count in pos_groups],
            key=lambda item: item['count'], reverse=True,
        )[:12]

        retrieval_domain = config_domain + [('report_date', '>=', start),
                                            ('report_date', '<=', end)]
        retrievals = {'pending': 0, 'partial': 0, 'done': 0, 'error': 0}
        issue = fields.Domain('state', '=', 'error') | fields.Domain('error_message', '!=', False)
        configs = self.env['ab_tax_eta_archive_config'].with_context(active_test=False).search([], order='name')
        fetch_scope = fields.Domain.OR([
            fields.Domain('config_id', '=', config.id) & fields.Domain('kind', '=', kind) &
            fields.Domain('report_date', '>=', config._fetch_start_date(kind))
            for config in configs for kind in ('invoice', 'receipt')
        ])
        scope = fields.Domain(retrieval_domain) & fetch_scope
        coverage_scope = fields.Domain.OR([
            fields.Domain('config_id', '=', config.id) & self._coverage_domain(config) for config in configs
        ])
        for state, count in self._read_group(scope & ~issue, ['state'], ['__count']):
            retrievals[state] += count
        stale_done = self.search_count(scope & ~issue & fields.Domain('state', '=', 'done') & ~coverage_scope)
        retrievals['done'] -= stale_done
        retrievals['pending'] += stale_done

        connections = configs.filtered('active')
        not_started = 0
        for config in connections.filtered(lambda item: not config_id or item.id == selected_id):
            scheduled_until = min(end, latest_submission_day(config._local_date()))
            for kind in ('invoice', 'receipt'):
                scheduled_from = max(start, config._fetch_start_date(kind))
                if scheduled_from > scheduled_until:
                    continue
                expected = ((scheduled_until - scheduled_from).days + 1) * 2
                attempted_count = self.search_count([
                    ('config_id', '=', config.id), ('kind', '=', kind),
                    ('report_date', '>=', scheduled_from),
                    ('report_date', '<=', scheduled_until),
                ])
                not_started += max(0, expected - attempted_count)
        retrievals['not_started'] = not_started

        export_model = self.env['ab_tax_eta_archive_export']
        export_domain = issue_domain
        # A sent obsolete revision must not make its pending replacement appear
        # delivered, nor inflate the current category/file counters.
        latest = {}
        for export in export_model.search(export_domain, order='revision desc, id desc'):
            latest.setdefault((export.config_id.id, export.report_date, export.category), export)
        files = {
            'generated': sum(row.generation_state == 'ready' and not row.generation_requested for row in latest.values()),
            'sent': sum(bool(row.telegram_sent_at) for row in latest.values()),
            'corrections': sum(row.revision > 1 for row in latest.values()),
        }
        error_domain = scope & issue
        recent_errors = self.search(error_domain, order='last_run_at desc, id desc', limit=5)
        retrievals['error'] = self.search_count(error_domain)
        latest_done = self.search(scope & ~issue & fields.Domain('state', '=', 'done') & coverage_scope,
                                  order='last_run_at desc, id desc', limit=1)
        return {
            'config_id': selected_id if config_id else False,
            'period': {'from': fields.Date.to_string(start), 'to': fields.Date.to_string(end)},
            'connections': [{'id': config.id, 'name': config.name} for config in connections],
            'categories': categories,
            'amounts': amounts,
            'daily': list(daily.values()),
            'pos_devices': pos_devices,
            'retrievals': retrievals,
            'last_success': fields.Datetime.to_string(latest_done.last_run_at)
            if latest_done and latest_done.last_run_at else False,
            'files': files,
            'errors': [{
                'id': run.id,
                'date': fields.Date.to_string(run.report_date),
                'kind': run.kind,
                'direction': run.direction,
                'connection': run.config_id.name,
                'message': run.error_message or '',
            } for run in recent_errors],
        }
