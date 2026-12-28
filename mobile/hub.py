"""Mobile home and account views. Keep authenticated requests on the app worker."""

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.uix.screenmanager import Screen
from home import Home
from kivy.metrics import dp
from missions import Missions
from profile_editor import ProfileEditor, ProfilePreview
from kivy.uix.popup import Popup
from i18n import tr
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.spinner import Spinner
from kivy.uix.switch import Switch


MODES = (
    ('play', 'Combate libre', 'menu1.png'),
    ('ranked', 'Camino Ninja', 'competitivo_5_aldeas.png'),
    ('koth', 'Monte Myōboku', 'monte_myoboku.png'),
    ('tournaments', 'Torneos', 'torneo_1.png'),
    ('missions', 'Misiones', 'misiones.png'),
    ('collection', 'Colección', 'coleccion.png'),
)
BANNERS = {key: image for key, _, image in MODES}
BANNERS.update(store='tienda.png', inventory='inventario.png', games='juegos.png')


def request(session, endpoint, body=None):
    from discord_auth import api_call
    from koth_client import DEFAULT_URL
    headers = {'X-Netplay-Session': session}
    if endpoint.startswith('history/?'):
        headers['Accept-Language'] = 'es'  # Older history pages identify wins by their Spanish labels.
    return api_call(DEFAULT_URL, 'GET' if body is None else 'POST', '/api/netplay/' + endpoint,
                    body, extra_headers=headers, follow_redirects=False)


def summary(stats, private=False):
    if not private:
        yield (f"{stats['total']} partidas   ·   {stats['wins']} victorias   ·   "
               f"{stats['losses']} derrotas   ·   {float(stats.get('rate') or 0):.1f}%")
    for item in stats.get('favorites', [])[:5]:
        yield item['name'] if private else (
            f"{item['name']}   ·   {item['uses']} partidas   ·   {item['wins']} victorias"
            f"   ·   {float(item.get('rate') or 0):.1f}%")


INVITE_PAGES = {'home', 'play', 'profile', 'visitor', 'history'}


