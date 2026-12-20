"""Launcher presence and private free-battle invitations."""
import tkinter as tk
from tkinter import ttk

from discord_auth import api_call
from i18n import tr
from koth_client import DEFAULT_URL
from launcher_menu import OptionsMenu
from launcher_theme import ACCENT, BG, BORDER, GREEN, MUTED, PANEL, TEXT

STATES = ("active", "playing", "offline")


def request(session, action, **fields):
    return api_call(DEFAULT_URL, "POST", "/api/netplay/social/", dict(action=action, **fields),
                    extra_headers={"X-Netplay-Session": session}, follow_redirects=False, timeout=8)


class PlayerMenu(OptionsMenu):
    def __init__(self, panel, player=None, incoming=None):
        self.panel, self.player, self.incoming = panel, player, incoming
        self.pending = None
        self.sending = False
        super().__init__(panel.app)
        self.title.configure(wraplength=380)

    def main(self, index=0):
        if self.incoming:
            invite = self.incoming
            self.page(tr("social.invite", name=invite["name"], game=invite["game"]), [
                (tr("controls.accept"), lambda: self.answer("accept")),
                (tr("social.reject"), lambda: self.answer("reject")),
            ], 1, lambda: self.answer("reject"))
            return
        actions = [(tr("social.view"), self.view)]
        if self.player["status"] == "active":
            actions.append((tr("social.challenge"), self.games))
        actions.append((tr("controls.back"), self.close))
        self.page(self.player["name"], actions, index, self.close)

    def games(self):
        self.page(tr("social.game"), [(game, lambda g=game: self.send(g)) for game in ("UN5", "UN6")]
                  + [(tr("controls.back"), self.main)], 0, self.main)

    def message(self, key):
        self.pending = self.incoming = None
        self.page(tr(key), [(tr("controls.back"), self.close)], 0, self.close)

    def run(self, action, success, **fields):
        if self.sending:
            return
        self.sending = True
        self.title.configure(text=tr("social.loading"))
        session = self.app.backend.session

        def done(data, error):
            self.sending = False
            if self.app.backend.session != session:
                self.close()
            elif error:
                self.message("social." + error if error in ("busy", "wait", "expired", "unavailable") else "social.error")
            else:
                success(data)

        self.app._window_task(self, lambda: request(session, action, **fields), done)

    def view(self):
        def show(data):
            self.close()
            self.app.open_account(public=data)
        self.run("profile", show, target=self.player["id"])

    def send(self, game):
        def waiting(data):
            self.pending = data["id"]
            self.page(tr("social.waiting", name=self.player["name"], game=game),
                      [(tr("options.cancel"), self.cancel)], 0, self.cancel)
        self.run("send", waiting, target=self.player["id"], game=game)

    def cancel(self):
        self.run("cancel", lambda _: self.close(), challenge=self.pending)

    def answer(self, action):
        def finish(data):
            self.close()
            if action == "accept":
                self.app._start_challenge(data, "guest")
        self.run(action, finish, challenge=self.incoming["id"])

    def update_invite(self, data, sent_id):
        if self.sending:
            return
        if self.player and not self.pending:
            current = self.panel.players.get(str(self.player["id"]))
            if current and current["status"] != self.player["status"]:
                self.player = current
                self.main()
            return
        if self.incoming and (data.get("incoming") or {}).get("id") != self.incoming["id"]:
            self.message("social.expired")
        elif self.pending and self.pending == sent_id:
            reply = data.get("outgoing")
            if not reply:
                self.message("social.expired")
            elif reply["state"] == "accepted":
                self.close()
                self.app._start_challenge(reply, "host")
            elif reply["state"] != "pending":
                self.message("social.rejected")

    def navigate(self, key):
        if not self.sending:
            super().navigate("back" if key == "options" else key)


