"""Account and visitor profiles with shared detail dialogs for Kivy."""
from kivy.metrics import dp
from kivy.uix.progressbar import ProgressBar
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.popup import Popup
from kivy.uix.label import Label
from kivy.graphics import Color, Ellipse
from kivy.uix.scrollview import ScrollView

from community_art import bands, texture
from mobile_locale import tr
from i18n import tr as desktop


def detail(app, title, content):
    body = BoxLayout(orientation='vertical', spacing=dp(4))
    scroll = ScrollView()
    scroll.add_widget(content)
    body.add_widget(scroll)
    dialog = Popup(title=title, content=body, size_hint=(.92, .96))
    app.button(body, 'Atrás', lambda: dialog.dismiss(animation=False))

    def scroll_detail(key):
        overflow = content.height - scroll.height
        if overflow > 0:
            step = max(dp(36), scroll.height * .65) / overflow
            scroll.scroll_y = max(0, min(1, scroll.scroll_y + (step if key == 'up' else -step)))

    dialog.scroll_detail = scroll_detail
    dialog.open(animation=False)


def caption(app, parent, text, height=22, size=13, color=(1, 1, 1, 1)):
    label = app.label(text, height, size)
    label.shorten = True
    label.shorten_from = 'right'
    label.max_lines = 1
    label.color = color
    parent.add_widget(label)
    return label


def identity(hub, panel, origin, visitor, avatar):
    app = hub.app
    account = (app.account.account or {}) if visitor is None else {}
    name = visitor['name'] if visitor else account.get('nick') or account.get('username') or 'Discord'
    row = hub.row(panel)
    avatar = texture(app.account.avatar_png if visitor is None else avatar)
    row.size_hint_y = .32
    if avatar:
        icon = Image(texture=avatar)
    else:
        icon = Label(text=name[:1].upper(), bold=True, color=(.1, .07, .04, 1))
        with icon.canvas.before:
            Color(1, .54, .2, 1)
            disc = Ellipse()
        def place(widget, *_):
            radius = min(widget.size)/2
            disc.size = (radius*2, radius*2)
            disc.pos = widget.center_x-radius, widget.center_y-radius
            widget.font_size = max(dp(14), radius*.6)
        icon.bind(pos=place, size=place)
    icon.size_hint_x = .42
    row.add_widget(icon)
    names = BoxLayout(orientation='vertical')
    row.add_widget(names)
    caption(app, names, name, size=17)
    if visitor:
        caption(app, names, 'Perfil privado' if origin.get('private') is not False else 'Perfil público',
                color=(1, .65, .28, 1))
    elif account.get('username'):
        caption(app, names, '@' + account['username'], color=(1, .65, .28, 1))
    badges = origin.get('badges') or []
    language = {'es': 0, 'en': 1, 'pt': 2}.get(app.language, 0)
    for index, field in enumerate(('village', 'country')):
        code = origin.get(field)
        badge = badges[index] if index < len(badges) else {}
        labels = badge.get('labels') or []
        label = labels[language] if language < len(labels) else code
        raw = badge.get('icon') or origin.get('icons', {}).get(code)
        if field == 'village':
            raw = bands(hub.assets.parent / 'aldeas' / 'symbols.json').get(code, {}).get('band') or raw
        if not label:
            continue
        row = hub.row(panel)
        row.height = dp(24)
        icon = texture(raw)
        if icon:
            row.add_widget(Image(texture=icon, size_hint_x=None, width=dp(48)))
        caption(app, row, label or '—', 24)


def favorite(app, row, index, item, portrait):
    tones = ((.27, .21, .11, 1), (.19, .24, .31, 1), (.25, .17, .14, 1))
    panel = app.rounded_panel(tones[index-1] if index <= 3 else (.10, .17, .26, 1), padding=3, height=110)
    panel.size_hint_y = 1
    row.add_widget(panel)
    name = item['name']
    rate = f"{float(item.get('rate') or 0):.1f}%"
    caption(app, panel, f'#{index}', 20, 12)
    if portrait:
        panel.add_widget(Image(source=str(portrait), fit_mode='contain'))
    else:
        panel.add_widget(Label(text=''))
    caption(app, panel, name, 20, 13).bold = True
    line = tr('{uses} partidas · {wins} victorias', uses=item['uses'], wins=item['wins'])

    def open_card():
        content = app.rounded_panel((.08, .13, .21, 1), padding=6)
        if portrait:
            content.add_widget(Image(source=str(portrait), size_hint_y=None, height=dp(128)))
        app.wrapped_label(content, f'{line}   ·   {rate}', centered=True)
        detail(app, name, content)

    button = app.button(panel, f"{item['uses']}  /  {item['wins']}\n{rate}", open_card)
    button.font_size = dp(13)
    button.background_color = (.04, .10, .16, 1)
    button.color = (.4, .95, .76, 1)
    panel.add_widget(ProgressBar(max=100, value=float(item.get('rate') or 0),
                                 size_hint_y=None, height=dp(6)))


