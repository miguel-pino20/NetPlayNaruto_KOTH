"""UN6 lineup cards and a paginated character picker for Android."""
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup

from backend import character_portrait
from i18n import tr
from ranked_roster import roster_move


class Lineup:
    def __init__(self, app, slots, rows, saved):
        self.app = app
        self.rows = rows
        self.indices = {row['id']: i for i, row in enumerate(rows)}
        self.picks = [cid if cid in self.indices else None for cid in saved or [None]*5]
        self.photos = {}
        self.pending = {}
        self.jobs = {}
        self.slots = []
        for i, cid in enumerate(self.picks):
            panel = app.rounded_panel((.04, .06, .10, .98), padding=3, height=124)
            panel.size_hint_y = 1
            slots.add_widget(panel)
            heading = app.label_in(panel, tr('lineup.fight', number=i+1), 14, 22)
            heading.halign = 'center'
            card = self.card(panel, lambda slot=i: self.open(slot))
            card.lineup_slot = i
            self.slots.append(card)
            self.fill(card, cid)

    def card(self, parent, action):
        button = Button(font_size=dp(12), halign='center', valign='bottom', max_lines=2,
                        padding=(dp(3), dp(4)), background_normal='', background_down='',
                        background_color=(.10, .15, .23, 1))
        button.bind(on_release=lambda *_: action())
        parent.add_widget(button)
        button.photo = Image(fit_mode='contain', opacity=0)
        button.code = Label(font_size=dp(18), bold=True, color=(.67, .79, .91, 1))
        button.add_widget(button.code)
        button.add_widget(button.photo)
        def loaded(_, texture):
            button.photo.opacity = 1 if texture else 0
            button.code.opacity = 0 if texture else 1
        button.photo.bind(texture=loaded)

        def fit(*_):
            button.text_size = (max(1, button.width-dp(6)), button.height)
            button.photo.pos = button.x+dp(4), button.y+dp(40)
            button.photo.size = max(1, button.width-dp(8)), max(1, button.height-dp(44))
            button.code.pos, button.code.size = button.photo.pos, button.photo.size
        button.bind(pos=fit, size=fit)
        fit()
        return button

    def fill(self, card, cid):
        card.cid = cid
        card.photo.source = ''
        if cid is None:
            card.text = '+'
            return
        row = self.rows[self.indices[cid]]
        card.code.text = row['code'].upper()
        if cid == 0:
            card.text = tr('lineup.random')
            return
        card.text = f"{cid} · {row['name']}"
        if cid in self.photos:
            card.photo.source = self.photos[cid]
            return
        if cid in self.pending:
            self.pending[cid].append(card)
            return
        self.pending[cid] = [card]
        future = self.app.store_preview_worker.submit(character_portrait, self.app.user_data_dir, cid)
        self.jobs[cid] = future

        def ready(_):
            if self.jobs.get(cid) is not future:
                return
            del self.jobs[cid]
            targets = self.pending.pop(cid)
            if self.app.closed or future.cancelled() or future.exception():
                return
            source = future.result()
            if source:
                self.photos[cid] = str(source)
                for target in targets:
                    if target.parent and target.cid == cid:
                        target.photo.source = str(source)
        future.add_done_callback(lambda _: Clock.schedule_once(ready))

    def open(self, slot):
        app, nav = self.app, self.app.navigation
        body = BoxLayout(orientation='vertical', spacing=dp(6))
        grid = GridLayout(cols=1, spacing=dp(5))
        body.add_widget(grid)
        bar = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        body.add_widget(bar)
        dialog = Popup(content=body, size_hint=(.98, .98), title_size=dp(16))
        index = self.indices.get(self.picks[slot], 0)
        cards = []

        def select(cid):
            if cid and cid in self.picks and self.picks[slot] != cid:
                dialog.title = tr('lineup.used', number=self.picks.index(cid)+1)
                return
            self.picks[slot] = cid
            self.fill(self.slots[slot], cid)
            dialog.dismiss(animation=False)

        def clear():
            grid.clear_widgets()
            for cid, job in list(self.jobs.items()):
                visible = [w for w in self.pending[cid] if w.parent and w.cid == cid]
                if not visible and job.cancel():
                    del self.jobs[cid], self.pending[cid]
                else:
                    self.pending[cid] = visible

        def draw(*_):
            if not dialog.parent:
                return
            clear()
            grid.cols = max(3, min(7, int(grid.width/dp(116))))
            grid.rows = max(1, min(3, int(grid.height/dp(106))))
            size = grid.cols * grid.rows
            page = index // size
            title = tr('lineup.fight', number=slot+1)
            dialog.title = f"{title}   ·   UN6     {page+1} / {(len(self.rows)-1)//size+1}"
            previous.disabled = following.disabled = len(self.rows) <= size
            cards.clear()
            for row in self.rows[page*size:(page+1)*size]:
                cid = row['id']
                card = self.card(grid, lambda n=cid: select(n))
                if cid == self.picks[slot]:
                    card.background_color = (.13, .38, .34, 1)
                self.fill(card, cid)
                if cid and cid in self.picks and cid != self.picks[slot]:
                    card.text = tr('lineup.used', number=self.picks.index(cid)+1)
                    card.background_color = (.32, .19, .13, 1)
                cards.append(card)
            if nav.scope() is dialog:
                nav.sync()
                nav.mark(cards[index % size])

        def move(key):
            nonlocal index
            size = grid.cols * grid.rows
            target = roster_move(index, len(self.rows), grid.cols, size, key)
            if target // size != index // size:
                index = target
                draw()
            else:
                index = target
                nav.mark(cards[index % size])

        previous = app.button(bar, 'Anterior', lambda: move('previous'))
        app.button(bar, 'Cancelar', lambda: dialog.dismiss(animation=False))
        following = app.button(bar, 'Siguiente', lambda: move('next'))
        def hints(layout):
            keys = {'keyboard': ('Q', 'E'), 'xbox': ('LB', 'RB'), 'switch': ('L', 'R'),
                    'playstation': ('L1', 'R1')}.get(layout, ('', ''))
            from mobile_locale import tr as local
            previous.text = (keys[0] + '  ' + local('Anterior')).strip()
            following.text = (local('Siguiente') + '  ' + keys[1]).strip()

        dialog.grid_hints = hints
        hints(nav.layout)
        dialog.navigate_grid = move
        dialog.cancel_action = lambda: dialog.dismiss(animation=False)
        nav.sync()
        nav.mark(self.slots[slot])

        def restore(*_):
            clear()
            Clock.schedule_once(lambda _: nav.sync())
        dialog.bind(on_dismiss=restore)
        dialog.open(animation=False)
        grid.bind(size=Clock.create_trigger(draw, -1))
        draw()
