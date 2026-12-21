"""Camino Ninja card and season standings."""
import base64
import io
import tkinter as tk
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image, ImageOps, ImageTk

from discord_auth import AccountError, api_call
from i18n import tr, get_lang
from launcher_account import village_symbols
from koth_client import DEFAULT_URL
from launcher_theme import ACCENT, BG, BORDER, GREEN, MUTED, PANEL, RED, TEXT, PillButton

SCENE = "competitivo_5_aldeas.png"
COLORS = ("#efac78", "#4bd795", "#53adff", "#b28efa", "#ff6574",
          "#90a3bc", "#ff9442", "#ffd060", "#65e3ef", "#e09aff")


BADGES = ("academy", "genin", "chunin", "tokubetsu_jonin", "jonin",
          "anbu", "sannin", "kage", "legendary_kage", "shinobi_god")
TITLES = ("Estudiante de Academia", "Genin", "Chūnin", "Tokubetsu Jōnin", "Jōnin",
          "ANBU", "Sannin", "Kage", "Kage legendario", "Dios Shinobi")
DIVISION_STARS = {"III": 1, "II": 2, "I": 3}


@lru_cache(maxsize=48)
def badge_image(name, size):
    path = Path(__file__).parent / "assets" / "ranks" / (name + ".png")
    with Image.open(path) as source:
        return ImageOps.contain(source.convert("RGBA"), (size, size), Image.Resampling.LANCZOS)


def draw_badge(canvas, x, y, size, rank):
    """Return the Tk images so the caller can retain them until the next redraw."""
    name = BADGES[rank["tier"]] if rank else "unranked"
    stars = DIVISION_STARS[rank["division"]] if rank else 0
    badge = ImageTk.PhotoImage(badge_image(name, size), master=canvas)
    star = ImageTk.PhotoImage(badge_image("star", round(size*.25)), master=canvas) if stars else None
    canvas.create_image(x, y - (size*.06 if stars else 0), image=badge, tags="rank-badge")
    for i in range(stars):
        offset = (i - (stars - 1)/2) * size*.26
        canvas.create_image(x + offset, y + size*.38, image=star, tags="rank-star")
    return badge, star


def rank_name(name):
    key = {"Estudiante de Academia": "rank.academy", "Kage legendario": "rank.legend",
           "Dios Shinobi": "rank.god"}.get(name)
    return tr(key) if key else name


def read_rating(session):
    try:
        data = api_call(DEFAULT_URL, "GET", "/api/netplay/ranked/un6/me/",
                        extra_headers={"X-Netplay-Session": session}, follow_redirects=False)
    except AccountError as error:
        if error.code in (404, 405):
            return None, "rank.update"
        if error.code in (401, 403):
            return None, "rank.expired"
        return None, "rank.error"
    try:
        if data["game"] != "UN6" or type(data["placed"]) is not bool:
            return None, "rank.update"
        for key in ("season", "placement_total", "placement_count", "wins", "losses", "streak", "best_streak"):
            if type(data[key]) is not int or data[key] < 0:
                return None, "rank.update"
        if not data["placement_total"] or data["placement_count"] > data["placement_total"]:
            return None, "rank.update"
        if data["placed"] != (data["placement_count"] == data["placement_total"]):
            return None, "rank.update"
        if data.get("provisional_rank") is not None and not isinstance(data["provisional_rank"], str):
            return None, "rank.update"
        if data["placed"]:
            rank = data["rank"]
            if not (0 <= rank["tier"] < len(COLORS) and isinstance(rank["tier"], int)
                    and isinstance(rank["name"], str) and rank["division"] in ("I", "II", "III")
                    and isinstance(data["pc"], int)
                    and (rank["remaining"] is None or 0 <= rank["progress"] < 100)):
                return None, "rank.update"
    except (KeyError, TypeError):
        return None, "rank.update"
    return data, None


