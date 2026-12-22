"""Launcher presence and private free-battle invitations."""
import base64
import io
import tkinter as tk
from tkinter import ttk, font
from time import monotonic

from PIL import Image, ImageDraw, ImageOps, ImageTk

from discord_auth import api_call
from i18n import tr
from koth_client import DEFAULT_URL
from launcher_account import ninja_request, player_avatar, village_symbols
from launcher_menu import OptionsMenu
from launcher_ranked import draw_badge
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
        if self.player["status"] == "active" and not self.app.ranked_queue.ticket:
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
        self.selected = None
        self.art = {}
        self.legacy_profiles = {}
        self.legacy_busy = False
        self.origin_images = {}
        self.origin_icons = None
        self.origin_retry = 0
        self.loading_origins = False
        self.pending = set()
        self.retry = {}
        self.tiles = {}
        self.row_height = 50
        self.name_font = font.Font(self, family="Segoe UI", size=-14, weight="bold")
        self.listing = tk.Canvas(self, bg=BG, highlightthickness=0, yscrollincrement=1)
        scroll = ttk.Scrollbar(self, command=self.listing.yview)
        scroll.pack(side="right", fill="y")

        def scrolled(first, last):
            scroll.set(first, last)
            self.load_visible()

        self.listing.configure(yscrollcommand=scrolled)
        self.listing.pack(fill="both", expand=True)
        self.listing.bind("<ButtonRelease-1>", self.click)
        self.listing.bind("<Map>", lambda e: self.load_visible())
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.listing.bind(event, lambda e: self.listing.yview_scroll(
                -self.row_height if e.num == 4 or e.delta > 0 else self.row_height, "units"))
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
            self.legacy_profiles.clear()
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
            self.place(in_=app.session_view if battle else self.master, relx=1, x=-22,
                       y=12, anchor="ne", width=324, relheight=.82)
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
            invite = data.get("incoming")
            if invite:
                app.match_alert("challenge", invite["id"],
                                tr("social.invite", name=invite["name"], game=invite["game"]))
            if isinstance(app._options, PlayerMenu):
                app._options.update_invite(data, sent)
            elif (invite and not app.ranked_queue.ticket and not app.ranked_queue.prompt and not app._options and not app._ninja and not app.dialog
                  and not app._other_grab() and not app.backend.running and not app._after_sync
                  and not app._after_allow and not app._boot_cancel and not app._koth_pending):
                app._options = PlayerMenu(self, incoming=invite)
        # A fresh installation with empty settings must not erase another device's profile.
        changes = {}
        for kind in ("background", "character", "banner"):
            raw = app.v[kind + "_id"].get()
            selected = int(raw) if raw.isascii() and raw.isdecimal() and len(raw) < 19 else None
            if self.synced_equipment.get(kind) != selected:
                changes[kind] = selected
        fields = {"playing": playing, **changes}
        if sent:
            fields["challenge"] = sent
        app._window_task(self, lambda: request(session, "poll", **fields), done)

    def load_origins(self, rows):
        if (self.origin_icons is not None or self.loading_origins or not self.session
                or monotonic() < self.origin_retry or not any(row.get("country") for row in rows)):
            return
        session = self.session
        self.loading_origins = True

        def done(data, error):
            self.loading_origins = False
            if error or not data.get("icons"):
                self.origin_retry = monotonic() + 60
                return
            # The catalog contains public artwork shared by all profiles.
            self.origin_icons = data["icons"]
            self.draw_origins()

        self.app._window_task(self, lambda: ninja_request(session, edit=True), done)

    def draw_origins(self):
        self.listing.delete("origin")
        for index, row in enumerate(self.players.values()):
            custom = bool(row.get("banner"))
            right = 205 if custom else 295
            for kind, size in (("village", (40, 18) if custom else (70, 32)),
                               ("country", (18, 14) if custom else (28, 21))):
                code = row.get(kind)
                if kind == "country" and not code and row.get("flag_icon"):
                    code = row["flag_icon"]
                if not code:
                    continue
                key = (kind, code, size)
                if key not in self.origin_images:
                    data = village_symbols().get(code, {}).get("band") if kind == "village" else None
                    if kind == "country" and not row.get("country"):
                        data = row["flag_icon"]
                    data = data or (self.origin_icons or {}).get(code)
                    if not data:
                        continue
                    try:
                        with Image.open(io.BytesIO(base64.b64decode(data)), formats=("PNG",)) as source:
                            icon = source.convert("RGBA")
                            icon.thumbnail(size, Image.Resampling.LANCZOS)
                            self.origin_images[key] = ImageTk.PhotoImage(icon, master=self)
                    except (OSError, ValueError):
                        continue
                icon = self.origin_images[key]
                self.listing.create_image(right, index*self.row_height+(34 if custom else 25), anchor="e",
                                          image=icon, tags="origin")
                right -= icon.width() + 5

    def render(self, rows):
        rows = [{**self.legacy_profiles.get(str(row["id"]), {}), **row}
                if "avatar_url" not in row else row for row in rows]
        self.load_origins(rows)
        count = sum(row["status"] != "offline" for row in rows)
        self.title.configure(text=tr("social.players", count=count, total=len(rows)))
        self.status.configure(text=(tr("social.left") if self.focused else self.entry_hint()) if rows else tr("social.empty"))
        players = {str(row["id"]): row for row in sorted(rows, key=lambda p: STATES.index(p["status"]))}
        if self.players == players:
            self.load_visible()
            return
        self.players = players
        self.listing.delete("all")
        self.tiles.clear()
        self.rank_icons = {}
        colors = dict(active=GREEN, playing=ACCENT, offline=MUTED)
        for index, (key, row) in enumerate(players.items()):
            y = index * self.row_height
            self.listing.create_rectangle(2, y+2, 302, y+48, fill=PANEL, outline="")
            banner = row.get("banner")
            if banner:
                token = (banner["id"], banner["image_version"])
                tile = self.listing.create_image(2, y+3, anchor="nw", image=self.art.get(token, ""))
                self.tiles.setdefault(token, []).append((index, tile))
            name = row["name"]
            self.listing.create_oval(7, y+6, 45, y+44, fill=BORDER, outline=colors[row["status"]])
            self.listing.create_text(26, y+25, text=name[:1].upper(), fill=TEXT, font=self.name_font)
            if row.get("avatar_url"):
                token = ("avatar", row["avatar_url"])
                tile = self.listing.create_image(26, y+25, image=self.art.get(token, ""), tags="avatar")
                self.tiles.setdefault(token, []).append((index, tile))
            if "un6_badge" in row:
                rank = row["un6_badge"]
                try:
                    self.rank_icons[key] = draw_badge(self.listing, 41, y+36, 24, rank)
                except (OSError, KeyError, TypeError, IndexError):
                    pass
            limit = 236 - (75 if row.get("village") else 0) - (33 if row.get("country") or row.get("flag_icon") else 0)
            if banner:
                limit = 153
            if self.name_font.measure(name) > limit:
                name = name[:32]
                while name and self.name_font.measure(name + "…") > limit:
                    name = name[:-1]
                name += "…"
            self.listing.create_text(52, y+16, anchor="w", text=name, fill=TEXT, font=self.name_font)
            state = row["status"]
            self.listing.create_text(52, y+34, anchor="w", text=tr("social."+state),
                                     fill=colors[state], font=("Segoe UI", -12, "bold"))
        self.draw_origins()
        for cache in (self.art, self.retry):
            for token in cache.keys() - self.tiles.keys():
                del cache[token]
        self.listing.configure(scrollregion=(0, 0, 304, len(players)*self.row_height))
        if players:
            self.point(self.selected if self.selected in players else next(iter(players)))
        else:
            self.selected = None
            self.leave()
        self.load_visible()

    def load_visible(self):
        if not self.listing.winfo_ismapped() or not self.session:
            return
        top = self.listing.canvasy(0) // self.row_height
        bottom = top + self.listing.winfo_height() // self.row_height + 1
        if not self.legacy_busy:
            for index, (key, row) in enumerate(self.players.items()):
                if top <= index <= bottom and "avatar_url" not in row:
                    self.load_legacy_profile(key)
                    break
        for token, tiles in self.tiles.items():
            if len(self.pending) >= 3:
                break
            if token in self.art or token in self.pending or self.retry.get(token, 0) > monotonic():
                continue
            if any(top <= index <= bottom for index, _ in tiles):
                self.load_tile(token)

    def load_legacy_profile(self, key):
        """Older servers only include identity artwork in the individual profile."""
        self.legacy_busy = True
        session = self.session

        def done(data, error):
            self.legacy_busy = False
            if session != self.session or key not in self.players:
                return
            data = data or {}
            identity = dict(avatar_url=data.get("avatar_url", ""), village=data.get("village", ""))
            badges = data.get("badges") or []
            if len(badges) > 1:
                identity["flag_icon"] = badges[1].get("icon")
            self.legacy_profiles[key] = identity
            if error:
                self.after(60000, lambda: self.legacy_profiles.pop(key, None)
                           if self.legacy_profiles.get(key) is identity else None)
            self.render(list(self.players.values()))

        self.app._window_task(self, lambda: request(session, "profile", target=int(key)), done)

    def load_tile(self, token):
        self.pending.add(token)
        session = self.session

        def work():
            if token[0] == "avatar":
                with Image.open(io.BytesIO(player_avatar(token[1])), formats=("PNG",)) as source:
                    image = ImageOps.fit(source.convert("RGBA"), (36, 36), Image.Resampling.LANCZOS)
                mask = Image.new("L", (144, 144))
                ImageDraw.Draw(mask).ellipse((0, 0, 143, 143), fill=255)
                image.putalpha(mask.resize(image.size, Image.Resampling.LANCZOS))
                return image
            item = dict(id=token[0], image_version=token[1])
            image = self.app.store_thumbnail(item, session, "banners", profile=True)
            image = image.convert("RGBA").resize((300, 44), Image.Resampling.LANCZOS)
            shade = Image.new("RGBA", image.size, BG)
            gradient = Image.new("L", (300, 1))
            gradient.putdata([max(0, min(205, 315-x)) for x in range(300)])
            shade.putalpha(gradient.resize(image.size))
            return Image.alpha_composite(image, shade)

        def done(image, error):
            self.pending.discard(token)
            if session == self.session and token in self.tiles:
                if error:
                    self.retry[token] = monotonic() + 60
                else:
                    self.art[token] = ImageTk.PhotoImage(image, master=self)
                    for _, tile in self.tiles[token]:
                        self.listing.itemconfigure(tile, image=self.art[token])
            self.after_idle(self.load_visible)

        self.app._window_task(self, work, done)

    def point(self, key):
        self.selected = key
        self.listing.delete("cursor")
        if self.focused:
            y = list(self.players).index(key) * self.row_height
            self.listing.create_rectangle(2, y+2, 302, y+48, outline=ACCENT, width=2, tags="cursor")
            top = self.listing.canvasy(0)
            h = self.listing.winfo_height()
            if y < top or y+self.row_height > top+h:
                start = y if y < top else y+self.row_height-h
                self.listing.yview_moveto(start / (len(self.players)*self.row_height))

    def entry_hint(self):
        if self.app.play_view_open and self.app.battle_step != "connection":
            return tr("controls.social")
        return tr("social.right")

    def leave(self):
        self.focused = False
        self.configure(highlightbackground=BORDER)
        self.listing.delete("cursor")
        if self.players:
            self.status.configure(text=self.entry_hint())

    def click(self, event):
        index = int(self.listing.canvasy(event.y) // self.row_height)
        if 0 <= index < len(self.players):
            key = list(self.players)[index]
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
        current = self.selected or ids[0]
        if key in ("down", "up"):
            current = ids[(ids.index(current) + (1 if key == "down" else -1)) % len(ids)]
        self.point(current)
        if key == "accept" and not self.app._options:
            self.app._options = PlayerMenu(self, self.players[current])
