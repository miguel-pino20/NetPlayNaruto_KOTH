"""Kivy room browser. A row selects a room, only the footer or Accept enters it."""
from math import isfinite
from time import monotonic

from kivy.clock import Clock
from kivy.utils import platform
from i18n import tr, has, get_lang

COLUMNS = ('host', 'guest', 'ping', 'status', 'time', 'game')
PLAYING = ('playing', 'full')


def room_key(row):
    return (row.get('id'), row.get('ip'), row.get('port'), row.get('game'), row.get('tag'))


def seconds_text(room, now):
    elapsed = room.get('elapsed')
    if (room.get('status') not in PLAYING or type(elapsed) not in (int, float)
            or not isfinite(elapsed) or elapsed < 0):
        return '—'
    seconds = int(elapsed + max(0, now - room.get('fetched', now)))
    return f'{seconds // 60:02d}:{seconds % 60:02d}'


def cells(room, now):
    from netlink import is_p2p_room
    from nat_check import room_label
    players = room.get('players') or {}
    host = (players.get('host') or {}).get('nick') or room.get('nick') or '?'
    if is_p2p_room(room):
        host = room_label(room, host, get_lang())
    guest = (players.get('guest') or {}).get('nick') or '—'
    status = tr('room.open')
    ping = '—'
    if room.get('status') in PLAYING:
        phase = 'phase.' + str(room.get('phase'))
        status = tr(phase if has(phase) else 'room.in_match')
        value = room.get('ping')
        if type(value) in (int, float) and 0 <= value <= 65535:
            ping = f'{value:g} ms'
    return host, guest, ping, status.upper(), seconds_text(room, now), room['game'].upper()


def resolve_stream(room, direct, address):
    import spectator
    from netlink import Api, DEFAULT_API_URL
    return spectator.selected_pvp_room(room, direct=direct, api=Api(DEFAULT_API_URL),
                                       zerotier_address=address)


