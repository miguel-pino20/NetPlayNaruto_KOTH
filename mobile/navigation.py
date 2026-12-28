"""Kivy focus and menu actions. SDL event pumping belongs to Kivy."""
import time
from weakref import WeakKeyDictionary, ref

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line
from kivy.logger import Logger
from kivy.metrics import dp
from kivy.uix.button import Button
from kivy.uix.dropdown import DropDown
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.switch import Switch
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.utils import platform

from launcher_gamepad import MenuInput, SDLController
from mobile_locale import tr

KEYS = {273: 'up', 274: 'down', 275: 'right', 276: 'left', 13: 'accept',
        271: 'accept', 27: 'back', 282: 'options', 283: 'profile', 284: 'social', 286: 'refresh',
        113: 'previous', 101: 'next'}
HINTS = {
    'xbox': 'A OK    B Atrás    Start Opciones    View Perfil    Y Comunidad',
    'playstation': '✕ OK    ○ Atrás    Options Opciones    Share Perfil    △ Comunidad',
    'switch': 'B OK    A Atrás    + Opciones    − Perfil    X Comunidad',
    'generic': 'Aceptar / Atrás    Start Opciones    Select Perfil',
    'keyboard': 'Enter OK    Esc Atrás    F1 Opciones    F2 Perfil    F3 Comunidad',
}


def dialog_message(app, body, message):
    """Keep actions visible even when the text needs more than one screen."""
    scroll = ScrollView(do_scroll_x=False)
    body.add_widget(scroll)
    from kivy.uix.label import Label
    label = Label(size_hint_y=None, font_size=dp(15), halign='center', valign='middle')
    app.set_text(label, message)
    def fit(*_):
        label.text_size = (label.width, None)
        label.height = max(scroll.height, label.texture_size[1] + dp(8))
    scroll.bind(height=fit)
    label.bind(width=fit, texture_size=fit, text=lambda *_: setattr(scroll, 'scroll_y', 1))
    scroll.add_widget(label)
    return label


def controls(node):
    if node.disabled or not node.opacity:
        return
    if isinstance(node, (Button, Switch, TextInput, Slider)):
        yield node
    elif isinstance(node, ScreenManager):
        if node.current_screen:
            yield from controls(node.current_screen)
    else:
        first = getattr(node, 'pad_first', None)
        if first and first.parent is node:
            yield from controls(first)
        for child in reversed(node.children):
            if child is not first:
                yield from controls(child)


