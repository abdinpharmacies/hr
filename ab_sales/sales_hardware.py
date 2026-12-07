import json
import re
import subprocess
from functools import lru_cache


_PLACEHOLDERS = {'0', 'none', 'null', 'unknown', 'to be filled by o.e.m.', 'to be filled by oem'}


def _device_order(device):
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part.lower())
        for part in re.split(r'(\d+)', str(device.get('name') or '')) if part
    )


@lru_cache(maxsize=1)
def read_sales_disk_serial():
    """Like the sync uploader, use the first internal disk visible to Odoo."""
    data = subprocess.run(
        ['lsblk', '--json', '--nodeps', '--output', 'NAME,TYPE,RM,TRAN,SERIAL'],
        capture_output=True, text=True, timeout=5, check=True,
    )
    disks = sorted([
        row for row in json.loads(data.stdout)['blockdevices']
        if row.get('type') == 'disk' and str(row.get('rm')).lower() not in ('1', 'true')
        and str(row.get('tran') or '').lower() != 'usb'
    ], key=_device_order)
    value = disks[0].get('serial') if disks else None
    serial = value.strip() if isinstance(value, str) else ''
    if (not serial or len(serial) > 128 or serial.startswith('---')
            or serial.lower() in _PLACEHOLDERS or set(serial) == {'0'}
            or any(ord(char) < 32 or ord(char) == 127 for char in serial)):
        raise ValueError('No stable internal disk serial')
    return serial
