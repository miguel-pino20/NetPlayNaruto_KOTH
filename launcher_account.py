#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UN5 Netplay - janelas da conta (login com Discord e perfil). Usadas pelo launcher.py."""
from __future__ import annotations

import io
from collections import Counter
from threading import Event
import json
from functools import lru_cache
from pathlib import Path
import re
import time
import tkinter as tk
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from tkinter import messagebox, ttk
from urllib.request import HTTPSHandler, build_opener

from i18n import AUTO_LANG, LANGS, get_lang, tr
from discord_auth import fetch_avatar, AccountError, NoRedirect, api_call, ssl_context
from koth_client import DEFAULT_URL
from launcher_menu import ActionPrompt, SearchKeyboard
from launcher_theme import ACCENT, BG, BORDER, DIM, GREEN, PANEL, RED, TEXT, PillButton, RoundFrame, Segmented, Switch


class _AccountControls:
    def preferences(self):
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(fill="x", pady=(12, 0))
        tk.Label(row, text=tr("lang.label"), bg=PANEL, fg=TEXT).pack(side="left")
        codes = (AUTO_LANG, *LANGS)
        languages = ttk.Combobox(row, values=(tr("lang.auto"), *LANGS.values()), state="readonly", width=15)
        self.languages = languages
        languages.current(codes.index(self.app.v["lang"].get()))
        languages.pack(side="right")

        def change_language(_event):
            self.app.v["lang"].set(codes[languages.current()])
            self.app._change_lang()

        languages.bind("<<ComboboxSelected>>", change_language)
        self.background_switch()

    def background_switch(self):
        self.background = Switch(self.body, tr("pf.background"), self.app.v["show_background"],
                                 self.app._change_background)
        self.background.pack(anchor="w", pady=(6, 0))

    def button(self, parent, text, command, style="TButton"):
        b = PillButton(parent, text=text, command=command, style=style)
        self.buttons.append(b)
        return b

    def say(self, text, color=DIM):
        self.msg.configure(text=text, fg=color)

    def busy(self, on):
        for b in self.buttons:
            b.configure(state="disabled" if on else "normal")


