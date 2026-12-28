"""Touch targets and controller state for the two desktop home menus."""
from pathlib import Path

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.graphics import Color, Line, Mesh, Rectangle, RoundedRectangle, Triangle
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.utils import get_color_from_hex as rgba

import i18n
from battle import Battle

HERE = Path(__file__).resolve().parent
ART = HERE / 'home_art' if (HERE / 'home_art').is_dir() else HERE / 'build/home_art'
ENTRIES = (
    ('play', 'menu.pvp'), ('ranked', 'menu.ranked'), ('koth', 'nav.koth'),
    ('tournaments', 'nav.tournaments'), ('missions', 'menu.missions'),
    ('collection', 'menu.collection'), ('store', 'store.nav'),
    ('inventory', 'menu.inventory'), ('games', 'menu.games'),
)
PAD = {
    'keyboard': ('Enter', 'Esc', 'F1', 'F2', 'F3'),
    'xbox': ('A', 'B', 'Start', 'View', 'Y'),
    'playstation': ('×', '○', 'Options', 'Share', '△'),
    'switch': ('B', 'A', '+', '−', 'X'),
    'generic': ('A', 'B', 'Start', 'Select', 'Y'),
    'touch': ('', '', '', '', ''),
}


class Home(FloatLayout):
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.index = 0
        self.expanded = False
        self.device = 'touch'
        self.last_mode = None
        self.touch_refresh = False
        self.storm_bounds = None
        self.notice = ''
        self.search_count = None
        self.expire_count = Clock.create_trigger(lambda *_: self.set_count(None), 30)
        self.clear_notice = Clock.create_trigger(self.dismiss_notice, 5)
        self.refresh = Clock.create_trigger(self.draw, -1)
        self.bind(size=self.refresh, pos=self.refresh)
        self.battle = Battle(self)
        hub.app.banner_art.bind(texture=self.refresh)

    @property
    def storm(self):
        return self.hub.style.text == 'Storm'

    def reset(self, *_):
        self.battle.close()
        self.index, self.expanded = 0, False
        self.show()

    def show(self):
        if self.hub.tabs.current == 'home':
            self.hub.banner(ENTRIES[self.index][0])
            self.refresh()

    def set_count(self, count):
        self.expire_count.cancel()
        self.search_count = count
        if count is not None:
            self.expire_count()
        self.refresh()

    def notify(self, text):
        self.notice = text
        self.clear_notice.cancel()
        self.clear_notice()
        self.refresh()

    def dismiss_notice(self, *_):
        self.notice = ''
        self.refresh()

    def select(self, index):
        self.battle.focused = False
        self.index = index
        self.navigate('accept', 'touch')

    def navigate(self, action, device):
        self.device = device
        if action == 'social' and device == 'touch':
            self.hub.go('social')
            return True
        if self.battle.navigate(action):
            self.refresh()
            return True
        if action in ('up', 'down'):
            self.move_selection(1 if action == 'down' else -1)
        elif action in ('back', 'left'):
            if self.expanded:
                self.expanded, self.index = False, 5
        elif action in ('accept', 'right') and self.index == 5:
            if action == 'accept' and self.expanded:
                self.expanded = False
            else:
                self.expanded = True
                if self.storm or action == 'right':
                    self.index = 6
        elif action == 'accept':
            name = ENTRIES[self.index][0]
            if name == 'play':
                self.battle.open()
            elif name in ('inventory', 'store'):
                if not self.hub.app.appearance_owner():
                    self.hub.go('settings')
                else:
                    self.hub.app.open_store(owned=name == 'inventory')
            else:
                self.hub.go(name)
        elif action in ('profile', 'social', 'options'):
            self.hub.go('settings' if action == 'options' else action)
        else:
            return False
        self.show()
        return True

    def move_selection(self, steps):
        start = 6 if self.storm and self.expanded else 0
        end = 9 if self.expanded else 6
        self.index = start + (self.index - start + steps) % (end - start)

    def storm_down(self, touch):
        if not self.storm_bounds or self.battle.step or not self.storm:
            return False
        left, top, width, area = self.storm_bounds
        if not (left <= touch.x < left+width and top-area < touch.y <= top):
            return False
        if getattr(touch, 'is_mouse_scrolling', False):
            return False
        target = next((w for w in self.children if hasattr(w, 'storm_action')
                       and w.collide_point(*touch.pos)), None)
        touch.ud['storm_drag'] = dict(x=touch.x, y=touch.y, target=target, moved=False,
                                      expanded=self.expanded, index=self.index, steps=0)
        touch.grab(self)
        return True

    def storm_move(self, touch, release=False):
        drag = touch.ud.get('storm_drag')
        if not drag or touch.grab_current is not self:
            return False
        if release:
            touch.ungrab(self)
        if (not self.storm_bounds or not self.storm or self.battle.step
                or self.expanded != drag['expanded'] or self.index != drag['index']
                or self.hub.tabs.current != 'home' or self.hub.app.navigation.paused
                or self.hub.app.navigation.scope() is not self.hub.tabs.current_screen):
            drag['cancelled'] = True
        if drag.get('cancelled'):
            return True
        dx, dy = touch.x - drag['x'], touch.y - drag['y']
        if max(abs(dx), abs(dy)) > dp(9):
            drag['moved'] = True
        if drag['moved']:
            # Advance by one option per vertical interval, including reversals.
            steps = round(dy / max(dp(56), self.storm_bounds[3]*.30))
            if steps != drag['steps'] and (drag['steps'] or abs(dy) > abs(dx)):
                self.battle.focused = False
                self.move_selection(steps - drag['steps'])
                drag.update(steps=steps, index=self.index)
                self.show()
        elif release:
            target = drag['target']
            if target and target.collide_point(*touch.pos):
                self.battle.focused = False
                self.navigate(target.storm_action, 'touch')
        return True

    def on_touch_down(self, touch):
        # Keep the hit targets in place until this finger lifts.
        if self.collide_point(touch.x, touch.y) and self.device != 'touch':
            self.device = 'touch'
            self.touch_refresh = True
        return (self.storm_down(touch) or self.battle.player_down(touch) or self.battle.table.touch_down(touch)
                or super().on_touch_down(touch))

    def on_touch_move(self, touch):
        return (self.storm_move(touch) or self.battle.player_move(touch) or self.battle.table.touch_move(touch)
                or super().on_touch_move(touch))

    def on_touch_up(self, touch):
        if self.touch_refresh:
            self.touch_refresh = False
            self.refresh()
        return (self.storm_move(touch, True) or self.battle.player_move(touch, release=True)
                or self.battle.table.touch_move(touch, release=True)
                or super().on_touch_up(touch))

    def draw(self, *_):
        self.storm_bounds = None
        self.clear_widgets()
        self.canvas.before.clear()
        app = self.hub.app
        i18n.set_lang(app.language)
        tr = i18n.tr
        w, h = self.size
        if min(w, h) < 10:
            return
        # Match the 1920-wide desktop view while retaining room for safe insets.
        scale = min(w/1920, h/860)
        # Preserve the PC proportions at full size, with readable controls on phones.
        header = min(max(scale, dp(.64)), w/1110, h/700)
        bar = min(h*.12, max(38*scale, dp(36)))
        top = 132*header
        mode = (self.storm, self.expanded, self.index)
        changed = self.last_mode is not None and self.last_mode != mode
        self.last_mode = mode
        area = h - bar - top
        if area <= 0:
            return

        def box(x, y, width, height, color, radius=0):
            with self.canvas.before:
                Color(*rgba(color))
                pos = self.x+x, self.top-y-height
                if radius:
                    RoundedRectangle(pos=pos, size=(width, height), radius=[radius])
                else:
                    Rectangle(pos=pos, size=(width, height))

        def item(x, y, width, height, text='', font=16, color='#eef3fb', *,
                 callback=None, path=None, tex=None, align='center', bold=True, wrap=False):
            props = dict(size_hint=(None, None), size=(width, height), pos=(self.x+x, self.top-y-height))
            if tex is not None:
                widget = Image(texture=tex, fit_mode='contain', **props)
            elif path and path.is_file():
                widget = Image(source=str(path), fit_mode='contain', **props)
            else:
                props.update(text=text, font_size=font*scale, bold=bold, color=rgba(color),
                             halign=align, valign='middle', text_size=(width, height), shorten=not wrap)
                if callback:
                    widget = Button(background_normal='', background_down='', background_color=(0,0,0,0),
                                    **props)
                    widget.bind(on_release=lambda *_: callback())
                else:
                    widget = Label(**props)
            self.add_widget(widget)
            return widget

        def pointer(x, y, unit=scale):
            with self.canvas.before:
                left, middle = self.x+x, self.top-y
                Color(*rgba('#dde8f7'))
                Line(circle=(left+5*unit, middle, 4*unit), width=max(.7, unit))
                Color(*rgba('#8a3920'))
                Rectangle(pos=(left+9*unit, middle-3*unit), size=(12*unit, 6*unit))
                Color(*rgba('#ffac52'))
                for i in range(10, 21, 3):
                    Line(points=(left+i*unit, middle-2*unit, left+(i+1)*unit, middle+2*unit),
                         width=max(.5, unit*.7))
                for sign, color in ((1, '#bfcee5'), (-1, '#566886')):
                    Color(*rgba(color))
                    Triangle(points=[left+18*unit, middle, left+23*unit, middle+sign*8*unit,
                                     left+40*unit, middle])

        def reveal(widget):
            if changed:
                widget.opacity = .48
                Animation(opacity=1, duration=.14, t='out_quad').start(widget)

        item(22*header, 34*header, 80*header, 64*header, path=ART/'logo.png')
        item(116*header, 33*header, 385*header, 39*header, 'NARUTIMATE ONLINE', 28*header/scale, align='left')
        item(116*header, 72*header, 240*header, 24*header, 'NETPLAY', 15*header/scale, '#ff8a35', align='left')
        ax = w-432*header
        box(ax, 35*header, 410*header, 62*header, '#27374f', 31*header)
        box(ax+header, 36*header, 408*header, 60*header, '#121a27', 30*header)
        banner = app.banner_art.texture if app.discord_verified and app.banner_art.source else None
        if banner is not None:
            with self.canvas.before:
                Color(1, 1, 1, .92)
                RoundedRectangle(texture=banner, pos=(self.x+ax, self.top-96*header),
                                 size=(410*header, 60*header), radius=[30*header])
            box(ax, 36*header, 238*header, 60*header, '#0a0d14bd', 30*header)
        box(ax+12*header, 46*header, 40*header, 40*header, '#ff8a35', 20*header)
        user = app.account.account or {}
        name = (user.get('nick') or user.get('username')) if app.discord_verified else None
        art = self.battle.art
        if name and app.account.avatar_png:
            art.icon('own', name, app.account.avatar_png, ax+12*header, 46*header, 40*header, 40*header, item)
        else:
            item(ax+12*header, 46*header, 40*header, 40*header, name[:1] if name else '?', 22*header/scale, '#121a27')
        if name:
            art.badges(art.origin, ax+(245 if banner else 395)*header,
                       66*header, header*(.55 if banner else 1), item)
        if art.cache.get('poster') and ax > 680*header:
            item(456*header, 0, 215*header, 129*header, tex=art.cache['poster'])
        item(ax+60*header, 45*header, (120 if banner else 206)*header, 21*header, name or tr('acct.guest'), 16*header/scale, align='left')
        item(ax+60*header, 66*header, (120 if banner else 250)*header, 20*header,
             tr('controls.profile') if name else tr('acct.login').rstrip('▸ '), 13*header/scale, '#ffb56c', align='left')
        item(ax, 30*header, 410*header, 78*header, callback=lambda: self.hub.go('profile' if name else 'settings'))

        count_label = tr('queue.count', n='—' if self.search_count is None else self.search_count)
        if not self.battle.step and not self.storm:
            count = 9 if self.expanded else 6
            unit = min(max(scale, dp(.8)), w/890, area/(21*count+12))
            row = min(max(42*unit, dp(38)), (area-12*unit)/count)
            x = 22*unit
            width = 302*unit
            for i in range(count):
                y = top+12*unit+i*row
                color = '#27374f' if i == self.index else ('#0a0d14' if i >= 6 else '#121a27')
                box(x, y, width, row, color)
                if i == self.index:
                    pointer(x+9*unit, y+row/2, unit)
                text = tr(ENTRIES[i][1])
                if i == 1:
                    text += '  ·  ' + count_label
                if i == 5:
                    with self.canvas.before:
                        cx, cy = self.x+x+62*unit, self.top-y-row/2
                        a = 5*unit
                        Color(*rgba('#ffa764' if self.expanded else '#eef3fb'))
                        Triangle(points=([cx-a, cy+a, cx+a, cy+a, cx, cy-a] if self.expanded
                                         else [cx-a, cy+a, cx-a, cy-a, cx+a, cy]))
                off = (76 if i == 5 else 65 if i >= 6 else 56)*unit
                expanded_header = i == 5 and self.expanded
                if expanded_header:
                    with self.canvas.before:
                        Color(*rgba('#ffa764'))
                        Line(rectangle=(self.x+x, self.top-y-row, width, row), width=max(1, unit*.6))
                label = item(x+off, y, width-off, row, text, (14 if i >= 6 else 15)*unit/scale,
                             '#ffa764' if expanded_header else '#eef3fb', align='left', bold=i < 6)
                if i == self.index:
                    reveal(label)
                item(x, y, width, row, callback=lambda n=i: self.select(n))
        elif not self.battle.step:
            self.storm_bounds = (self.x, self.top-top, w*.56, area)
            center = w*.285
            size = min(w/64, area/25)
            key = ENTRIES[self.index][1]
            heading = 'menu.collection' if self.expanded else 'mode.select'
            item(center-w*.19, top-area*.036, w*.38, area*.224, tr(heading), 27,
                 path=ART/f'{app.language}-head-{heading}.png')
            title = item(center-w*.24, top+area*.206, w*.48, area*.428, tr(key), 40,
                 path=ART/f'{app.language}-{key}.png')
            reveal(title)
            for sign, action in ((-1, 'up'), (1, 'down')):
                y = top+area*(.42+.23*sign)
                with self.canvas.before:
                    for factor, color in ((1.35,'#442005'), (1.24,'#fff9d4'), (.78,'#ffae21')):
                        a = factor*size
                        cx, cy = self.x+center, self.top-y
                        Color(*rgba(color))
                        for edge in (-1, 1):
                            Triangle(points=[cx+edge*a, cy+sign*a*.32, cx, cy-sign*a*.58,
                                             cx, cy-sign*a*.04])
                item(center-w*.13, y-area*.073, w*.26, area*.146,
                     callback=lambda k=action: self.navigate(k, 'touch')).storm_action = action
            page = self.index-5 if self.expanded else self.index+1
            pointer(center-72*scale, top+area*.745)
            item(center-42*scale, top+area*.70, 118*scale, area*.09,
                 f'{page:02} / {3 if self.expanded else 6:02}', size/scale, '#fff9d4')
            item(0, top+area*.27, w*.56, area*.30, callback=lambda: self.navigate('accept', 'touch')).storm_action = 'accept'
            item(0, top+area*.715, w*.56, area*.075, callback=lambda: self.navigate('accept', 'touch')).storm_action = 'accept'
            # Desktop Storm caption, with tapered ends and a shaded footer.
            with self.canvas.before:
                cy = self.top-top-area*.855
                for offset, fill in ((3, '#67401c'), (1, '#f5bb49'), (0, '#ffe59d')):
                    d = area*.057 + offset*scale
                    Color(*rgba(fill))
                    vertices = []
                    for u, v in ((0, 0), (.05, 1), (.96, 1), (1, 0), (.94, -1), (.04, -1)):
                        vertices.extend((self.x+w*u, cy+d*v, 0, 0))
                    Mesh(vertices=vertices, indices=list(range(6)), mode='triangle_fan')
                for band in range(16):
                    Color(0, 0, 0, .84*(1-band/16))
                    Rectangle(pos=(self.x, self.y+bar+band*area*.09/16), size=(w, area*.09/16+.5))
            description = tr('mode.'+key)
            if key == 'menu.ranked':
                description += '   ·   ' + count_label
            item(w*.06, top+area*.798, w*.88, area*.114, description,
                 min(size, w*.88/max(1, len(description)*.59))/scale, '#2d190a', wrap=True)
            item(0, top+area*.916, w*.46, area*.084, tr('mode.move'), size/scale, '#fff9d4')
            for sign in (-1, 1):
                cx = self.x + w*.23 - (3.1+sign*.5)*size
                cy = self.top - top - area*.958
                a = size*.24
                with self.canvas.before:
                    Color(*rgba('#fff9d4'))
                    Triangle(points=[cx-a, cy-sign*a, cx+a, cy-sign*a, cx, cy+sign*a])
            if self.expanded:
                with self.canvas.before:
                    cx = self.x+w*.80-size*2
                    Color(*rgba('#fff9d4'))
                    Triangle(points=[cx-a, cy, cx+a, cy+a, cx+a, cy-a])
                item(w*.60, top+area*.916, w*.4, area*.084, tr('controls.back'), size/scale,
                     callback=lambda: self.navigate('back', 'touch'))

        panel_scale = scale if self.battle.step else min(max(scale, dp(.7)), w/1050, area/260)

        def panel_item(x, y, width, height, text='', font=16, *args, **kwargs):
            return item(x, y, width, height, text, font*panel_scale/scale, *args, **kwargs)

        self.battle.draw(box, panel_item, pointer, w, top, area, panel_scale, name)
        if self.notice:
            box(w*.24, h-bar-65*scale, w*.52, 60*scale, '#121a27', 8*scale)
            item(w*.25, h-bar-65*scale, w*.5, 60*scale, self.notice, 16)
        box(0, h-bar, w, bar, '#0a0d14')
        keys = PAD.get(self.device, PAD['generic'])
        actions = ['accept', 'back', 'options', 'profile']
        if self.battle.step == 'rooms' and self.device != 'touch':
            shortcut = {'keyboard': 'Q/E', 'xbox': 'LB/RB', 'switch': 'L/R'}.get(self.device, 'L1/R1')
            keys = keys[:4] + (shortcut,)
            actions.append('next')
        elif app.discord_verified and self.battle.step != 'rooms':
            actions.append('social')
        unit = min(max(scale, dp(.78)), w/(len(actions)*144), bar/36)
        span = min(w/len(actions), 178*unit)
        box(0, h-bar, w, max(1, scale), '#27374f')
        for i, action in enumerate(actions):
            x = (w-span*len(actions))/2+i*span
            title = tr('rooms.title') if action == 'next' else tr('controls.'+action)
            key = keys[i]
            if key:
                round_key = (i < 2 and self.device != 'keyboard') or key == '△'
                key_width = (28 if round_key else max(34, 16+8*len(key)))*unit
                left, cy = x+8*unit, h-bar/2
                if round_key:
                    accent = {'×': '#69aaff', '○': '#ff6680', '△': '#44d59a'}.get(key, '#eef3fb')
                    if self.device == 'xbox':
                        accent = '#44d59a' if key == 'A' else '#ff6680'
                    self.draw_key(left+14*unit, cy, unit, key, accent, item, scale)
                else:
                    box(left, cy-12*unit, key_width, 24*unit, '#93a3ba', 3*unit)
                    box(left+unit, cy-11*unit, key_width-2*unit, 22*unit, '#1a2536', 2*unit)
                    item(left, h-bar, key_width, bar, key, 13*unit/scale)
                off = key_width+15*unit
                item(x+off, h-bar, span-off, bar, title, 15*unit/scale, align='left')
            else:
                item(x, h-bar, span, bar, title, 17*unit/scale)
            item(x, h-bar, span, bar, callback=lambda k=action: self.navigate(k, 'touch'))

    def draw_key(self, x, y, unit, key, accent, item, scale):
        # Draw the PlayStation symbols directly, including on fonts without these glyphs.
        cx, cy = self.x+x, self.top-y
        with self.canvas.before:
            Color(*rgba(accent))
            stroke = max(.75, unit)
            Line(circle=(cx, cy, 13*unit), width=stroke)
            r = 6*unit
            if key == '○':
                Line(circle=(cx, cy, r), width=stroke)
            elif key == '×':
                for sign in (-1, 1):
                    Line(points=(cx-r, cy-sign*r, cx+r, cy+sign*r), width=stroke)
            elif key == '△':
                Line(points=(cx, cy+r, cx-r, cy-r, cx+r, cy-r), close=True, width=stroke)
        if key not in ('×', '○', '△'):
            item(x-13*unit, y-13*unit, 26*unit, 26*unit, key, 17*unit/scale, accent)
