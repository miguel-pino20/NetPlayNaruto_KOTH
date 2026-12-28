"""Free battle and the right-hand list used by both home menu styles."""
from time import monotonic
from kivy.clock import Clock
from room_table import RoomTable, room_key
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from i18n import tr
from community_art import CommunityArt

TRANSPORTS = ('Netplay', 'P2P', 'ZeroTier')
GAMES = ('un5', 'un6')
STATES = {'active': '#44d59a', 'playing': '#ff8a35', 'offline': '#93a3ba'}


def list_rooms(transport, game, address, session):
    if transport == 'ZeroTier':
        from backend import discover_zerotier_rooms, validate_address
        rows = discover_zerotier_rooms(validate_address(address), session, include_playing=True)
    else:
        from netlink import Api, DEFAULT_API_URL, is_p2p_room
        rows = [r for r in Api(DEFAULT_API_URL).list_rooms()
                if is_p2p_room(r) == (transport == 'P2P')]
    return [r for r in rows if r.get('status') in ('waiting', 'playing', 'full')
            and str(r.get('game', '')).lower() == game]


def player_popup(title, content):
    popup = Popup(title=title, content=content, size_hint=(.9, None), height=dp(234),
                  size_hint_max_x=dp(460), title_align='center', title_color=(1, .55, .21, 1),
                  title_size=dp(18), separator_color=(.18, .24, .33, 1),
                  background='atlas://data/images/defaulttheme/button',
                  background_color=(.09, .14, .22, 1), overlay_color=(0, 0, 0, .18))
    def style_buttons(container, children):
        for button in children:
            button.player_option = True
            button.background_color = (.12, .18, .26, 1)
            button.halign = 'left'
    content.bind(children=style_buttons)
    return popup


