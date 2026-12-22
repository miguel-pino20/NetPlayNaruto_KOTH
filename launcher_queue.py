"""PC client for Tourney's UN6 test queue. Simulation and official FT3 seasons."""
import json
from pathlib import Path
from functools import lru_cache
from datetime import datetime
from math import ceil, cos, sin, pi
from threading import Event, Thread
import launcher_probe
from time import monotonic
import tkinter as tk
from uuid import uuid4

from discord_auth import AccountError, api_call
from i18n import tr
from koth_client import DEFAULT_URL
from launcher_ranked import TITLES, rank_name
from launcher_theme import ACCENT, BG, BORDER, PANEL, TEXT, PillButton

PATH = "/api/netplay/ranked/un6/queue/"
RULES = "un6-s0-v1"
ROUTES = {"p2p": "P2P", "netplay": "Netplay", "zerotier": "ZeroTier"}
CANCEL_KEYS = {"keyboard": "F5", "xbox": "X", "playstation": "□", "switch": "Y", "generic": "X"}


@lru_cache(maxsize=1)
def fighter_codes():
    try:
        data = json.loads(Path(__file__).with_name("chars_un6.json").read_text(encoding="utf8"))
        return {int(k): v["code"].upper() for k, v in data["characters"].items()}
    except (OSError, ValueError, KeyError):
        return {}


def request(session, action, ticket=None, offer=None, extra=None):
    body = dict(game="UN6", action=action, protocol=8)
    if action != "status":
        body["ticket"] = ticket
    if action == "join":
        body.update(rules=RULES)
    if extra:
        body.update(extra)
    if action in ("accept", "reject", "report", "play"):
        body["offer"] = offer
    try:
        result = api_call(DEFAULT_URL, "POST", PATH, body, timeout=5, follow_redirects=False,
                          extra_headers={"X-Netplay-Session": session})
    except AccountError as exc:
        if exc.code == 409:
            return str(exc).split(": ")[-1]
        if exc.code in (404, 405):
            return "update"
        if exc.code in (401, 403):
            return "login"
        if exc.code == 400:
            return "invalid"
        raise
    season = result.get("season")
    if season is not None:
        if (not isinstance(season, dict) or type(season.get("official")) is not bool
                or season.get("state") not in ("active", "scheduled", "paused", "closed")
                or not isinstance(season.get("name"), str)
                or any(type(season.get(k)) is not int or season[k] < 0
                       for k in ("id", "number", "winner", "participant"))):
            return "update"
    if result.get("simulation") is not (not (season and season["official"])) or result.get("game") != "UN6" or result.get("rules") != RULES:
        return "update"
    state = result["state"]
    if state != "idle" and result.get("protocol") != 8:
        return "update"
    if state not in ("idle", "searching", "reserved", "ready", "measuring", "checking") or not isinstance(result["counts"]["searching"], int):
        raise ValueError("queue response")
    stamp = datetime.fromisoformat(result["server_time"].replace("Z", "+00:00"))
    for field in ("joined", "deadline"):
        if field in result:
            result[field] = (datetime.fromisoformat(result[field].replace("Z", "+00:00")) - stamp).total_seconds()
    if state != "idle" and "joined" not in result:
        raise ValueError("missing joined")
    if state in ("reserved", "ready") and not (result.get("offer") and "deadline" in result
                                                and set(result["methods"]).intersection(ROUTES)):
        raise ValueError("invalid offer")
    return result


