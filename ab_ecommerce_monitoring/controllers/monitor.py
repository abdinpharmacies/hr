import hmac
import os
import time

import psutil

from werkzeug.exceptions import Forbidden, ServiceUnavailable

from odoo import http, tools
from odoo.http import request

from .. import business, metrics


def internal():
    secret = os.getenv('AB_MONITOR_TOKEN', '')
    supplied = request.httprequest.headers.get('Authorization', '').encode()
    if len(secret) < 32 or not metrics.enabled(request.db) or not hmac.compare_digest(supplied, ('Bearer ' + secret).encode()):
        raise Forbidden()


class Monitoring(http.Controller):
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
    def overview(self, section='overview'):
        if not request.env.user.has_group('base.group_system'):
            raise Forbidden()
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
        return request.render('ab_ecommerce_monitoring.overview', {
            'pool': pool, 'expected': expected, 'section': section,
            'configured': metrics.enabled(request.db), 'queue': queue, 'integration': integration,
            'worker': ('healthy' if http_count == expected else 'warning') if http_count else 'unknown',
            'memory': 'warning' if psutil.virtual_memory().percent > 90 else 'healthy',
        })
