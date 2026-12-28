"""Read-only UN6 standings. No matchmaking or ticket side effects."""
from datetime import datetime
from urllib.parse import urlencode

from discord_auth import AccountError
from i18n import tr
from kivy.metrics import dp
from ranked_roster import BADGES, COLORS, DIVISION_STARS, TITLES, validate_rating
from kivy.graphics import Color, Rectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.progressbar import ProgressBar
from kivy.utils import get_color_from_hex as rgba
from profile_view import detail

KINDS = ('world', 'country', 'village', 'teams', 'history')


def unpack(data, kind, language):
    if data['kind'] != kind or not isinstance(data['rows'], list):
        raise ValueError
    page, pages = data['page'], data['pages']
    codes, code = data['codes'], data['code']
    if (type(page) is not int or type(pages) is not int or not 1 <= page <= pages
            or not isinstance(codes, list) or not all(isinstance(c, str) for c in codes)
            or (codes and code not in codes) or (not codes and code)):
        raise ValueError

    def origin(key):
        labels = data['labels'].get(key)
        if not labels:
            return key or '—'
        return labels[{'es': 0, 'en': 1, 'pt': 2}[language]]

    def result(row):
        if kind == 'history':
            stamp = datetime.fromisoformat(row['date']).astimezone()
            a, b = row['score']
            return (f"{stamp:%d/%m/%Y %H:%M}   ·   {row['name']}   ·   {a} – {b}\n"
                    + tr('rank.points', n=f"{row['delta']:+d}") + '   ·   ' + tr('board.confirmed'))
        pos = f"#{row['position']}" if row['position'] else '—'
        points = tr('rank.points', n=row['pc']) if row['pc'] is not None else '—'
        if kind == 'teams':
            return f"{pos}   {origin(row['village'])}   ·   {row['count']} / 5   ·   {points}"
        tier = row['badge']['tier']
        if type(tier) is not int or not 0 <= tier < len(TITLES):
            raise ValueError
        title = rank_label(tier)
        return (f"{pos}   {row['name']}   ·   {title} {row['badge']['division']}   ·   {points}\n"
                f"{origin(row['country'])}   ·   {origin(row['village'])}")

    note = origin(code) if code else tr('board.note.' + kind)
    filters = [(c, origin(c)) for c in codes]
    rows = [(result(r), r.get('mine'), r['badge']['tier'] if kind in KINDS[:3] else None)
            for r in data['rows']]
    return page, pages, filters, code, note, rows


def rank_label(key):
    names = {0: 'rank.academy', 8: 'rank.legend', 9: 'rank.god'}
    return tr(names[key]) if key in names else TITLES[key]


def rank_tier(player):
    rank = player.get('un6_badge')
    if isinstance(rank, dict):
        tier = rank.get('tier')
        if type(tier) is int and 0 <= tier < len(BADGES):
            return tier


def badge(hub, tier, height):
    name = BADGES[tier] if tier is not None else 'unranked'
    image = Image(source=str(hub.assets.parent / 'ranks' / (name + '.png')),
                  size_hint_x=None, width=dp(height), fit_mode='contain')
    image.bind(height=lambda w, h: setattr(w, 'width', min(dp(height*1.6), h)))
    return image


def label(app, parent, text, size=14, color='#eef3fb', fraction=1, align='left'):
    widget = app.label(str(text), 24, size)
    widget.size_hint = (fraction, 1)
    widget.halign = align
    widget.color = rgba(color)
    widget.bold = True
    def fit_text(w, *_):
        scale = min(1.45, w.height / dp(30), max(1, w.width / dp(160)))
        w.font_size = dp(size) * max(.9, scale)
    widget.bind(size=fit_text)
    parent.add_widget(widget)
    return widget


