import os
import time
from contextlib import suppress

from odoo import models
from odoo.http import request

from .. import metrics


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _dispatch(cls, endpoint):
        path = request.httprequest.path
        if not metrics.enabled(request.db) or '/ab/monitoring/' in path:
            return super()._dispatch(endpoint)
        active = None
        with suppress(Exception):
            gauge, duration, _, _ = metrics.instruments()
            group = metrics.route_group(path, endpoint.__name__, request.httprequest.args.keys())
            metrics.observe_process(os.getpid())
            gauge.inc()
            active = gauge
        started = time.monotonic()
        outcome = 'exception'
        try:
            response = super()._dispatch(endpoint)
            outcome = str(getattr(response, 'status_code', 200) // 100) + 'xx'
            return response
        finally:
            if active is not None:
                with suppress(Exception):
                    active.dec()
                    duration.labels(group, outcome).observe(time.monotonic() - started)
