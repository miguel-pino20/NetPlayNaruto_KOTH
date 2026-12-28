"""Read-only lifetime missions, backed by the signed-in player's history."""
from threading import Event
from time import monotonic

from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from i18n import tr
from discord_auth import AccountError
from profile_summary import MISSION_GOALS, read_stats

GREEN = (.42, .92, .62, 1)
WHITE = (.93, .96, 1, 1)


class Meter(Widget):
    def __init__(self, goal):
        super().__init__(size_hint_y=None, height=dp(12))
        self.goal, self.value = goal, 0
        with self.canvas:
            Color(.16, .22, .33, 1)
            self.track = RoundedRectangle(radius=[dp(6)])
            self.tint = Color(.26, .68, 1, 1)
            self.fill = RoundedRectangle(radius=[dp(6)])
        self.bind(pos=self.draw, size=self.draw)
        self.draw()

    def draw(self, *_):
        self.track.pos = self.fill.pos = self.pos
        self.track.size = self.size
        self.fill.size = self.width * self.value / self.goal, self.height
        self.tint.rgba = GREEN if self.value == self.goal else (.26, .68, 1, 1)


class Missions:
    def __init__(self, hub, request):
        self.hub, self.app, self.request = hub, hub.app, request
        self.page = hub.pages['missions']
        self.pending = None
        self.reset()

    def reset(self):
        if self.pending:
            self.pending.set()
        self.owner = self.pending = self.cached = None
        self.bars = {}
        self.page.clear_widgets()

    @property
    def signed_in(self):
        return bool(self.app.discord_verified and self.owner and self.owner == self.app.account.session)

    @staticmethod
    def hint(layout):
        key = {'xbox': 'X', 'playstation': '□', 'switch': 'Y', 'keyboard': 'F5'}.get(layout, 'X')
        return key + ' ' + tr('store.refresh')

    def show(self):
        app, page = self.app, self.page
        if not self.signed_in:
            self.reset()
            self.owner = app.account.session if app.discord_verified else None
        app.navigation.update_hints()
        header = self.hub.row(page)
        app.label_in(header, tr('menu.missions'), 21, 44).bold = True
        if not self.signed_in:
            app.button(header, tr('acct.login'), app.open_account_settings)
            return
        self.refresh = app.button(header, tr('store.refresh'), self.load)
        self.status = app.label_in(page, tr('history.loading'), 15, 34)
        # Keep both meters in view on short landscape displays with pad hints.
        goals = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(18))
        page.add_widget(goals)
        for key, goal in MISSION_GOALS:
            column = BoxLayout(orientation='vertical', spacing=dp(4))
            goals.add_widget(column)
            label = app.label_in(column, tr('stats.' + key), 17, 32)
            label.bold = True
            meter = Meter(goal)
            column.add_widget(meter)
            self.bars[key] = label, meter
        if self.cached is not None:
            self.display(self.cached)
            if monotonic() - self.updated < 60:
                return
        self.load()

    def display(self, values):
        self.status.text = tr('missions.progress')
        for key, (label, meter) in self.bars.items():
            meter.value = min(values[key], meter.goal)
            meter.draw()
            label.text = f"{tr('stats.' + key)}   {meter.value} / {meter.goal}"
            label.color = GREEN if meter.value == meter.goal else WHITE

    def load(self):
        if not self.signed_in or self.hub.tabs.current != 'missions':
            return
        if self.pending:
            self.refresh.disabled = True
            return
        if self.app.busy:
            self.app.set_text(self.status, 'Espera a que termine la consulta actual.')
            return
        session = self.owner
        stop = self.pending = Event()
        self.status.text = tr('history.loading')
        self.refresh.disabled = True

        def fetch():
            try:
                stats = read_stats(lambda endpoint: self.request(session, endpoint), stop,
                                   include_favorites=False)
                values = {key: stats[key] for key, _ in MISSION_GOALS}
                if all(type(n) is int and n >= 0 for n in values.values()) and values['wins'] <= values['total']:
                    return values
            except (AccountError, OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError):
                return None
            return None

        def finish(values):
            if self.pending is not stop:
                return
            self.pending = None
            if not self.signed_in or self.owner != session:
                self.reset()
                return
            self.refresh.disabled = False
            if values is not None:
                self.cached, self.updated = values, monotonic()
            if self.hub.tabs.current != 'missions':
                return
            if values is None:
                self.status.text = tr('history.error')
            else:
                self.display(values)
            self.app.say("Listo." if values is not None else self.status.text)
            nav = self.app.navigation
            if nav.hints.text and nav.scope() is self.hub.tabs.current_screen:
                nav.sync()
                nav.mark(self.refresh)

        self.app.run_job(fetch, finish)
