"""Tournaments on Android. Only server responses determine enrollment and scores."""
import webbrowser

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner

import koth_client as client
from backend import event_match, https_url
from i18n import tr
from mobile_locale import tr as local


class TournamentMenu:
    tournament_poll = None
    tournament_popup = None
    tournament_generation = 0
    tournament_scope = None
    tournament_data = None

    def tournament_controls(self, parent):
        self.tournament_catalog = []
        self.tournament_id = None
        self.tournament_confirmed = {}
        self.tournament_category = self.event_categories(parent, 'official', self.render_tournaments)
        row = self.hill_row(parent)
        self.button(row, 'Actualizar torneos', self.open_tournaments)
        self.tournament_create = self.button(row, 'Crear torneo casual', self.new_tournament)
        self.tournament_create.disabled = True
        self.tournament_create.opacity = 0
        self.tournament_events = self.tournament_column(parent)
        self.tournament_details = self.tournament_column(parent)
        row = self.hill_row(parent)
        self.button(row, 'Detener partida', self.stop_tournament)
        self.button(row, 'Volver a ARMSX2', self.open_emulator)
        self.tournament_status = self.label_in(parent, 'Sin conexión.', 14, 100)

    def stop_tournament(self):
        from pathlib import Path
        from backend import load_preferences
        state = load_preferences(Path(self.user_data_dir) / 'host-status.json')
        if state.get('tournament') and self.active_mobile_session():
            self.stop_host()
        else:
            self.say('No hay una partida de torneo activa.')

    def tour_scope(self):
        return (self.tournament_source(), self.account.session if self.discord_verified else None)

    def tour_current(self, generation):
        return (not self.closed and self.sections.current == 'tournaments'
                and self.tournament_generation == generation and self.tournament_scope == self.tour_scope())

    def invalidate_tournament(self):
        self.tournament_generation += 1
        if self.tournament_poll:
            self.tournament_poll.cancel()
            self.tournament_poll = None
        if self.tournament_popup:
            self.tournament_popup.dismiss(animation=False)

    def open_tournaments(self, preferred=None):
        if self.busy:
            self.say('Espera a que termine la consulta actual.')
            return
        self.invalidate_tournament()
        generation = self.tournament_generation
        if self.tournament_scope != self.tour_scope():
            self.tournament_catalog = []
            self.tournament_details.clear_widgets()
            self.tournament_events.clear_widgets()
            self.tournament_id = None
        self.tournament_scope = self.tour_scope()
        source, session = self.tournament_scope

        def show(events):
            if self.tour_current(generation):
                self.tournament_catalog = events
                if preferred is not None:
                    self.tournament_id = preferred
                self.say('Torneos actualizados.')
                self.render_tournaments()

        self.run_job(lambda: client.scheduled_tournaments(https_url(source), all_statuses=True,
                                                        session=session), show)

    def render_tournaments(self):
        self.invalidate_tournament()
        casual = self.tournament_category() == 'casual'
        self.tournament_create.disabled = not casual
        self.tournament_create.opacity = int(casual)
        if self.tournament_scope != self.tour_scope():
            self.tournament_catalog = []
        events = [e for e in self.tournament_catalog if bool(e.get('casual')) == casual]
        selected = next((e for e in events if e['id'] == self.tournament_id), None)
        self.tournament_id = None
        self.tournament_details.clear_widgets()
        self.tournament_events.clear_widgets()
        self.tournament_buttons = {}
        for event in events:
            game = client.KOTH_STATES.get(event.get('match_state'), ('—',))[0].upper()
            caption = (f"{event['name']} · {game} · " + tr('tourney.format_' + event['format'])
                       + f"\n{event.get('event_date') or '—'} · {event['enrolled']}/{event['max_participants']} · "
                       + self.tournament_state(event['status']))
            button = self.button(self.tournament_events, caption, lambda e=event: self.select_tournament(e))
            button.height = dp(58)
            self.tournament_buttons[event['id']] = button
        if events:
            self.select_tournament(selected or events[0])
        else:
            self.label_in(self.tournament_events, 'No hay torneos disponibles.')

    def select_tournament(self, event):
        if self.tournament_scope != self.tour_scope():
            self.say('Actualiza los torneos con la cuenta actual.')
            return
        self.invalidate_tournament()
        self.tournament_id = event['id']
        self.tournament_data = None
        self.tournament_details.clear_widgets()
        for key, button in self.tournament_buttons.items():
            self.highlight_event(button, key == event['id'])
        self.load_bracket(event, self.tournament_generation)

    def load_bracket(self, event, generation, background=False):
        if not self.tour_current(generation):
            return

        def later(delay=5):
            self.tournament_poll = Clock.schedule_once(
                lambda _: self.load_bracket(event, generation, True), delay)

        if self.busy or self.navigation.paused or self.preflight.pending:
            later(1)
            return
        source = self.tournament_source()

        def fetch():
            try:
                return client.tournament_bracket(https_url(source), event['id'])
            except Exception:
                return None

        def loaded(data):
            if not self.tour_current(generation):
                return
            if background and (self.navigation.paused or self.preflight.pending):
                later(1)
                return
            if not isinstance(data, dict) or not isinstance(data.get('fixtures'), list):
                self.say('No se pudo actualizar el cuadro.')
                if self.tournament_data is None:
                    self.tournament_details.clear_widgets()
                    self.button(self.tournament_details, 'Reintentar', lambda: self.select_tournament(event))
                if background:
                    later()
                return
            status = data.get('status', event['status'])
            if status != event['status']:
                event['status'] = status
                button = self.tournament_buttons[event['id']]
                button.text = button.text.rsplit(' · ', 1)[0] + ' · ' + self.tournament_state(status)
                self.tournament_data = None
            first = self.tournament_data is None
            self.tournament_data = data
            if first:
                self.show_tournament(source, event, data)
            lines = []
            for row in data['fixtures'][:3]:
                stage = tr('bracket.stage_round', stage=tr('bracket.' + row['stage']), number=row['round_number'])
                lines.append(f"#{row['number']} · {stage}   {self.tournament_player(row, 1)}   "
                             f"{row['p1_wins']} – {row['p2_wins']}   {self.tournament_player(row, 2)}"
                             f" · {self.tournament_state(row['status'])}")
            self.bracket_preview.text = '\n'.join(lines) or tr('bracket.pending')
            if self.tournament_popup:
                self.draw_bracket()
            if status == 'running':
                later()

        if background:
            future = self.worker.submit(fetch)
            future.add_done_callback(lambda f: Clock.schedule_once(
                lambda _: loaded(f.result()) if not f.cancelled() else None))
        else:
            self.run_job(fetch, loaded)

    def show_tournament(self, source, event, data):
        panel = self.tournament_details
        panel.clear_widgets()
        status = event['status']
        self.label_in(panel, event['name'] + ' · ' + self.tournament_state(status), 18, 42)
        if event.get('casual'):
            self.label_in(panel, tr('tourney.casual_prizes'), 14, 32)
        self.bracket_preview = self.wrapped_label(panel, '', size=16, color=(1, .85, .59, 1))
        participant = self.tournament_confirmed.get((self.tournament_scope, event['id']))
        if participant:
            self.label_in(panel, f'Inscripción confirmada · #{participant}', 15, 36)
        try:
            match = event_match(data, self.game.text, event=event)
        except ValueError as error:
            self.label_in(panel, str(error), 14, 42)
            match = None
        if status == 'draft':
            row = self.hill_row(panel)
            join = self.button(row, 'Inscribirme en el torneo', lambda: self.enroll_tournament(event))
            join.disabled = bool(participant)
            if event.get('casual') and event.get('can_start'):
                start = self.button(row, 'Iniciar torneo', lambda: self.manage_tournament(event_id=event['id']))
                start.disabled = event['enrolled'] < 2
        if status == 'running' and match:
            row = self.hill_row(panel)
            network = None
            if event['format'] == 'round_robin':
                network = Spinner(text='ZeroTier', values=('ZeroTier', 'Netplay'), font_size=dp(15))
                row.add_widget(network)
            self.button(row, 'Conectar a mi cruce', lambda: self.connect_tournament(
                source, event, self.tournament_data, network))
        row = self.hill_row(panel)
        self.button(row, 'Ver cuadro y resultados', lambda: self.open_bracket(event))
        self.button(row, 'Abrir cuadro público', lambda: webbrowser.open(
            f"{client.site_url(source)}/torneos/{int(event['id'])}/publico/"))

    def open_bracket(self, event):
        body = BoxLayout(orientation='vertical', spacing=dp(5))
        self.tournament_page = 0
        self.fixture_text = self.label_in(body, '', 15, 32)
        self.fixture_rows = []
        for index in range(3):
            row = BoxLayout(spacing=dp(6), padding=(dp(10), 0))
            body.add_widget(row)
            with row.canvas.before:
                Color(.12, .19 + .025 * (index % 2), .30, 1)
                background = Rectangle(pos=row.pos, size=row.size)
            def resize(widget, _, rect=background):
                rect.pos, rect.size = widget.pos, widget.size
            row.bind(pos=resize, size=resize)
            cells = []
            for width, align in ((.31, 'left'), (.22, 'right'), (.12, 'center'), (.22, 'left'), (.16, 'center')):
                cell = self.label_in(row, '', 14, 48)
                cell.size_hint = (width, 1)
                cell.halign = align
                cells.append(cell)
            cells[2].bold = True
            cells[2].color = (1, .83, .36, 1)
            cells[4].color = (.59, .88, 1, 1)
            self.fixture_rows.append((row, cells))
        row = self.hill_row(body)
        popup = self.tournament_popup = Popup(title=event['name'], content=body, size_hint=(.95, .95))
        self.fixture_prev = self.button(row, 'Anterior', lambda: self.draw_bracket(-1))
        self.fixture_next = self.button(row, 'Siguiente', lambda: self.draw_bracket(1))

        def close():
            popup.dismiss(animation=False)
            self.navigation.sync()
        popup.cancel_action = close
        self.button(row, 'Atrás', close)
        popup.bind(on_dismiss=lambda *_: setattr(self, 'tournament_popup', None))
        self.draw_bracket()
        popup.open(animation=False)

    def draw_bracket(self, delta=0):
        data = self.tournament_data
        fixtures = data['fixtures']
        last = max(0, (len(fixtures)-1)//3)
        page = self.tournament_page = min(last, max(0, self.tournament_page + delta))
        self.fixture_prev.disabled = page == 0
        self.fixture_next.disabled = page >= last
        summary = [self.tournament_state(data.get('status', '')), f'{page+1}/{last+1}']
        if data.get('team_scores'):
            summary.extend(f'{team} {score}' for team, score in data['team_scores'].items())
        if not fixtures:
            summary.append(local('El cuadro todavía no está disponible.'))
        self.fixture_text.text = '   ·   '.join(summary)
        for index, (line, cells) in enumerate(self.fixture_rows, page*3):
            line.opacity = int(index < len(fixtures))
            if not line.opacity:
                continue
            row = fixtures[index]
            stage = tr('bracket.' + row['stage'])
            cells[0].text = f"#{row['number']} · {stage}\nRonda {row['round_number']}"
            cells[1].text = self.tournament_player(row, 1)
            cells[2].text = f"{row['p1_wins']} – {row['p2_wins']}"
            cells[3].text = self.tournament_player(row, 2)
            cells[4].text = self.tournament_state(row['status'])

    def new_tournament(self):
        if not self.tour_scope()[1]:
            self.say('Inicia sesión con Discord para crear un torneo.')
            return
        scope = self.tour_scope()
        body = BoxLayout(orientation='vertical', spacing=dp(5))
        scroll = ScrollView(do_scroll_x=False)
        form = self.tournament_column(scroll)
        body.add_widget(scroll)
        popup = Popup(title='Crear torneo casual', content=body, size_hint=(.95, .96))
        self.label_in(form, 'Nombre del torneo', 14, 28)
        name = self.hill_input(form, default='Torneo · ' + (self.account.account or {}).get('nick', ''))
        self.label_in(form, 'Cupo de jugadores (2–32)', 14, 28)
        capacity = self.hill_input(form, numeric=True, default='8')
        formats = {tr('tourney.format_' + key): key for key in client.TOURNAMENT_FORMATS}
        row = self.hill_row(form)
        kind = Spinner(text=next(iter(formats)), values=tuple(formats), font_size=dp(15))
        game = Spinner(text='UN6', values=('UN5', 'UN6'), font_size=dp(15))
        row.add_widget(kind)
        row.add_widget(game)
        self.label_in(form, tr('tourney.casual_prizes'), 14, 36)
        row = self.hill_row(body)

        def create():
            if not 1 <= len(name.text.strip()) <= 150 or not capacity.text.isdecimal() or len(capacity.text) > 2 or not 2 <= int(capacity.text) <= 32:
                popup.title = tr('tourney.casual_invalid')
                return
            popup.dismiss(animation=False)
            if self.tour_scope() == scope and self.tournament_category() == 'casual':
                self.manage_tournament(dict(name=name.text.strip(), format=formats[kind.text],
                                            max_participants=int(capacity.text), match_state=game.text.lower()))
        self.button(row, 'Cancelar', lambda: popup.dismiss(animation=False))
        self.button(row, 'Crear', create)
        popup.open(animation=False)

    def manage_tournament(self, body=None, event_id=None):
        source, session = self.tour_scope()
        if not session or self.tournament_category() != 'casual':
            return
        if event_id is not None and (self.tournament_scope != (source, session)
                                     or self.tournament_id != event_id):
            self.say('Actualiza los torneos con la cuenta actual.')
            return
        self.tournament_scope = (source, session)
        generation = self.tournament_generation
        def done(result):
            if self.tour_current(generation):
                self.open_tournaments(preferred=result['id'])
        self.run_job(lambda: client.manage_casual_tournament(source, session, body, event_id=event_id), done)

    def enroll_tournament(self, event):
        source, session = self.tour_scope()
        if not session:
            self.say('Inicia sesión con Discord para inscribirte.')
            return
        if self.tournament_scope != (source, session):
            self.say('Actualiza los torneos con la cuenta actual.')
            return
        generation = self.tournament_generation
        def done(participant):
            if self.tour_current(generation):
                self.tournament_confirmed[(self.tournament_scope, event['id'])] = participant
                self.open_tournaments(preferred=event['id'])
        self.run_job(lambda: client.join_tournament(source, session, event['id']), done)
