import os
from functools import lru_cache
from pathlib import Path

import psutil

ROUTES = ('home', 'catalog', 'category', 'product', 'search', 'filters', 'offers', 'cart', 'checkout', 'account', 'other')
BUCKETS = (.025, .05, .1, .25, .5, 1, 2, 5, 10, 30, 60)


def enabled(database):
    return database == os.getenv('AB_MONITOR_DATABASE') and bool(os.getenv('PROMETHEUS_MULTIPROC_DIR'))


def route_group(path, endpoint, keys):
    parts = path.strip('/').split('/')
    if parts[0] in ('ar', 'en', 'en_US', 'ar_001'):
        parts = parts[1:]
    path = '/'.join(parts)
    if not path:
        return 'home'
    if endpoint == 'product':
        return 'product'
    if path == 'shop' or path.startswith('shop/page/'):
        if 'search' in keys:
            return 'search'
        if {'min_price', 'max_price', 'attribute_values', 'tags'}.intersection(keys):
            return 'filters'
        return 'catalog'
    for prefix, group in [('shop/category', 'category'), ('shop/cart', 'cart'), ('shop/checkout', 'checkout'), ('shop/offers', 'offers'), ('my', 'account')]:
        if path == prefix or path.startswith(prefix + '/'):
            return group
    return 'other'


@lru_cache(maxsize=1)
def instruments():
    from prometheus_client import Counter, Gauge, Histogram

    return (
        Gauge('ab_dispatch_active', 'Requests inside the Odoo controller dispatch hook', multiprocess_mode='all'),
        Histogram('ab_dispatch_seconds', 'Controller dispatch duration including QWeb render in seconds', ['route', 'outcome'], buckets=BUCKETS),
        Histogram('ab_browser_load_seconds', 'Opt-in browser navigation load time in seconds', ['route', 'phase'], buckets=BUCKETS),
        Counter('ab_dispatch_processes', 'Process lifetimes first observed serving monitored dispatches'),
    )


@lru_cache(maxsize=1)
def observe_process(pid):
    instruments()[0].set(0)
    instruments()[3].inc()


def workers(parent=None):
    parent = parent or psutil.Process().parent()
    result = []
    for proc in parent.children() if parent else []:
        try:
            title = ' '.join(proc.cmdline()).strip()
            role = next((role for token, role in [('odoo: WorkerHTTP ', 'http'), ('odoo: WorkerCron ', 'cron')] if title.startswith(token)), None)
            if 'gevent' in proc.cmdline() and 'odoo' in title:
                role = 'gevent'
            if role:
                cpu = proc.cpu_times()
                result.append((proc.pid, role, proc.status(), proc.memory_info().rss, cpu.user + cpu.system))
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            continue
    return result


def current_shard(pid):
    path = snapshot_path().parent / f'gauge_all_{pid}.db'
    try:
        return path if path.stat().st_mtime >= psutil.Process(int(pid)).create_time() else None
    except (FileNotFoundError, psutil.Error):
        return None


def exposition(expected):
    from prometheus_client import CollectorRegistry, generate_latest, multiprocess
    from prometheus_client.core import GaugeMetricFamily

    registry = CollectorRegistry()
    pool = workers() if expected else []
    http_pids = {str(pid) for pid, role, *_ in pool if role == 'http'}
    class Collector:
        def collect(self):
            for family in multiprocess.MultiProcessCollector(None).collect():
                if family.name != 'ab_dispatch_active':
                    if family.name.startswith(('ab_dispatch_', 'ab_browser_')):
                        yield family
                    continue
                if http_pids:
                    active = sum(sample.value for sample in family.samples if sample.labels.get('pid') in http_pids and current_shard(sample.labels['pid']))
                    yield GaugeMetricFamily('ab_http_dispatch_active', 'Identified HTTP processes currently dispatching', value=active)
            yield GaugeMetricFamily('ab_workers_expected', 'Configured HTTP processes', value=expected)
            if http_pids:
                yield GaugeMetricFamily('ab_http_workers', 'Identified HTTP child processes', value=len(http_pids))
    registry.register(Collector())
    return generate_latest(registry)


def snapshot_path():
    return Path(os.environ['PROMETHEUS_MULTIPROC_DIR']) / 'business.prom'