class _Dialog(_AccountControls, tk.Toplevel):
    def __init__(self, app, title, width=380):
        super().__init__(app)
        self.app, self.buttons = app, []
        self.title(title)
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(app)
        card = RoundFrame(self, radius=20, padx=20, pady=18, minwidth=width)
        card.pack(fill="both", expand=True, padx=14, pady=14)
        self.card, self.body = card, card.inner
        self.msg = tk.Label(self.body, text="", bg=PANEL, fg=DIM, font=("Segoe UI", 9), wraplength=width - 50,
                            justify="left", anchor="w")
        app.dialog = self
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())

    def present(self):
        self.card.sync()
        self.update_idletasks()
        a = self.app
        x = a.winfo_x() + (a.winfo_width() - self.winfo_width()) // 2
        y = a.winfo_y() + (a.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def close(self):
        if self.app.dialog is self:
            self.app.dialog = None
        self.destroy()

    def on_result(self, op, ok, err):
        pass


class DiscordDialog(_Dialog):
    """Entrar com o Discord: abre o navegador e espera o servidor confirmar."""

    def __init__(self, app):
        super().__init__(app, tr("dlg.login_title"))
        tk.Label(self.body, text=tr("dc.title"), bg=PANEL, fg=TEXT, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        tk.Label(self.body, text=tr("dc.intro"), bg=PANEL, fg=DIM,
                 font=("Segoe UI", 8), wraplength=330, justify="left").pack(anchor="w", pady=(2, 10))
        self.msg.pack(fill="x", pady=(4, 0))
        self.go = self.button(self.body, tr("dc.continue"), self.submit, "Accent.TButton")
        self.go.pack(fill="x", pady=(12, 0))
        self.preferences()
        self.copy = PillButton(self.body, text=tr("dc.copy"), style="Small.TButton", command=self.copy_link)
        self.cursor = 0
        self.present()
        self.focus_set()
        self.navigate(None)
        for sym, key in (("Up", "up"), ("Down", "down"), ("Left", "left"), ("Right", "right"), ("Return", "accept")):
            for target in (self, self.languages):
                target.bind("<" + sym + ">", lambda e, k=key: self.navigate(k))
        self.languages.bind("<Escape>", lambda e: self.close() or "break")

    def navigate(self, key):
        controls = [self.go, self.languages, self.background]
        if self.copy.winfo_manager():
            controls.append(self.copy)
        if key == "back":
            self.close()
            return
        if key in ("up", "down"):
            self.cursor += 1 if key == "down" else -1
        self.cursor %= len(controls)
        target = controls[self.cursor]
        if target == self.languages and key in ("accept", "left", "right"):
            step = -1 if key == "left" else 1
            target.current((target.current() + step) % len(target["values"]))
            target.event_generate("<<ComboboxSelected>>")
        elif key == "accept":
            target.invoke()
        for widget in controls:
            if widget != self.languages:
                widget.configure(highlightthickness=2, highlightbackground=ACCENT if widget == target else PANEL)
        if target == self.languages:
            target.focus_set()
            target.selection_range(0, "end")
        else:
            self.focus_set()
        return "break"

    def submit(self):
        self.app.backend.acct_login_discord()
        self.busy(True)
        self.say(tr("dc.finish"))
        self.copy.pack(fill="x", pady=(8, 0))
        self.present()

    def copy_link(self):
        self.app._clip(self.app.backend.login_url)
        self.say(tr("dc.copied"), GREEN)

    def close(self):
        self.app.backend.acct_cancel_login()
        super().close()
        self.app.focus_set()

    def on_result(self, op, ok, err):
        if op != "login":
            return
        self.busy(False)
        if ok:
            self.app._log(tr("log.signed_in", nick=self.app.backend.account["nick"]), "success")
            self.close()
        else:
            self.copy.pack_forget()
            self.say(str(err), RED)
            self.present()


def profile_stats(session, cancelled):
    counts = Counter()
    characters = Counter()
    victories = Counter()
    portraits = {}
    page = 1
    while not cancelled.is_set():
        path = "/api/netplay/history/?summary=1" if page == 1 else f"/api/netplay/history/?page={page}"
        data = api_call(DEFAULT_URL, "GET", path, follow_redirects=False,
                        extra_headers={"X-Netplay-Session": session, "Accept-Language": "es"})
        # Older Tourney versions ignore summary and return the first page.
        if page == 1 and "stats" in data:
            return data["stats"]
        if data["page"] != page:
            raise ValueError("History changed during loading")
        for fight in data["fights"]:
            counts[{"Victoria": "wins", "Derrota": "losses", "Empate": "draws"}[fight["outcome"]]] += 1
            players = fight["players"]
            rivals = [i for i, player in enumerate(players) if player["name"] == fight["rival"]]
            if len(players) != 2 or len(rivals) != 1:
                continue
            own = players[1 - rivals[0]]
            name = (own.get("character") or "").strip()
            if name:
                characters[name] += 1
                if fight["outcome"] == "Victoria":
                    victories[name] += 1
                if own.get("portrait"):
                    portraits[name] = own["portrait"]
        if page >= data["pages"]:
            break
        page += 1
    total = sum(counts.values())
    favorites = [
        dict(name=name, uses=uses, wins=victories[name], rate=100 * victories[name] / uses,
             portrait=portraits.get(name))
        for name, uses in characters.most_common(5)
    ]
    return dict(total=total, wins=counts["wins"], losses=counts["losses"],
                rate=100 * counts["wins"] / total if total else 0, favorites=favorites)


@lru_cache(maxsize=32)
def player_avatar(url):
    return fetch_avatar(url)


@lru_cache(maxsize=1)
def portrait_paths():
    """Older Tourney summaries only include names. Skip ambiguous variants."""
    try:
        chars = json.loads(Path(__file__).with_name("chars_un6.json").read_text(encoding="utf8"))["characters"]
    except (OSError, ValueError, KeyError):
        return {}
    paths = {}
    for code, item in chars.items():
        name = item["name"]
        paths[name] = None if name in paths else f"/static/characters/{code}.png"
    return paths


class ProfileCache:
    """One in-flight request per launcher session, independent of view lifetime."""
    def __init__(self):
        self.session = None
        self.stats = None
        self.pending = None
        self.callbacks = []
        self.updated = 0

    def clear(self):
        if self.pending:
            self.pending.set()
        self.__init__()

    def load(self, app, callback=None, force=False):
        session = app.backend.session
        if session != self.session:
            self.clear()
            self.session = session
        if not session:
            return
        if self.stats is not None and not force:
            if callback:
                callback(self.stats, None)
            if time.monotonic() - self.updated < 60:
                return
        if callback:
            self.callbacks.append(callback)
        if self.pending:
            return
        cancel = self.pending = Event()

        def finished(stats, error):
            if self.pending is not cancel or session != app.backend.session:
                return
            self.pending = None
            if not error:
                self.stats, self.updated = stats, time.monotonic()
            callbacks, self.callbacks = self.callbacks, []
            for done in callbacks:
                done(stats, error)

        app._window_task(app, lambda: profile_stats(session, cancel), finished)


class FightHistory(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=PANEL, padx=16, pady=14)
        self.app = app
        self.session = app.backend.session
        self.portraits = {}
        self.page = 1
        self.pages = 1

        heading = tk.Frame(self, bg=PANEL)
        heading.pack(fill="x", pady=(0, 8))
        tk.Label(heading, text=tr("history.title"), bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 14, "bold")).pack(side="left")
        self.refresh = PillButton(heading, text=tr("store.refresh"), command=lambda: self.load(1))
        self.refresh.pack(side="right")

        listing = tk.Frame(self, bg=PANEL)
        listing.pack(fill="both", expand=True)
        canvas = self.canvas = tk.Canvas(listing, bg=PANEL, highlightthickness=0)
        scroll = ttk.Scrollbar(listing, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.cards = tk.Frame(canvas, bg=PANEL)
        window = canvas.create_window(0, 0, window=self.cards, anchor="nw")
        self.cards.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
        for column in range(2):
            self.cards.columnconfigure(column, weight=1, uniform="fights")
        self.canvas.bind("<MouseWheel>", self.scroll_cards)
        self.canvas.bind("<Button-4>", self.scroll_cards)
        self.canvas.bind("<Button-5>", self.scroll_cards)

        actions = tk.Frame(self, bg=PANEL)
        actions.pack(fill="x", pady=(8, 0))
        tk.Label(heading, bg=PANEL, fg=DIM, text=tr("history.keys")).pack(side="right", padx=12)
        self.previous = PillButton(actions, text=tr("history.previous"), command=lambda: self.load(self.page - 1))
        self.previous.pack(side="left")
        self.next = PillButton(actions, text=tr("history.next"), command=lambda: self.load(self.page + 1))
        self.next.pack(side="right")
        self.status = tk.Label(actions, bg=PANEL, fg=TEXT)
        self.status.pack(expand=True)
        self.load(1)

    def scroll_cards(self, event):
        direction = -1 if event.num == 4 or event.delta > 0 else 1
        self.canvas.yview_scroll(direction, "units")

    def navigate(self, key):
        if key in ("up", "down"):
            self.canvas.yview_scroll(2 if key == "down" else -2, "units")
        elif key in ("left", "right", "accept"):
            {"left": self.previous, "right": self.next, "accept": self.refresh}[key].invoke()

    def load(self, page):
        self.previous.configure(state="disabled")
        self.next.configure(state="disabled")
        self.refresh.configure(state="disabled")
        self.status.configure(text=tr("history.loading"))

        def work():
            data = api_call(DEFAULT_URL, "GET", f"/api/netplay/history/?page={page}", follow_redirects=False,
                            extra_headers={"X-Netplay-Session": self.session, "Accept-Language": get_lang()})
            paths = {player.get("portrait") for fight in data["fights"] for player in fight["players"]}
            missing = [path for path in paths if path and path not in self.portraits]
            if missing:
                with ThreadPoolExecutor(max_workers=6) as pool:
                    for path, image in zip(missing, pool.map(self.fetch_portrait, missing)):
                        if image is not None:
                            self.portraits[path] = image
            return data

        def finished(data, error):
            self.refresh.configure(state="normal")
            if error is not None:
                self.status.configure(text=tr("history.error"))
                self.previous.configure(state="normal" if self.page > 1 else "disabled")
                self.next.configure(state="normal" if self.page < self.pages else "disabled")
                return
            self.page, self.pages = data["page"], data["pages"]
            for card in self.cards.winfo_children():
                card.destroy()
            for index, fight in enumerate(data["fights"]):
                self.add_card(index, fight)
            self.canvas.yview_moveto(0)
            self.previous.configure(state="normal" if self.page > 1 else "disabled")
            self.next.configure(state="normal" if self.page < data["pages"] else "disabled")
            self.status.configure(text=tr("history.page", page=self.page, pages=data["pages"])
                                  if data["fights"] else tr("history.empty"))

        self.app._window_task(self, work, finished)

    @staticmethod
    @lru_cache(maxsize=32)
    def fetch_portrait(path, size=64):
        if not re.fullmatch(r"/static/characters/[0-9]+(?:\.[a-f0-9]+)?\.png", path):
            return None
        try:
            from PIL import Image
            opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl_context()))
            # Tourney also serves full-size portraits (Iruka is 993 × 1584).
            limit = 2 * 1024 * 1024
            with opener.open(DEFAULT_URL + path, timeout=12) as response:
                data = response.read(limit + 1)
            if len(data) <= limit:
                with Image.open(io.BytesIO(data)) as source:
                    if source.format == "PNG" and max(source.size) <= 2048:
                        image = source.convert("RGBA")
                        image.thumbnail((size, size), Image.Resampling.LANCZOS)
                        return image
        except (OSError, ValueError, ImportError):
            return None

    def add_card(self, index, fight):
        card = tk.Frame(self.cards, bg=BG, padx=12, pady=10, highlightbackground=BORDER, highlightthickness=1)
        card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=4, pady=4)

        def line(text, color=TEXT, bold=False):
            font = ("Segoe UI", 10, "bold" if bold else "normal")
            tk.Label(card, text=text, bg=BG, fg=color, font=font, wraplength=224,
                     justify="left", anchor="w").pack(fill="x")

        date = datetime.fromisoformat(fight["date"]).astimezone().strftime("%d/%m/%Y %H:%M")
        line(f"{fight['outcome']} · {date}", ACCENT, bold=True)
        line(fight["event"] or tr("history.casual"), DIM)
        line(tr("history.rival", name=fight["rival"]), bold=True)
        matchup = tk.Frame(card, bg=BG)
        matchup.pack(fill="x", pady=8)
        matchup.columnconfigure((0, 2), weight=1, uniform="players")
        tk.Label(matchup, text="VS", bg=BG, fg=DIM).grid(row=0, column=1, padx=6)
        for slot, player in enumerate(fight["players"]):
            panel = tk.Frame(matchup, bg=PANEL, padx=6, pady=6, highlightbackground=BORDER, highlightthickness=1)
            panel.grid(row=0, column=slot * 2, sticky="nsew")
            tk.Label(panel, text=f"P{slot + 1}", bg=PANEL, fg=DIM).pack()
            tk.Label(panel, text=player["name"] or "—", bg=PANEL, fg=TEXT, wraplength=130).pack()
            image = self.portraits.get(player.get("portrait"))
            if image is not None:
                from PIL import ImageTk
                portrait = tk.Label(panel, bg=PANEL)
                portrait.image = ImageTk.PhotoImage(image, master=portrait)
                portrait.configure(image=portrait.image)
                portrait.pack()
            if player["character"]:
                tk.Label(panel, text=player["character"], bg=PANEL, fg=DIM, wraplength=130).pack()
        if fight["score"] is not None:
            line(tr("history.score", **fight["score"]), DIM)


