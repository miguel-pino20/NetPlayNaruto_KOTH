"""Small, session-scoped image cache for the mobile home view."""
import base64
import json
from functools import lru_cache
from io import BytesIO
from urllib.request import HTTPSHandler, Request, build_opener

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage


def league_poster():
    from discord_auth import NoRedirect, UA, ssl_context
    from koth_client import DEFAULT_URL
    url = DEFAULT_URL + '/api/netplay/store/news/header/league/'
    opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl_context()))
    with opener.open(Request(url, headers={'User-Agent': UA}), timeout=8) as response:
        if response.headers.get('X-Netplay-News-Kind') == 'league':
            data = response.read(1048577)
            if data.startswith(b'\xff\xd8') and len(data) <= 1048576:
                return data


@lru_cache(maxsize=1)
def bands(path):
    try:
        return json.loads(path.read_text(encoding='utf8'))
    except (OSError, ValueError):
        return {}


def texture(data, ext='png'):
    if not data:
        return None
    try:
        if isinstance(data, str):
            data = base64.b64decode(data, validate=True)
        if ext == 'png':
            if not data.startswith(b'\x89PNG\r\n\x1a\n') or any(
                    int.from_bytes(data[i:i+4], 'big') > 2048 for i in (16, 20)):
                return None
        return CoreImage(BytesIO(data), ext=ext).texture
    except (OSError, ValueError, AttributeError, TypeError):
        return None


class CommunityArt:
    def __init__(self, home):
        self.home = home
        self.app = home.hub.app
        self.cache = {}
        self.pending = set()
        self.origin = {}

    def load(self, key, fetch, ext='png'):
        if key in self.cache:
            return self.cache[key]
        if key in self.pending or len(self.pending) >= 12 or self.app.closed:
            return None
        self.pending.add(key)
        future = self.app.store_preview_worker.submit(fetch)

        def ready(_):
            self.pending.discard(key)
            if self.app.closed or self.home.battle.art is not self:
                return
            data = None if future.exception() else future.result()
            if key == 'origin':
                self.origin = data or {}
            self.cache[key] = texture(data, ext) if key != 'origin' else None
            self.home.refresh()
        future.add_done_callback(lambda _: Clock.schedule_once(ready))

    def avatar(self, url):
        from discord_auth import fetch_avatar
        if url:
            return self.load(('avatar', url), lambda: fetch_avatar(url))

    def badges(self, row, x, y, s, item):
        village = row.get('village')
        country = row.get('country')
        icons = self.origin.get('icons', {})
        if village:
            path = self.home.hub.assets.parent / 'aldeas' / 'symbols.json'
            data = bands(path).get(village, {}).get('band') or icons.get(village)
            if data:
                self.icon('band', village, data, x-70*s, y-16*s, 70*s, 32*s, item)
                x -= 75*s
        flag = icons.get(country) or row.get('flag_icon')
        if flag:
            self.icon('flag', country or flag, flag, x-28*s, y-11*s, 28*s, 22*s, item)

    def icon(self, kind, code, raw, x, y, w, h, item):
        key = (kind, code)
        if key not in self.cache:
            self.cache[key] = texture(raw)
        if self.cache[key]:
            item(x, y, w, h, tex=self.cache[key])
