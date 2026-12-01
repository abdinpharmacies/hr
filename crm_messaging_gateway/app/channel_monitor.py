import json
import os
from pathlib import Path
import shutil
import time

from .config import settings
from .health import reception_health
from .storage import Store


def inspect(config, store, *, min_free_bytes=1024**3, max_backlog_seconds=120):
    alerts = []
    with store.connect(transaction=False) as conn:
        polling = conn.execute('SELECT provider_account,updated_at FROM telegram_polling').fetchall()
        backlog = conn.execute("SELECT account,MIN(created_at) AS oldest FROM incoming_event WHERE state NOT IN ('done','ignored') GROUP BY account").fetchall()
        oldest = conn.execute("SELECT MIN(created_at) AS oldest FROM outgoing_operation WHERE state NOT IN ('done','superseded')").fetchone()['oldest']
        reviews = conn.execute("SELECT count(*) AS count FROM outgoing_operation WHERE outcome->>'status'='review'").fetchone()['count']
    health = reception_health(config, polling, backlog)
    if any(value['healthy'] is False for value in health.values()):
        alerts.append('polling_stale')
    if any((value['backlog_age_seconds'] or 0) > max_backlog_seconds for value in health.values()):
        alerts.append('incoming_backlog')
    if oldest is not None and time.time() - oldest > max_backlog_seconds:
        alerts.append('outgoing_backlog')
    if reviews:
        alerts.append('uncertain_send_review')
    if shutil.disk_usage(store.path.parent).free < min_free_bytes:
        alerts.append('disk_low')
    backup = backup_health(store)
    if not backup['healthy']:
        alerts.append('backup_stale')
    return {'service': config.service, 'alerts': alerts, 'reception': health, 'backup': backup}


def backup_health(store):
    try:
        directory = store.path.parent / 'backups'
        record = json.loads((directory / '.last-verified-backup.json').read_text())
        filename = record['file']
        if Path(filename).name != filename or not filename.startswith('queue-') or not filename.endswith('.db'):
            raise ValueError('Invalid backup record')
        path = directory / filename
        age = time.time() - record['verified_at']
        valid = not path.is_symlink() and path.is_file() and path.stat().st_size == record['size']
        return {'healthy': valid and 0 <= age <= 1800, 'age_seconds': age}
    except (OSError, ValueError, TypeError, KeyError):
        return {'healthy': False, 'age_seconds': None}


def main():
    config = settings(load_provider_tokens=False)
    try:
        result = inspect(config, Store(config.database_url.get_secret_value()))
        import httpx
        ports = {'fastwhatsapp': 5088, 'fastelegram': 5089, 'fastecommerce': 5090}
        port = int(os.environ.get('CRM_CHANNEL_PORT', ports[config.service]))
        try:
            response = httpx.get(f'http://127.0.0.1:{port}/ready', timeout=5, trust_env=False)
            if response.status_code != 200:
                result['alerts'].append('required_loop_unavailable')
        except httpx.HTTPError:
            result['alerts'].append('owner_unavailable')
    except Exception:
        result = {'service': config.service, 'alerts': ['queue_unavailable']}
    print(json.dumps(result))
    raise SystemExit(1 if result['alerts'] else 0)


if __name__ == '__main__':
    main()
