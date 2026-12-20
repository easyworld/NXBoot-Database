"""Ask a private mirror to pull from the fixed official catalog. No upload credentials."""
import http.client
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit


def sync(endpoint, token, expected):
    url = urlsplit(endpoint)
    if (url.scheme != 'https' or not url.hostname or url.netloc != url.hostname or
            url.path != '/_sync' or url.query or url.fragment or
            not re.fullmatch(r'[a-z0-9.-]+', url.hostname) or
            not re.fullmatch(r'[A-Za-z0-9._~-]{24,96}', token)):
        raise ValueError('Invalid mirror configuration')
    conn = http.client.HTTPSConnection(url.hostname, timeout=75)
    try:
        conn.request('POST', url.path, body=b'', headers={'Authorization': 'Bearer '+token})
        response = conn.getresponse()
        if response.status != 200:
            return False
        result = json.loads(response.read(2048))
        return result['serial'] == expected['serial'] and result['revision'] == expected['revision']
    finally:
        conn.close()


if __name__ == '__main__':
    expected = json.loads(Path('catalog.json').read_text())
    # The raw GitHub endpoint may serve the previous serial just after a push.
    for delay in (0, 20, 65, 95):
        time.sleep(delay)
        try:
            if sync(os.environ['SYNC_URL'], os.environ['SYNC_TOKEN'], expected):
                print('Mirror confirmed signed catalog serial', expected['serial'])
                break
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
            pass  # Never print URLs, request headers or response content.
    else:
        raise SystemExit('Mirror could not confirm this serial. The official catalog is unaffected.')
