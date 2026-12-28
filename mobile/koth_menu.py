"""Monte Myōboku controls and turn order for the Android launcher."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput
from i18n import tr
from backend import event_match


class KothMenu:
    def hill_row(self, parent):
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(5))
        parent.add_widget(row)
        return row

    def hill_game(self, game):
        self.koth_default_game = game
        self.render_koth_events()

    def hill_filter(self, event):
        try:
            return event_match(event, self.koth_default_game)[0] == self.koth_default_game
        except ValueError:
            return False

    def hill_context(self):
        return (self.koth_url, self.account.session, self.discord_verified, self.sections.current,
                self.koth_category(), self.koth_default_game, self.koth_selected_id,
                self.koth_network.text, self.inputs['pine_slot'].text, self.inputs['zt_address'].text)

    def hill_confirm(self, title, detail, action):
        context = self.hill_context()
        box = BoxLayout(orientation='vertical')
        popup = Popup(title=title, content=box, size_hint=(.92, None), height=dp(202))
        self.label_in(box, detail, 15, 76)
        row = self.hill_row(box)

        def confirm():
            popup.dismiss(animation=False)
            if context == self.hill_context() and not self.busy:
                action()

        self.button(row, 'Cancelar', lambda: popup.dismiss(animation=False))
        self.button(row, 'Confirmar', confirm)
        popup.open(animation=False)

    def hill_action(self, action):
        event = self.koth_choices.get(self.koth_selected_id)
        if not event or self.koth_events_url != self.koth_url:
            return
        if action == 'leave':
            from pathlib import Path
            from backend import load_preferences
            state = load_preferences(Path(self.user_data_dir) / 'host-status.json')
            if (state.get('koth_observing') and state.get('koth_event_id') == event['id']
                    and self.active_mobile_session()):
                self.say('Para dejar de observar usa Desconectar de KOTH.')
                return
        source = self.koth_url
        session = self.account.session if self.discord_verified else ''
        ticket = '' if session else self.hill_guest_ticket(event)
        if not session and not ticket:
            return
        def submit():
            if action != 'leave':
                self.manage_casual(source, session, dict(action=action), event)
                return
            from koth_client import leave_casual
            def left(result):
                if source != self.koth_url or session != (self.account.session if self.discord_verified else ''):
                    return
                self.stop_matching_event(event['id'])
                self.show_koth_events(source, [result if item['id'] == event['id'] else item
                                               for item in self.koth_events])
                self.say('Saliste del evento.')
            self.run_job(lambda: leave_casual(source, event['id'], session, ticket), left)
        key = 'koth.leave_confirm' if action == 'leave' else 'koth.casual_' + action
        self.hill_confirm(event['name'], tr(key), submit)

    def stop_matching_event(self, event_id):
        from pathlib import Path
        from backend import load_preferences
        state = load_preferences(Path(self.user_data_dir) / 'host-status.json')
        if state.get('role') == 'koth' and state.get('koth_event_id') == event_id:
            self.stop_koth()

    def hill_board(self, event, change=0):
        if not event:
            return
        queue = event.get('queue') or []
        match = event.get('current_match') or {}
        players = (match.get('player1'), match.get('player2'), event.get('next_player'))
        if event.get('status') == 'finished':
            players = (event.get('champion'), None, None)
        for card, role, player in zip(self.hill_cards, ('koth.king', 'koth.challenger', 'koth.next'), players):
            detail = f"{player['name']} · {player.get('points', '—')} pts" if player else '—'
            card.text = tr(role) + '\n' + detail
        if getattr(self, 'board_id', None) != event['id']:
            self.board_id, self.board_page = event['id'], 0
        last = max(0, (len(queue)-1)//5)
        self.board_page = min(last, max(0, self.board_page + change))
        first = self.board_page * 5
        lines = [f"{event['name']} · {len(queue)}/{event.get('max_participants', '—')} · "
                 + tr('koth.target', n=event.get('target_points', '—'))]
        if not event.get('casual') and event.get('prize_points'):
            lines.append(tr('koth.prize_points', n=event['prize_points']))
        for index, player in enumerate(queue[first:first+5], first):
            turn = ('finished' if event.get('status') == 'finished' else
                    'playing' if event.get('current_match') and index < 2 else
                    'next' if event.get('current_match') and index == 2 else 'waiting')
            lines.append(f"{index+1}. {player['name']} · {player['points']} pts · " + tr('koth.' + turn))
        self.koth_table.text = '\n'.join(lines)
        self.koth_table.height = dp(26 * len(lines) + 8)
        self.koth_prev.disabled = not first
        self.koth_next.disabled = self.board_page >= last
        self.koth_last_board = event

    def show_hill_board(self):
        event = self.koth_choices.get(self.koth_selected_id)
        if not event:
            return
        body = BoxLayout(orientation='vertical', spacing=dp(4))
        cards = self.hill_row(body)
        self.hill_cards = [self.label_in(cards, '', 14, 48) for _ in range(3)]
        for card in self.hill_cards:
            card.halign = 'center'
            card.bold = True
            card.color = (.58, .86, 1, 1)
            card.max_lines = 2
        self.koth_table = self.label_in(body, '', 15, 180)
        self.koth_table.size_hint_y = 1
        self.koth_table.bind(height=lambda widget, h: setattr(widget, "font_size", min(dp(17), h / 9)))
        row = self.hill_row(body)
        popup = Popup(title='Turnos y puntos', content=body, size_hint=(.96, .98),
                      background='', background_color=(.07, .1, .16, 1))
        self.koth_prev = self.button(row, 'Anterior', lambda: self.hill_board(self.koth_last_board, -1))
        self.koth_next = self.button(row, 'Siguiente', lambda: self.hill_board(self.koth_last_board, 1))
        self.button(row, 'Atrás', lambda: popup.dismiss(animation=False))
        self.hill_board(event)
        self.board_popup = popup
        popup.bind(on_dismiss=lambda *_: setattr(self, 'board_popup', None))
        popup.open(animation=False)

    def hill_input(self, parent, numeric=False, default='', secret=False):
        row = self.hill_row(parent)
        field = TextInput(text=default, multiline=False, password=secret, font_size=dp(16),
                          input_type='number' if numeric else 'text', input_filter='int' if numeric else None)
        row.add_widget(field)
        button = self.button(row, 'Escribir', lambda: self.hill_keyboard(field, numeric))
        button.size_hint_x = .3
        return field

    def hill_keyboard(self, field, numeric):
        body = BoxLayout(orientation='vertical', spacing=dp(3))
        display = self.label_in(body, '', 16, 34)
        keys = GridLayout(cols=10, spacing=dp(2))
        body.add_widget(keys)
        value = field.text
        popup = Popup(title='Escribir', content=body, size_hint=(.97, .97))

        def edit(char):
            nonlocal value
            value = value[:-1] if char is None else value + char
            display.text = '•' * len(value) if field.password else value
        edit('')
        def fill(upper):
            keys.clear_widgets()
            letters = '0123456789' if numeric else '0123456789abcdefghijklmnopqrstuvwxyz-_.@'
            if field is getattr(self, 'ipv6_invite', None):
                letters = '0123456789abcdef:@'
            for char in (letters.upper() if upper else letters):
                key = self.button(keys, char, lambda c=char: edit(c))
                key.size_hint_y = 1
        fill(False)
        row = self.hill_row(body)
        if not numeric:
            def shift():
                fill(toggle.text == 'ABC')
                toggle.text = 'abc' if toggle.text == 'ABC' else 'ABC'
            toggle = self.button(row, 'ABC', shift)
            self.button(row, 'Espacio', lambda: edit(' '))
        self.button(row, 'Borrar', lambda: edit(None))
        def done():
            field.text = value
            popup.dismiss(animation=False)
        self.button(row, 'Listo', done)
        self.button(row, 'Cancelar', lambda: popup.dismiss(animation=False))
        popup.open(animation=False)

    def hill_guest_ticket(self, event):
        from appdata import DATA_DIR
        from koth_client import MembershipStore
        return MembershipStore(DATA_DIR / 'mobile-koth-guest.json').stored_ticket(self.koth_url, event['id'])

    def hill_player(self):
        account = self.account.account if self.discord_verified else {}
        account = account or {}
        body = BoxLayout(orientation='vertical', spacing=dp(6))
        popup = Popup(title='Nombre del jugador', content=body, size_hint=(.94, None), height=dp(244))
        field = self.hill_input(body, default=account.get('nick') or account.get('username') or '')
        from kivy.uix.switch import Switch
        options = self.hill_row(body)
        self.label_in(options, 'Permitir espectadores', 15, 48)
        spectators = Switch(active=True)
        options.add_widget(spectators)
        row = self.hill_row(body)
        context = self.hill_context()
        def submit():
            if not field.text.strip():
                popup.title = 'Escribe un nombre para entrar'
                return
            popup.dismiss(animation=False)
            if context == self.hill_context():
                self.join_koth(player=field.text.strip(), spectators=spectators.active)
        self.button(row, 'Cancelar', lambda: popup.dismiss(animation=False))
        self.button(row, 'Entrar', submit)
        popup.open(animation=False)

    def hill_code(self):
        body = BoxLayout(orientation='vertical')
        popup = Popup(title='Código personal KOTH', content=body, size_hint=(.94, None), height=dp(190))
        field = self.hill_input(body, secret=True)
        row = self.hill_row(body)
        def connect():
            if field.text.strip():
                popup.dismiss(animation=False)
                self.join_koth(code=field.text.strip())
            else:
                popup.title = 'Escribe el código del evento'
        self.button(row, 'Cancelar', lambda: popup.dismiss(animation=False))
        self.button(row, 'Conectar', connect)
        popup.open(animation=False)
