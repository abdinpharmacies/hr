import json
import socket

from . import log_reader

SOCKET_PATH = '/run/ab-monitor-log-reader.sock'


class ReaderUnavailable(Exception):
    pass


def read_snapshot():
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(2)
            connection.connect(SOCKET_PATH)
            connection.sendall(b'{"operation":"snapshot"}\n')
            data = bytearray()
            while len(data) <= log_reader.MAX_RESPONSE_BYTES:
                chunk = connection.recv(min(65536, log_reader.MAX_RESPONSE_BYTES + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                if data.endswith(b'\n'):
                    break
        if len(data) > log_reader.MAX_RESPONSE_BYTES:
            raise ReaderUnavailable()
        payload = json.loads(data)
        if not isinstance(payload, dict) or payload.get('version') != 1 or payload.get('state') != 'ok' or payload.get('host') != log_reader.HOSTNAME:
            raise ReaderUnavailable()
        rows = payload.get('rows')
        if not isinstance(rows, list) or len(rows) > log_reader.MAX_ROWS:
            raise ReaderUnavailable()
        safe_rows = []
        for source in rows:
            row = log_reader.sanitize_record(source)
            if row is None:
                raise ReaderUnavailable()
            safe_rows.append(row)
        metadata = log_reader.sanitize_record({
            'time': payload.get('captured_at'), 'host': log_reader.HOSTNAME,
            'status': 200, 'seconds': 0, 'uri': '/', 'method': 'GET',
        })
        size = payload.get('read_bytes')
        elapsed = payload.get('read_milliseconds')
        if metadata is None or type(size) is not int or not 0 <= size <= log_reader.MAX_READ_BYTES or type(elapsed) not in (float, int) or not 0 <= elapsed <= 86400000:
            raise ReaderUnavailable()
        return {
            'state': 'ok', 'rows': safe_rows, 'captured_at': metadata['time'],
            'partial': payload.get('partial') is True, 'read_bytes': size,
            'read_milliseconds': elapsed, 'max_rows': log_reader.MAX_ROWS,
        }
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        raise ReaderUnavailable() from error
