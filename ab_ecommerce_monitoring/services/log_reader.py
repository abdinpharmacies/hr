import datetime as dt
import json
import math
import os
import socket
import stat
import time

HOSTNAME = 'abdinpharmacies.com'
LOG_FILES = ('/var/log/nginx/odoo.performance.log', '/var/log/nginx/odoo.performance.log.1')
MAX_READ_BYTES = 1024 * 1024
MAX_LINES = 4000
MAX_ROWS = 2000
MAX_RESPONSE_BYTES = 1600000
METHODS = {'GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'CONNECT', 'TRACE'}


def sanitize_record(source):
    if not isinstance(source, dict) or source.get('host') != HOSTNAME:
        return None
    stamp = source.get('time')
    if not isinstance(stamp, str) or len(stamp) > 40:
        return None
    try:
        moment = dt.datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if moment.tzinfo is None or not 2000 <= moment.year <= 2100:
        return None
    status = source.get('status')
    if type(status) is not int or not 100 <= status <= 599:
        return None
    duration = source.get('seconds')
    if type(duration) not in (int, float) or not 0 <= duration <= 86400 or not math.isfinite(duration):
        return None
    uri = source.get('uri')
    if not isinstance(uri, str) or not uri.startswith('/'):
        return None
    uri = ''.join(character for character in uri.split('?', 1)[0].split('#', 1)[0][:512] if ord(character) >= 32 and ord(character) != 127)
    uri = uri.encode('utf-8')[:256].decode('utf-8', errors='ignore')
    method = source.get('method')
    if not isinstance(method, str) or method not in METHODS:
        method = 'OTHER'
    upstream = source.get('upstream')
    if type(upstream) is not bool:
        upstream = source.get('upstream_seconds') not in (None, '', '-')
    crawler = source.get('crawler')
    return {
        'time': moment.astimezone(dt.timezone.utc).isoformat(), 'host': HOSTNAME,
        'method': method, 'uri': uri, 'status': status, 'seconds': float(duration),
        'upstream': upstream, 'crawler': crawler if crawler in ('human', 'search', 'blocked') else 'unknown',
        'catalog': source.get('catalog') in (1, True),
        'source_block': source.get('source_block') in (1, True),
    }


def read_snapshot(paths=LOG_FILES):
    started = time.monotonic()
    remaining = MAX_READ_BYTES
    chunks = []
    seen = set()
    partial = False
    opened = 0
    read_bytes = 0
    for path in paths:
        if remaining <= 0:
            partial = True
            break
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            continue
        with os.fdopen(descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise OSError('Unsupported source')
            identity = (info.st_dev, info.st_ino)
            if identity in seen:
                continue
            seen.add(identity)
            opened += 1
            length = min(info.st_size, remaining)
            offset = info.st_size - length
            stream.seek(offset)
            data = stream.read(length)
            read_bytes += len(data)
            remaining -= len(data)
            if offset:
                partial = True
                data = data.partition(b'\n')[2]
            if data and not data.endswith(b'\n'):
                data = data.rpartition(b'\n')[0]
            chunks.append(data)
    if not opened:
        raise FileNotFoundError('Source unavailable')
    lines = b'\n'.join(reversed(chunks)).splitlines()
    partial = partial or len(lines) > MAX_LINES
    rows = []
    for line in lines[-MAX_LINES:]:
        if not line or len(line) > 8192:
            continue
        try:
            source = json.loads(line)
            row = sanitize_record(source)
        except (ValueError, TypeError, UnicodeError, RecursionError):
            continue
        if row is not None:
            rows.append(row)
    rows.reverse()
    rows.sort(key=lambda row: row['time'], reverse=True)
    partial = partial or len(rows) > MAX_ROWS
    rows = rows[:MAX_ROWS]
    return {
        'version': 1, 'state': 'ok', 'host': HOSTNAME,
        'captured_at': dt.datetime.now(dt.timezone.utc).isoformat(), 'rows': rows,
        'partial': partial, 'read_bytes': read_bytes,
        'read_milliseconds': round((time.monotonic() - started) * 1000, 2),
        'max_rows': MAX_ROWS, 'max_read_bytes': MAX_READ_BYTES,
    }


def serve_connection(connection):
    with connection:
        connection.settimeout(2)
        try:
            raw = b''
            while b'\n' not in raw and len(raw) <= 128:
                chunk = connection.recv(129 - len(raw))
                if not chunk:
                    break
                raw += chunk
            if raw != b'{"operation":"snapshot"}\n':
                result = {'version': 1, 'state': 'invalid_request'}
            else:
                result = read_snapshot()
            encoded = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
            if len(encoded) + 1 > MAX_RESPONSE_BYTES:
                encoded = b'{"version":1,"state":"unavailable"}'
            connection.sendall(encoded + b'\n')
        except (OSError, ValueError, TypeError, RecursionError):
            try:
                connection.sendall(b'{"version":1,"state":"unavailable"}\n')
            except OSError:
                pass


if __name__ == '__main__':
    serve_connection(socket.socket(fileno=0))
