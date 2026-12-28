from urllib.parse import urlsplit

import requests


class RemoteUnavailable(Exception):
    pass


class RemoteRejected(Exception):
    pass


def endpoint(url):
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.path not in ('', '/')):
        raise ValueError('Invalid HTTPS destination')
    return url.rstrip('/')


def call(url, database, key, method, payload):
    try:
        response = requests.post(endpoint(url) + '/json/2/' + method,
                                 headers={'Authorization': 'Bearer ' + key, 'X-Odoo-Database': database},
                                 json=payload, timeout=(5, 30), allow_redirects=False)
        if response.status_code in (408, 425, 429) or response.status_code >= 500:
            raise RemoteUnavailable()
        if response.status_code != 200:
            raise RemoteRejected()
        return response.json()
    except (requests.Timeout, requests.ConnectionError, requests.exceptions.JSONDecodeError):
        raise RemoteUnavailable() from None
    except requests.RequestException:
        raise RemoteUnavailable() from None