class Battle:
    def __init__(self, home):
        self.home = home
        self.hub = home.hub
        self.app = self.hub.app
        self.step = None
        self.connection = self.game = self.action = 0
        self.request_id = 0
        self.loading = False
        self.rooms = []
        self.room_index = 0
        self.error = ''
        self.table = RoomTable(self)
        self.reset_social()

    def reset_social(self):
        if self.step == 'rooms':
            self.leave_rooms()
            self.step = 'action'
        self.art = CommunityArt(self.home)
        self.player_bounds = None
        self.players = []
        self.player = None
        self.focused = False
        self.message = 'social.loading'
        self.invite = None
        self.home.refresh()

    @property
    def signed_in(self):
        return bool(self.app.discord_verified and self.app.account.session)

    def update_players(self, data):
        order = list(STATES)
        self.players = sorted((p for p in data.get('players', []) if p.get('status') in STATES),
                              key=lambda p: order.index(p['status']))
        urls = {p.get('avatar_url') for p in self.players}
        for key in list(self.art.cache):
            if isinstance(key, tuple) and key[0] == 'avatar' and key[1] not in urls:
                del self.art.cache[key]
        ids = [p['id'] for p in self.players]
        if self.player not in ids:
            self.player = ids[0] if ids else None
        self.invite = data.get('incoming')
        self.message = 'social.empty'
        self.home.refresh()

    def open(self):
        mode = self.app.host_transport.text
        self.connection = TRANSPORTS.index(mode) if mode in TRANSPORTS else 0
        self.game = GAMES.index(self.app.game.text) if self.app.game.text in GAMES else 1
        self.step = 'connection'
        self.focused = False
        self.home.show()

    def leave_rooms(self):
        self.table.reset()
        self.request_id += 1
        self.loading = False
        self.rooms = []
        self.room_index = 0

    def choose(self, step, index):
        self.focused = False
        if self.step == 'rooms':
            self.leave_rooms()
        if step == 'connection':
            collapse = self.step != 'connection' and self.connection == index
            self.connection = index
            self.step = 'connection' if collapse else 'game'
        elif step == 'game':
            self.game = index
            self.step, self.action = 'action', 0
        else:
            self.step, self.action = 'action', index
            if index == 0:
                self.launch('host')
            elif index == 1:
                self.step = 'rooms'
                self.room_index = 0
                self.refresh_rooms()
            elif index == 2:
                self.hub.set_auto(None, not self.hub.auto)
                self.app.persist()
            elif index == 3:
                toggle = self.app.pvp_spectator_switch
                toggle.active = not toggle.active
            else:
                self.advanced('watch' if index == 4 else 'host')
        self.home.refresh()

    def advanced(self, role):
        self.hub.go('play')
        self.app.match_roles.current = role

    def refresh_rooms(self):
        if self.loading or self.step != 'rooms':
            return
        self.request_id += 1
        token = self.request_id
        self.loading = True
        self.error = ''
        app = self.app
        session = app.account.session if self.signed_in else None
        future = app.worker.submit(list_rooms, TRANSPORTS[self.connection], GAMES[self.game],
                                   app.inputs['zt_address'].text.strip(), session)

        def finish(_):
            if app.closed or token != self.request_id:
                return
            self.loading = False
            old = self.rooms[self.room_index] if self.rooms else {}
            try:
                now = monotonic()
                self.rooms = [dict(room, fetched=now) for room in future.result()]
            except Exception as exc:
                self.rooms = []
                self.error = str(exc)[:110]
            self.room_index = next((i for i, r in enumerate(self.rooms)
                                    if room_key(r) == room_key(old)), 0)
            self.table.sync()
            self.home.refresh()
        future.add_done_callback(lambda _: Clock.schedule_once(finish))
        self.home.refresh()

    def launch(self, role, room=None):
        app = self.app
        if room and room not in self.rooms:
            app.say('La sala cambió. Selecciona otra vez.')
            return
        if app.busy:
            app.say('Espera a que termine la consulta actual.')
            return
        transport, game = TRANSPORTS[self.connection], GAMES[self.game]
        direct = transport == 'ZeroTier'
        if room and room['status'] != 'waiting':
            return
        if role == 'host':
            app.game.text = game
            app.host_transport.text = transport
            app.start_host()
        else:
            app.start_session('guest', room_ip=room.get('ip') if direct else None,
                              room_tag=room.get('tag'), battle=(transport, game, room.get('id')))

    def view_player(self, player):
        self.player = player['id']
        self.focused = True
        self.home.refresh()
        target = player['id']
        session = self.app.account.session
        content = BoxLayout(orientation='vertical', spacing=dp(5))
        popup = player_popup(player['name'], content)

        def choose(game=None):
            popup.dismiss(animation=False)
            if (not self.signed_in or session != self.app.account.session
                    or self.hub.tabs.current != 'home'):
                return
            current = next((p for p in self.players if p['id'] == target), None)
            if not current or (game and (current['status'] != 'active' or self.hub.pending
                                         or self.invite or self.app.active_mobile_session())):
                self.app.say('Jugador no disponible.')
            elif game:
                self.hub.send_challenge(target, game)
            else:
                self.hub.social('profile', lambda data: self.hub.visitor(current, data), target=target)

        def games():
            content.clear_widgets()
            popup.title = tr('social.game')
            popup.cancel_action = main
            for game in ('UN5', 'UN6'):
                self.app.button(content, game, lambda g=game: choose(g))
            self.app.button(content, tr('controls.back'), main)

        def main():
            content.clear_widgets()
            popup.title = player['name']
            popup.cancel_action = lambda: popup.dismiss(animation=False)
            self.app.button(content, tr('social.view'), choose)
            if self.hub.can_challenge(player):
                self.app.button(content, tr('social.challenge'), games)
            self.app.button(content, tr('controls.back'), popup.cancel_action)
        main()
        popup.open()

    def navigate(self, key):
        if self.signed_in and self.step != 'rooms':
            if key == 'social' or (key == 'right' and self.step == 'connection' and not self.focused):
                if self.focused or self.invite or self.hub.pending or not self.players:
                    self.hub.go('social')
                else:
                    self.focused = True
                return True
            if self.focused:
                if key in ('left', 'back'):
                    self.focused = False
                elif key in ('up', 'down') and self.players:
                    ids = [p['id'] for p in self.players]
                    self.player = ids[(ids.index(self.player) + (1 if key == 'down' else -1)) % len(ids)]
                elif key == 'accept' and self.players:
                    self.view_player(next(p for p in self.players if p['id'] == self.player))
                elif key == 'accept':
                    self.hub.go('social')
                return key not in ('profile', 'options')
        if not self.step or key in ('profile', 'options'):
            return False
        if self.step == 'rooms' and self.table.navigate(key):
            return True
        if key in ('back', 'left'):
            if self.step == 'rooms':
                self.leave_rooms()
            self.step = {'connection': None, 'game': 'connection', 'action': 'game', 'rooms': 'action'}[self.step]
        elif key in ('up', 'down'):
            count = {'connection': 3, 'game': 2, 'action': 6}[self.step]
            setattr(self, self.step, (getattr(self, self.step) + (1 if key == 'down' else -1)) % count)
        elif key == 'accept' or (key == 'right' and (self.step != 'action' or self.action == 1)):
            self.choose(self.step, getattr(self, self.step))
        return True

    def player_down(self, touch):
        if not self.player_bounds or getattr(touch, 'is_mouse_scrolling', False):
            return False
        left, top, width, step, count, start = self.player_bounds
        if not (left <= touch.x < left+width and top-count*step < touch.y <= top):
            return False
        row = start + int((top-touch.y)/step)
        if row >= len(self.players):
            return False
        touch.ud['player_drag'] = dict(x=touch.x, y=touch.y, step=step, start=start,
                                       count=count, current=start, target=self.players[row]['id'], moved=False)
        touch.grab(self.home)
        return True

    def player_move(self, touch, release=False):
        drag = touch.ud.get('player_drag')
        if not drag or touch.grab_current is not self.home:
            return False
        if release:
            touch.ungrab(self.home)
        if (not self.player_bounds or not self.signed_in or self.step == 'rooms'
                or self.app.navigation.scope() is not self.app.sections.current_screen
                or self.app.sections.current != 'home'):
            drag['cancelled'] = True
            return True
        if drag.get('cancelled'):
            return True
        dy = touch.y - drag['y']
        step, count = drag['step'], drag['count']
        # Keep a drag distinct from a tap even after returning to its starting point.
        if max(abs(dy), abs(touch.x-drag['x'])) > min(dp(9), step*.35):
            drag['moved'] = True
        if drag['moved'] and len(self.players) > count:
            start = max(0, min(drag['start'] + round(dy/step), len(self.players)-count))
            if start != drag['current']:
                drag['current'] = start
                self.player = self.players[start + count//2]['id']
                self.focused = True
                self.home.refresh()
        elif release and not drag['moved']:
            left, top, width, height, _, first = self.player_bounds
            index = first + int((top-touch.y)//height)
            if (left <= touch.x < left+width and 0 <= index < len(self.players)
                    and self.players[index]['id'] == drag['target']):
                self.view_player(self.players[index])
        return True

    def draw(self, box, item, pointer, w, top, area, s, name):
        self.player_bounds = None
        y = top + (40 if self.step else 12)*s
        if self.step:
            area -= 28*s
            self.draw_card(box, item, pointer, y, area, s, name)
            box(w-110*s, top-2*s, 88*s, 32*s, '#121a27')
            item(w-110*s, top-2*s, 88*s, 32*s, '× '+tr('nav.close_view'), 13,
                 callback=self.close)
        if self.step == 'rooms':
            self.table.draw(box, item, pointer, w, y, area, s)
            return
        if not self.signed_in:
            return
        rows = self.players
        focused = self.focused
        width = 324*s
        x = w-width-22*s
        height = min(area*.82, area*.798-16*s) if self.home.storm and not self.step else area*.82
        box(x, y, width, height, '#ff8a35' if focused else '#27374f')
        box(x+2*s, y+2*s, width-4*s, height-4*s, '#121a27')
        online = sum(p['status'] != 'offline' for p in self.players)
        title = tr('social.players', count=online, total=len(rows))
        item(x+12*s, y, width-24*s, 45*s, title, 16, align='left')
        count = max(1, int((height-87*s)/(50*s)))
        index = next((i for i,p in enumerate(rows) if p['id']==self.player), 0)
        start = max(0, min(index-count//2, len(rows)-count))
        if rows:
            self.player_bounds = (self.home.x+x, self.home.top-y-46*s, width, 50*s, count, start)
        if not rows:
            text = tr(self.message)
            item(x+10*s, y+50*s, width-20*s, 70*s, text, 14, '#93a3ba')
        for i, row in enumerate(rows[start:start+count], start):
            py = y+(46+50*(i-start))*s
            active = focused and i == index
            box(x+6*s, py, width-12*s, 47*s, '#27374f' if active else '#0a0d14')
            color = STATES[row['status']]
            box(x+12*s, py+4*s, 39*s, 39*s, color, 20*s)
            box(x+14*s, py+6*s, 35*s, 35*s, '#27374f', 18*s)
            avatar = self.art.avatar(row.get('avatar_url'))
            item(x+14*s, py+6*s, 35*s, 35*s, row['name'][:1].upper(), 16, tex=avatar)
            if 'un6_badge' in row:
                from standings import rank_tier, BADGES
                tier = rank_tier(row)
                name = BADGES[tier] if tier is not None else 'unranked'
                item(x+34*s, py+23*s, 23*s, 23*s, path=self.hub.assets.parent / 'ranks' / (name+'.png'))
            self.art.badges(row, x+width-13*s, py+23*s, s, item)
            space = 72 + (76 if row.get('village') else 0) + (33 if row.get('country') else 0)
            item(x+58*s, py+4*s, width-space*s, 21*s, row['name'], 15, align='left')
            item(x+58*s, py+25*s, width-72*s, 17*s, tr('social.'+row['status']), 12, color, align='left')
            item(x+6*s, py, width-12*s, 47*s, callback=lambda p=row: self.view_player(p))
        bottom = y+height-40*s
        if len(rows)>count:
            def move(delta):
                self.focused = True
                self.player = rows[(index+delta) % len(rows)]['id']
                self.home.refresh()
            item(x, bottom, 54*s, 40*s, '<', 18, callback=lambda: move(-count))
            item(x+width-54*s, bottom, 54*s, 40*s, '>', 18, callback=lambda: move(count))
        label = tr('social.left' if focused else 'social.right').lstrip('←→ ')
        if self.invite or self.hub.pending:
            from mobile_locale import tr as mobile_tr
            label = mobile_tr('Ver reto')
        def toggle_focus():
            if self.invite or self.hub.pending or not self.players:
                self.hub.go('social')
            else:
                self.focused = not self.focused
                self.home.refresh()
        item(x+54*s, bottom, width-108*s, 40*s, label, 13, '#93a3ba',
             callback=toggle_focus)

    def close(self):
        self.leave_rooms()
        self.step = None
        self.focused = False
        self.home.show()

    def draw_card(self, box, item, pointer, y, area, s, name):
        rows = []
        for n, title in enumerate(TRANSPORTS):
            rows.append(('connection', n, title))
            if self.connection != n or self.step == 'connection':
                continue
            rows.extend([('game', 0, 'UN5'), ('game', 1, 'UN6')])
            if self.step in ('action', 'rooms'):
                spec = self.app.pvp_spectator_switch.active
                labels = (tr('battle.create'), tr('battle.search'),
                          ('[x] ' if self.hub.auto else '[ ] ')+'Abrir ARMSX2 automáticamente',
                          ('[x] ' if spec else '[ ] ')+tr('Permitir espectadores'),
                          tr('battle.invite'), 'Conexión avanzada')
                rows.extend(('action', i, text) for i, text in enumerate(labels))
        x, width = 22*s, 360*s
        header = (122 if name else 148)*s
        row = min(34*s, (area-header-38*s)/len(rows))
        box(x, y, width, header+12*s+len(rows)*row, '#121a27', 16*s)
        item(x+17*s, y+7*s, width-34*s, 25*s, tr('battle.title'), 17, align='left')
        item(x+17*s, y+35*s, width-34*s, 18*s, tr('playing_as'), 12, '#ff8a35', align='left')
        item(x+17*s, y+54*s, width-34*s, 23*s, name or tr('nick.none'), 15, align='left')
        hint = tr('nick.sub_game', shown=name) if name else tr('nick.none_sub')
        item(x+17*s, y+78*s, width-34*s, header-80*s, hint, 12, '#93a3ba', align='left', bold=False, wrap=True)
        for i, (kind, index, text) in enumerate(rows):
            py = y+header+row*i
            selected = index == getattr(self, kind)
            current = selected and self.step == kind and not self.focused
            color = '#ff8a35' if selected and kind == 'connection' else '#27374f' if current or kind == 'connection' else '#0a0d14'
            box(x+16*s, py, width-32*s, row-2*s, color)
            if current:
                pointer(x+22*s, py+row/2)
            if kind == 'connection':
                expanded = selected and self.step != 'connection'
                text = ('-   ' if expanded else '+   ') + text
            fg = '#1a1008' if color == '#ff8a35' else '#ffa764' if selected and kind == 'game' else '#eef3fb'
            item(x+70*s, py, width-90*s, row, text, min(15, row/s*.55), fg, align='left')
            item(x+16*s, py, width-32*s, row, callback=lambda k=kind,n=index: self.choose(k,n))