class QueuePrompt(tk.Frame):
    """Preserve the underlying view, including any open store confirmation."""
    def __init__(self, queue, kind, title, detail, choices, default=0):
        app = queue.app
        super().__init__(app, bg=PANEL, highlightbackground=ACCENT, highlightthickness=2, padx=26, pady=20)
        self.queue, self.kind = queue, kind
        self.previous, self.grabbed = app.focus_get(), app.grab_current()
        self.index = default
        self.armed = monotonic() + .35
        tk.Label(self, text="UN6   ·   "+queue.mode_label(), bg=PANEL, fg=ACCENT,
                 font=("Segoe UI", 11, "bold")).pack()
        self.title = tk.Label(self, text=title, bg=PANEL, fg=TEXT, font=("Segoe UI", 17, "bold"))
        self.title.pack(pady=8)
        tk.Label(self, text=detail, wraplength=510, justify="center", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 11)).pack(pady=(0, 15))
        row = tk.Frame(self, bg=PANEL)
        row.pack()
        self.buttons = []
        self.actions = []
        for i, (caption, callback) in enumerate(choices):
            button = PillButton(row, text=caption, command=lambda n=i: self.invoke(n))
            button.pack(side="left", padx=5)
            button.bind("<Motion>", lambda e, n=i: self.select(n), add="+")
            self.buttons.append(button)
            self.actions.append(callback)
        self.select(default)
        self.place(relx=.5, rely=.5, anchor="center")
        self.lift()
        self.grab_set()
        self.focus_set()
        app._pad_input.reset()

    def select(self, index):
        self.index = index
        for n, button in enumerate(self.buttons):
            button.configure(highlightthickness=2, highlightbackground=ACCENT if index == n else PANEL)

    def navigate(self, key):
        if key in ("left", "right", "up", "down"):
            self.select((self.index+1) % len(self.buttons))
        elif key in ("accept", "back", "refresh"):
            self.invoke(self.index if key == "accept" else len(self.buttons)-1)

    def invoke(self, index):
        if monotonic() >= self.armed:
            self.actions[index]()

    def close(self):
        app = self.queue.app
        self.queue.prompt = None
        if self.grab_current() == self:
            self.grab_release()
        self.destroy()
        if self.grabbed and self.grabbed.winfo_ismapped():
            self.grabbed.grab_set()
        (self.previous if self.previous and self.previous.winfo_ismapped() else app).focus_set()
        app._pad_input.reset()
        self.queue.guard = monotonic()+.28