class RoomTable:
    def __init__(self, battle):
        self.battle = battle
        self.app = battle.app
        self.home = battle.home
        self.timer = None
        self.pending = None
        self.revision = 0
        self.reset()

    def reset(self):
        if self.timer:
            self.timer.cancel()
        self.timer = None
        self.toolbar = None
        self.bounds = None
        self.target = self.details = None
        self.retry = 0
        self.elapsed_labels = []
        self.revision += 1

    @property
    def current(self):
        b = self.battle
        return b.rooms[b.room_index] if b.rooms else None

    @property
    def visible(self):
        return (not self.app.closed and self.battle.step == 'rooms'
                and self.app.sections.current == 'home' and not self.app.navigation.paused)

    def selection(self):
        row = self.current
        if self.battle.step == 'rooms' and row:
            return self.battle.connection, room_key(row), row['status']

    def select(self, index):
        b = self.battle
        if b.rooms:
            b.room_index = index % len(b.rooms)
        self.toolbar = None
        self.sync()
        self.home.refresh()

    def sync(self):
        if not self.visible:
            return
        if not self.timer:
            self.timer = Clock.schedule_interval(self.tick, 1)
        row = self.current
        target = None
        if row and row['status'] in PLAYING:
            target = (self.battle.connection, room_key(row), self.app.inputs['zt_address'].text.strip())
        if self.target != target:
            self.target = target
            self.details = None
            self.retry = 0
            self.revision += 1
        if not target or self.pending or monotonic() < self.retry or self.app.busy:
            return
        if self.app.active_mobile_session():
            return
        revision = self.revision
        future = self.pending = self.app.store_preview_worker.submit(
            resolve_stream, row, target[0] == 2, target[2])

        def finish(_):
            self.pending = None
            if not self.visible:
                return
            if self.target == target and self.revision == revision:
                result = None if future.cancelled() or future.exception() else future.result()
                if result and result[1] == row['game'] and (not row.get('tag') or result[2] == row['tag']):
                    self.details = result
                else:
                    self.details = None
                self.retry = monotonic() + (20 if self.details else 8)
            self.sync()
            self.home.refresh()
        future.add_done_callback(lambda _: Clock.schedule_once(finish))

    def tick(self, _):
        if not self.visible:
            return
        now = monotonic()
        for label, room in self.elapsed_labels:
            label.text = seconds_text(room, now)
        self.sync()

    def action(self):
        if not self.current:
            return 'koth.refresh', not self.battle.loading
        if self.current['status'] == 'waiting':
            return 'rooms.join', True
        if self.details:
            return 'pvp_watch.watch', True
        return ('battle.checking' if self.pending else 'battle.unavailable'), False

    def enter(self):
        self.sync()
        if not self.visible:
            return
        if self.app.busy or self.app.active_mobile_session():
            self.app.say('Espera a que termine la operación o la partida activa.')
            return
        if self.toolbar is not None:
            self.toolbar = None
            self.home.refresh()
        if not self.current:
            self.battle.refresh_rooms()
        elif self.current['status'] == 'waiting':
            self.battle.launch('guest', self.current)
        elif self.details:
            if platform != 'android':
                self.app.say('El servicio host se inicia desde la APK Android.')
                return
            self.app.begin_pvp_watch(self.details)

    def tools(self):
        options = [('nat', tr('nat.title')), ('refresh', tr('koth.refresh'))]
        if self.battle.connection == 2:
            options.append(('ip', tr('rooms.zt_by_ip')))
        else:
            if self.battle.connection == 1:
                options.append(('code', 'Prueba P2P'))
            options.append(('ipv6', 'IPv6'))
        return options

    def tool(self, key):
        app = self.app
        if key == 'refresh':
            self.battle.refresh_rooms()
            return
        if key == 'nat':
            self.battle.hub.go('settings')
            widget = app.nat_button
        else:
            app.client_game.text = ('un5', 'un6')[self.battle.game]
            app.client_transport.text = {'ipv6': 'IPv6', 'ip': 'ZeroTier', 'code': 'P2P'}[key]
            self.battle.advanced('guest')
            widget = {'ipv6': app.ipv6_invite, 'ip': app.host_ip, 'code': app.test_code}[key]

        def focus(_):
            nav = app.navigation
            if not app.closed and widget in nav.sync():
                nav.mark(widget)
        Clock.schedule_once(focus)

    def navigate(self, key):
        options = self.tools()
        if key in ('previous', 'next'):
            delta = 1 if key == 'next' else -1
            self.toolbar = ((self.toolbar + delta) % len(options) if self.toolbar is not None
                            else (0 if delta > 0 else len(options)-1))
        elif key == 'refresh':
            self.battle.refresh_rooms()
        elif self.toolbar is not None:
            if key == 'accept':
                self.tool(options[self.toolbar][0])
            elif key in ('left', 'right'):
                self.toolbar = (self.toolbar + (1 if key == 'right' else -1)) % len(options)
            else:
                self.toolbar = None
        elif key in ('back', 'left'):
            return False
        elif key in ('up', 'down'):
            self.select(self.battle.room_index + (1 if key == 'down' else -1))
        elif key == 'accept':
            self.enter()
        return True

    def touch_down(self, touch):
        if not self.bounds or not self.visible:
            return False
        x, top, width, step, count, start = self.bounds
        if not (x <= touch.x < x+width and top-count*step < touch.y <= top):
            return False
        if getattr(touch, 'is_mouse_scrolling', False):
            self.select(self.battle.room_index + (1 if touch.button == 'scrolldown' else -1))
            return True
        index = start + int((top-touch.y)/step)
        key = room_key(self.battle.rooms[index]) if index < len(self.battle.rooms) else None
        touch.ud['room_table'] = (touch.y, step, self.battle.room_index, key)
        touch.grab(self.home)
        return True

    def touch_move(self, touch, release=False):
        if touch.grab_current is not self.home or 'room_table' not in touch.ud:
            return False
        y, step, origin, key = touch.ud['room_table']
        offset = round((touch.y-y)/step)
        if release:
            touch.ungrab(self.home)
        if self.visible and self.battle.rooms:
            if offset:
                self.select(max(0, min(origin+offset, len(self.battle.rooms)-1)))
            elif release:
                for i, row in enumerate(self.battle.rooms):
                    if room_key(row) == key:
                        self.select(i)
                        break
        return True

    def draw(self, box, item, pointer, w, y, area, s):
        b = self.battle
        self.sync()
        x = 400*s
        width, height = w-x-22*s, area-25*s
        small = min(s, width/840)
        left, inner = x+16*s, width-32*s
        box(x, y, width, height, '#121a27dc', 20*s)
        pointer(left, y+32*s)
        item(left+45*s, y+10*s, 193*small, 42*s, tr('rooms.title')+' · '+('UN5','UN6')[b.game], 20, align='left')
        tools = self.tools()
        tx = left+208*small
        counter = tr('rooms.count', n=len(b.rooms)) if not b.loading else '…'
        tool_width = sum((81+len(title)*4.5)*small for _, title in tools[1:])
        for i, (key, name) in enumerate(tools):
            if i == 1:
                right = max(tx, left+inner-tool_width)
                item(tx, y+10*s, max(1, right-tx), 42*s, counter, 14*small/s, '#93a3ba', align='right')
                tx = right
            tw = (74+len(name)*4.5)*small
            selected = self.toolbar == i
            box(tx, y+14*s, tw, 36*s, '#ff8a35' if selected else '#1a2536', 18*s)
            item(tx, y+9*s, tw, 46*s, name, 13*small/s, '#121a27' if selected else '#eef3fb',
                 callback=lambda k=key: self.tool(k))
            tx += tw+7*small
        table_y = y+60*s
        box(left, table_y, inner, height-122*s, '#1a253699')
        box(left, table_y, inner, 32*s, '#1a2536')
        ratios = (0, .34, .57, .67, .815, .91, 1)
        for i, key in enumerate(COLUMNS):
            item(left+inner*ratios[i]+6*s, table_y, inner*(ratios[i+1]-ratios[i])-6*s,
                 32*s, tr('col.'+key), 13, '#93a3ba', align='left')
        row_height = 46*s
        count = max(1, int((height-156*s)/row_height))
        start = max(0, min(b.room_index-count//2, len(b.rooms)-count))
        top = table_y+32*s
        self.bounds = (self.home.x+left, self.home.top-top, inner, row_height, count, start)
        self.elapsed_labels = []
        now = monotonic()
        if not b.rooms:
            message = b.error or ('…' if b.loading else tr('rooms.zt_none' if b.connection == 2 else 'rooms.none'))
            item(left+8*s, top, inner-16*s, 76*s, message, 16, '#ff6680' if b.error else '#93a3ba')
        for index, room in enumerate(b.rooms[start:start+count], start):
            py = top+(index-start)*row_height
            selected = index == b.room_index
            color = '#1a1008' if selected else '#eef3fb'
            box(left, py, inner-8*s, row_height-1, '#ff8a35' if selected else '#1a2536')
            for i, text in enumerate(cells(room, now)):
                cx = left+inner*ratios[i]+6*s
                right = left+inner*ratios[i+1]-9*s
                if i < 2 and text != '—':
                    side = ('host', 'guest')[i]
                    player = (room.get('players') or {}).get(side) or {}
                    avatar = b.art.avatar(player.get('avatar_url'))
                    if avatar:
                        item(cx, py+6*s, 34*s, 34*s, tex=avatar)
                        cx += 40*s
                label = item(cx, py, right-cx, row_height, text, 14, color, align='left')
                if i == 4 and text != '—':
                    self.elapsed_labels.append((label, room))
        if len(b.rooms)>count:
            track = count*row_height
            box(left+inner-7*s, top+track*start/len(b.rooms), 6*s,
                track*count/len(b.rooms), '#93a3ba', 3*s)
        key, enabled = self.action()
        footer = y+height-52*s
        hint = tr(('rooms.join_hint', 'rooms.p2p_hint', 'rooms.zt_hint')[b.connection])
        if b.rooms:
            if self.current['status'] in PLAYING:
                hint = tr('room.in_match').upper()
            hint = f'{b.room_index+1}/{len(b.rooms)}   ·   '+hint
        item(left, footer, inner-248*s, 42*s, hint, 14, '#93a3ba', align='left')
        box(left+inner-236*s, footer, 236*s, 42*s, '#27374f' if enabled else '#1a2536', 20*s)
        item(left+inner-236*s, footer, 236*s, 42*s, tr(key), 15, '#eef3fb' if enabled else '#93a3ba',
             callback=self.enter if enabled else None)