def render(hub, area, stats, pictures, settings, origin, preview, *, visitor=None, avatar=None):
    app = hub.app
    area.clear_widgets()
    left = app.rounded_panel((.04, .09, .16, .95), padding=6, height=208)
    left.size_hint = (.29, 1)
    area.add_widget(left)
    identity(hub, left, origin, visitor, avatar)
    preview.size_hint_y = .68
    left.add_widget(preview)
    from standings import badge, rank_label, rank_tier
    tier = rank_tier(settings)
    rank = settings.get('un6_badge') or {}
    record = settings.get('un6_card') or {}
    name = rank_label(tier) if tier is not None else rank.get('name')
    title = ' '.join(filter(None, [name, rank.get('division')]))
    if 'un6_badge' in settings and not rank:
        title = desktop('rank.new')
    if 'pc' in record:
        title += f"  {record['pc']} PC"
    private = visitor is not None and settings.get('private') is not False
    if not title and not private:
        title = desktop('menu.ranked')
    if title and not private:
        strip = hub.row(left)
        strip.height = dp(30)
        if 'un6_badge' in settings:
            strip.add_widget(badge(hub, tier, 26))
        text = app.label_in(strip, 'UN6 · ' + title, 12, 30)
        text.color = (1, .65, .28, 1)
    right = app.rounded_panel((.04, .09, .16, .95), padding=6, height=208)
    right.size_hint = (.71, 1)
    area.add_widget(right)
    if private:
        caption(app, right, 'Estadísticas privadas', 26, 15, (1, .65, .28, 1))
        caption(app, right, 'Favoritos', 22)
        row = hub.row(right)
        row.size_hint_y = 1
        favorites = (stats or {}).get('favorites') or []
        if not favorites:
            app.wrapped_label(row, 'Sin personajes registrados.', centered=True)
        for item in favorites[:5]:
            panel = app.rounded_panel((.10, .17, .26, 1), padding=4, height=130)
            panel.size_hint_y = 1
            row.add_widget(panel)
            portrait = pictures.get(item.get('portrait'))
            if portrait:
                panel.add_widget(Image(source=str(portrait), fit_mode='contain'))
            else:
                caption(app, panel, '—', 68, 20, (.52, .64, .76, 1)).halign = 'center'

            def open_favorite(name=item['name'], path=portrait):
                content = app.rounded_panel((.08, .13, .21, 1), padding=6)
                if path:
                    content.add_widget(Image(source=str(path), size_hint_y=None, height=dp(128)))
                app.wrapped_label(content, name, centered=True)
                detail(app, 'Favoritos', content)

            button = app.button(panel, item['name'], open_favorite)
            button.font_size = dp(12)
            button.max_lines = 2
        return
    if stats is None:
        app.wrapped_label(right, 'Estadísticas no disponibles.' if visitor else
                          'Pulsa Actualizar para cargar tu perfil.', centered=True)
        return
    heading_text = desktop('stats.title')
    if isinstance(settings.get('private'), bool):
        heading_text += '   ·   ' + desktop('pf.private' if settings['private'] else 'pf.public')
    heading = caption(app, right, heading_text, 30, 18)
    def resize_heading(widget, height):
        heading.height = dp(30) if height >= dp(250) else 0
        heading.opacity = int(bool(heading.height))
    right.bind(height=resize_heading)
    resize_heading(right, right.height)
    summary = hub.row(right)
    summary.height = dp(50)
    for title, value, color in (
            ('Partidas', stats['total'], (1, 1, 1, 1)), ('Victorias', stats['wins'], (.38, .94, .69, 1)),
            ('Derrotas', stats['losses'], (1, .52, .48, 1)),
            ('Porcentaje', f"{float(stats.get('rate') or 0):.1f}%", (1, .65, .28, 1))):
        column = BoxLayout(orientation='vertical')
        summary.add_widget(column)
        caption(app, column, title).halign = 'center'
        caption(app, column, str(value), 28, 18, color).halign = 'center'
    caption(app, right, desktop('stats.favorite')+' · '+desktop('stats.total')+' / '+desktop('stats.wins'), 22, 13)
    favorites = stats.get('favorites') or []
    if not favorites:
        app.wrapped_label(right, 'Sin personajes registrados.', centered=True)
    row = hub.row(right)
    row.size_hint_y = 1
    for index, item in enumerate(favorites[:5], 1):
        favorite(app, row, index, item, pictures.get(item.get('portrait')))