class RankedQueue:
    def __init__(self, app):
        self.app = app
        self.stop_probe = Event()
        self.nonce = self.report = None
        self.expanded = self.route_failed = False
        self.search_limits = ""
        self.local = ""
        self.trial = None
        self.season = None
        self.session = self.ticket = self.prompt = self.offer = None
        self.pending = self.busy = None
        self.count = self.last = self.online = None
        self.due = self.guard = self.deadline = self.started = 0
        self.failed = False
        self.state = "idle"
        self.cancel_until = 0
        self.name = None
        self.generation = 0
        self.held = None
        self.release_job = None
        app.bind("<KeyRelease>", self.release, add="+")
        app.after(500, self.tick)

    def consume_repeat(self, event):
        # X11 sends a release/press pair during autorepeat. Do not pass a held
        # confirmation to a purchase or another action underneath the offer.
        if event.keysym == self.held:
            if self.release_job:
                self.app.after_cancel(self.release_job)
                self.release_job = None
            return True
        if self.prompt and event.time and event.keysym in ("Return", "KP_Enter", "Escape"):
            self.held = event.keysym
        return False

    def release(self, event):
        if event.keysym == self.held:
            def clear():
                self.held = self.release_job = None
            self.release_job = self.app.after_idle(clear)

    def attach(self):
        self.bar = tk.Frame(self.app, bg=BORDER)
        self.spinner = tk.Canvas(self.bar, width=28, height=28, bg=BORDER, highlightthickness=0)
        self.spinner.pack(side="left", padx=(12, 0))
        self.status = tk.Label(self.bar, bg=BORDER, fg=TEXT, font=("Segoe UI", -13, "bold"))
        self.status.pack(side="left", padx=15)
        self.cancel_button = PillButton(self.bar, text=tr("options.cancel"), style="Small.TButton", command=self.cancel)
        self.cancel_button.pack(side="right", padx=16, pady=2)
        self.name = None

    def dismiss(self):
        if self.prompt:
            self.prompt.close()

    def notice(self, message):
        self.dismiss()
        self.prompt = QueuePrompt(self, "notice", tr("menu.ranked"), message,
                                  [(tr("controls.back"), self.dismiss)])

    def mode_label(self):
        return tr("season.live" if self.season and self.season["official"] else "queue.demo")

    def unavailable(self):
        if self.season and self.season["state"] != "active":
            return tr("season." + self.season["state"])
        return ""

    def ask(self):
        if self.ticket:
            self.cancel()
        elif self.unavailable():
            self.notice(self.season["name"] + " · " + self.unavailable())
        elif not self.app.backend.session:
            self.app.open_account()
        elif self.app.backend.running or self.app._after_sync or self.app._after_allow or self.app._koth_pending:
            self.notice(tr("queue.busy"))
        elif not self.prompt:
            detail = tr("queue.explain")
            if self.season:
                if self.season["official"]:
                    detail = tr("season.rules", win=self.season["winner"], loss=self.season["participant"])
                detail = self.season["name"] + "\n\n" + detail
            self.prompt = QueuePrompt(self, "join", tr("battle.search"),
                detail+"\n\n"+tr("board.note.world"),
                [(tr("controls.accept"), self.join), (tr("controls.back"), self.dismiss)])

    def join(self):
        self.dismiss()
        self.sync()
        if not self.session or self.ticket:
            return
        address = self.app.v.get("zerotier_address")
        self.local = address.get().strip() if address else ""
        self.expanded = self.route_failed = False
        self.search_limits = ""
        self.join_season = self.season["id"] if self.season else None
        self.ticket = str(uuid4())
        self.state = "joining"
        self.started = monotonic()
        self.offer = None
        self.send("join")

    def cancel(self):
        if self.trial:
            if not self.prompt:
                self.prompt = QueuePrompt(self, "abandon", tr("menu.ranked"), tr("ft2.quit"),
                    [(tr("controls.accept"), self.withdraw), (tr("controls.back"), self.dismiss)], 1)
            return
        self.withdraw()

    def withdraw(self):
        if self.ticket and self.state != "cancelling":
            self.dismiss()
            self.cancel_until = monotonic()+26
            self.state = "cancelling"
            self.stop_probe.set()
            self.stop_trial()
            self.send("cancel")

    def answer(self, accept):
        if monotonic() >= self.deadline:
            return
        self.dismiss()
        self.cancel_until = monotonic()+26
        self.state = "waiting" if accept else "cancelling"
        self.send("accept" if accept else "reject")

    def probe(self, data):
        self.state = data["state"]
        if self.prompt:
            self.dismiss()
        if data["reported"] or self.nonce == data["nonce"]:
            return
        self.stop_probe.set()
        stop = self.stop_probe = Event()
        self.nonce = data["nonce"]
        local = self.local

        def done(samples, error):
            if not stop.is_set() and self.nonce == data["nonce"]:
                self.report = dict(nonce=self.nonce, samples=samples or {})
                self.send("report")

        self.app._window_task(self.app, lambda: launcher_probe.measure(data, local, stop), done)

    def expand(self):
        self.dismiss()
        self.send("expand")

    def stop_trial(self):
        trial, self.trial = self.trial, None
        if trial:
            trial.close()

    def finish(self):
        self.stop_trial()
        self.stop_probe.set()
        self.nonce = self.report = None
        self.dismiss()
        self.ticket = self.offer = self.pending = None
        self.state = "idle"
        self.bar.pack_forget()

    def sync(self):
        session = self.app.backend.session
        if self.session != session:
            self.disconnect()
            self.finish()
            self.generation += 1
            self.session = session
            self.busy = self.count = self.last = self.online = None
            self.failed = False
            self.due = 0

    def disconnect(self):
        self.stop_trial()
        self.stop_probe.set()
        if self.session and self.ticket:
            def stop(session, ticket):
                try:
                    request(session, "cancel", ticket)
                except Exception:
                    pass  # An unreachable server reaps the lease.
            Thread(target=stop, args=(self.session, self.ticket), daemon=True).start()

    def send(self, action):
        self.pending = action
        self.due = 0
        self.render()
        self.pump()

    def pump(self):
        if self.busy or not self.session or monotonic() < self.due:
            return
        action = self.pending or ("play" if self.trial else "poll" if self.ticket else "status")
        if self.state == "cancelling" and monotonic() >= self.cancel_until:
            self.finish()
            self.notice(tr("queue.lost"))
            return
        self.busy, self.pending = action, None
        extra = None
        if action == "join":
            extra = dict(methods=["netplay", "p2p"] + (["zerotier"] if self.local and self.local != "0.0.0.0" else []))
            if self.join_season is not None:
                extra["season_id"] = self.join_season
        elif action == "report":
            extra = self.report
        elif action == "play":
            extra = dict(progress=self.trial.payload())
        args = self.session, action, self.ticket, self.offer, extra
        generation = self.generation
        sent = monotonic()

        def done(data, error):
            if generation != self.generation:
                return
            if self.app.backend.session != args[0]:
                self.sync()
                return
            self.busy = None
            now = monotonic()
            if self.pending:
                self.pump()
                return
            if error or not data:
                if self.trial and now - self.trial.last > 18:
                    self.finish()
                    self.notice(tr("ft2.network"))
                    return
                self.failed = True
                self.due = now + (1 if self.ticket else 6)
                if self.ticket and action in ("join", "cancel", "reject", "accept", "report", "expand"):
                    self.pending = action
            elif isinstance(data, str):
                self.failed = True
                self.due = now+6
                if data == "stale_offer" or data == "already_accepted":
                    self.due = 0
                elif self.ticket:
                    self.finish()
                    key = {"season": "season.changed", "lineup": "ft2.lineup", "probe_offline": "queue.no_probe", "login": "rank.expired", "update": "rank.update", "expired": "queue.expired",
                           "busy": "queue.busy", "unavailable": "queue.busy"}.get(data, "rank.error")
                    self.notice(tr(key))
            else:
                self.failed, self.last = False, now
                changed = self.season != data.get("season")
                self.season = data.get("season")
                if changed and self.prompt and self.prompt.kind == "join":
                    self.dismiss()
                    self.notice(tr("season.changed"))
                self.count = data["counts"]["searching"]
                self.online = data["counts"].get("online")
                self.due = now + (1 if self.ticket else 5)
                if self.ticket:
                    self.receive(data, sent)
                if changed and hasattr(self.app.extra_view, "queue_status"):
                    self.app.extra_view.reload()
            self.render()

        self.app._window_task(self.app, lambda: request(*args), done)

    def series(self, series):
        from launcher_ft2 import Trial
        self.due = monotonic() + 1
        self.state = series["status"]
        if self.state not in ("preparing", "playing"):
            detail = self.trial.detail if self.trial else ""
            self.finish()
            if series["status"] == "finished":
                receipt = series["receipt"]
                if hasattr(self.app.extra_view, "queue_status"):
                    self.app.extra_view.reload()
                detail = tr("season.result" if self.season and self.season["official"] else "ft2.result", p1=series["score"][0], p2=series["score"][1],
                            role=series["role"].upper(), pc=receipt["pc"], coins=receipt["coins"])
            elif series["status"] == "timeout" and series.get("missing"):
                detail = tr("ft2.unconfirmed", role=series["missing"].upper(), n=series["round"])
            elif not detail:
                detail = tr("ft2.review" if series["status"] == "review" else "ft2.void",
                            reason=tr("ft2."+series["status"]))
            self.notice(detail+"\n"+tr("ft2.cooldown"))
            return
        if not self.trial:
            self.trial = Trial(self, series)
            self.trial.start()
        else:
            self.trial.last = monotonic()
            self.trial.series = series
            self.trial.launch()

    def receive(self, data, sent):
        state = data["state"]
        if state == "idle":
            self.finish()
            return
        self.started = sent + data["joined"]
        if state not in ("measuring", "checking"):
            self.stop_probe.set()
            self.nonce = self.report = None
        if state == "searching":
            self.route_failed = data.get("route_failed", False)
            self.search_limits = ""
            if "mmr_window" in data and "limit" in data:
                self.search_limits = f'±{data["mmr_window"]} MMR · ≤{data["limit"]} ms'
            # Older Tourney versions only accept expansion after four minutes.
            if data["joined"] <= -data.get("expand_after", 240) and not self.expanded and not self.prompt:
                self.expanded = True
                self.prompt = QueuePrompt(self, "expand", tr("queue.expand"), tr("queue.limit"),
                    [(tr("queue.expand"), self.expand), (tr("queue.keep"), self.dismiss)], 1)
            if self.prompt and self.prompt.kind == "offer":
                self.dismiss()
            self.offer = None
            self.state = state
            return
        if self.prompt and self.prompt.kind != "abandon" and (
                self.prompt.kind != "offer" or self.offer != data["offer"]):
            self.dismiss()
        self.offer = data["offer"]
        self.deadline = sent + data["deadline"]
        if state == "ready" and data.get("series"):
            self.series(data["series"])
            return
        if state == "ready":
            self.finish()
            self.notice(tr("queue.ready"))
            return
        self.due = monotonic()+1
        if state in ("measuring", "checking"):
            self.probe(data)
            return
        self.state = "waiting" if data.get("accepted") else "reserved"
        if self.state == "reserved" and not self.prompt and self.deadline > monotonic():
            quality = data["quality"]
            route = ROUTES[quality["method"]]
            tier = data.get("opponent_tier")
            rival = rank_name(TITLES[tier]) if type(tier) is int and 0 <= tier < len(TITLES) else tr(
                "rank.new" if "opponent_tier" in data else "rank.unavailable")
            self.prompt = QueuePrompt(self, "offer", tr("queue.offer"),
                tr("queue.rival", rival=rival) + "\n\n" + tr("queue.estimate" if quality["method"] == "netplay" else "queue.metrics", route=route, loss=quality["lost"]*5, **quality),
                [(tr("controls.accept"), lambda: self.answer(True)),
                 (tr("social.reject"), lambda: self.answer(False))], 1)

            self.app.match_alert("ranked", self.offer, tr("queue.offer") + " · UN6")

    def caption(self):
        if not self.ticket and self.unavailable():
            return self.unavailable()
        if self.failed and self.last is None:
            return tr("queue.offline")
        caption = tr("queue.count", n="—" if self.count is None else self.count)
        if self.failed:
            caption += " · " + tr("queue.age", n=int(monotonic()-self.last))
        return caption

    def activity(self):
        caption = self.caption()
        if self.online is not None and not self.failed:
            caption += "  ·  " + tr("queue.online", n=self.online)
        return caption

    def render(self):
        app = self.app
        caption = self.caption()
        if caption != self.name:
            self.name = caption
            app.ranked_label.configure(text=tr("menu.ranked")+"  ·  "+caption)
            app._storm.queue_caption = caption
            if app._storm.winfo_ismapped() and app.menu_selection["storm"] == "menu.ranked":
                app._storm.draw()
        view = app.extra_view
        if hasattr(view, "queue_status"):
            view.queue_status(self.activity())
        if not self.ticket:
            return
        if not self.bar.winfo_manager():
            self.bar.pack(side="bottom", fill="x", after=app._controls)
        now = monotonic()
        elapsed = max(0, int(now-self.started))
        remaining = max(0, ceil(self.deadline-now))
        if self.prompt and self.prompt.kind == "offer":
            self.prompt.title.configure(text=f'{tr("queue.offer")}  ·  {remaining} s')
            if not remaining:
                self.dismiss()
        layout = CANCEL_KEYS.get(app._controls.layout, "X")
        cancel_text = layout+"  "+tr("options.cancel")
        if self.cancel_button._text != cancel_text:
            self.cancel_button.configure(text=cancel_text)
        self.spinner.delete("all")
        for i in range(4):
            angle = i*pi/2 + now*1.8
            points = [(14+r*cos(angle+offset), 14+r*sin(angle+offset))
                      for r, offset in ((3, 0), (12, .5), (6, 1.1), (3, 1.6))]
            self.spinner.create_polygon(points, fill=ACCENT)
        self.spinner.create_oval(10, 10, 18, 18, fill=BG, outline=ACCENT)
        label = tr("queue.retry" if self.failed else "queue."+self.state)
        if self.trial:
            info = self.trial.series
            if not self.failed and not info.get("confirmed"):
                label = tr("queue.preparing")
            label += f" · {info['role'].upper()} · {info['score'][0]} – {info['score'][1]}"
            if self.trial.plan and not self.trial.failure and info.get("fight"):
                from un6_selection import STAGES
                number, p1, p2, stage = info['fight']
                codes = fighter_codes()
                caption = (f"{tr('lineup.fight', number=number)} · {codes.get(p1, p1)} vs "
                           f"{codes.get(p2, p2)} · {STAGES[stage]}")
            if info.get("missing"):
                caption = tr("ft2.pending", role=info["missing"].upper(), n=info["round"])
        if self.state in ("waiting", "reserved"):
            label += f" {remaining} s"
        if self.state == "searching":
            caption += "    " + (self.search_limits or tr("queue.compatible"))
            if self.route_failed:
                caption += " · " + tr("queue.unstable")
        self.status.configure(text=f'{self.mode_label()}  ·  UN6    {label}    {elapsed//60:02}:{elapsed%60:02}    {caption}')

    def tick(self):
        self.sync()
        self.render()
        if self.ticket or (not self.app.backend.running and
                           (self.app._home_nav.winfo_ismapped() or hasattr(self.app.extra_view, "queue_status"))):
            self.pump()
        self.app.after(125 if self.ticket else 500, self.tick)