class Standings(tk.Canvas):
    tabs = ("world", "country", "village", "teams", "history")

    def __init__(self, panel):
        super().__init__(panel.master, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        self.panel = panel
        self.tab = 0
        self.data = None
        self.error = None
        self.busy = False
        self.images = []
        self.bind("<Configure>", self.render)
        self.bind("<Button-4>", lambda e: self.navigate("up"))
        self.bind("<Button-5>", lambda e: self.navigate("down"))
        self.bind("<MouseWheel>", lambda e: self.navigate("up" if e.delta > 0 else "down"))

    def load(self, page=1, code=""):
        session = self.panel.session
        kind = self.tabs[self.tab]
        params = urlencode(dict(kind=kind, page=page, code=code))
        self.busy, self.error = True, None
        self.render()

        def fetch():
            try:
                return api_call(DEFAULT_URL, "GET", "/api/netplay/ranked/un6/board/?" + params,
                                extra_headers={"X-Netplay-Session": session}, follow_redirects=False)
            except AccountError as exc:
                if exc.code in (404, 405):
                    return "rank.update"
                if exc.code in (401, 403):
                    return "rank.expired"
                raise

        def done(result, error):
            if self.panel.session != session:
                return
            self.busy = False
            if result in ("rank.update", "rank.expired"):
                self.error = result
            elif (error or not isinstance(result, dict) or result.get("kind") != kind
                  or not isinstance(result.get("rows"), list)
                  or not {"codes", "code", "labels", "icons", "page", "pages"} <= result.keys()):
                self.error = "rank.error"
            else:
                self.data = result
            self.render()

        self.panel.app._window_task(self, fetch, done)

    def switch(self, index):
        if not self.busy:
            self.tab = index % len(self.tabs)
            self.data = None
            self.load()

    def navigate(self, key):
        if self.busy:
            return
        data = self.data or {}
        step = -1 if key in ("previous", "left", "up") else 1
        if key in ("previous", "next"):
            self.switch(self.tab + step)
        elif key in ("left", "right"):
            codes = data.get("codes", [])
            if codes:
                self.load(code=codes[(codes.index(data["code"]) + step) % len(codes)])
            else:
                self.switch(self.tab + step)
        elif key in ("up", "down") and data:
            self.load((data["page"]-1+step) % data["pages"]+1, data["code"])
        elif key in ("accept", "refresh"):
            self.load(data.get("page", 1), data.get("code", ""))

    def origin(self, code, x, y, size):
        if not code:
            return
        raw = village_symbols().get(code, {}).get("band") or self.data["icons"].get(code)
        if raw:
            try:
                with Image.open(io.BytesIO(base64.b64decode(raw)), formats=("PNG",)) as src:
                    img = ImageOps.contain(src.convert("RGBA"), size, Image.Resampling.LANCZOS)
            except (ValueError, OSError):
                return
            self.images.append(ImageTk.PhotoImage(img, master=self))
            self.create_image(x, y, image=self.images[-1])

    def render(self, event=None):
        w, h = self.winfo_width(), self.winfo_height()
        if h < 100:
            return
        self.delete("all")
        self.images.clear()
        font = ("Segoe UI", -min(17, max(12, h//27), max(12, w//75)), "bold")

        def label(x, y, value, color=TEXT, anchor="center"):
            return self.create_text(x*w, y, text=value, fill=color, anchor=anchor, font=font)

        def button(x, y, title, command, active=False):
            tag = "button" + str(len(self.find_all()))
            self.create_rectangle((x-.093)*w, y-15, (x+.093)*w, y+15, outline="",
                                  fill=ACCENT if active else BORDER, tags=tag)
            self.addtag_withtag(tag, label(x, y, title, BG if active else TEXT))
            self.tag_bind(tag, "<Button-1>", lambda e: command())

        for i, key in enumerate(self.tabs):
            button(.1+.2*i, 22, tr("board."+key), lambda n=i: self.switch(n), i == self.tab)
        controls = self.panel.app._controls
        label(.5, h-16, tr("board.help", keys=controls.CATEGORY[controls.layout]), MUTED)
        button(.1, h-47, tr("controls.back"), self.panel.close_board)
        button(.9, h-47, tr("store.refresh"), lambda: self.navigate("refresh"))
        if self.busy or self.error or not self.data:
            label(.5, h/2, tr(self.error or "rank.loading"), ACCENT)
            return
        data = self.data
        lang = {"es": 0, "en": 1, "pt": 2}[get_lang()]
        kind = data["kind"]
        if data["code"]:
            button(.1, 60, "◀", lambda: self.navigate("left"))
            button(.9, 60, "▶", lambda: self.navigate("right"))
            label(.5, 60, data["labels"][data["code"]][lang], ACCENT)
        else:
            label(.5, 60, tr("board.note."+kind), MUTED)
        button(.31, h-47, "▲", lambda: self.navigate("up"))
        button(.69, h-47, "▼", lambda: self.navigate("down"))
        label(.5, h-47, f'{data["page"]} / {data["pages"]}')
        if not data["rows"]:
            label(.5, h/2, tr("board.empty"), MUTED)
        step = (h-148)/5
        for i, row in enumerate(data["rows"]):
            y = 79 + (i+.5)*step
            self.create_rectangle(10, y-step/2, w-10, y+step/2-2,
                                  fill=BORDER if row.get("mine") else BG, outline="")
            size = min(64, max(20, int(step)-5))
            if kind == "history":
                stamp = datetime.fromisoformat(row["date"]).astimezone()
                label(.025, y, stamp.strftime("%d/%m/%Y  %H:%M"), MUTED, "w")
                label(.22, y, row["name"][:22], TEXT, "w")
                label(.57, y, "%d – %d" % tuple(row["score"]))
                label(.72, y, tr("rank.points", n=f'{row["delta"]:+d}'), GREEN if row["delta"] >= 0 else RED)
                label(.91, y, tr("board.confirmed"), GREEN)
                continue
            label(.045, y, f'#{row["position"]}' if row["position"] else "—", ACCENT)
            if kind == "teams":
                self.origin(row["village"], .15*w, y, (86, size))
                label(.24, y, data["labels"][row["village"]][lang], TEXT, "w")
                label(.7, y, f'{row["count"]} / 5')
            else:
                label(.085, y, row["name"][:19], TEXT, "w")
                self.origin(row["country"], .345*w, y, (36, size))
                self.origin(row["village"], .435*w, y, (74, size))
                badge = row["badge"]
                try:
                    self.images.extend(draw_badge(self, .54*w, y, size, badge))
                except OSError:
                    pass
                tier = badge["tier"]
                label(.59, y, rank_name(TITLES[tier])+" "+badge["division"], COLORS[tier], "w")
            label(.93, y, tr("rank.points", n=row["pc"]) if row["pc"] is not None else "—", GREEN)


class RankedPanel(tk.Frame):
    background_file = SCENE

    def __init__(self, app):
        super().__init__(app.session_view.master, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        self.app = app
        self.board = None
        self.cursor = 0
        self.busy = False
        actions = tk.Frame(self, bg=PANEL)
        actions.pack(side="bottom", fill="x", padx=14, pady=(0, 12))
        self.primary = PillButton(actions, command=app.ranked_queue.ask, text=tr("battle.search"))
        self.buttons = (self.primary, PillButton(actions, command=self.open_board, text=tr("board.title")),
                        PillButton(actions, command=app._close_play, text=tr("controls.back")))
        for i, button in enumerate(self.buttons):
            button.pack(side="left", expand=True, fill="x", padx=3)
            button.bind("<Motion>", lambda e, n=i: self.select(n), add="+")
        self.card = tk.Canvas(self, width=378, height=390, bg=PANEL, highlightthickness=0)
        self.card.pack(fill="both", expand=True)
        self.card.bind("<Configure>", self.draw)
        self.guide = tk.Canvas(self.master, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        self.bind("<Map>", self.show_guide)
        self.bind("<Configure>", self.show_guide)
        self.bind("<Unmap>", self.hide_panels)
        self.guide.bind("<Configure>", self.draw_guide)
        self.select(0)
        self.reload()

    def destroy(self):
        self.close_board()
        self.guide.destroy()
        super().destroy()

    def hide_panels(self, event):
        self.guide.place_forget()
        if self.board:
            self.board.place_forget()

    def open_board(self):
        if not self.session:
            self.app.open_account()
            return
        self.select(1)
        self.board = Standings(self)
        self.show_guide()
        self.board.load()

    def close_board(self):
        if self.board:
            self.board.destroy()
            self.board = None
            self.show_guide()

    def show_guide(self, event=None):
        if self.winfo_ismapped():
            top = self.winfo_y()
            if self.board:
                self.guide.place_forget()
                self.board.place(x=22, y=top, relwidth=1, width=-44, relheight=1, height=-top-12)
                return
            self.guide.place(relx=1, x=-22, y=top, anchor="ne", width=400,
                             relheight=1, height=-top-12)

    def draw_guide(self, event=None):
        c = self.guide
        height = c.winfo_height()
        if height < 100:
            return
        c.delete("all")
        self.guide_images = []
        row = (height-38)/len(TITLES)
        current = self.data["rank"] if self.data and self.data["placed"] else None
        font = ("Segoe UI", -min(14, max(11, int(row*.43))), "bold")
        cols = (255, 312, 369)
        c.create_text(14, 18, text=tr("rank.guide"), fill=TEXT, anchor="w", font=("Segoe UI", -16, "bold"))
        for x, division in zip(cols, DIVISION_STARS):
            c.create_text(x, 18, text=division, fill=ACCENT, font=font)
        for tier, title in enumerate(TITLES):
            y = 34 + row*(tier+.5)
            active = current and current["tier"] == tier
            c.create_rectangle(6, y-row/2, 394, y+row/2-1, outline="",
                               fill=BORDER if active else BG if tier%2 == 0 else PANEL)
            try:
                icon = ImageTk.PhotoImage(badge_image(BADGES[tier], min(58, int(row)-3)), master=c)
                self.guide_images.append(icon)
                c.create_image(37, y, image=icon)
            except OSError:
                pass
            c.create_text(70, y, text=rank_name(title), font=font, fill=COLORS[tier], anchor="w")
            for i, (x, division) in enumerate(zip(cols, DIVISION_STARS)):
                selected = active and current["division"] == division
                c.create_text(x, y, text=str(tier*300 + i*100), font=font,
                              fill=ACCENT if selected else TEXT)

    def select(self, index):
        self.cursor = index
        for i, button in enumerate(self.buttons):
            button.configure(highlightthickness=2, highlightbackground=ACCENT if i == index else PANEL)

    def navigate(self, key):
        if self.board:
            self.board.navigate(key)
        elif key == "accept":
            self.buttons[self.cursor].invoke()
        elif key in ("left", "right", "up", "down"):
            self.select((self.cursor + (1 if key in ("right", "down") else -1)) % len(self.buttons))

    def activate(self):
        if self.board:
            self.board.navigate("refresh")
        elif not self.session:
            self.app.open_account()
        else:
            self.reload()

    def reload(self):
        session = self.app.backend.session
        if self.busy and session == self.session:
            return
        if getattr(self, "session", None) != session:
            self.close_board()
        self.session = session
        self.data = None
        self.busy = bool(session)
        self.message = "rank.loading" if session else "rank.login"
        self.primary.configure(text=tr("battle.search" if session else "acct.login"))
        self.draw()
        if not session:
            return

        def done(result, error):
            if session != self.session or session != self.app.backend.session:
                return
            self.busy = False
            self.data, self.message = result if result else (None, "rank.error")
            self.primary.configure(state="normal")
            self.draw()

        self.app._window_task(self, lambda: read_rating(session), done)

    def draw(self, event=None):
        self.draw_guide()
        c = self.card
        w, h = c.winfo_width(), c.winfo_height()
        if min(w, h) < 10:
            return
        c.delete("all")
        scale = min(1, h / 350)

        def label(x, y, value, size=14, color=TEXT, anchor="w", **opts):
            return c.create_text(x, y*h, text=value, fill=color, anchor=anchor,
                                 font=("Segoe UI", -max(11, round(size*scale)), "bold"), **opts)

        data = self.data
        label(17, .075, tr("menu.ranked"), 23)
        season = tr("rank.season", n=data["season"]) + "   /   " if data else ""
        label(w-17, .075, season+"UN6", 13, ACCENT, "e")
        c.create_line(17, .14*h, w-17, .14*h, fill=BORDER)
        if not data:
            label(w/2, .49, tr(self.message), 16, MUTED, "center", width=w-54, justify="center")
        else:
            placed = data["placed"]
            rank = data["rank"] if placed else None
            color = COLORS[rank["tier"]] if placed else ACCENT
            try:
                self.badge_images = draw_badge(c, 56, h*.28, round(82*scale), rank)
            except OSError:
                label(56, .28, rank["division"] if placed else "?", 23, color, "center")
            if placed:
                name = rank_name(rank["name"]) + " " + rank["division"]
                detail = tr("rank.points", n=data["pc"])
                if data.get("protected"):
                    detail += "   ·   " + tr("rank.shield")
                top = rank["remaining"] is None
                fill = 1 if top else rank["progress"]/100
                caption = tr("rank.max") if top else tr("rank.next", n=rank["remaining"])
            else:
                name = tr("rank.new")
                detail = tr("rank.placement", n=data["placement_count"], total=data["placement_total"])
                fill = data["placement_count"]/data["placement_total"]
                provisional = data.get("provisional_rank")
                caption = tr("rank.provisional", name=rank_name(provisional)) if provisional else tr("rank.exam")
            title = label(104, .24, name, 21, color)
            if c.bbox(title)[2] > w-8:
                c.itemconfigure(title, font=("Segoe UI", -15, "bold"))
            label(104, .321, detail, 15)
            c.create_rectangle(18, h*.417, w-18, h*.417+6, fill=BORDER, outline="")
            if fill:
                c.create_rectangle(18, h*.417, 18+(w-36)*fill, h*.417+6, fill=color, outline="")
            label(18, .484, caption, 13, MUTED)
            stats = (("stats.wins", data["wins"], GREEN), ("stats.losses", data["losses"], RED),
                     ("stats.ratio", "—" if data.get("win_rate") is None else str(data["win_rate"])+"%", TEXT),
                     ("rank.streak", data["streak"], TEXT), ("rank.best", data["best_streak"], TEXT),
                     ("rank.peak", data.get("peak_pc") if placed else "—", color))
            for i, (key, value, ink) in enumerate(stats):
                x, y = 18 + (i%3)*(w-32)/3, .55 + (i//3)*.155
                right = x+(w-32)/3-5
                c.create_rectangle(x, y*h, right, (y+.14)*h, fill=BG, outline="")
                label((x+right)/2, y+.037, tr(key), 12, MUTED, "center")
                label((x+right)/2, y+.099, value, 18, ink, "center")
        self.queue_line = label(w/2, .924, "", 13, MUTED, "center")
        self.queue_status(self.app.ranked_queue.activity())

    def queue_status(self, caption):
        if hasattr(self, "queue_line"):
            self.card.itemconfigure(self.queue_line, text=tr("queue.demo")+"   ·   "+caption)
        key = "options.cancel" if self.app.ranked_queue.ticket else "battle.search" if self.session else "acct.login"
        if self.primary._text != tr(key):
            self.primary.configure(text=tr(key))