class StoreView(ttk.Notebook):
    def __init__(self, parent, app, owned=False):
        self.owned = owned
        super().__init__(parent, style="Store.TNotebook")
        self.session = app.backend.session
        categories = (("backgrounds", "store.title"), ("characters", "store.characters"),
                      ("banners", "store.banners"))
        self.panels = {}
        for category, label in categories:
            tab = tk.Frame(self, bg=PANEL)
            self.add(tab, text=tr(label))
            self.panels[str(tab)] = (tab, category)
        # Intercept ttk's native arrow bindings when a tab was clicked with the mouse.
        for symbol in ("Left", "Right", "Up", "Down"):
            self.bind("<" + symbol + ">", app._keyboard_menu)
        self.bind("<<NotebookTabChanged>>", lambda _event: self.show_category(app))
        self.show_category(app)

    def show_category(self, app):
        tab, category = self.panels[self.select()]
        if not tab.winfo_children():
            ProfileStore(tab, app, category, self.owned).pack(fill="both", expand=True)

    def navigate(self, key):
        if key in ("previous", "next"):
            self.select((self.index("current") + (1 if key == "next" else -1)) % len(self.panels))
            return
        tab, _ = self.panels[self.select()]
        if tab.winfo_children():
            tab.winfo_children()[0].navigate(key)

    def set_balance(self, balance):
        for tab, _category in self.panels.values():
            for panel in tab.winfo_children():
                panel.set_balance(balance)