def ranked_home(hub, page):
    app = hub.app
    layout = hub.row(page)
    card = app.rounded_panel((.07, .10, .15, .98), padding=8, height=304)
    card.size_hint = (1, 1)
    layout.add_widget(card)
    space = BoxLayout(size_hint_x=None, width=0)
    layout.add_widget(space)
    guide = app.rounded_panel((.07, .10, .15, .98), padding=5, height=304)
    guide.size_hint = (1, 1)
    layout.add_widget(guide)

    def fit(row, width):
        space.width = max(0, width - min(dp(1100), max(dp(820), width*.48)))
    layout.bind(width=fit)
    refresh = app.button(card, 'Actualizar', lambda: hub.refresh('ranked'))
    refresh.height = dp(40)
    refresh.font_size = dp(13)
    refresh.background_color = (.12, .18, .26, 1)
    info = BoxLayout(orientation='vertical', spacing=dp(3))
    card.add_widget(info)
    label(app, info, tr('rank.loading'))
    lineup = app.button(card, tr('lineup.title')+' · UN6', lambda: hub.go('lineup'))
    lineup.height = dp(42)
    buttons = hub.row(card)
    search = app.button(buttons, 'Buscar rival UN6', hub.open_queue)
    search.background_color = (.65, .28, .10, 1)
    app.button(buttons, tr('board.title'), lambda: hub.go('board'))
    for button in buttons.children:
        button.font_size = dp(12)
        button.height = buttons.height
    card.pad_first = buttons

    def fit_season(height):
        layout.height = max(dp(352), min(dp(660), height - dp(20)))
        compact = height < dp(372)
        order = (buttons, lineup, info, refresh) if compact else (refresh, info, lineup, buttons)
        if tuple(reversed(card.children)) != order:
            card.clear_widgets()
            for child in order:
                card.add_widget(child)
    layout.fit_season = fit_season
    fit_season(page.parent.height)

    def show(result):
        if layout.parent is not page:
            return
        info.clear_widgets()
        data, error = result
        rank = data['rank'] if data and data['placed'] else None
        tier = rank['tier'] if rank else None
        accent = COLORS[tier] if rank else '#ff8a35'
        for i in range(-1, len(TITLES)):
            row = BoxLayout(spacing=dp(3))
            guide.add_widget(row)
            if i == -1:
                label(app, row, tr('rank.guide'), 14, fraction=2.9)
            else:
                row.add_widget(badge(hub, i, 22))
                label(app, row, rank_label(i), 12, COLORS[i], 2.6)
            for j, division in enumerate(DIVISION_STARS):
                current = i == tier and division == rank['division']
                value = division if i < 0 else str(i*300+j*100)
                label(app, row, value, 12, '#ff983c' if i < 0 or current else '#eef3fb', align='center')
            if i == tier:
                with row.canvas.before:
                    Color(*rgba('#27374f'))
                    rect = Rectangle(pos=row.pos, size=row.size)
                row.bind(pos=lambda _, pos: setattr(rect, 'pos', pos),
                         size=lambda _, size: setattr(rect, 'size', size))
        if error:
            label(app, info, tr(error))
            if error == 'rank.expired':
                app.button(info, 'Cuenta Discord', app.open_account_settings)
            return
        hub.ranked_session = (app.account.session, app.language)
        heading = BoxLayout()
        info.add_widget(heading)
        label(app, heading, tr('menu.ranked'), 16)
        label(app, heading, tr('rank.season', n=data['season'])+' / UN6', 12, '#ffa764', align='right')
        identity = BoxLayout(size_hint_y=1.8, spacing=dp(6))
        info.add_widget(identity)
        identity.add_widget(badge(hub, tier, 54))
        lines = BoxLayout(orientation='vertical')
        identity.add_widget(lines)
        if rank:
            name = rank_label(tier)+' '+rank['division']
            points = tr('rank.points', n=data['pc'])
            if data.get('protected'):
                points += ' · '+tr('rank.shield')
            remaining = rank['remaining']
            progress = 100 if remaining is None else rank['progress']
            note = tr('rank.max') if remaining is None else tr('rank.next', n=remaining)
        else:
            name = tr('rank.new')
            points = tr('rank.placement', n=data['placement_count'], total=data['placement_total'])
            progress = 100*data['placement_count']/data['placement_total']
            provisional = data.get('provisional_rank')
            note = tr('rank.provisional', name=provisional) if provisional else tr('rank.exam')
        label(app, lines, name, 16, accent)
        label(app, lines, points, 13)
        info.add_widget(ProgressBar(value=progress, size_hint_y=None, height=dp(8)))
        label(app, info, note, 12, '#bfcee5')
        rate = data.get('win_rate')
        metrics = [('stats.wins', data['wins'], '#4bd795'), ('stats.losses', data['losses'], '#ff6574'),
                   ('stats.ratio', '—' if rate is None else f'{rate}%', '#eef3fb'),
                   ('rank.streak', data['streak'], '#eef3fb'), ('rank.best', data['best_streak'], '#eef3fb'),
                   ('rank.peak', data.get('peak_pc', '—') if rank else '—', accent)]
        for start in (0, 3):
            row = BoxLayout(size_hint_y=1.5, spacing=dp(3))
            info.add_widget(row)
            for key, value, color in metrics[start:start+3]:
                tile = app.rounded_panel((.04, .05, .08, 1), padding=1, height=44)
                tile.size_hint_y = 1
                row.add_widget(tile)
                label(app, tile, tr(key), 11, '#bfcee5', align='center')
                label(app, tile, value, 14, color, align='center')

    from hub import request
    def load_rating(session):
        try:
            return validate_rating(request(session, 'ranked/un6/me/'))
        except AccountError as exc:
            return None, 'rank.expired' if exc.code in (401, 403) else 'rank.error'
    hub.job(load_rating, show)