class Navigation:
    def __init__(self, root, tabs, hints, profile, pad=None):
        self.root, self.tabs, self.hints, self.profile = root, tabs, hints, profile
        self.saved = WeakKeyDictionary()
        self.history = []
        self.previous = tabs.current
        self.returning = False
        self.focus = self.layer = None
        self.paused = False
        self.held = set()
        self.home = None
        self.layout = 'touch'
        self.menu = MenuInput()
        self.pad = pad
        if pad is None:
            try:
                self.pad = SDLController(embedded=True, android=platform == 'android')
            except (OSError, AttributeError) as exc:
                Logger.warning('Navigation: SDL controller unavailable: %s', exc)
        tabs.bind(current=self.changed)
        Window.bind(on_key_down=self.down, on_key_up=self.up, on_touch_down=self.touch)
        self.timer = Clock.schedule_interval(self.tick, 1 / 30)

    def changed(self, _, name):
        if name == 'home':
            self.history.clear()
        elif not self.returning:
            self.history = (self.history + [self.previous])[-16:]
        self.previous = name
        if name == 'home' and self.home:
            self.home.device = self.layout
            self.home.refresh()
        self.menu.reset()
        self.update_hints()

    def update_hints(self):
        layout = self.layout
        text = '' if layout == 'touch' else tr(HINTS.get(layout, HINTS['generic']))
        if (text and self.tabs.current == 'missions' and self.home
                and self.home.hub.missions.signed_in and self.scope() is self.tabs.current_screen):
            text += '    ' + self.home.hub.missions.hint(layout)
        if text and self.tabs.current == 'store' and self.scope() is self.tabs.current_screen:
            keys = {'keyboard': 'Q/E', 'xbox': 'LB/RB', 'switch': 'L/R'}.get(layout, 'L1/R1')
            text += '    ' + keys + ' ' + tr('Categoría')
        self.hints.text = text

    def scope(self):
        return next((w for w in Window.children if isinstance(w, (ModalView, DropDown))),
                    self.tabs.current_screen)

    def mark(self, widget, *, scroll=True):
        if self.focus is not None:
            if getattr(self.focus, 'player_option', False):
                self.focus.background_color = (.12, .18, .26, 1)
                self.focus.color = (1, 1, 1, 1)
            self.focus.canvas.after.remove_group('pad_focus')
            self.focus.unbind(pos=self.outline, size=self.outline)
        self.focus = widget
        if widget is None:
            return
        self.saved[self.layer] = ref(widget)
        if getattr(widget, 'player_option', False):
            widget.background_color = (1, .54, .2, 1)
            widget.color = (.09, .06, .03, 1)
        with widget.canvas.after:
            Color(1, .8, .15, 1, group='pad_focus')
            self.border = Line(width=dp(1.6), group='pad_focus')
        widget.bind(pos=self.outline, size=self.outline)
        self.outline()
        parent = widget.parent
        while scroll and parent and parent is not Window:
            if isinstance(parent, ScrollView):
                parent.scroll_to(widget, padding=dp(4), animate=False)
                break
            parent = parent.parent

    def outline(self, *_):
        w = self.focus
        self.border.rectangle = (w.x + dp(2), w.y + dp(2),
                                 max(0, w.width - dp(4)), max(0, w.height - dp(4)))

    def sync(self):
        layer = self.scope()
        if self.home and layer is self.tabs.current_screen and self.tabs.current == 'home':
            self.layer = layer
            self.mark(None)
            return []
        items = list(controls(layer if isinstance(layer, (ModalView, DropDown)) else self.root))
        if layer is not self.layer or self.focus not in items:
            self.layer = layer
            saved = self.saved.get(layer)
            target = saved() if saved else None
            if target not in items:
                target = next(controls(layer), next(iter(items), None))
            self.mark(target)
        return items

    def action(self, key, layout):
        if self.paused:
            return
        self.layout = layout
        self.update_hints()
        items = self.sync()
        modal = isinstance(self.layer, (ModalView, DropDown))
        if modal and hasattr(self.layer, 'navigate_grid'):
            self.layer.grid_hints(layout)
            if key in ('up', 'down', 'left', 'right', 'previous', 'next'):
                self.layer.navigate_grid(key)
                return
        if (not modal and key == 'refresh' and self.tabs.current == 'missions'
                and self.home and self.home.hub.missions.signed_in):
            self.home.hub.missions.load()
            self.menu.reset()
            return
        message = getattr(self.layer, 'message_label', None)
        if modal and message is not None and key in ('left', 'right'):
            scroll = message.parent
            overflow = message.height - scroll.height
            if overflow > dp(1):
                delta = scroll.height * .8 / overflow
                scroll.scroll_y = max(0, min(1, scroll.scroll_y + (delta if key == 'left' else -delta)))
                return
        if modal and key in ('up', 'down') and hasattr(self.layer, 'scroll_detail'):
            self.layer.scroll_detail(key)
            return
        if not modal and self.home and self.tabs.current == 'home':
            if self.home.navigate(key, layout):
                if key == 'accept':
                    self.menu.reset()
                return
        editing = next((w for w in items if isinstance(w, TextInput) and w.focus), None)
        if editing is not None:
            if key in ('accept', 'back'):
                editing.focus = False
                self.mark(editing)
            return
        if key == 'back':
            if modal:
                cancel = getattr(self.layer, 'cancel_action', None)
                if cancel:
                    self.menu.reset()
                    cancel()
                elif isinstance(self.layer, DropDown) or self.layer.auto_dismiss:
                    self.layer.dismiss()
            elif self.history:
                self.go_back()
            elif self.tabs.current != ('home' if self.tabs.has_screen('home') else 'play'):
                self.tabs.current = 'home' if self.tabs.has_screen('home') else 'play'
            else:
                self.mark(next(controls(self.layer), None))
        elif not modal and key == 'social' and self.home:
            self.home.hub.go('social')
            self.sync()
        elif not modal and key == 'profile' and self.tabs.has_screen(key):
            self.tabs.current = key
            self.sync()
        elif not modal and key in ('options', 'profile'):
            self.tabs.current = 'settings'
            self.sync()
            if key == 'profile' and not self.profile.disabled:
                self.mark(self.profile)
            elif key == 'options':
                self.mark(next(controls(self.layer), None))
        elif not modal and key in ('previous', 'next') and self.tabs.current == 'store' and self.home:
            app = self.home.hub.app
            if not app.busy:
                categories = list(app.store_categories)
                index = categories.index(app.store_category)
                category = categories[(index + (1 if key == 'next' else -1)) % len(categories)]
                self.mark(app.store_categories[category])
                app.load_store(category)
                self.menu.reset()
        elif not modal and key in ('previous', 'next'):
            names = [n for n in ('home', 'play', 'ranked', 'koth', 'tournaments', 'missions',
                                 'collection', 'profile', 'settings', 'help') if self.tabs.has_screen(n)]
            index = names.index(self.tabs.current) if self.tabs.current in names else 0
            self.tabs.current = names[(index + (1 if key == 'next' else -1)) % len(names)]
        elif isinstance(self.focus, Slider) and key in ('left', 'right'):
            slider = self.focus
            slider.value = max(slider.min, min(slider.max, slider.value + (5 if key == 'right' else -5)))
        elif items and key in ('up', 'down', 'left', 'right'):
            step = 1 if key in ('right', 'down') else -1
            history = getattr(self.focus, 'history_grid', None)
            grid = getattr(self.focus, 'store_grid', None)
            if history is not None and history.cols == 2:
                grid = list(controls(history))
            if grid and key in ('left', 'right'):
                position = grid.index(self.focus)
                other = position + step
                if 0 <= other < len(grid) and position // 2 == other // 2:
                    self.mark(grid[other])
                return
            if grid and key in ('up', 'down'):
                position = grid.index(self.focus) + 2 * step
                if 0 <= position < len(grid):
                    self.mark(grid[position])
                elif position < 0:
                    self.mark(items[items.index(grid[0]) - 1])
                else:
                    self.mark(items[(items.index(grid[-1]) + 1) % len(items)])
                return
            index = items.index(self.focus)
            self.mark(items[(index + step) % len(items)])
        elif key == 'accept' and self.focus is not None:
            w = self.focus
            if isinstance(w, Slider):
                self.mark(items[(items.index(w) + 1) % len(items)])
            elif isinstance(w, Switch):
                w.active = not w.active
            elif isinstance(w, TextInput):
                if layout != 'keyboard' and hasattr(w, 'pad_edit'):
                    w.pad_edit()
                else:
                    w.focus = True
            else:
                w.trigger_action(duration=0)
            self.menu.reset()

    def go_home(self):
        if self.paused or self.scope() is not self.tabs.current_screen:
            return
        if self.home:
            self.home.battle.close()
            if self.home.expanded:
                self.home.expanded, self.home.index = False, 5
        self.tabs.current = 'home'
        self.sync()
        self.menu.reset()

    def go_back(self):
        self.returning = True
        try:
            self.tabs.current = self.history.pop() if self.history else 'home'
        finally:
            self.returning = False
        self.menu.reset()

    def tick(self, _):
        if self.paused:
            return
        if self.hints.text and (self.scope() is not self.layer or
                                (self.focus is not None and (self.focus.disabled or not self.focus.parent))):
            self.sync()
            self.menu.reset()
        if self.pad is not None:
            key = self.menu.step(self.pad.poll(), time.monotonic())
            if key:
                self.action(key, self.pad.layout)

    def down(self, _, code, *args):
        if self.paused or code not in KEYS:
            return False
        if code != 27 and any(isinstance(w, TextInput) and w.focus
                              for w in controls(self.scope())):
            return False
        if code not in self.held or code in (273, 274):
            self.held.add(code)
            self.action(KEYS[code], 'keyboard')
        return True

    def up(self, _, code, *args):
        self.held.discard(code)

    def touch(self, *_):
        self.layout = 'touch'
        if hasattr(self.layer, 'grid_hints'):
            self.layer.grid_hints('touch')
        self.mark(None)
        self.hints.text = ''

    def pause(self, paused):
        self.paused = paused
        self.held.clear()
        self.menu.reset()

    def close(self):
        self.timer.cancel()
        Window.unbind(on_key_down=self.down, on_key_up=self.up, on_touch_down=self.touch)
        self.tabs.unbind(current=self.changed)
        self.mark(None)
        if self.pad is not None:
            self.pad.close()