class ProfileStore(tk.Frame):
    def __init__(self, parent, app, category, owned):
        self.owned = owned
        self.targets = []
        self.cursor = 0
        super().__init__(parent, bg=PANEL, padx=16, pady=14)
        self.app = app
        self.session = app.backend.session
        self.category = category
        self.characters = category == "characters"
        self.banners = category == "banners"
        self.selection_key = {"characters": "character_id", "backgrounds": "background_id",
                              "banners": "banner_id"}[category]
        self.items, self.balance = [], 0
        self.cards = {}
        self.pending_previews = {}
        self.previews_in_flight = 0
        self.preview_job = None
        self.balance_label = tk.Label(self, bg=PANEL, fg=TEXT, anchor="w")
        self.balance_label.pack(fill="x")
        title = tr("menu.inventory" if owned else "store.nav")
        hints = tk.Frame(self, bg=PANEL)
        hints.pack(anchor="w", pady=(6, 0))
        for label in ({"text": title + "    ·    "}, {"textvariable": app._controls.store_hint}):
            tk.Label(hints, **label, bg=PANEL, fg=ACCENT, font=("Segoe UI", 10, "bold")).pack(side="left")
        search_row = tk.Frame(self, bg=PANEL)
        search_row.pack(fill="x", pady=(8, 0))
        tk.Label(search_row, text=tr("store.search"), bg=PANEL, fg=TEXT).pack(side="left", padx=(0, 8))
        self.search = tk.StringVar(self)
        self.keyboard = PillButton(search_row, text="⌨", style="Small.TButton", command=self.open_keyboard)
        self.keyboard.pack(side="right", padx=4)
        ttk.Entry(search_row, textvariable=self.search).pack(side="left", fill="x", expand=True)
        listing = tk.Frame(self, bg=PANEL)
        listing.pack(fill="both", expand=True, pady=8)
        scroll = ttk.Scrollbar(listing, orient="vertical")
        def view_changed(first, last):
            scroll.set(first, last)
            self.schedule_previews()

        self.canvas = tk.Canvas(listing, bg=PANEL, bd=0, height=1, highlightthickness=0, yscrollcommand=view_changed)
        scroll.configure(command=self.canvas.yview)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.grid_frame = tk.Frame(self.canvas, bg=PANEL)
        self.no_matches = tk.Label(self.grid_frame, text=tr("store.no_matches"), bg=PANEL, fg=DIM)
        for column in range(2):
            self.grid_frame.columnconfigure(column, weight=1, uniform="cards")
        grid_window = self.canvas.create_window(0, 0, window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda _event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        def layout(event):
            self.canvas.itemconfigure(grid_window, width=event.width)
            self.canvas.after_idle(self.reveal)
        self.canvas.bind("<Configure>", layout)
        self.canvas.bind("<MouseWheel>", self.scroll_cards)
        self.canvas.bind("<Button-4>", self.scroll_cards)
        self.canvas.bind("<Button-5>", self.scroll_cards)
        self.search.trace_add("write", lambda *_: self.filter_items())

        self.status = tk.Label(self, bg=PANEL, fg=DIM, anchor="w", justify="left", wraplength=550)
        self.status.pack(fill="x")
        actions = tk.Frame(self, bg=PANEL)
        actions.pack(fill="x", pady=(8, 0))
        self.refresh = PillButton(actions, text=tr("store.refresh"), command=self.load)
        self.refresh.pack(side="left")
        self.default = PillButton(actions, text=tr("store.default_banner" if self.banners else "store.default_character" if self.characters else "store.default"),
                   command=self.use_default)
        if owned:
            self.default.pack(side="left", padx=6)
        self.filter_items()
        self.load()

    def destroy(self):
        if self.preview_job is not None:
            self.after_cancel(self.preview_job)
            self.preview_job = None
        super().destroy()

    def scroll_cards(self, event):
        direction = -1 if event.num == 4 or event.delta > 0 else 1
        self.canvas.yview_scroll(direction, "units")

    def use_default(self):
        if self.characters:
            self.app.select_character()
        elif self.banners:
            self.app.select_banner()
        else:
            self.app.select_background("")
        self.update_labels()

    def request(self, method, suffix="", body=None):
        return api_call(DEFAULT_URL, method, f"/api/netplay/store/{self.category}/" + suffix, body,
                        extra_headers={"X-Netplay-Session": self.session}, follow_redirects=False)

    def working(self, on):
        self.default.configure(state="disabled" if on else "normal")
        self.refresh.configure(state="disabled" if on else "normal")
        for _label, button in self.cards.values():
            button.configure(state="disabled" if on else "normal")

    def set_balance(self, balance):
        self.balance = balance
        self.balance_label.configure(text=tr("store.balance", points=balance))

    def update_labels(self):
        self.set_balance(self.balance)
        selected = self.app.v[self.selection_key].get()
        for item in self.items:
            label, button = self.cards[item["id"]]
            locked = item["price"] and not item["owned"]
            if locked:
                text = "🔒 " + tr("store.price", points=item["price"])
            else:
                text = tr("store.owned" if item["owned"] else "store.free")
            if str(item["id"]) == selected:
                text += "  ✓"
            label.configure(text=text)
            if self.characters:
                button.configure(text=tr("store.buy_character" if locked else "store.apply_character"))
            else:
                button.configure(text=tr("store.buy" if locked else "store.apply"))

    def render_items(self):
        self.pending_previews.clear()
        for label, _button in self.cards.values():
            label.master.destroy()
        self.cards.clear()
        for item in self.items:
            card = tk.Frame(self.grid_frame, bg=BG, padx=10, pady=10, highlightbackground=BORDER,
                            highlightthickness=1)
            compact = self.app.winfo_height() < 725
            image_box = tk.Frame(card, width=115 if compact else 320 if self.banners else 240,
                                 height=85 if compact else 76 if self.banners else 135, bg=BG)
            if compact:
                image_box.pack(side="left", padx=(0, 8))
            else:
                image_box.pack(fill="x")
            image_box.pack_propagate(False)
            preview = tk.Label(image_box, text=tr("store.preview_loading"), bg=BG, fg=DIM)
            preview.pack(fill="both", expand=True)
            self.pending_previews[item["id"]] = item, preview
            tk.Label(card, text=item["name"], bg=BG, fg=TEXT, anchor="w",
                     justify="left", wraplength=240, font=("Segoe UI", 10, "bold")).pack(fill="x", pady=(6, 0))
            label = tk.Label(card, bg=BG, fg=DIM, anchor="w")
            label.pack(fill="x")
            button = PillButton(card, style="Small.TButton", command=lambda item=item: self.select(item))
            button.pack(anchor="w", pady=(6, 0))
            self.cards[item["id"]] = label, button
        self.update_labels()
        self.filter_items()

    def schedule_previews(self):
        if self.preview_job is None:
            self.preview_job = self.after_idle(self.load_visible_previews)

    def load_visible_previews(self):
        self.preview_job = None
        top = self.canvas.canvasy(0)
        bottom = top + self.canvas.winfo_height()
        for item_id, (item, preview) in list(self.pending_previews.items()):
            if self.previews_in_flight >= 4:
                break
            card = self.cards[item_id][0].master
            if not card.winfo_ismapped():
                continue
            y = card.winfo_y()
            if y >= bottom or y + card.winfo_height() <= top:
                continue
            del self.pending_previews[item_id]
            self.previews_in_flight += 1
            self.load_preview(item, preview)

    def load_preview(self, item, preview):
        def work():
            if self.banners:
                return self.app.store_banner_preview(item, self.session)
            return self.app.store_thumbnail(item, self.session, self.category)

        def finished(image, error):
            self.previews_in_flight -= 1
            if preview.winfo_exists():
                if error is not None:
                    preview.configure(text=tr("store.preview_unavailable"))
                elif self.banners:
                    self.animate_banner_preview(item["id"], preview, image)
                else:
                    from PIL import ImageTk
                    if preview.master.cget("width") == 115:
                        image = image.copy()
                        image.thumbnail((115, 85))
                    preview.image = ImageTk.PhotoImage(image, master=self)
                    preview.configure(text="", image=preview.image)
            self.schedule_previews()

        self.app._window_task(self, work, finished)

    def animate_banner_preview(self, item_id, preview, frames):
        from PIL import ImageTk

        card = self.cards[item_id][0].master
        timer = None

        def play(index):
            nonlocal timer
            top = self.canvas.canvasy(0)
            y = card.winfo_y()
            if index and (not card.winfo_ismapped() or y >= top + self.canvas.winfo_height()
                          or y + card.winfo_height() <= top):
                timer = preview.after(250, play, index)
                return
            artwork, delay = frames[index % len(frames)]
            if preview.master.cget("width") == 115:
                artwork = artwork.copy()
                artwork.thumbnail((115, 85))
            preview.image = ImageTk.PhotoImage(artwork, master=preview)
            preview.configure(text="", image=preview.image)
            if len(frames) > 1:
                timer = preview.after(delay, play, index + 1)

        def stop(_event):
            if timer is not None:
                preview.after_cancel(timer)

        preview.bind("<Destroy>", stop, add="+")
        play(0)

    @staticmethod
    def search_text(value):
        letters = unicodedata.normalize("NFKD", value.casefold())
        return "".join(letter for letter in letters if not unicodedata.combining(letter))

    def filter_items(self):
        query = self.search_text(self.search.get().strip())
        self.targets = []
        visible = 0
        for item in sorted(self.items, key=lambda item: not item["owned"]):
            label, _button = self.cards[item["id"]]
            card = label.master
            matches_category = item["owned"] == self.owned
            if matches_category and query in self.search_text(item["name"]):
                self.targets.append(_button)
                card.grid(row=visible // 2, column=visible % 2, sticky="nsew", padx=(0, 8), pady=(0, 8))
                visible += 1
            else:
                card.grid_remove()
        if not visible and self.items:
            self.no_matches.grid(row=0, column=0, columnspan=2, pady=16)
        else:
            self.no_matches.grid_remove()
        self.article_count = visible
        self.column = 0
        self.targets.extend((self.refresh, self.keyboard))
        if self.owned:
            self.targets.append(self.default)
        for i, button in enumerate(self.targets):
            button.bind("<Motion>", lambda e, n=i: self.point(n) if n != self.cursor else None)
        self.canvas.yview_moveto(0)
        self.point(0)
        self.canvas.after_idle(self.reveal)
        self.schedule_previews()

    def point(self, index):
        self.cursor = index
        if index < self.article_count:
            self.column = index % 2
        elif self.owned and self.targets[index] != self.keyboard:
            self.column = int(self.targets[index] == self.default)
        for i, button in enumerate(self.targets):
            button.configure(highlightthickness=2, highlightbackground=ACCENT if i == self.cursor else BG)
        self.reveal()

    def reveal(self):
        if not self.targets:
            return
        card = self.targets[self.cursor].master
        if card.master == self.grid_frame and card.winfo_ismapped():
            top = card.winfo_y()
            bottom = top + card.winfo_height()
            current = self.canvas.canvasy(0)
            height = self.canvas.winfo_height()
            if top < current or bottom > current + height:
                y = top if top < current else bottom - height
                self.canvas.yview_moveto(y / max(1, self.grid_frame.winfo_height()))

    def open_keyboard(self):
        self.app._options = SearchKeyboard(self.app, self.search)

    def navigate(self, key):
        if key == "refresh":
            self.refresh.invoke()
        elif key == "accept":
            self.targets[self.cursor].invoke()
        elif key in ("up", "down", "left", "right"):
            self.point(self.neighbor(key))

    def neighbor(self, key):
        # Cards are row-major. The keyboard sits above them and actions below.
        count, index = self.article_count, self.cursor
        refresh, keyboard, default = count, count + 1, count + 2
        if key in ("left", "right"):
            if index < count:
                target = index - index % 2 + int(key == "right")
                return target if target < count else index
            if self.owned and index != keyboard:
                return default if key == "right" else refresh
            return index
        footer = default if self.owned and self.column else refresh
        if index == keyboard:
            return self.column if key == "down" and self.column < count else footer
        if index >= count:
            if key == "down" or self.column >= count:
                return keyboard
            return self.column + 2 * ((count - 1 - self.column) // 2)
        if key == "up":
            return index - 2 if index >= 2 else keyboard
        return index + 2 if index + 2 < count else footer

    def load(self):
        self.working(True)
        self.status.configure(text=tr("store.loading"))

        def finished(data, error):
            if error is None:
                self.items, self.balance = data["items"], data["balance"]
                self.app.set_store_balance(self.balance, self.session)
                self.render_items()
            empty = tr("store.empty_banners" if self.banners else "store.empty_characters" if self.characters else "store.empty")
            self.status.configure(text=error if error is not None else "" if self.items else empty)
            self.working(False)

        self.app._window_task(self, lambda: self.request("GET"), finished)

    def select(self, item, confirmed=False):
        locked = bool(item["price"] and not item["owned"])
        if locked and not confirmed:
            title = tr("store.confirm", name=item["name"], points=item["price"])
            self.app._options = ActionPrompt(self.app, title, [
                (tr("controls.accept"), lambda: self.select(item, confirmed=True))])
            return
        self.working(True)
        self.status.configure(text=tr("store.preparing_banner" if self.banners else "store.preparing_character" if self.characters else "store.preparing"))

        def work():
            balance = None
            if not item["owned"]:
                try:
                    balance = self.request("POST", f"{item['id']}/purchase/", {"price": item["price"]})["balance"]
                except AccountError as error:
                    if str(error) == "insufficient_balance":
                        return None, tr("store.insufficient")
                    if str(error) == "price_changed":
                        return None, tr("store.price_changed")
                    raise
            try:
                download = {"characters": self.app.download_character, "banners": self.app.download_banner,
                            "backgrounds": self.app.download_background}[self.category]
                download(item, self.session)
            except Exception as error:
                return balance, str(error)
            return balance, None

        def finished(result, error):
            balance, error = result if error is None else (None, error)
            if balance is not None:
                self.balance = balance
                self.app.set_store_balance(balance, self.session)
                item["owned"] = True
                self.filter_items()
            if error is None and self.app.backend.session == self.session:
                if self.characters:
                    self.app.select_character(item)
                elif self.banners:
                    self.app.select_banner(item)
                else:
                    self.app.select_background(item["id"])
                self.status.configure(text=tr("store.applied_banner" if self.banners else "store.applied_character" if self.characters else "store.applied"))
            else:
                self.status.configure(text=error or tr("store.session_changed"))
            self.update_labels()
            self.working(False)

        self.app._window_task(self, work, finished)


@lru_cache(maxsize=1)
def village_symbols():
    path = Path(__file__).with_name("assets") / "aldeas" / "symbols.json"
    try:
        return json.loads(path.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def ninja_request(session, *, edit=False, selection=None):
    path = "/api/netplay/ninja/"
    if selection is None:
        path += f"?lang={get_lang()}&edit={int(edit)}"
    result = api_call(DEFAULT_URL, "GET" if selection is None else "POST", path, selection,
                      extra_headers={"X-Netplay-Session": session}, follow_redirects=False)
    if isinstance(result, dict) and result.get("badges"):
        symbol = village_symbols().get(result.get("village"))
        if symbol:
            result["badges"][0].update(symbol)
    return result


def search_key(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if not unicodedata.combining(c))


class NinjaOrigin(tk.Frame):
    """Choose a village, then a country. Only the final confirmation writes data."""
    def __init__(self, app, data, session):
        super().__init__(app, bg=PANEL, highlightthickness=2, highlightbackground=BORDER, padx=20, pady=14)
        self.stage = "village"
        self.app, self.session, self.data = app, session, data
        self.previous = app.focus_get()
        self.selected = {key: data[key] for key in ("village", "country")}
        self.images = {}
        self.saving = False
        account = app.backend.account
        username = account.get("username") or account["nick"]
        tk.Label(self, text=tr("ninja.hello", name=username), bg=PANEL, fg=ACCENT,
                 font=("Segoe UI", 15, "bold"), wraplength=460).pack()
        self.question = tk.Label(self, bg=PANEL, fg=TEXT, font=("Segoe UI", 12, "bold"))
        self.question.pack(pady=(2, 9))
        self.search = tk.StringVar(self)
        self.filter_bar = tk.Frame(self, bg=PANEL)
        tk.Label(self.filter_bar, text=tr("store.search"), bg=PANEL, fg=TEXT).pack(side="left", padx=(0, 10))
        self.entry = ttk.Entry(self.filter_bar, textvariable=self.search)
        self.entry.pack(side="left", fill="x", expand=True)
        self.search.trace_add("write", self.filter)
        self.listing = tk.Frame(self, bg=BG)
        ttk.Style(self).configure("Origin.Treeview", rowheight=35)
        self.tree = ttk.Treeview(self.listing, show="tree", selectmode="browse", height=6,
                                 style="Origin.Treeview", takefocus=False)
        self.tree.column("#0", width=455)
        scroll = ttk.Scrollbar(self.listing, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.navigate("accept") if self.tree.identify_row(e.y) else None)
        self.tree.bind("<ButtonRelease-1>", lambda e: self.entry.focus_set())
        self.review = tk.Frame(self, bg=PANEL)
        self.status = tk.Label(self, fg=RED, bg=PANEL, wraplength=460)
        self.status.pack()
        self.actions = tk.Frame(self, bg=PANEL)
        self.actions.pack(fill="x", pady=(4, 0))
        self.back = PillButton(self.actions, text=tr("controls.back"), command=lambda: self.navigate("back"))
        self.back.pack(side="left")
        self.next = PillButton(self.actions, text=tr("controls.accept"), style="Accent.TButton",
                               command=lambda: self.navigate("accept"))
        self.next.pack(side="right")

    def present(self):
        # Populate the panel before exposing any clickable controls.
        self.page(self.stage)
        self.place(relx=.5, rely=.5, anchor="center")
        self.lift()
        self.grab_set()
        self.entry.focus_set()

    def image(self, code):
        if code not in self.images:
            symbol = village_symbols().get(code)
            self.images[code] = tk.PhotoImage(master=self, data=symbol["icon"] if symbol else self.data["icons"][code])
        return self.images[code]

    def page(self, stage):
        self.stage = stage
        self.question.configure(text=tr("ninja." + stage))
        self.status.configure(text="")
        self.back.configure(text=tr("ninja.later" if stage == "village" else "controls.back"))
        self.next.configure(text=tr("boot.save" if stage == "review" else "controls.accept"))
        if stage == "review":
            self.filter_bar.pack_forget()
            self.listing.pack_forget()
            for child in self.review.winfo_children():
                child.destroy()
            for field, code in self.selected.items():
                tk.Label(self.review, text="   " + self.data["villages" if field == "village" else "countries"][code],
                         image=self.image(code), compound="left", bg=BG, fg=TEXT, anchor="w",
                         font=("Segoe UI", 11, "bold"), padx=14, pady=10).pack(fill="x", pady=2)
            self.review.pack(fill="x", before=self.status)
            self.focus_set()
        else:
            self.review.pack_forget()
            self.filter_bar.pack(fill="x", before=self.status)
            self.listing.pack(fill="both", before=self.status, pady=(8, 0))
            self.search.set("")
            self.entry.focus_set()

    def filter(self, *_):
        choices = self.data["villages" if self.stage == "village" else "countries"]
        codes = list(choices)
        if self.stage == "country":
            codes.sort(key=lambda code: search_key(choices[code]))
        term = search_key(self.search.get().strip())
        self.tree.delete(*self.tree.get_children())
        for code in codes:
            if term in search_key(choices[code]) or term == code.casefold():
                self.tree.insert("", "end", iid=code, image=self.image(code), text="   " + choices[code])
        rows = self.tree.get_children()
        self.status.configure(text="" if rows else tr("ninja.empty"))
        if rows:
            current = self.selected[self.stage]
            self.point(current if current in rows else rows[0])

    def point(self, code):
        self.tree.selection_set(code)
        self.tree.focus(code)
        self.tree.see(code)

    def navigate(self, key):
        if self.saving:
            return
        if key == "back":
            if self.stage == "village":
                self.close()
            else:
                self.page("country" if self.stage == "review" else "village")
        elif self.stage == "review":
            if key == "accept":
                self.saving = True
                self.status.configure(text=tr("ninja.saving"))
                self.app._window_task(self, lambda: ninja_request(self.session, selection=self.selected), self.saved)
        elif self.tree.selection():
            code = self.tree.selection()[0]
            if key == "accept":
                self.selected[self.stage] = code
                self.page("country" if self.stage == "village" else "review")
            elif key in ("up", "down", "left", "right"):
                rows = self.tree.get_children()
                delta = {"up": -1, "down": 1, "left": -6, "right": 6}[key]
                self.point(rows[(rows.index(code) + delta) % len(rows)])

    def saved(self, result, error):
        self.saving = False
        if self.session != self.app.backend.session:
            self.close()
        elif not error and result and result.get("complete"):
            self.app.ninja_badges = result.get("badges", [])
            self.app._show_origin_banner()
            if self.app.profile_view:
                self.app.profile_view.show_badges()
            self.close()
        else:
            self.status.configure(text=tr("ninja.error"))

    def close(self):
        self.grab_release()
        self.destroy()
        self.app._ninja = None
        if self.previous and self.previous.winfo_exists():
            self.previous.focus_set()
        else:
            self.app.focus_set()
