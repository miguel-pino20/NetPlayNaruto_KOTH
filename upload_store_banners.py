"""Publish the prepared Netplay banner GIFs using a scoped Django credential."""
import argparse
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

PRICES = {'1': 300, '2': 250, '3': 200}
BANNERS = Path(__file__).parent / 'assets' / 'banner' / 'transparentes'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def publish(opener, site, token, path, name, price):
    boundary = uuid4().hex
    parts = []
    for key, value in (('name', name), ('price', str(price))):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    parts.extend((
        f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{path.name}"\r\n'
        'Content-Type: image/gif\r\n\r\n'.encode(),
        path.read_bytes(),
        f'\r\n--{boundary}--\r\n'.encode(),
    ))
    request = Request(f'{site}/api/netplay/store/banners/publish/', data=b''.join(parts), headers={
        'Authorization': f'Token {token}',
        'Content-Type': f'multipart/form-data; boundary={boundary}',
    })
    with opener.open(request, timeout=60) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path, help='Private JSON containing the Django site and DRF token')
    options = parser.parse_args()
    if options.config.stat().st_mode & 0o077:
        parser.error('The credential file must be private. Set its permissions to 600.')
    config = json.loads(options.config.read_text(encoding='utf-8'))
    token = config.get('token', '').strip()
    if not token:
        parser.error('Add the DRF token to the private JSON configuration.')
    site = config['site'].rstrip('/')
    url = urlsplit(site)
    if (url.scheme != 'https' or not url.hostname or url.username or url.password
            or url.path or url.query or url.fragment):
        parser.error('The credential must specify an HTTPS site origin.')

    opener = build_opener(NoRedirect)
    paths = sorted(BANNERS.glob('banner_*.gif'))
    if not paths:
        parser.error(f'No prepared GIFs in {BANNERS}.')
    for path in paths:
        _, character, tier = path.stem.split('_')
        name = f'{character.title()} {tier}'
        try:
            item = publish(opener, site, token, path, name, PRICES[tier])
        except HTTPError as error:
            try:
                detail = json.loads(error.read(4096))
            except ValueError:
                detail = None
            parser.exit(1, f'{name}: HTTP {error.code}' + (f' {detail}\n' if detail else '\n'))
        except URLError as error:
            parser.exit(1, f'{name}: {error.reason}\n')
        print(f"{item['name']}: {item['price']} pts (#{item['id']})", flush=True)


if __name__ == '__main__':
    main()