class PlayerPanel(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=2)
        self.app = app
        self.session = None
        self.focused = False
        self.players = {}
        self.job = None
        self.title = tk.Label(self, bg=PANEL, fg=TEXT, anchor="w", font=("Segoe UI", 11, "bold"))
        self.title.pack(fill="x", padx=12, pady=10)
        self.status = tk.Label(self, text=tr("social.loading"), bg=PANEL, fg=MUTED, wraplength=260)
        self.status.pack(side="bottom", pady=8)
        ttk.Style(self).configure("Players.Treeview", rowheight=32, background=BG, fieldbackground=BG)
        self.tree = ttk.Treeview(self, show="tree", selectmode="browse", style="Players.Treeview",
                                 columns=("state",), takefocus=False)
        self.tree.column("#0", width=175, minwidth=100)
        self.tree.column("state", width=110, anchor="e", stretch=False)
        scroll = ttk.Scrollbar(self, command=self.tree.yview)
        scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(fill="both", expand=True)
        for state, color in zip(STATES, (GREEN, ACCENT, MUTED)):
            self.tree.tag_configure(state, foreground=color)
        self.tree.bind("<ButtonRelease-1>", self.click)
        self.bind("<Destroy>", self.stop, add="+")

    def stop(self, event):
        if event.widget is self and self.job is not None:
            self.after_cancel(self.job)
            self.job = None

    def sync(self):
        session = self.app.social_session
        if not session or session != self.app.backend.session:
            session = None
        if session != self.session:
            self.session = session
            self.synced_equipment = {}
            self.render([])
            self.leave()
            if self.job is not None:
                self.after_cancel(self.job)
                self.job = None
            if session:
                self.poll()
        app = self.app
        battle = (app.play_view_open and app.session_view.winfo_manager()
                  and app.section.get() == "casual" and app.battle_step != "rooms")
        visible = bool(session and (app._home_nav.winfo_manager() or battle))
        app._controls.show(app._controls.layout, social=visible)
        if visible:
            if self.players and not self.focused:
                self.status.configure(text=self.entry_hint())
            self.place(relx=1, x=-22, y=12, anchor="ne", width=324, relheight=.82)
            self.lift()
        else:
            self.leave()
            self.place_forget()

    def poll(self):
        self.job = None
        session, app = self.session, self.app
        if not session or session != app.backend.session:
            return
        menu = app._options
        sent = menu.pending if isinstance(menu, PlayerMenu) else None
        playing = bool(app.backend.running or app._after_sync or app._after_allow or app._boot_cancel or app._koth_pending)
        def done(data, error):
            if session != self.session or session != app.backend.session:
                return
            self.job = self.after(12000 if error else 5000, self.poll)
            if error:
                self.render([])
                self.status.configure(text=tr("social.error"))
                return
            self.synced_equipment.update(changes)
            self.render(data["players"])
            if isinstance(app._options, PlayerMenu):
                app._options.update_invite(data, sent)
            elif (data.get("incoming") and not app._options and not app._ninja and not app.dialog
                  and not app._other_grab() and not app.backend.running and not app._after_sync
                  and not app._after_allow and not app._boot_cancel and not app._koth_pending):
                app._options = PlayerMenu(self, incoming=data["incoming"])
        # A fresh installation with empty settings must not erase another device's profile.
        changes = {}
        for kind in ("background", "character"):
            raw = app.v[kind + "_id"].get()
            selected = int(raw) if raw.isascii() and raw.isdecimal() and len(raw) < 19 else None
            if self.synced_equipment.get(kind) != selected:
                changes[kind] = selected
        fields = {"playing": playing, **changes}
        if sent:
            fields["challenge"] = sent
        app._window_task(self, lambda: request(session, "poll", **fields), done)

    def render(self, rows):
        count = sum(row["status"] != "offline" for row in rows)
        self.title.configure(text=tr("social.players", count=count, total=len(rows)))
        self.status.configure(text=(tr("social.left") if self.focused else self.entry_hint()) if rows else tr("social.empty"))
        players = {str(row["id"]): row for row in sorted(rows, key=lambda p: STATES.index(p["status"]))}
        if self.players == players:
            return
        selected = self.tree.focus()
        self.players = players
        self.tree.delete(*self.tree.get_children())
        for key, row in players.items():
            state = row["status"]
            self.tree.insert("", "end", iid=key, text=row["name"], tags=(state,),
                             values=(tr("social."+state) + "  ",))
        if players:
            self.point(selected if selected in players else next(iter(players)))
        else:
            self.leave()

    def point(self, key):
        self.tree.focus(key)
        if self.focused:
            self.tree.selection_set(key)
            self.tree.see(key)

    def entry_hint(self):
        if self.app.play_view_open and self.app.battle_step != "connection":
            return tr("controls.social")
        return tr("social.right")

    def leave(self):
        self.focused = False
        self.configure(highlightbackground=BORDER)
        self.tree.selection_remove(*self.tree.selection())
        if self.players:
            self.status.configure(text=self.entry_hint())

    def click(self, event):
        key = self.tree.identify_row(event.y)
        if key in self.players:
            self.point(key)
            self.navigate("accept")
        return "break"

    def navigate(self, key):
        if not self.players:
            return
        if key in ("left", "back"):
            self.leave()
            self.app.focus_set()
            return
        self.app.focus_set()
        self.focused = True
        self.configure(highlightbackground=ACCENT)
        self.status.configure(text=tr("social.left"))
        ids = list(self.players)
        current = self.tree.focus() or ids[0]
        if key in ("down", "up"):
            current = ids[(ids.index(current) + (1 if key == "down" else -1)) % len(ids)]
        self.point(current)
        if key == "accept" and not self.app._options:
            self.app._options = PlayerMenu(self, self.players[current])
