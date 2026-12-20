"""KOTH event browser and live score board for the Tk launcher."""
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from appdata import DATA_DIR
from discord_auth import AccountError
from i18n import tr
from koth_client import DEFAULT_URL, KOTH_STATES, MembershipStore, get_event, leave_casual, list_events, management_access, management_command
from launcher_theme import ACCENT, ACCENT_HI, BG, ON_ACCENT, BORDER, DIM, GREEN, MUTED, PANEL, RED, TEXT, PillButton, RoundFrame


class KothMenu(tk.Frame):
    """Accordion for categories, games and event actions."""
    def __init__(self, parent, app):
        super().__init__(parent, bg=PANEL)
        self.app = app
        self.game = app.v["pvp_game"].get().lower()
        self.category = app.koth_category
        self.step = "category"
        self.cursor = self.category.get()
        self.intent = "search"
        self.buttons = {}
        self.details = tk.Frame(self, bg=PANEL)
        self.actions = tk.Frame(self.details, bg=PANEL)
        for key, label in (("casual", "nav.casual"), ("official", "koth.official")):
            self._button(self, key, tr(label)).pack(fill="x", pady=1)
        app._label(self.details, tr("koth.game"))
        for game in ("un5", "un6"):
            self._button(self.details, game, game.upper()).pack(fill="x", pady=1)
        for key, label in (("create", "koth.casual_new"), ("search", "koth.search"),
                           ("watch", "koth.watch"), ("code", "koth.manual")):
            self._button(self.actions, key, tr(label))
        self.back = tk.Button(self, command=lambda: self.navigate("back"), anchor="w", bg=BORDER,
                              fg=TEXT, font=("Segoe UI", 10, "bold"), cursor="hand2", bd=0,
                              activebackground=ACCENT, activeforeground=ON_ACCENT, padx=12, pady=6)
        self.boot = app._boot_row(self.actions)
        self.render()

    def _button(self, parent, key, text):
        button = tk.Button(parent, text=text, anchor="w", compound="left", image=self.app._spacer,
                           font=("Segoe UI", 10, "bold"), bg=BORDER, fg=TEXT, padx=8, pady=4,
                           activebackground=ACCENT, activeforeground=ON_ACCENT, cursor="hand2",
                           bd=0, highlightthickness=0, command=lambda: self.choose(key))
        self.buttons[key] = button
        return button

    def options(self):
        if self.step == "category":
            return ("casual", "official")
        if self.step == "game":
            return ("un5", "un6")
        return (("create",) if self.category.get() == "casual" else ()) + ("search", "watch", "code")

    def render(self):
        category = self.category.get()
        self.details.pack_forget()
        if self.step == "events":
            for key in ("casual", "official"):
                self.buttons[key].pack_forget()
            label = tr("nav.casual" if category == "casual" else "koth.official")
            self.back.configure(text=f"◂   {tr('mode.back')}   ·   {label}   ·   {self.game.upper()}")
            self.back.pack(fill="x")
            return
        self.back.pack_forget()
        for key in ("casual", "official"):
            self.buttons[key].pack(fill="x", pady=1)
        if self.step != "category":
            self.details.pack(fill="x", after=self.buttons[category], pady=(0, 3))
        self.actions.pack_forget()
        if self.step == "action":
            self.actions.pack(fill="x", pady=(5, 0))
            for key in ("create", "search", "watch", "code"):
                self.buttons[key].pack_forget()
            for key in self.options():
                self.buttons[key].pack(fill="x", before=self.boot, pady=1)
        for key, button in self.buttons.items():
            button.configure(image=self.app._pointer if self.cursor == key else self.app._spacer)
            if key in ("casual", "official"):
                active = category == key and self.step != "category"
                label = tr("nav.casual" if key == "casual" else "koth.official")
                button.configure(text=("▾   " if active else "▸   ") + label,
                                 bg=ACCENT if active else BORDER, fg=ON_ACCENT if active else TEXT)
            elif key in ("un5", "un6"):
                button.configure(bg=BG, fg=ACCENT_HI if key == self.game and self.step != "game" else TEXT)
        if self.cursor in self.buttons:
            self.app._reveal_match_button(self.buttons[self.cursor])

    def change(self, step, cursor):
        self.step, self.cursor = step, cursor
        self.render()
        self.app._sync_mode()
        self.app.match_card.after(40, self.app.match_card.refresh)

    def choose(self, key):
        if self.app.koth_panel._connected():
            return
        if key in ("casual", "official"):
            collapse = key == self.category.get() and self.step != "category"
            self.category.set(key)
            self.change("category" if collapse else "game", key if collapse else self.game)
        elif key in ("un5", "un6"):
            self.game = key
            self.change("action", "search")
        elif key == "create":
            self.app.koth_panel._create_casual()
        elif key == "code":
            self.app.hill()
        else:
            self.intent = key
            self.change("events", None)
            self.app.koth_panel.tree.after_idle(self.app.koth_panel.tree.focus_set)

    def navigate(self, key):
        if self.app.koth_panel._connected():
            return
        if key in ("left", "back"):
            if self.step == "category":
                self.app._close_play()
            else:
                self.change(*{"events": ("action", self.intent), "action": ("game", self.game),
                              "game": ("category", self.category.get())}[self.step])
        elif self.step == "events":
            if key in ("up", "down"):
                self.app.koth_panel.select_row(1 if key == "down" else -1)
            elif key == "accept" and self.app.koth_panel.selected_event():
                if self.intent == "watch":
                    self.app.watch_hill()
                else:
                    self.app.start()
        elif key in ("up", "down"):
            options = self.options()
            self.cursor = options[(options.index(self.cursor) + (1 if key == "down" else -1)) % len(options)]
            self.render()
        elif key == "accept" or (key == "right" and self.cursor not in ("create", "code")):
            self.buttons[self.cursor].invoke()


