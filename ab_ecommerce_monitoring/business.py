import fcntl
import os
import tempfile
import time
from datetime import timedelta, timezone

from odoo import fields
from odoo.addons.ab_queue_monitor.services.runtime import adapters

from .metrics import snapshot_path


def timestamp(value):
    return value.replace(tzinfo=timezone.utc).timestamp()


def refresh(env):
    path = snapshot_path()
    with path.with_suffix('.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if path.is_file() and time.time() - path.stat().st_mtime < 60:
            return
        _publish(env, path)


def _publish(env, path):
    lines = []
    sources = adapters(env)
    day_start = fields.Datetime.now() - timedelta(days=1)
    for backend, adapter in sources.items():
        domain = adapter.domain()
        grouped = dict(adapter.jobs._read_group(domain, ['state'], ['__count']))
        for state, _ in adapter.states():
            lines.append(f'ab_queue_jobs{{backend="{backend}",state="{state}"}} {grouped.get(state, 0)}')
        cohort = dict(adapter.jobs._read_group(domain & fields.Domain(adapter.created, '>=', day_start), ['state'], ['__count']))
        if cohort:
            lines.append(f'ab_queue_failed_fraction_24h{{backend="{backend}"}} {cohort.get("failed", 0) / sum(cohort.values())}')
        delayed = adapter.jobs.search_count(domain & adapter.delayed_domain())
        lines.append(f'ab_queue_delayed_jobs{{backend="{backend}"}} {delayed}')
        pending = adapter.jobs.search(domain & adapter.status_domain('pending'), order=adapter.created, limit=1)
        if pending and pending[adapter.created]:
            lines.append(f'ab_queue_oldest_created_timestamp_seconds{{backend="{backend}"}} {timestamp(pending[adapter.created])}')
        done = adapter.jobs.search(domain & adapter.status_domain('completed') & fields.Domain(adapter.finished, '!=', False), order=adapter.finished + ' desc', limit=1)
        if done:
            lines.append(f'ab_queue_last_done_timestamp_seconds{{backend="{backend}"}} {timestamp(done[adapter.finished])}')
            if done[adapter.started]:
                lines.append(f'ab_queue_last_duration_seconds{{backend="{backend}"}} {(done[adapter.finished]-done[adapter.started]).total_seconds()}')
    branch_jobs = sources['queue'].jobs
    branch_counts = dict(branch_jobs._read_group([
        ('model_name', '=', 'ab_eplus_stock_snapshot'),
        ('method_name', '=', '_refresh_branches_after_replication'),
    ], ['state'], ['__count']))
    for state, _ in sources['queue'].states():
        lines.append(f'ab_branch_refresh_jobs{{state="{state}"}} {branch_counts.get(state, 0)}')
    session = env['ab_queue_monitor_session'].sudo().search([('state', '=', 'done')], order='finished_at desc', limit=1)
    if session.finished_at:
        lines.append(f'ab_discovery_last_done_timestamp_seconds {timestamp(session.finished_at)}')
    if 'ab_eplus_inventory_sync_job' in env:
        jobs = env['ab_eplus_inventory_sync_job'].sudo()
        errors = fields.Domain('state', '=', 'failed') | fields.Domain('failed_count', '>', 0)
        failed_runs = jobs.search_count(fields.Domain('date_done', '>=', day_start) & errors)
        lines.append(f'ab_inventory_failed_runs_24h {failed_runs}')
        latest = jobs.search([('state','in',['failed','done'])], order='date_done desc, id desc', limit=1)
        if latest:
            lines.append(f'ab_inventory_last_failed {int(latest.state == "failed" or latest.failed_count > 0)}')
            if latest.date_start and latest.date_done:
                lines.append(f'ab_inventory_last_duration_seconds {(latest.date_done - latest.date_start).total_seconds()}')
        success = jobs.search([('state','=','done'),('failed_count','=',0),('date_done','!=',False)],order='date_done desc',limit=1)
        if success:
            lines.append(f'ab_inventory_last_success_timestamp_seconds {timestamp(success.date_done)}')
    lines.append(f'ab_business_snapshot_timestamp_seconds {time.time()}')
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as target:
        target.write('\n'.join(lines) + '\n')
    os.replace(target.name, path)