class Hub:
    def __init__(self, app, tabs, assets, play):
        self.app, self.tabs = app, tabs
        self.assets = assets / 'Banner_Menu'
        self.profile_ready = None
        self.pending = None
        self.polling = False
        self.origin_prompted = False
        self.origin_popup = None
        self.pending_popup = None
        self.last_invite = self.invite_popup = None
        self.revision = 0
        self.skip_guest_refresh = False
        self.visitor_challenges = []
        self.disconnected = False
        self.pages = {}
        self.auto = bool(app.prefs.get('auto_armsx2', True))
        self.toggles = []
        for parent in (app.connection, play):
            row = self.row(parent)
            if parent is play:
                parent.remove_widget(row)
                parent.add_widget(row, index=len(parent.children)-2)
            row.add_widget(app.label('Abrir ARMSX2 automáticamente', 44, 15))
            toggle = Switch(active=self.auto, size_hint_x=.26)
            toggle.bind(active=self.set_auto)
            self.toggles.append(toggle)
            row.add_widget(toggle)
        style = Spinner(text='Storm' if app.prefs.get('menu_style') == 'storm' else 'Acordeón',
                        values=('Acordeón', 'Storm'), size_hint_y=None, height=dp(48))
        self.style = style
        app.label_in(app.connection, 'Estilo del menú', 15, 32)
        app.connection.add_widget(style)
        app.button(app.connection, 'Salir', self.exit)
        screen = Screen(name='home')
        self.home = Home(self)
        screen.add_widget(self.home)
        tabs.add_widget(screen)
        self.pages['home'] = self.home
        for name in ('ranked', 'missions', 'collection', 'games', 'profile',
                     'visitor', 'origin', 'lineup', 'board'):
            self.pages[name] = app.page(tabs, name)
        for name in ('board', 'lineup'):
            screen = tabs.get_screen(name)
            with screen.canvas.before:
                Color(.07, .10, .15, .97)
                panel = Rectangle(pos=screen.pos, size=screen.size)
            screen.bind(pos=lambda _, pos, rect=panel: setattr(rect, 'pos', pos),
                        size=lambda _, size, rect=panel: setattr(rect, 'size', size))
        for name in ('ranked', 'lineup'):
            self.pages[name].parent.bind(height=self.fit_competitive)
        for name in ('profile', 'visitor'):
            self.pages[name].parent.bind(height=self.fit_profile)
        self.missions = Missions(self, lambda session, endpoint: request(session, endpoint))
        # A ScrollView would capture vertical drags intended for the preview.
        editor = Screen(name='editor')
        self.pages['editor'] = BoxLayout(orientation='vertical', spacing=dp(4), padding=dp(4))
        editor.add_widget(self.pages['editor'])
        tabs.add_widget(editor)
        style.bind(text=self.home.reset)
        style.bind(text=lambda *_: app.persist())
        collection = self.pages['collection']
        app.button(collection, 'Tienda', app.open_store)
        app.button(collection, 'Inventario', lambda: app.open_store(owned=True))
        app.button(collection, 'Juegos', lambda: self.go('games'))
        from downloads import STATE_NAMES
        from host import GAMES
        games = self.pages['games']
        self.catalog_status = app.label_in(games, 'Catálogo de juegos', 15, 36)
        from backend import state_slot
        for game, crc in GAMES.items():
            card = app.rounded_panel((.10, .15, .23, 1), padding=8)
            games.add_widget(card)
            app.wrapped_label(card, f"{tr('menu.' + game)}   ·   CRC {crc}", size=16, bold=True)
            app.wrapped_label(card, f"{STATE_NAMES[game]}   ·   ARMSX2   ·   Slot {state_slot(game)}",
                              size=15, color=(1, .73, .43, 1))
            app.button(card, 'Descargar estado ' + game.upper(), lambda g=game: app.export_match_state(g))
            links = self.row(card)
            links.height = dp(48)
            app.button(links, 'Descargar juego ' + game.upper(), lambda g=game: self.catalog(g, False))
            app.button(links, 'Descargar BIOS ' + game.upper(), lambda g=game: self.catalog(g, True))
        app.button(games, 'Cómo instalar los estados', self.state_guide)
        app.button(games, 'Abrir ARMSX2', app.open_emulator)
        tabs.bind(current=self.enter)
        self.timer = Clock.schedule_interval(self.poll, 6)

    def catalog(self, game, bios):
        import webbrowser
        from downloads import catalog_url, save_bios
        from koth_client import fetch_bios
        from discord_auth import AccountError
        app = self.app
        if app.busy or app.preflight.pending:
            app.say('Espera a que termine la consulta actual.')
            return

        def status(message):
            self.catalog_status.text = message
            app.say(message)

        def active():
            return not app.closed and self.tabs.current == 'games'

        def fetch():
            try:
                url = catalog_url(game, 'bios_url' if bios else 'rom_url')
            except (AccountError, OSError, KeyError, TypeError, AttributeError):
                return None, tr('games.links_failed')
            except ValueError as error:
                return None, str(error)
            if not bios:
                return url, None
            try:
                return fetch_bios(url), None
            except Exception as error:
                return None, tr('games.bios_failed', error=error)

        def show(result):
            value, error = result
            self.catalog_status.text = tr('games.catalog')
            if not active() or app.navigation.paused or app.navigation.scope() is not self.tabs.current_screen:
                return
            if error:
                status(error)
                return
            if not bios:
                try:
                    if not webbrowser.open(value):
                        status(tr('games.links_failed'))
                except Exception:
                    status(tr('games.links_failed'))
                return

            def write(document=None):
                def job():
                    try:
                        return save_bios(game, value, document)
                    except Exception as exc:
                        return tr('games.bios_failed', error=exc)
                if active():
                    app.run_job(job, status)

            def selected(uri):
                if not active():
                    return
                if uri:
                    write(uri)
                else:
                    app.say('Selección cancelada.')

            def choose():
                app.preflight.android.save_bios(game.upper() + '-BIOS.bin', selected)

            app.preflight.dialog(game, tr('games.bios_save') + ' · ' + game.upper() + '-BIOS.bin',
                                 [(tr('games.save_default'), write), (tr('games.save_as'), choose)])

        self.catalog_status.text = tr('games.bios_downloading', game=game.upper()) if bios else tr('games.loading_links')
        app.run_job(fetch, show)

    def state_guide(self, game=None):
        from downloads import STATE_NAMES
        from mobile_locale import STATE_GUIDE, tr as translate
        from profile_view import detail
        from backend import state_slot
        from host import GAMES
        names = '\n'.join(f'{key.upper()} · CRC {GAMES[key]} · {STATE_NAMES[key]} · Slot {state_slot(key)}'
                          for key in ([game] if game else STATE_NAMES))
        title = translate('Descarga verificada' if game else 'Cómo instalar los estados')
        body = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(12))
        body.bind(minimum_height=body.setter('height'))
        self.app.wrapped_label(body, names, size=16, bold=True)
        for number, step in enumerate(STATE_GUIDE, 1):
            self.app.wrapped_label(body, translate(step, number=number), size=15)
        detail(self.app, title, body)

    def exit(self):
        if self.app.active_mobile_session():
            self.app.say('Detén la partida antes de salir.')
        else:
            self.app.stop()

    def set_auto(self, _, active):
        self.auto = active
        for toggle in self.toggles:
            toggle.active = active

    def row(self, parent):
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        parent.add_widget(row)
        return row

    def queue_factory(self):
        from ranked_queue import live_search
        return live_search(self.app)

    queue_dialog = None

    def open_queue(self):
        from queue_dialog import QueueDialog
        if self.queue_dialog:
            return
        if not self.app.discord_verified or not self.app.account.session:
            self.app.open_account_settings()
            return
        if self.app.active_mobile_session() or self.app.preflight.pending:
            self.app.say('Detén la partida antes de buscar rival.')
            return
        self.queue_dialog = QueueDialog(self, self.queue_factory())
        self.queue_dialog.open()

    def go(self, name):
        if name != 'social':
            self.tabs.current = name
            return
        self.tabs.current = 'home'
        battle = self.home.battle
        if battle.step == 'rooms':
            battle.close()
        if not battle.signed_in:
            return
        battle.focused = True
        self.home.refresh()
        if self.pending:
            self.show_pending()
        elif battle.invite and not self.playing():
            self.show_invite(battle.invite)
        elif not battle.players or self.disconnected:
            self.players()

    def back(self):
        self.app.navigation.go_back()

    def banner(self, name):
        if name == 'home':
            self.home.show()
            return
        image = self.app.menu_art
        if name in ('profile', 'visitor', 'history', 'editor'):
            name = 'play'
        if name in ('board', 'lineup'):
            name = 'ranked'
        image.source = str(self.assets / BANNERS[name]) if name in BANNERS else ''
        image.opacity = (1 if self.tabs.current == 'home' else .85) if image.source else 0

    def enter(self, _, name):
        if name != 'tournaments':
            self.app.invalidate_tournament()
        elif self.app.tournament_catalog:
            self.app.render_tournaments()
        if self.queue_dialog and name != 'ranked':
            self.queue_dialog.close()
        self.banner('inventory' if name == 'store' and self.app.owned_only else name)
        if (name == 'ranked' and self.app.navigation.returning and self.app.discord_verified
                and self.pages['ranked'].children and getattr(self, 'ranked_session', None)
                == (self.app.account.session, self.app.language)):
            return
        if (name == 'profile' and self.app.navigation.returning
                and self.profile_ready == (self.app.account.session, self.app.language)
                and self.app.discord_verified and self.pages['profile'].children):
            return
        if name in ('profile', 'missions', 'ranked', 'origin', 'editor', 'lineup', 'board'):
            self.refresh(name)

    def reset(self):
        self.origin_prompted = False
        if self.origin_popup:
            self.origin_popup.dismiss(animation=False)
        self.missions.reset()
        self.app.invalidate_tournament()
        self.app.tournament_confirmed.clear()
        self.app.tournament_catalog = []
        self.app.tournament_details.clear_widgets()
        self.app.tournament_events.clear_widgets()
        if self.queue_dialog:
            self.queue_dialog.close()
        self.profile_ready = None
        self.dismiss_pending()
        self.dismiss_invite()
        self.revision += 1
        self.disconnected = False
        self.visitor_challenges = []
        self.home.set_count(None)
        self.pages['profile'].pad_first = None
        self.home.battle.reset_social()
        self.pending = self.last_invite = None
        for page in ('profile', 'missions', 'ranked', 'visitor', 'origin', 'editor', 'lineup', 'board'):
            self.pages[page].clear_widgets()

    def job(self, fetch, show):
        app = self.app
        session, page = app.account.session, self.tabs.current
        if not session or not app.discord_verified:
            app.say('Inicia sesión con Discord.')
            return

        def finish(data):
            if session == app.account.session and app.discord_verified and page == self.tabs.current:
                app.say('Listo.')
                show(data)
        app.run_job(lambda: fetch(session), finish)

    def social(self, action, show, **fields):
        if action in ('profile', 'settings'):
            def fetch(session):
                data = request(session, 'social/', dict(action=action, **fields))
                if action == 'profile':
                    from backend import visitor_profile
                    return visitor_profile(data)
                return data
            self.job(fetch, show)
            return

        from discord_auth import AccountError
        app = self.app
        session, page = app.account.session, self.tabs.current
        if not session or not app.discord_verified or app.busy:
            return
        self.revision += 1
        revision = self.revision

        def work():
            try:
                return request(session, 'social/', dict(action=action, **fields)), None
            except (AccountError, OSError) as error:
                return None, str(error)

        def finish(result):
            if revision != self.revision or session != app.account.session or not app.discord_verified:
                return
            data, error = result
            if error is not None:
                if error in ('busy', 'wait', 'expired', 'unavailable'):
                    if error == 'expired':
                        self.pending = None
                        self.home.battle.invite = None
                        self.dismiss_pending()
                        self.home.refresh()
                    app.say(tr('social.' + error))
                else:
                    self.connection_lost()
                return
            if page != self.tabs.current or app.navigation.paused:
                # A sent challenge still belongs to the account after leaving this screen.
                if action == 'send':
                    self.pending = data['id']
                elif action == 'cancel':
                    self.pending = None
                elif action in ('reject', 'accept'):
                    self.home.battle.invite = None
                self.home.refresh()
                return
            app.say('Listo.')
            show(data)
        app.run_job(work, finish)

    def refresh(self, name):
        app, page = self.app, self.pages[name]
        page.clear_widgets()
        if name != 'editor':
            page.parent.scroll_y = 1
        if name == 'missions':
            self.missions.show()
            return
        if not app.discord_verified or not app.account.session:
            app.label_in(page, 'Sin sesión verificada', 18, 44)
            app.button(page, 'Cuenta Discord', app.open_account_settings)
            return
        if name == 'editor':
            app.button(page, 'Actualizar', lambda: self.refresh(name))
            app.button(page, 'Cancelar', self.back)
            self.social('settings', lambda data: ProfileEditor(self, data))
            return
        if name == 'profile':
            self.profile(page)
            return
        if name == 'board':
            from standings import Standings
            Standings(self, page)
            return
        if name == 'ranked':
            from standings import ranked_home
            self.ranked_session = None
            ranked_home(self, page)
            return
        app.button(page, 'Actualizar', lambda: self.refresh(name))
        if name == 'lineup':
            self.job(lambda s: request(s, 'ranked/un6/characters/'), self.lineup)
        elif name == 'origin':
            lang = app.language
            self.job(lambda s: request(s, f'ninja/?lang={lang}&edit=1'), self.origin)

    def fit_competitive(self, viewport, *_):
        for page in viewport.children:
            for row in page.children:
                if hasattr(row, 'fit_season'):
                    row.fit_season(viewport.height)
                if getattr(row, 'lineup_slots', False):
                    row.height = max(dp(124), min(dp(360), viewport.height - dp(204)))

    def fit_profile(self, viewport, *_):
        for page in viewport.children:
            for child in page.children:
                if getattr(child, 'profile_area', False):
                    child.height = max(dp(208), viewport.height - dp(138))

    def profile(self, page):
        from backend import history_portraits
        from discord_auth import AccountError
        from profile_view import render
        app = self.app
        self.profile_ready = None
        lang = app.language
        directory = app.user_data_dir
        actions = self.row(page)
        actions.height = dp(48)
        for label, target in [('Historial de peleas', 'history'), ('Personalizar perfil', 'collection'),
                              ('Aldea y país', 'origin'), ('Privacidad y encuadre', 'editor')]:
            app.button(actions, label, lambda n=target: self.go(n)).font_size = dp(13)
        app.button(actions, 'Actualizar', lambda: self.refresh('profile')).font_size = dp(13)
        area = self.row(page)
        area.profile_area = True
        self.fit_profile(page.parent)
        app.label_in(area, 'Pulsa Actualizar para cargar tu perfil.' if app.busy else 'Consultando…')
        logout = app.button(page, 'Cerrar sesión', app.logout)
        logout.background_color = (.23, .09, .12, 1)
        logout.color = (1, .55, .52, 1)
        # Actions appear below the card but remain first for controller navigation.
        page.remove_widget(actions)
        page.add_widget(actions, index=1)
        page.pad_first = actions

        def fetch(session):
            def optional(endpoint, body=None):
                try:
                    return request(session, endpoint, body)
                except AccountError:
                    return None

            summary = optional('history/?summary=1') or {}
            stats = summary.get('stats')
            favorites = (stats or {}).get('favorites') or []
            pictures = history_portraits(directory, [{'players': favorites[:5]}])
            settings = optional('social/', {'action': 'settings'})
            origin = optional(f'ninja/?lang={lang}&edit=0')
            return stats, pictures, settings, origin

        def show(result):
            if area.parent is not page or lang != app.language:
                return
            stats, pictures, settings, origin = result
            layout = (settings or {}).get('layout')
            render(self, area, stats, pictures, settings or {}, origin or {}, ProfilePreview(app, layout))
            self.profile_ready = (app.account.session, lang)
            if stats is None or settings is None or origin is None:
                app.say('No se pudo cargar todo el perfil. Pulsa Actualizar.')

        self.job(fetch, show)

    def lineup(self, data):
        from ranked_roster import parse_roster
        rows, error, saved, shuffle = parse_roster(data)
        page = self.pages['lineup']
        if error:
            self.app.label_in(page, 'No se pudo cargar la lista de personajes.', 16, 44)
            return
        from lineup import Lineup
        title = self.app.label_in(page, tr('lineup.title')+' · UN6', 18, 32)
        title.color = (1, .63, .32, 1)
        slots = self.row(page)
        slots.lineup_slots = True
        self.fit_competitive(page.parent)
        lineup = Lineup(self.app, slots, rows, saved)

        def save():
            picks = lineup.picks.copy()
            if None in picks:
                self.app.say(tr('lineup.hint'))
                return
            body = {'lineup': picks}
            if shuffle is not None:
                body['shuffle'] = shuffle
            def confirm(result):
                ok = result.get('lineup') == picks and result.get('shuffle') is body.get('shuffle')
                self.app.say('Alineación guardada.' if ok else
                             'No se confirmó la alineación. Actualiza la lista.')
            self.job(lambda s: request(s, 'ranked/un6/characters/', body), confirm)
        actions = self.row(page)
        def toggle():
            nonlocal shuffle
            shuffle = not shuffle
            check.text = ('[x] ' if shuffle else '[ ] ') + tr('lineup.shuffle')
        if shuffle is not None:
            check = self.app.button(actions, ('[x] ' if shuffle else '[ ] ') + tr('lineup.shuffle'), toggle)
        save_button = self.app.button(actions, 'Guardar', save)
        save_button.background_color = (1, .54, .21, 1)
        save_button.color = (.04, .06, .10, 1)

    def origin_dialog(self, title, content):
        dialog = Popup(title=title, content=content, size_hint=(.92, None),
                       size_hint_max_x=dp(480), height=dp(200))
        self.origin_popup = dialog
        dialog.bind(on_dismiss=lambda *_: setattr(self, 'origin_popup', None))
        dialog.cancel_action = lambda: dialog.dismiss(animation=False)
        self.app.navigation.menu.reset()
        dialog.open(animation=False)
        return dialog

    def offer_origin(self):
        app = self.app
        battle = self.home.battle
        data = battle.art.origin
        if (self.origin_prompted or data.get('complete') is not False
                or not data.get('villages') or not data.get('countries')
                or self.tabs.current != 'home' or battle.step or battle.invite or self.pending
                or self.playing() or app.busy or app.navigation.paused or not battle.signed_in
                or app.navigation.scope() is not self.tabs.current_screen):
            return
        self.origin_prompted = True
        content = BoxLayout(orientation='vertical', spacing=dp(6))
        dialog = self.origin_dialog(tr('ninja.village'), content)

        def edit():
            dialog.dismiss(animation=False)
            self.go('origin')

        app.button(content, 'Aldea y país', edit)
        app.button(content, 'Más tarde', dialog.cancel_action)

    def origin(self, data):
        from community_art import bands, texture
        from kivy.uix.image import Image
        app, page = self.app, self.pages['origin']
        self.origin_prompted = True
        if not data.get('villages') or not data.get('countries'):
            app.say(tr('ninja.error'))
            return
        choices = {}
        for field, label in [('village', 'Aldea'), ('country', 'País')]:
            names = data['villages' if field == 'village' else 'countries']
            options = {v: k for k, v in names.items()}
            row = self.row(page)
            row.height = dp(48)
            app.label_in(row, label, 15, 48).size_hint_x = .35
            icon = Image(size_hint_x=None, width=dp(56), fit_mode='contain')
            row.add_widget(icon)
            picker = Spinner(text=names.get(data.get(field), '—'), values=sorted(options),
                             size_hint_y=None, height=dp(48))
            row.add_widget(picker)
            choices[field] = picker, options

            def preview(_, text, kind=field, lookup=options, image=icon):
                code = lookup.get(text)
                raw = (data.get('icons') or {}).get(code)
                if kind == 'village':
                    raw = bands(self.assets.parent / 'aldeas' / 'symbols.json').get(code, {}).get('band') or raw
                image.texture = texture(raw)
                image.opacity = int(image.texture is not None)
            picker.bind(text=preview)
            preview(picker, picker.text)

        def review():
            selection = {k: opts.get(p.text) for k, (p, opts) in choices.items()}
            if not all(selection.values()):
                app.say('Selecciona aldea y país.')
                return
            content = BoxLayout(orientation='vertical', spacing=dp(6))
            dialog = self.origin_dialog(tr('ninja.review'), content)
            app.label_in(content, '  ·  '.join(p.text for p, _ in choices.values()), 16, 64)
            actions = self.row(content)
            app.button(actions, 'Cancelar', dialog.cancel_action)

            def saved(result):
                if not result.get('complete') or any(result.get(k) != v for k, v in selection.items()):
                    app.say(tr('ninja.error'))
                    return
                self.profile_ready = None
                self.home.battle.art.origin.update(result)
                self.home.refresh()
                self.back()

            def confirm():
                dialog.dismiss(animation=False)
                self.job(lambda s: request(s, 'ninja/', selection), saved)
            app.button(actions, 'Guardar', confirm)
        footer = self.row(page)
        footer.height = dp(48)
        self.app.button(footer, 'Guardar', review)
        self.app.button(footer, 'Cancelar', self.back)

    def playing(self):
        return bool(self.app.preflight.pending or self.app.active_mobile_session())

    def can_challenge(self, player):
        return (player['status'] == 'active' and not self.pending and not self.home.battle.invite
                and not self.playing() and not self.disconnected)

    def send_challenge(self, target, game):
        player = next((p for p in self.home.battle.players if p['id'] == target), None)
        if not player or not self.can_challenge(player):
            self.app.say(tr('social.unavailable'))
            return
        self.social('send', self.sent, target=target, game=game)

    def poll(self, _):
        app = self.app
        if app.closed:
            return False
        if app.busy or app.navigation.paused:
            return
        if app.active_mobile_session():
            return  # The service owns presence while ARMSX2 is in front.
        if self.tabs.current == 'home' and self.home.battle.step == 'rooms':
            self.home.battle.refresh_rooms()
        session = app.account.session
        if self.polling or not session or not app.discord_verified:
            return
        if self.tabs.current in ('home', 'play'):
            from community_art import league_poster
            art = self.home.battle.art
            lang = app.language
            art.load('poster', league_poster, 'jpg')
            art.load('origin', lambda: request(session, f'ninja/?lang={lang}&edit=1'))
        self.polling = True
        pending, revision = self.pending, self.revision
        fields = dict(action='poll', playing=bool(app.preflight.pending))
        if pending:
            fields['challenge'] = pending
        future = app.worker.submit(request, session, 'social/', fields)

        def done(_):
            self.polling = False
            if (app.closed or app.busy or app.navigation.paused or session != app.account.session
                    or not app.discord_verified or pending != self.pending or revision != self.revision
                    or self.playing() or future.cancelled()):
                return
            if future.exception():
                self.connection_lost()
                return
            self.roster(future.result())
        future.add_done_callback(lambda _: Clock.schedule_once(done))

    def players(self):
        fields = {'playing': self.playing()}
        if self.pending:
            fields['challenge'] = self.pending
        self.social('poll', self.roster, **fields)

    def connection_lost(self):
        self.disconnected = True
        self.dismiss_invite()
        self.last_invite = None
        battle = self.home.battle
        battle.update_players({})
        battle.message = 'social.error'
        self.update_visitor()
        if self.tabs.current in ('home', 'play', 'visitor'):
            self.app.say(tr('social.error'))

    def update_visitor(self):
        if self.tabs.current == 'visitor' and self.visitor_challenges:
            current = next((p for p in self.home.battle.players if p['id'] == self.visitor_id), None)
            allowed = current is not None and self.can_challenge(current)
            for button in self.visitor_challenges:
                button.disabled = not allowed

    def roster(self, data):
        self.disconnected = False
        battle = self.home.battle
        battle.update_players(data)
        self.update_visitor()
        invite = battle.invite or {}
        if invite.get('id') != self.last_invite:
            self.dismiss_invite()
            self.last_invite = None
        if self.pending:
            reply = data.get('outgoing') or {}
            if reply.get('id') is not None and reply['id'] != self.pending:
                return
            if reply.get('state') != 'pending':
                self.dismiss_pending()
            if reply.get('state') == 'accepted':
                if (self.tabs.current in INVITE_PAGES and not self.playing()
                        and self.app.navigation.scope() is self.tabs.current_screen):
                    self.pending = None
                    self.challenge(reply, 'host')
                return
            if reply.get('state') != 'pending':
                self.pending = None
                self.app.say(tr('social.rejected' if reply.get('state') == 'rejected' else 'social.expired'))
        if (self.tabs.current in INVITE_PAGES and invite.get('id') and not self.pending
              and self.last_invite != invite['id'] and not self.playing()
              and self.app.navigation.scope() is self.tabs.current_screen):
            self.show_invite(invite)
        elif not invite:
            self.offer_origin()

    def dismiss_invite(self):
        if self.invite_popup:
            self.invite_popup.dismiss(animation=False)
            self.invite_popup = None

    def show_invite(self, invite):
        self.last_invite = invite['id']
        content = BoxLayout(orientation='vertical', spacing=dp(6))
        prompt = tr('social.invite', name=invite['name'], game=invite['game'])
        from battle import player_popup
        popup = player_popup(prompt, content)
        self.invite_popup = popup
        self.invite_buttons(content, invite)
        self.app.button(content, 'Más tarde', self.dismiss_invite)
        popup.cancel_action = self.dismiss_invite
        popup.bind(on_dismiss=lambda *_: setattr(self, 'invite_popup', None))
        self.app.navigation.menu.reset()
        popup.open(animation=False)

    def invite_buttons(self, parent, invite):
        buttons = {}
        for action, title in [('reject', 'Rechazar'), ('accept', 'Aceptar')]:
            buttons[action, invite['id']] = self.app.button(
                parent, title, lambda a=action: self.answer(a, invite['id']))
        return buttons

    def answer(self, action, challenge_id):
        self.dismiss_invite()
        battle = self.home.battle
        if (self.pending or (battle.invite or {}).get('id') != challenge_id
                or self.playing() or self.disconnected):
            self.app.say(tr('social.expired'))
            return

        def answered(data):
            battle.invite = None
            self.last_invite = None
            self.home.refresh()
            if action == 'accept':
                self.challenge(data, 'guest')
            else:
                self.update_visitor()
        self.social(action, answered, challenge=challenge_id)

    def visitor(self, player, data):
        from backend import visitor_art
        from navigation import controls
        from profile_view import detail, render
        app, page = self.app, self.pages['visitor']
        page.clear_widgets()
        page.parent.scroll_y = 1
        actions = self.row(page)
        app.button(actions, 'Atrás', self.back)
        self.visitor_id = player['id']
        self.visitor_challenges = []
        if self.can_challenge(player):
            for game in ('UN5', 'UN6'):
                button = app.button(actions, 'Retar · ' + game,
                                    lambda g=game: self.send_challenge(player['id'], g))
                self.visitor_challenges.append(button)
        area = self.row(page)
        area.profile_area = True
        self.fit_profile(page.parent)
        self.go('visitor')
        session = app.account.session
        assets = self.assets.parent
        defaults = (str(self.assets / 'menu1.png'), str(assets / 'naruto_mascot.png'))

        expanded = None

        def enlarge():
            nonlocal expanded
            expanded = ProfilePreview(app, data.get('layout'), sources=sources)
            expanded.height = max(dp(128), Window.height * .9 - dp(156))
            detail(app, player['name'], expanded)

        sources = defaults
        app.button(page, 'Ver encuadre', enlarge)

        def draw(media):
            nonlocal sources
            nav = app.navigation
            old = list(controls(area))
            selected = old.index(nav.focus) if nav.focus in old else None
            sources = tuple(str(media.get(key) or fallback) for key, fallback in
                            zip(('background', 'character'), defaults))
            if expanded is not None:
                for image, source in zip((expanded.scene, expanded.character), sources):
                    image.source = source
                expanded.redraw()
            preview = ProfilePreview(app, data.get('layout'), sources=sources)
            render(self, area, data.get('stats'), media.get('portraits', {}), data, data, preview,
                   visitor=player, avatar=media.get('avatar'))
            if selected is not None and nav.scope() is self.tabs.current_screen:
                items = list(controls(area))
                if selected < len(items):
                    nav.mark(items[selected])

        draw({})
        future = app.store_preview_worker.submit(visitor_art, app.user_data_dir, session, player['id'], data)

        def ready(_):
            if (not app.closed and session == app.account.session and app.discord_verified
                    and self.tabs.current == 'visitor' and area.parent is page and not future.cancelled()
                    and not future.exception()):
                draw(future.result())
        future.add_done_callback(lambda _: Clock.schedule_once(ready))

    def cancel_challenge(self, pending):
        if pending and pending == self.pending:
            self.social('cancel', self.cancelled, challenge=pending)

    def dismiss_pending(self):
        if self.pending_popup:
            self.pending_popup.dismiss(animation=False)
            self.pending_popup = None

    def show_pending(self):
        from battle import player_popup
        from mobile_locale import tr as mobile_tr
        self.dismiss_pending()
        pending = self.pending
        content = BoxLayout(orientation='vertical', spacing=dp(5))
        popup = self.pending_popup = player_popup(mobile_tr('Esperando respuesta al reto.'), content)
        popup.cancel_action = self.dismiss_pending
        self.app.button(content, 'Actualizar', self.players)
        self.app.button(content, 'Cancelar reto', lambda: self.cancel_challenge(pending))
        self.app.button(content, 'Atrás', self.dismiss_pending)
        popup.bind(on_dismiss=lambda *_: setattr(self, 'pending_popup', None))
        self.app.navigation.menu.reset()
        popup.open(animation=False)

    def cancelled(self, _):
        self.pending = None
        self.dismiss_pending()
        self.home.refresh()

    def sent(self, data):
        self.pending = data['id']
        self.go('social')

    def challenge(self, invite, role):
        from netlink import test_code
        if self.playing() or not self.home.battle.signed_in:
            self.app.say(tr('social.busy'))
            return
        try:
            if invite.get('game') not in ('UN5', 'UN6'):
                raise ValueError
            test_code(invite.get('code') or '')
        except (ValueError, AttributeError):
            self.app.say(tr('social.expired'))
            return
        self.dismiss_invite()
        self.home.battle.invite = None
        self.revision += 1
        self.go('play')
        # The guest screen's on_enter event is delivered on a later frame.
        self.skip_guest_refresh = role == 'guest' and self.app.match_roles.current != 'guest'
        self.app.match_roles.current = role
        self.app.start_session(role, challenge=invite)