class KothPanel(RoundFrame):
    def __init__(self, parent, app, sidebar):
        super().__init__(parent, radius=20, padx=16, pady=14, grow=True)
        self.app, self.events = app, {}
        ttk.Style(self).configure('Koth.Treeview', rowheight=30)
        self.loaded_url, self.last_event = None, None
        self.events_error = ''
        self.busy, self.next_poll = False, 0
        self.admin_busy = False
        self.leave_busy = False
        self.admin_access = {}
        self.access_key = None
        self.next_access_poll = 0
        inner = self.inner
        self.title = tk.Label(inner, text=tr('koth.events'), bg=PANEL, fg=TEXT, image=app._pointer, compound='left',
                              font=('Segoe UI', 14, 'bold'), anchor='w')
        self.title.pack(fill='x')
        self.status = tk.Label(inner, text='', bg=PANEL, fg=MUTED, anchor='w', wraplength=620,
                               justify='left', font=('Segoe UI', 9))
        self.status.pack(fill='x', pady=(2, 8))
        actions = tk.Frame(sidebar, bg=PANEL)
        actions.pack(fill='x', pady=(10, 0))
        for column in range(2):
            actions.columnconfigure(column, weight=1, uniform='actions')
        self.admin_button = PillButton(actions, text=tr('koth.manage'), command=self._admin_menu, style='Small.TButton')
        self.admin_button.grid(row=0, column=0, sticky='ew', padx=(0, 4))
        self.leave_button = PillButton(actions, text=tr('koth.leave'), command=self._leave_event, style='Small.TButton')
        self.leave_button.grid(row=0, column=1, sticky='ew', padx=(4, 0))
        self.leave_button.grid_remove()
        self.admin_menu = tk.Menu(self.admin_button, tearoff=False)
        self.watch_button = PillButton(actions, text=tr('koth.watch'), command=app.watch_hill, style='Small.TButton')
        self.watch_button.grid(row=1, column=0, sticky='ew', padx=(0, 4), pady=(6, 0))
        self.refresh_button = PillButton(actions, text=tr('koth.refresh'), command=self.refresh, style='Small.TButton')
        self.refresh_button.grid(row=1, column=1, sticky='ew', padx=(4, 0), pady=(6, 0))

        self.events_frame = tk.Frame(inner, bg=PANEL)
        self.events_frame.pack(fill='both', expand=True)
        scrollbar = ttk.Scrollbar(self.events_frame, orient='vertical')
        self.tree = ttk.Treeview(self.events_frame, columns=('game', 'state', 'players', 'goal', 'prize'),
                                 displaycolumns=('game', 'state', 'players', 'goal'), style='Koth.Treeview',
                                 show='tree headings', selectmode='browse', height=7,
                                 yscrollcommand=scrollbar.set)
        self.tree.heading('#0', text=tr('koth.event'))
        self.tree.column('#0', width=240, minwidth=140)
        for key, label, width in [('game', 'koth.game', 64), ('state', 'koth.state', 110), ('players', 'koth.players', 85),
                                  ('goal', 'koth.goal', 75), ('prize', 'koth.prize', 110)]:
            self.tree.heading(key, text=tr(label))
            self.tree.column(key, width=width, minwidth=60, stretch=False)
        scrollbar.configure(command=self.tree.yview)
        scrollbar.pack(side='right', fill='y')
        self.tree.pack(fill='both', expand=True)
        self.list_background = app._tree_preview(self.tree)

        def scrolled(first, last):
            scrollbar.set(first, last)
            app._sync_tree_preview(self.list_background, self.tree)

        self.tree.configure(yscrollcommand=scrolled)
        self.tree.bind('<<TreeviewSelect>>', self._select)
        self.tree.bind('<Double-1>', lambda event: app.koth_menu.navigate("accept"))

        self.preview = tk.Label(inner, text=tr('koth.pick'), bg=PANEL, fg=MUTED, anchor='w',
                                wraplength=620, justify='left', font=('Segoe UI', 9))
        self.preview.pack(fill='x', pady=(8, 0))
        self.board = tk.Frame(inner, bg=PANEL)
        tk.Label(self.board, text=tr('koth.current'), bg=PANEL, fg=TEXT,
                 font=('Segoe UI', 10, 'bold'), anchor='w').pack(fill='x', pady=(0, 8))
        cards = self.cards = tk.Frame(inner, bg=PANEL)
        self.names, self.points = [], []
        for index, title in enumerate(('koth.king', 'koth.challenger', 'koth.next')):
            cards.columnconfigure(index, weight=1, uniform='players')
            card = tk.Frame(cards, bg='#111b29', highlightbackground=ACCENT if index == 2 else BORDER,
                             highlightthickness=1, padx=10, pady=10)
            card.grid(row=0, column=index, sticky='nsew', padx=(0 if index == 0 else 6, 0))
            tk.Label(card, text=tr(title), bg='#111b29', fg=GREEN if index == 2 else MUTED,
                     font=('Segoe UI', 9, 'bold')).pack(anchor='w')
            name = tk.Label(card, text='—', bg='#111b29', fg=TEXT, font=('Segoe UI', 12, 'bold'),
                            wraplength=160, anchor='w', justify='left')
            name.pack(fill='x', pady=(8, 4))
            points = tk.Label(card, text='—', bg='#111b29', fg=GREEN, font=('Segoe UI', 23, 'bold'), anchor='w')
            points.pack(fill='x')
            self.names.append(name)
            self.points.append(points)
        self.goal = tk.Label(self.board, text='', bg=PANEL, fg=MUTED, anchor='w')
        self.goal.pack(fill='x', pady=(0, 8))
        tk.Label(self.board, text=tr('koth.queue'), bg=PANEL, fg=TEXT,
                 font=('Segoe UI', 10, 'bold'), anchor='w').pack(fill='x', pady=(0, 5))
        wrap = tk.Frame(self.board, bg=PANEL)
        wrap.pack(fill='both', expand=True)
        scroll = ttk.Scrollbar(wrap, orient='vertical')
        self.queue = ttk.Treeview(wrap, columns=('points', 'turn'), show='tree headings', style='Koth.Treeview',
                                  selectmode='none', height=4, yscrollcommand=scroll.set)
        self.queue.heading('#0', text=tr('koth.player'))
        self.queue.column('#0', width=270, minwidth=160)
        for key, label, width in [('points', 'koth.points', 80), ('turn', 'koth.turn', 160)]:
            self.queue.heading(key, text=tr(label))
            self.queue.column(key, width=width, minwidth=65, stretch=False)
        scroll.configure(command=self.queue.yview)
        scroll.pack(side='right', fill='y')
        self.queue.pack(fill='both', expand=True)
        self.display(getattr(app, 'koth_live_event', None))

    def selected_event(self):
        if self.loaded_url != self.app.v['hill_url'].get().strip():
            return None
        selected = self.tree.selection()
        return self.events.get(selected[0]) if selected else None

    def _admin_menu(self):
        if not self.app.backend.session:
            return messagebox.showinfo(tr('koth.manage'), tr('koth.casual_login'), parent=self)
        menu = self.admin_menu
        menu.delete(0, 'end')
        connected = self._connected()
        if not connected and self.app.koth_category.get() == 'casual':
            menu.add_command(label=tr('koth.casual_new'), command=self._create_casual)
        event = self.app.koth_live_event if connected else self.selected_event()
        if self._can_manage(event) and event['status'] != 'finished':
            if event['status'] == 'draft':
                menu.add_command(label=tr('koth.casual_start'),
                                 command=lambda: self._event_action(event, 'start'))
            if event.get('casual'):
                menu.add_command(label=tr('koth.casual_finish'),
                                 command=lambda: self._event_action(event, 'finish'))
        if menu.index('end') is not None:
            menu.tk_popup(self.admin_button.winfo_rootx(),
                          self.admin_button.winfo_rooty() + self.admin_button.winfo_height())

    def _create_casual(self):
        if self._connected() or self.admin_busy or self.app.koth_category.get() != 'casual':
            return
        if not self.app.backend.session:
            return messagebox.showinfo(tr('koth.manage'), tr('koth.casual_login'), parent=self)
        title = tr('koth.casual_new')
        dialog = tk.Toplevel(self, bg=PANEL, padx=20, pady=16)
        dialog.title(title)
        dialog.transient(self.winfo_toplevel())

        def field(label, widget, **options):
            tk.Label(dialog, text=tr(label), bg=PANEL, fg=TEXT).pack(anchor='w', pady=(6, 3))
            control = widget(dialog, **options)
            control.pack(fill='x')
            return control

        name = field('koth.event', ttk.Entry, width=40)
        points = field('koth.casual_points', ttk.Spinbox, from_=1, to=1000)
        points.set('5')
        capacity = field('koth.casual_capacity', ttk.Spinbox, from_=2, to=100)
        capacity.set('8')
        game = field('koth.game', ttk.Combobox, values=(self.app.koth_menu.game.upper(),), state='readonly')
        game.set(self.app.koth_menu.game.upper())
        state = field('koth.match_state', ttk.Combobox, state='readonly')
        labels = {}

        def update_states(_event=None):
            labels.clear()
            for key, (supported_game, _) in KOTH_STATES.items():
                if supported_game == game.get().lower():
                    labels[tr('zt.state_standard')] = key
            state.configure(values=tuple(labels))
            state.current(0)

        game.bind('<<ComboboxSelected>>', update_states)
        update_states()

        def submit():
            event_name = name.get().strip()
            try:
                goal, slots = int(points.get()), int(capacity.get())
                if not 1 <= len(event_name) <= 150 or not 1 <= goal <= 1000 or not 2 <= slots <= 100:
                    raise ValueError
            except ValueError:
                return messagebox.showerror(title, tr('koth.invalid_event'), parent=dialog)
            url = self.app.v['hill_url'].get().strip()
            self._submit_management(url, {'name': event_name, 'target_points': goal,
                                         'max_participants': slots, 'match_state': labels[state.get()]})
            dialog.destroy()

        PillButton(dialog, text=title, command=submit).pack(fill='x', pady=(12, 0))
        dialog.grab_set()
        name.focus_set()

    def _event_action(self, event, action):
        url = self.app.v['hill_url'].get().strip()
        body = {'action': action, 'version': event['version']}
        prompt = tr('koth.casual_' + action)
        if messagebox.askokcancel(event['name'], prompt, parent=self):
            self._submit_management(url, body, event)

    def _leave_target(self):
        app = self.app
        connected = self._connected()
        event = app.koth_live_event if connected else self.selected_event()
        if (not event or not event.get('casual') or event['status'] == 'finished'
                or app._koth_pending or (connected and app.koth_observing)):
            return None
        url = app.v['hill_url'].get().strip()
        session = app.backend.session
        ticket = app.koth_live_ticket if connected else ''
        if not session and not ticket:
            ticket = MembershipStore(DATA_DIR / 'koth-memberships.json').stored_ticket(url, event['id'])
        return (event, url, session, ticket) if session or ticket else None

    def _update_leave(self):
        if self._leave_target():
            self.leave_button.grid()
            self.leave_button.configure(state='disabled' if self.leave_busy else 'normal')
        else:
            self.leave_button.grid_remove()

    def _leave_event(self):
        target = self._leave_target()
        if self.leave_busy or target is None:
            return
        event, url, session, ticket = target
        if not messagebox.askokcancel(event['name'], tr('koth.leave_confirm'), parent=self):
            return
        proc = self.app.backend.proc if self._connected() else None
        self.leave_busy = True
        self._update_leave()

        def finished(result, error):
            self.leave_busy = False
            app = self.app
            if error is None and proc is not None and app.backend.proc is proc:
                app.koth_live_event = result
                app.stop()
            if not self.winfo_exists():
                return
            if error is not None:
                messagebox.showerror(tr('koth.leave'), error, parent=self)
            elif url == app.v['hill_url'].get().strip():
                self.events[str(event['id'])] = result
                self.render_events()
                self.display(app.koth_live_event)
                self.refresh()
            self._update_leave()

        self.app._window_task(self.app, lambda: leave_casual(url, event['id'], session, ticket), finished)

    def _submit_management(self, url, body, event=None):
        if self.admin_busy:
            return
        session = self.app.backend.session
        event_id = event['id'] if event else None
        self.admin_busy = True
        self.admin_button.configure(state='disabled')

        def work():
            try:
                result = management_command(url, session, body, event)
                error = ''
            except (AccountError, ValueError) as exc:
                result, error = None, str(exc)
            self.app.backend.q.put(('koth_management', self, url, event_id, result, error))

        threading.Thread(target=work, daemon=True).start()

    def management_updated(self, url, event_id, result, error):
        self.admin_busy = False
        self.admin_button.configure(state='normal')
        event = self.app.koth_live_event if self._connected() else self.selected_event()
        self._update_player_cards(event)
        if error:
            messagebox.showerror(tr('koth.manage'), error, parent=self)
        elif event_id is None and url == self.app.v['hill_url'].get().strip() and not self._connected():
            self.app.koth_category.set('casual')
            state = KOTH_STATES.get(result.get('match_state'))
            if state:
                self.app.koth_menu.game = state[0]
            self.tree.selection_remove(*self.tree.selection())
            self.app.v['hill_event_id'].set(str(result['id']))
            if self.app.play_view_open and self.app.section.get() == 'koth':
                self.app.koth_menu.choose("search")
            self.next_access_poll = 0
        self.refresh()

    def _select(self, event=None):
        selected = self.selected_event()
        if selected:
            self.app.v['hill_event_id'].set(str(selected['id']))
            self.app.koth_hint.configure(text=selected['name'])
            players = selected.get('current_match') or {}
            names = ' vs '.join(players[slot]['name'] for slot in ('player1', 'player2') if players.get(slot))
            self.preview.configure(text=names or selected['name'])
        if not self._connected():
            if not selected:
                self.app.koth_hint.configure(text=tr('koth.pick'))
                self.preview.configure(text=tr('koth.pick'))
            self._update_player_cards(selected)
        self._update_leave()

    def _can_manage(self, event):
        if not event or self.access_key != (self.app.v['hill_url'].get().strip(), self.app.backend.session):
            return False
        if event.get('casual'):
            return event['id'] in self.admin_access.get('casual_ids', ())
        return self.admin_access.get('official') is True

    def _poll_management_access(self, url):
        session = self.app.backend.session
        key = (url, session)
        if key != self.access_key:
            self.access_key, self.admin_access, self.next_access_poll = key, {}, 0
        if not session or time.monotonic() < self.next_access_poll:
            return
        self.next_access_poll = time.monotonic() + 30

        def work():
            try:
                access = management_access(url, session)
            except (AccountError, ValueError):
                access = {}
            self.app.backend.q.put(('koth_access', self, key, access))

        threading.Thread(target=work, daemon=True).start()

    def update_management_access(self, key, access):
        if key == self.access_key == (self.app.v['hill_url'].get().strip(), self.app.backend.session):
            self.admin_access = access
            event = self.app.koth_live_event if self._connected() else self.selected_event()
            self._update_player_cards(event)

    def _update_player_cards(self, event):
        connected = self._connected()
        match = (event or {}).get('current_match') or {}
        show_preview = bool(self._can_manage(event) and event['status'] == 'running'
                          and match.get('player1') and match.get('player2'))
        if connected:
            self.cards.pack(in_=self.board, before=self.goal, fill='x', pady=(0, 10))
        elif show_preview:
            self.cards.pack(in_=self.inner, after=self.preview, fill='x', pady=(8, 0))
        else:
            self.cards.pack_forget()
        players = [match.get('player1'), match.get('player2'), (event or {}).get('next_player')]
        if event and event['status'] == 'finished':
            players = [event.get('champion'), None, None]
        for index, player in enumerate(players):
            self.names[index].configure(text=player['name'] if player else '—')
            self.points[index].configure(text=str(player['points']) if player else '—')

    def refresh(self):
        self.next_poll = 0
        self.tick()

    def tick(self):
        if self.busy or time.monotonic() < self.next_poll:
            return
        url = DEFAULT_URL
        self._poll_management_access(url)
        self.busy, self.next_poll = True, time.monotonic()+3
        live = getattr(self.app, 'koth_live_event', None)
        live_id = live.get('id') if live else None

        def work():
            try:
                events = list_events(url)
                detail = next((event for event in events if event['id'] == live_id), None)
                if live_id and detail is None:
                    detail = get_event(url, live_id)
                result = (events, detail, '')
            except Exception as error:
                result = ([], None, str(error))
            self.app.backend.q.put(('koth_events', self, url, *result))

        threading.Thread(target=work, daemon=True).start()

    def update_events(self, url, events, detail, error):
        self.busy = False
        if url != self.app.v['hill_url'].get().strip():
            self.next_poll = 0
            return
        self.events_error = error
        if error:
            self.status.configure(text=error, fg=RED)
            return
        self.events = {str(event['id']): event for event in events}
        self.loaded_url = url
        if detail:
            self.app.koth_live_event = detail
        self.display(detail or getattr(self.app, 'koth_live_event', None))
        self.render_events()

    def render_events(self):
        casual = self.app.koth_category.get() == 'casual'
        columns = ('game', 'state', 'players', 'goal')
        self.tree.configure(displaycolumns=columns if casual else (*columns, 'prize'))
        selected_game = self.app.koth_menu.game
        events = {key: event for key, event in self.events.items()
                  if bool(event.get('casual')) == casual
                  and KOTH_STATES.get(event.get('match_state'), (None,))[0] == selected_game}
        wanted = self.app.v['hill_event_id'].get()
        old_ids = set(self.tree.get_children())
        for key in old_ids - events.keys():
            self.tree.delete(key)
        for index, (key, event) in enumerate(events.items()):
            match = KOTH_STATES.get(event.get('match_state'))
            game = match[0].upper() if match else '—'
            values = (game, tr('koth.'+event['status']), f"{len(event['queue'])}/{event['max_participants']}",
                      event['target_points'], event.get('prize_points') or '—')
            if key in old_ids:
                self.tree.item(key, text=event['name'], values=values)
            else:
                self.tree.insert('', 'end', iid=key, text=event['name'], values=values)
            self.tree.move(key, '', index)
        if not self._connected():
            if self.app.koth_menu.intent == "watch":
                self.watch_button.grid_remove()
                action = tr("koth.watch")
            else:
                self.watch_button.grid()
                action = tr("koth.join")
            self.title.configure(text=f"{tr('koth.events')} · {selected_game.upper()} · {action}")
            if events and not self.tree.selection():
                self.select_row(0, wanted)
            self.status.configure(text=self.events_error or tr('koth.event_count', n=len(events)),
                                  fg=RED if self.events_error else MUTED)
        self._select()
        self.app._sync_tree_preview(self.list_background, self.tree)

    def select_row(self, delta, wanted=None):
        rows = self.tree.get_children()
        if not rows:
            return
        selection = self.tree.selection()
        index = rows.index(selection[0]) + delta if selection else 0
        row = wanted if wanted in rows else rows[index % len(rows)]
        self.tree.selection_set(row)
        self.tree.focus(row)
        self.tree.see(row)

    def _connected(self):
        return (self.app.backend.running and self.app.backend.session_role == 'hill') or getattr(self.app, '_koth_pending', False)

    def display(self, event=None, role=None, reason=None):
        connected = self._connected()
        self._update_leave()
        if connected and role is None and reason is None:
            state = getattr(self.app, 'koth_live_state', {})
            if event and (state.get('event') or {}).get('id') == event['id']:
                role, reason = state.get('role'), state.get('reason')
        if connected:
            self.watch_button.grid_remove()
            self.refresh_button.grid_remove()
            self.events_frame.pack_forget()
            self.preview.pack_forget()
            self.board.pack(fill='both', expand=True)
        else:
            self.board.pack_forget()
            if self.app.koth_menu.intent != "watch":
                self.watch_button.grid()
            self.refresh_button.grid()
            self.events_frame.pack(fill='both', expand=True)
            self.preview.pack(fill='x', pady=(8, 0))
        self._update_player_cards(event if connected else self.selected_event())
        self.title.configure(text=event['name'] if connected and event else tr('koth.events'))
        if role is not None or reason:
            label = tr('koth.role.'+role) if role else tr('koth.waiting')
            self.status.configure(text=f'{label} · {reason}' if reason else label, fg=MUTED)
        elif connected and not event:
            self.status.configure(text=tr('koth.loading'), fg=MUTED)
        if not event:
            self.queue.delete(*self.queue.get_children())
            self.goal.configure(text='')
            self.last_event = None
            return
        if event == self.last_event:
            return
        self.last_event = event
        match = event.get('current_match') or {}
        if event['status'] == 'finished':
            self.status.configure(text=tr('koth.finished'), fg=GREEN)
        goal = tr('koth.target', n=event['target_points'])
        if not event.get('casual') and event.get('prize_points'):
            goal += ' · ' + tr('koth.prize_points', n=event['prize_points'])
        self.goal.configure(text=goal)
        for key in self.queue.get_children():
            self.queue.delete(key)
        for index, player in enumerate(event.get('queue', [])):
            turn = ('koth.finished' if event['status'] == 'finished' else
                    'koth.playing' if match and index < 2 else 'koth.next' if (match and index == 2) else 'koth.waiting')
            self.queue.insert('', 'end', text=f"{index+1}. {player['name']}",
                               values=(player['points'], tr(turn)))