class Standings:
    def __init__(self, hub, page):
        self.hub, self.page, self.app = hub, page, hub.app
        self.target = ('world', 1, '')
        self.tabs = hub.row(page)
        self.buttons = {}
        for kind in KINDS:
            button = self.app.button(self.tabs, tr('board.' + kind), lambda k=kind: self.load(k))
            button.height = self.tabs.height
            self.buttons[kind] = button
        self.refresh = self.app.button(page, 'Actualizar', lambda: self.load(*self.target))
        self.load('world')

    def load(self, kind, number=1, code=''):
        from hub import request
        if self.app.busy:
            self.app.say('Espera a que termine la consulta actual.')
            return
        self.target = kind, number, code
        lang = self.app.language
        params = urlencode(dict(kind=kind, page=number, code=code))
        for key, button in self.buttons.items():
            button.background_color = (1, .54, .21, 1) if key == kind else (.14, .20, .30, 1)
            button.color = (.04, .06, .10, 1) if key == kind else (1, 1, 1, 1)
        self.page.clear_widgets(children=[w for w in self.page.children if w not in (self.tabs, self.refresh)])
        nav = self.app.navigation
        if nav.hints.text and nav.scope() is self.hub.tabs.current_screen:
            nav.sync()
            nav.mark(self.buttons[kind])
        self.page.parent.scroll_y = 1
        status = self.app.label_in(self.page, tr('rank.loading'), 14, 44)
        status.halign = 'center'

        def fetch(session):
            try:
                return unpack(request(session, 'ranked/un6/board/?' + params), kind, lang), None
            except AccountError as exc:
                error = ('rank.expired' if exc.code in (401, 403) else
                         'rank.update' if exc.code in (404, 405) else 'rank.error')
                return None, error
            except (KeyError, IndexError, TypeError, AttributeError, ValueError, OverflowError, OSError):
                return None, 'rank.error'

        def show(response):
            if status.parent is not self.page:
                return
            result, error = response
            if error:
                self.app.set_text(status, tr(error))
                if error == 'rank.expired':
                    self.app.button(self.page, 'Cuenta Discord', self.app.open_account_settings)
                return
            page, pages, codes, current, note, rows = result
            self.target = kind, page, current
            self.app.set_text(status, note)
            if len(codes) > 1:
                filters = self.hub.row(self.page)
                index = next(i for i, item in enumerate(codes) if item[0] == current)
                for step in (-1, 1):
                    value, name = codes[(index + step) % len(codes)]
                    self.app.button(filters, ('‹ ' if step < 0 else '› ') + name,
                                    lambda v=value: self.load(kind, 1, v))
            pager = self.hub.row(self.page)
            if pages > 1:
                self.app.button(pager, 'Anterior', lambda: self.load(kind, (page-2) % pages+1, current))
            self.app.label_in(pager, f'{page} / {pages}', 15, 44)
            if pages > 1:
                self.app.button(pager, 'Siguiente', lambda: self.load(kind, page % pages+1, current))
            if not rows:
                self.app.label_in(self.page, tr('board.empty'), 16, 44)
            for index, (text, mine, tier) in enumerate(rows):
                color = (.15, .22, .32, 1) if mine else (.07, .10, .15, 1) if index%2 else (.04, .06, .1, 1)
                row = self.hub.row(self.page)
                row.height = dp(64)
                with row.canvas.before:
                    Color(*color)
                    background = Rectangle(pos=row.pos, size=row.size)
                row.bind(pos=lambda _, value, rect=background: setattr(rect, 'pos', value),
                         size=lambda _, value, rect=background: setattr(rect, 'size', value))
                if tier is not None:
                    row.add_widget(badge(self.hub, tier, 40))
                button = self.app.button(row, text, lambda t=text: detail(
                    self.app, tr('board.' + kind), self.app.label(t, 160, 17)))
                button.height = dp(64)
                button.background_color = (0, 0, 0, 0)
                button.halign = 'left'
                if mine:
                    button.color = (.5, 1, .75, 1)
        self.hub.job(fetch, show)
