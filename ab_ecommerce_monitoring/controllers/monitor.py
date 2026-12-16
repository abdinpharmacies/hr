import hmac
import os
import time
from urllib.parse import urlencode, urlsplit

import psutil

from werkzeug.exceptions import BadRequest, Forbidden, ServiceUnavailable

from odoo import fields, http, tools
from odoo.http import request
from odoo.tools.misc import format_datetime

from .. import business, metrics
from ..services import log_client


def request_logs_allowed():
    if not request.env.user.has_group('base.group_system'):
        return False
    if request.db != os.getenv('AB_MONITOR_LOG_DATABASE'):
        return False
    website = request.env.ref('website.default_website')
    try:
        hostname = urlsplit(website.domain or '').hostname
    except ValueError:
        return False
    return hostname == log_client.log_reader.HOSTNAME and website.company_id in request.env.companies


def internal():
    secret = os.getenv('AB_MONITOR_TOKEN', '')
    supplied = request.httprequest.headers.get('Authorization', '').encode()
    if len(secret) < 32 or not metrics.enabled(request.db) or not hmac.compare_digest(supplied, ('Bearer ' + secret).encode()):
        raise Forbidden()


class Monitoring(http.Controller):
    @http.route('/ab/monitoring/requests/snapshot', type='http', auth='user', methods=['GET'], readonly=True, save_session=False)
    def requests_snapshot(self, **parameters):
        if not request_logs_allowed():
            raise Forbidden()
        if parameters:
            raise BadRequest()
        try:
            snapshot = log_client.read_snapshot()
        except log_client.ReaderUnavailable:
            return request.make_json_response({'state': 'unavailable'}, status=503, headers=[('Cache-Control', 'no-store')])
        return request.make_json_response(snapshot, headers=[('Cache-Control', 'no-store')])

    @http.route('/ab/monitoring/metrics', type='http', auth='public', methods=['GET'], readonly=True, save_session=False)
    def export(self):
        internal()
        try:
            data = metrics.exposition(tools.config['workers'])
            path = metrics.snapshot_path()
            if path.exists() and time.time() - path.stat().st_mtime < 360:
                data += path.read_bytes()
        except (ImportError, OSError):
            raise ServiceUnavailable() from None
        return request.make_response(data, headers=[('Content-Type', 'text/plain; version=0.0.4'), ('Cache-Control', 'no-store')])

    @http.route('/ab/monitoring/refresh', type='http', auth='public', methods=['POST'], csrf=False, readonly=True, save_session=False)
    def refresh(self):
        internal()
        business.refresh(request.env)
        return request.make_response('', status=204)

    @http.route('/ab/monitoring/browser', type='jsonrpc', auth='user', methods=['POST'], readonly=True)
    def browser(self, route, phase, seconds):
        if not request.env.user.has_group('base.group_system'):
            raise Forbidden()
        if metrics.enabled(request.db) and route in metrics.ROUTES and phase in ('before', 'after') and type(seconds) in (int, float) and 0 < seconds <= 600:
            metrics.instruments()[2].labels(route, phase).observe(seconds)
        return True

    @http.route('/ab/monitoring/overview', type='http', auth='user', methods=['GET'], readonly=True)
    def overview(self, section='overview', query='', kind='', page=1):
        if not request.env.user.has_group('base.group_system'):
            raise Forbidden()
        sections = ('overview', 'activity', 'requests', 'workers', 'integrations', 'configuration')
        section = section if section in sections else 'overview'
        can_view_request_logs = request_logs_allowed()
        if section == 'requests' and not can_view_request_logs:
            raise Forbidden()
        event_model = request.env['ab_ecommerce_monitoring_event']
        kinds = dict(event_model.fields_get(['kind'])['kind']['selection'])
        severities = dict(event_model.fields_get(['severity'])['severity']['selection'])
        query = str(query or '')[:120].strip()
        kind = kind if kind in kinds else ''
        try:
            page = max(1, min(10000, int(page)))
        except (TypeError, ValueError):
            page = 1
        domain = fields.Domain.TRUE
        if kind:
            domain &= fields.Domain('kind', '=', kind)
        if query:
            domain &= fields.Domain.OR([
                fields.Domain(field, 'ilike', query)
                for field in ('title', 'summary', 'details', 'incident_reference')
            ])
        event_count = event_model.search_count(domain)
        page_size = 20 if section == 'activity' else 5
        page = min(page, max(1, (event_count + page_size - 1) // page_size))
        events = event_model.search(domain, limit=page_size, offset=(page - 1) * page_size)
        snapshot = event_model.search([
            ('kind', '=', 'verification'), ('evidence', '!=', False),
        ], limit=1)
        snapshot_metrics = snapshot._measurement_summary() if snapshot else None

        def page_url(number):
            return '/ab/monitoring/overview?' + urlencode({
                'section': 'activity', 'query': query, 'kind': kind, 'page': number,
            })
        expected = tools.config['workers']
        pool = metrics.workers() if expected else []
        http_count = sum(role == 'http' for _, role, *_ in pool)
        queue = 'unknown'
        integration = 'unknown'
        if metrics.enabled(request.db):
            path = metrics.snapshot_path()
            try:
                if time.time() - path.stat().st_mtime < 360:
                    lines = path.read_text().splitlines()
                    failed = sum(int(line.split()[-1]) for line in lines if line.startswith('ab_queue_jobs{') and 'state="failed"' in line)
                    overdue = any(int(line.split()[-1]) > 0 for line in lines if line.startswith('ab_queue_delayed_jobs{'))
                    completed = any(time.time() - float(line.split()[-1]) < 1800 for line in lines if line.startswith('ab_queue_last_done_timestamp_seconds{'))
                    queue = 'warning' if failed or overdue else ('healthy' if completed else 'unknown')
                    if 'ab_inventory_last_failed 1' in lines:
                        integration = 'critical'
                    elif 'ab_inventory_last_failed 0' in lines:
                        integration = 'healthy'
            except (OSError, ValueError):
                pass
        response = request.render('ab_ecommerce_monitoring.overview', {
            'pool': pool, 'expected': expected, 'section': section,
            'configured': metrics.enabled(request.db), 'queue': queue, 'integration': integration,
            'worker': ('healthy' if http_count == expected else 'warning') if http_count else 'unknown',
            'memory': 'warning' if psutil.virtual_memory().percent > 90 else 'healthy',
            'events': events, 'event_count': event_count, 'event_kinds': kinds,
            'event_severities': severities, 'query': query, 'kind': kind, 'page': page,
            'previous_page': page_url(page - 1) if page > 1 else None,
            'next_page': page_url(page + 1) if page * page_size < event_count else None,
            'snapshot': snapshot, 'snapshot_metrics': snapshot_metrics,
            'observed_at': fields.Datetime.now(),
            'format_event_time': lambda value: format_datetime(request.env, value, dt_format='d MMM y, HH:mm'),
            'timezone': request.env.user.tz or 'UTC',
            'events_action_url': '/odoo/action-' + str(request.env.ref('ab_ecommerce_monitoring.action_monitoring_events').id),
            'can_view_request_logs': can_view_request_logs,
        })
        response.headers['Cache-Control'] = 'no-store'
        return response
