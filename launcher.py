#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UN5 Netplay Launcher - FRONTEND (janela). Toda a logica esta em launcher_core.py.

Coloque os arquivos (launcher.py, launcher_core.py, launcher_theme.py, launcher_account.py, discord_auth.py,
appdata.py, i18n.py) na pasta do netplay.py e rode:
    python launcher.py

Os dados do usuario (preferencias, sessao do Discord, estado da partida) ficam em %APPDATA%\\UN5 Netplay.

Idiomas: todo texto da janela vem de i18n.tr(). O idioma fica salvo na configuracao (chave "lang"); na primeira
execucao vem de i18n.detect(). Trocar o idioma reconstroi a janela na hora (o historico do console e preservado).
"""
from __future__ import annotations

import io
import json
import math
import os
import queue
import re
import sys
import shutil
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, simpledialog, ttk
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, Request, build_opener, urlopen

from release_info import VERSION

try:
    from PIL import Image, ImageChops, ImageDraw, ImageOps, ImageSequence, ImageTk
except ImportError:                                       # sem Pillow: a lista de salas fica sem avatares
    Image = None

import i18n
import nat_check
import launcher_core as core
import launcher_gamepad
from launcher_social import PlayerMenu, PlayerPanel
from launcher_ranked import RankedPanel
from launcher_queue import RankedQueue
from launcher_menu import ActionPrompt, ControlHints, ModeMenu, OptionsMenu, SidePanel
import pvp_restart
import spectator
from rooms import RoomListener, django_rooms, uses_interface
from discord_auth import UA, NoRedirect, api_call, ssl_context
from i18n import has, tr
from koth_client import DEFAULT_URL, KOTH_STATES, event_for_ticket, game_downloads
from launcher_account import NinjaOrigin, ninja_request, DiscordDialog, FightHistory, ProfileCache, StoreView
from launcher_profile import ProfileView, fit_scene
from launcher_core import SERVER_ADDR
from netlink import is_p2p_room
from launcher_koth import KothMenu, KothPanel
from launcher_tournaments import TournamentPanel
from launcher_theme import (ACCENT, ACCENT_HI, BG, BLUE, BORDER, COLORS, DIM, GREEN, MUTED, ON_ACCENT, PANEL, RED, TEXT, WARN,
                            AvatarView, PillButton, RoundFrame, Segmented, Switch, _pill, apply_style)

ROW_AV = 30                                               # lado do avatar (px) na lista de salas
GUEST_PAD = " " * 11                                      # recuo do nome do guest (espaco do avatar)

MAX_BIOS_SIZE = 8 * 1024 * 1024


def save_bios(url, destination):
    request = Request(url, headers={"User-Agent": UA})
    with urlopen(request, timeout=15, context=ssl_context()) as response:
        data = response.read(MAX_BIOS_SIZE + 1)
        if not data or len(data) > MAX_BIOS_SIZE or response.headers.get_content_type() in (
                "text/html", "application/xhtml+xml", "application/json"):
            raise ValueError(tr("games.bios_invalid"))

    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(data)
            output.close()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


def make_avatar(png):
    """PNG (bytes) -> PhotoImage redondo de ROW_AV px, ou None."""
    if Image is None or not png:
        return None
    try:
        big = ROW_AV * 2
        resample = getattr(Image, "Resampling", Image).LANCZOS
        im = Image.open(io.BytesIO(png)).convert("RGBA").resize((big, big), resample)
        mask = Image.new("L", (big, big), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
        im.putalpha(mask)
        return ImageTk.PhotoImage(im.resize((ROW_AV, ROW_AV), resample))
    except Exception:                                     # noqa: BLE001 - arquivo invalido: fica sem avatar
        return None


# ======================================================================================================================
# Janela principal
# ======================================================================================================================
APP_NAME = "NARUTIMATE ONLINE"
APP_SUBTITLE = "NETPLAY"


class Launcher(tk.Tk):
    SHOW_MASCOT = False

    def match_alert(self, kind, event_id, message):
        """Announce each invitation once. Responses stay in the existing dialog."""
        if self._last_alert.get(kind) == event_id:
            return
        self._last_alert[kind] = event_id
        self.bell()
        try:
            if sys.platform == "win32":
                self._windows_alert(message)
            elif sys.platform.startswith("linux") and shutil.which("notify-send"):
                import html
                import subprocess
                def notify():
                    try:
                        subprocess.run(["notify-send", "-a", APP_NAME, "-t", "8000",
                                        APP_NAME, html.escape(message)], timeout=4,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                threading.Thread(target=notify, daemon=True).start()
        except (OSError, AttributeError, ValueError, tk.TclError):
            pass  # Desktop notifications are optional.

    def _windows_alert(self, message):
        import ctypes as c
        from ctypes import wintypes as w

        # NOTIFYICONDATAW v2. Use the Tk wrapper HWND and a temporary tray icon.
        class Balloon(c.Structure):
            _fields_ = [("size", w.DWORD), ("window", w.HWND), ("uid", w.UINT),
                        ("flags", w.UINT), ("callback", w.UINT), ("icon", w.HICON),
                        ("tip", w.WCHAR * 128), ("state", w.DWORD), ("mask", w.DWORD),
                        ("info", w.WCHAR * 256), ("timeout", w.UINT),
                        ("title", w.WCHAR * 64), ("info_flags", w.DWORD)]

        user = c.windll.user32
        user.LoadIconW.restype = w.HICON
        data = Balloon()
        data.size = Balloon.info_flags.offset + c.sizeof(w.DWORD)
        data.window = int(self.wm_frame(), 0)
        data.uid = 61
        data.flags = 2 | 4 | 16  # NIF_ICON, NIF_TIP, NIF_INFO
        data.icon = user.LoadIconW(None, 32512)
        data.tip = data.title = APP_NAME
        data.info = message.encode("utf-16-le")[:510].decode("utf-16-le", "ignore")
        data.info_flags = 1 | 16  # Information, sound already played by Tk.
        notify = c.windll.shell32.Shell_NotifyIconW
        if getattr(self, "_alert_cleanup", None):
            self.after_cancel(self._alert_cleanup)
            notify(2, c.byref(data))
        if not notify(0, c.byref(data)):
            user.FlashWindow(w.HWND(data.window), True)
            self._alert_cleanup = None
            return

        def remove():
            notify(2, c.byref(data))
            self._alert_cleanup = None
        self._alert_cleanup = self.after(10000, remove)


    def __init__(self):
        super().__init__(className="UN5Netplay")
        self._last_alert = {}
        self.title(f"{APP_NAME} {APP_SUBTITLE} - {VERSION}")
        icon = Path(__file__).with_name("un5-netplay.png")
        if not icon.is_file():
            icon = Path(__file__).parent / "appimage" / "un5-netplay.png"
        if icon.is_file():
            self._app_icon = tk.PhotoImage(file=str(icon))
            self.iconphoto(True, self._app_icon)
        windows_icon = Path(__file__).with_name("un5-netplay.ico")
        if os.name == "nt" and windows_icon.is_file():
            self.iconbitmap(default=str(windows_icon))
        width = min(1120, self.winfo_screenwidth() - 24)
        height = min(740, self.winfo_screenheight() - 92)
        self.geometry(f"{width}x{height}")
        self.minsize(min(980, width), min(540, height))
        if self.tk.call("tk", "windowingsystem") == "x11":
            self.attributes("-zoomed", True)
        else:
            self.state("zoomed")
        self.configure(bg=BG)
        cfg = core.load_config()
        cfg["hill_url"] = DEFAULT_URL
        cfg["ignore_desync"] = False                      # debug: sempre OFF ao abrir
        cfg["lang"] = cfg.get("lang") if cfg.get("lang") in i18n.LANGS else i18n.AUTO_LANG
        i18n.set_lang(i18n.detect() if cfg["lang"] == i18n.AUTO_LANG else cfg["lang"])
        self.v = {k: (tk.BooleanVar(value=val) if isinstance(val, bool) else tk.StringVar(value=val))
                  for k, val in cfg.items()}

        mode = self.v['mode'].get()
        self.section = tk.StringVar(value=mode if mode in ('koth', 'tournaments') else 'casual')
        self.casual_transport = tk.StringVar(value='netplay')
        self.reserve_p2p_port = tk.BooleanVar(value=False)
        self.koth_category = tk.StringVar(value='casual')
        self.zerotier_rooms = None
        self.zerotier_discovery = []
        self.zerotier_discovery_session = None
        self.zerotier_discovery_pending = False
        self.zerotier_discovery_at = 0
        self.play_view_open = False
        self.profile_cache = ProfileCache()
        self.social_session = None
        self._ninja = None
        self.ninja_badges = []
        self._ninja_request = None
        self._form = None
        self._zt_settings = None
        self._options = None
        self._background_only = True
        self.bind("<F8>", self._toggle_home_ui)
        self.background_revision = 0
        self._background_download_lock = threading.Lock()
        self.backend = core.Backend()                     # carrega a sessao do Discord salva no AppData
        self.dialog = None
        self.console_window = None
        self.game = "un5"                                 # jogo detectado pelo CRC (ver _pick_game)
        self._emulator = None
        self._boot_cancel = None
        self._after_sync = None                           # o que fazer quando o download do save padrao terminar
        self._after_allow = None
        self._koth_pending = False
        self.koth_live_event = None
        self.koth_live_ticket = ''
        self.koth_observing = False
        self.koth_live_state = {}
        self.rooms_data: dict = {}
        self.guest_imgs: dict = {}                        # id da sala -> avatar do guest (ou None)
        self.guest_labels: dict = {}                      # id da sala -> Label por cima da celula GUEST
        self._avimgs: dict = {}                           # url do avatar -> PhotoImage (precisa manter referencia)
        self._history: list = []                          # (texto, tag) do console: reaplicado ao trocar de idioma
        self.match_connection = ""
        self.status_key, self.status_color = "READY", MUTED

        apply_style(self)
        ttk.Style(self).configure("Treeview", rowheight=ROW_AV + 8)
        self.blank_av = tk.PhotoImage(width=ROW_AV, height=ROW_AV)   # transparente: alinha linhas sem avatar
        self.ranked_queue = RankedQueue(self)
        self._build()
        self._sync_mode()
        self._refresh_account()
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(event, self._scroll_match_card, add="+")
        self._menu_pad = launcher_gamepad.open_controller()
        self._pad_input = launcher_gamepad.MenuInput()
        if self._menu_pad:
            self.after(32, self._poll_menu_pad)
        self.bind("<KeyPress>", self._keyboard_menu, add="+")
        self.bind("<ButtonPress-1>", lambda e: self._controls.show("keyboard"), add="+")
        self.backend.acct_restore()
        self.after(80, self._drain)
        self.after(120, self._poll_pvp_controls)
        self.after(600, self._rooms_tick)
        self._set_status("READY", MUTED)
        self._log(tr("log.server", addr=SERVER_ADDR), "dim")
        self._log(tr("log.data", path=core.DATA_DIR), "dim")
        self._log(tr("log.hint"), "dim")

    # ================================================================ configuracao completa
    def raw(self) -> dict:
        return {k: v.get() for k, v in self.v.items()}

    def cfg(self) -> dict:
        """Escolhas da tela + tudo que e fixo/detectado (core.full_config) + o nick do perfil do Discord."""
        cfg = core.full_config(self.raw(), self.backend.is_admin(), getattr(self, "game", "un5"))
        acc = self.backend.account
        cfg["nick"] = core.account_game_nick(acc) if acc else ""
        return cfg

    # ================================================================ idioma
    def _change_lang(self):
        preference = self.v["lang"].get()
        code = i18n.detect() if preference == i18n.AUTO_LANG else preference
        if code not in i18n.LANGS:
            return
        core.save_config({**self.raw(), "ignore_desync": False})
        if code == i18n.get_lang():
            return
        i18n.set_lang(code)

        def rebuild_account():
            reopen = self.dialog is not None or self.profile_view is not None
            self._rebuild()
            if reopen:
                self.open_account()

        self.after_idle(rebuild_account)

    def _change_background(self):
        core.save_config({**self.raw(), "ignore_desync": False})
        if self.profile_view and not self.profile_view.public:
            self.profile_view.update_artwork()
        self._redraw_background()
        self._sync_rooms_preview()

    def _fetch_store_image(self, item_id, session, action, maximum, category="backgrounds", *, version=None):
        data = self._fetch_store_asset(item_id, session, action, maximum, category, version=version)
        with Image.open(io.BytesIO(data)) as source:
            if source.format not in ("PNG", "JPEG", "WEBP") or max(source.size) > 4096:
                raise ValueError(tr("store.invalid_image"))
            return ImageOps.exif_transpose(source).convert("RGBA")

    def _fetch_store_asset(self, item_id, session, action, maximum, category, *, version=None, animated=False):
        url = f"{DEFAULT_URL}/api/netplay/store/{category}/{item_id}/{action}/"
        if animated:
            url += "?animated=1"
        headers = {"User-Agent": UA, "X-Netplay-Session": session}
        if version:
            headers["If-Match"] = f'"{version}"'
        request = Request(url, headers=headers)
        opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl_context()))
        try:
            with opener.open(request, timeout=15) as response:
                data = response.read(maximum + 1)
        except HTTPError as error:
            if error.code == 412:
                raise ValueError(tr("store.image_changed")) from None
            raise
        if len(data) > maximum:
            raise ValueError(tr("store.invalid_image"))
        return data

    def store_banner_preview(self, item, session):
        data = self._fetch_store_asset(item["id"], session, "preview", 8 * 1024 * 1024,
                                       "banners", animated=True)
        frames = []
        with Image.open(io.BytesIO(data), formats=("GIF", "PNG")) as source:
            if source.width > 480 or source.height > 270 or source.n_frames > 480:
                raise ValueError(tr("store.invalid_image"))
            for frame in ImageSequence.Iterator(source):
                artwork = frame.convert("RGBA")
                artwork.thumbnail((320, 60), Image.Resampling.LANCZOS)
                frames.append((artwork, max(20, frame.info.get("duration", 100))))
        return frames

    def store_thumbnail(self, item, session, category, *, profile=False):
        item_id = int(item["id"])
        version = item.get("image_version") or ""
        cache = None
        if re.fullmatch(r"[0-9a-f]{64}", version):
            cache = core.DATA_DIR / ("profile_previews" if profile else "store_previews") / category / f"{item_id}-{version}.png"
            try:
                with Image.open(cache) as source:
                    return source.convert("RGBA")
            except OSError:
                pass

        source_path = None
        if not profile and (not item["price"] or item["owned"]):
            if category == "characters":
                candidate = self._character_folder(item_id, version) / "idle.png"
                if candidate.is_file():
                    source_path = candidate
            elif category == "backgrounds":
                source_path = self._cached_background(item)
        if source_path is not None:
            with Image.open(source_path) as source:
                image = source.convert("RGBA")
        else:
            image = self._fetch_store_image(item_id, session, "preview", 1024 * 1024, category)
        image.thumbnail((480, 270) if profile else (240, 135), Image.Resampling.LANCZOS)
        if cache is not None:
            try:
                self._save_store_png(image, cache)
            except OSError:
                pass
        return image

    @staticmethod
    def _cached_background(item):
        path = core.DATA_DIR / "backgrounds" / f"{int(item['id'])}.png"
        if not path.is_file():
            return None
        version = item.get("image_version")
        if version:
            try:
                saved = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            if saved != {"version": version}:
                return None
        return path

    def download_background(self, item, session):
        item_id = int(item["id"])
        with self._background_download_lock:
            cached = self._cached_background(item)
            if cached is not None:
                return cached
            image = self._fetch_store_image(item_id, session, "download", 12 * 1024 * 1024)
            path = core.DATA_DIR / "backgrounds" / f"{item_id}.png"
            self._save_store_png(image, path)
            core.write_json(path.with_suffix(".json"), {"version": item.get("image_version")}, private=True)
            return path

    @staticmethod
    def _save_store_png(image, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            try:
                image.save(output, format="PNG")
                output.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def _banner_path(item_id, version):
        item_id = str(item_id)
        if item_id.isascii() and item_id.isdecimal() and re.fullmatch(r"[0-9a-f]{64}", version):
            return core.DATA_DIR / "banners" / f"{item_id}-{version}.gif"
        return None

    def download_banner(self, item, session):
        version = item.get("image_version") or ""
        path = self._banner_path(item["id"], version)
        if path is None:
            raise ValueError(tr("store.invalid_image"))
        if path.is_file():
            return
        data = self._fetch_store_asset(item["id"], session, "download", 12 * 1024 * 1024,
                                       "banners", version=version)
        with Image.open(io.BytesIO(data), formats=("GIF",)) as source:
            if max(source.size) > 2048 or source.n_frames > 480 or source.width * source.height * source.n_frames > 64_000_000:
                raise ValueError(tr("store.invalid_image"))
            for frame in ImageSequence.Iterator(source):
                frame.load()
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            try:
                output.write(data)
                output.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)

    def select_banner(self, item=None):
        self.v["banner_id"].set(str(item["id"]) if item else "")
        self.v["banner_version"].set(item.get("image_version", "") if item else "")
        self._reload_account_banner()
        core.save_config({**self.raw(), "ignore_desync": False})

    def select_background(self, item_id):
        self.background_revision += 1
        self.v["background_id"].set(str(item_id))
        self.v["show_background"].set(True)
        self._change_background()

    @staticmethod
    def _character_folder(item_id, version):
        if not re.fullmatch(r"[0-9]+", str(item_id)) or not re.fullmatch(r"[0-9a-f]{64}", version):
            raise ValueError(tr("store.invalid_image"))
        return core.DATA_DIR / "characters" / f"{item_id}-{version}"

    def download_character(self, item, session):
        folder = self._character_folder(item["id"], item["image_version"])
        assets = {"download": folder / "idle.png"}
        if item.get("has_poses"):
            assets["poses"] = folder / "poses.png"
        with self._background_download_lock:
            for action, path in assets.items():
                if path.is_file():
                    continue
                image = self._fetch_store_image(item["id"], session, action, 12 * 1024 * 1024, "characters",
                                                version=item["image_version"])
                if not image.getbbox():
                    raise ValueError(tr("store.invalid_image"))
                self._save_store_png(image, path)

    def select_character(self, item=None):
        self.v["character_id"].set(str(item["id"]) if item else "")
        self.v["character_version"].set(item["image_version"] if item else "")
        for canvas in (self.home_mascot, self.sidebar_mascot):
            if canvas is not None:
                canvas.reload_character()
        core.save_config({**self.raw(), "ignore_desync": False})

    def _rebuild(self):
        """Reconstroi a janela inteira no idioma atual. O console e o status sao restaurados."""
        reopen_console = self.console_window is not None
        if reopen_console:
            self._close_console()
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.destroy()
        self.dialog = None
        layout = self._controls.layout
        for w in self.winfo_children():
            w.destroy()
        self.guest_imgs, self.guest_labels = {}, {}
        self._build()
        self._controls.show(layout)
        self._sync_mode()
        self._refresh_account()
        self._set_buttons(self.backend.running or self._koth_pending)
        self._log(tr("log.lang"), "info")
        if reopen_console:
            self.open_console()
        self._relayout()
        self.after(80, self._relayout)
        self.after(300, self._relayout)

    # ================================================================ layout
    def _relayout(self):
        """Depois de reconstruir a janela (troca de idioma): recalcula, de dentro para fora, todos os cards
        arredondados com o tamanho real, sem depender dos eventos <Configure> (que podem nao chegar)."""
        frames = []

        def walk(w):
            for c in w.winfo_children():
                walk(c)
                if isinstance(c, RoundFrame):
                    frames.append(c)
        try:
            for _ in range(3):
                frames.clear()
                walk(self)
                self.update_idletasks()
                for rf in frames:
                    rf.refresh()
            self.update_idletasks()
        except tk.TclError:
            pass

    def _build(self):
        head = self._header()

        self._controls = ControlHints(self)
        self._controls.pack(side="bottom", fill="x")
        self.ranked_queue.attach()
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        self.profile_view = None
        self.profile_inventory = None
        self.history_view = None
        self.store_view = None
        self.extra_view = None
        self.menu_selection = {"accordion": "menu.pvp", "storm": "menu.pvp"}
        self.players_panel = PlayerPanel(body, self)
        self._navigation(body)

        # Keep the existing session widgets available to callbacks while redesigning the main view.
        session_view = self.session_view = tk.Frame(body, bg=BG)
        if self.play_view_open:
            session_view.pack(fill="both", expand=True)
        left = tk.Frame(session_view, bg=BG, width=360)
        left.pack(side="left", fill="y", padx=(22, 18), pady=(12, 0))
        left.pack_propagate(False)
        self._card_main(left)
        sidebar_mascot = self.sidebar_mascot = self._build_mascot(left)
        if sidebar_mascot is not None:
            sidebar_mascot.pack(fill="both", expand=True)
        self.home_mascot = self._build_mascot(body)
        self._show_home_mascot()

        right = tk.Frame(session_view, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(0, 22), pady=(12, 0))
        self._rooms_panel(right)                          # as salas ocupam o resto: e a informacao principal
        self.koth_panel = KothPanel(right, self, self.koth_controls)
        self.tournaments = TournamentPanel(right, self, self.play_actions, self.tournament_box)
        self.tournaments.category.trace_add("write", lambda *_: self._redraw_background())
        self._build_background(head, body, session_view, left, right, sidebar_mascot=sidebar_mascot)

        foot = self._home_footer = tk.Frame(self, bg=BG, padx=22, pady=8)
        foot.pack(fill="x", side="bottom", before=body)
        tk.Label(foot, text=tr("footer"), bg=BG, fg=DIM, font=("Segoe UI", 8)).pack(side="left")
        if self._background_only:
            self._hide_home_ui()

    def _hide_home_ui(self):
        self._home_footer.pack_forget()

    def _toggle_home_ui(self, _event=None):
        if self._options or self._ninja:
            return "break"
        if self.profile_view or self.play_view_open or self.extra_view or self.store_view:
            return
        self._background_only = not self._background_only
        if self._background_only:
            self._hide_home_ui()
        else:
            self._home_footer.pack(fill="x", side="bottom", before=self._home_nav.master)
        self._show_home_mascot()
        self._redraw_background()

    def _build_mascot(self, parent):
        if not self.SHOW_MASCOT or Image is None:
            return
        default_idle = Path(__file__).with_name("assets") / "naruto_mascot.png"
        default_poses = default_idle.with_name("naruto_mascot_poses.png")
        poses = {}
        canvas = tk.Canvas(parent, bg=BG, width=1, height=1, bd=0, highlightthickness=0)
        canvas.create_image(0, 0, anchor="nw", tags="backdrop")
        clone = canvas.create_image(0, 0, anchor="s", state="hidden")
        mascot = canvas.create_image(0, 0, anchor="s")
        current_size = None
        images = {}

        def resize(width, height):
            nonlocal current_size
            size = (min(200, width - 20), min(270, height - 20))
            if min(size) < 48 or not poses:
                canvas.itemconfigure(mascot, state="hidden")
                return
            if size != current_size:
                for name, pose in poses.items():
                    frame = pose.copy()
                    limit = tuple(int(edge * 0.78) for edge in size) if name == "charge" and canvas.builtin_character else size
                    frame.thumbnail(limit, Image.Resampling.LANCZOS)
                    images[name] = ImageTk.PhotoImage(frame, master=canvas)
                    if name == "charge" and canvas.builtin_character:
                        images["assist"] = ImageTk.PhotoImage(ImageOps.mirror(frame), master=canvas)
                canvas.mascot_image = images["idle"]
                canvas.itemconfigure(mascot, image=images["idle"])
                canvas.itemconfigure(clone, image=images["idle"])
                current_size = size
            canvas.coords(mascot, width // 2, (height + images["idle"].height()) // 2)
            canvas.itemconfigure(mascot, state="normal")

        restart = self._animate_mascot(canvas, mascot, clone, images)

        def crop_pose(image, builtin):
            if builtin:
                bounds = image.getbbox()
            else:
                # Ignore faint pixels in transparent margins when sizing downloaded poses.
                alpha = image.getchannel("A").point(lambda value: 255 if value >= 32 else 0)
                bounds = alpha.getbbox()
                if bounds:
                    x0, y0, x1, y1 = bounds
                    bounds = (max(0, x0 - 2), max(0, y0 - 2),
                              min(image.width, x1 + 2), min(image.height, y1 + 2))
            return image.crop(bounds) if bounds else None

        def reload_character():
            nonlocal current_size
            item_id = self.v["character_id"].get()
            version = self.v["character_version"].get()
            paths = [(default_idle, default_poses, True)]
            if item_id:
                try:
                    folder = self._character_folder(item_id, version)
                    paths.insert(0, (folder / "idle.png", folder / "poses.png", False))
                except ValueError:
                    pass
            poses.clear()
            for idle_path, sheet_path, builtin in paths:
                try:
                    with Image.open(idle_path) as source:
                        idle = crop_pose(source.convert("RGBA"), builtin)
                except OSError:
                    continue
                if idle is None:
                    continue
                poses["idle"] = idle
                canvas.builtin_character = builtin
                try:
                    with Image.open(sheet_path) as source:
                        sheet = source.convert("RGBA")
                        width, height = sheet.width // 2, sheet.height // 2
                        for index, name in enumerate(("charge", "release", "sign", "land")):
                            x, y = index % 2 * width, index // 2 * height
                            pose = crop_pose(sheet.crop((x, y, x + width, y + height)), builtin)
                            if pose is not None:
                                poses[name] = pose
                except OSError:
                    pass
                break
            restart()
            images.clear()
            current_size = None
            resize(canvas.winfo_width(), canvas.winfo_height())

        canvas.reload_character = reload_character
        canvas.bind("<Configure>", lambda event: resize(event.width, event.height))
        reload_character()
        return canvas

    @staticmethod
    def _animate_mascot(canvas, mascot, clone, images):
        # Pose changes are defined in seconds from the start of each attack.
        attacks = (
            ("rasengan", ((0.0, "sign"), (0.20, "charge"), (0.84, "release"), (1.26, "land"))),
            ("clone", ((0.0, "sign"), (0.60, "land"), (1.02, "idle"))),
        )
        next_attack = 0
        timer = None
        started = 0.0
        playing = False

        def clear():
            canvas.delete("mascot-effect")
            canvas.itemconfigure(clone, state="hidden")
            if images:
                canvas.itemconfigure(mascot, image=images["idle"])
                canvas.coords(mascot, canvas.winfo_width() // 2,
                              (canvas.winfo_height() + images["idle"].height()) // 2)

        def begin():
            nonlocal started, playing
            started = time.monotonic()
            playing = True
            tick()

        def tick():
            nonlocal timer, next_attack, playing
            timer = None
            if not canvas.winfo_ismapped():
                return
            elapsed = time.monotonic() - started
            if elapsed >= 1.55 or not images or canvas.itemcget(mascot, "state") == "hidden":
                playing = False
                clear()
                next_attack = (next_attack + 1) % len(attacks)
                timer = canvas.after(14000, begin)
                return
            builtin = canvas.builtin_character and {"assist", "release", "sign", "land"} <= images.keys()
            if builtin:
                effect, timeline = attacks[next_attack]
                pose = next(name for at, name in reversed(timeline) if elapsed >= at)
            else:
                effect = "gesture"
                pose = ("charge", "release", "sign", "land", "idle")[min(4, int(elapsed / 0.29))]
            frame = images.get(pose, images["idle"])
            x = canvas.winfo_width() // 2
            feet = (canvas.winfo_height() + images["idle"].height()) // 2
            canvas.delete("mascot-effect")
            canvas.itemconfigure(mascot, image=frame)
            if effect == "rasengan" and pose in ("charge", "release"):
                if pose == "charge":
                    spread = min(1, (elapsed - 0.20) / 0.20)
                    separation = frame.width() * 0.64 * spread
                    x += separation / 2
                    canvas.coords(clone, x - separation, feet)
                    canvas.itemconfigure(clone, image=images["assist"], state="normal")
                else:
                    canvas.itemconfigure(clone, state="hidden")
                    x -= int(22 * math.sin(math.pi * (elapsed - 0.84) / 0.42))
                cx = x - frame.width() * (0.31 if pose == "charge" else 0.29)
                cy = feet - frame.height() * (0.36 if pose == "charge" else 0.56)
                radius = max(4, min(frame.height() * 0.15, (elapsed - 0.20) * 55))
                bounds = (cx - radius, cy - radius, cx + radius, cy + radius)
                canvas.create_oval(*bounds, fill="#2485e8", outline="#9fefff", width=2, tags="mascot-effect")
                for offset in (0, 140):
                    canvas.create_arc(*bounds, start=(elapsed * 720 + offset) % 360, extent=95,
                                      style="arc", outline="#e9fbff", width=3, tags="mascot-effect")
            elif effect == "clone" and elapsed >= 0.48:
                progress = min(1, (elapsed - 0.48) / 0.28, (1.55 - elapsed) / 0.26)
                offset = min(canvas.winfo_width() * 0.18, images["idle"].width() * 0.74) * progress
                x -= int(offset / 2)
                canvas.coords(clone, x + offset * 1.5, feet - 5)
                canvas.itemconfigure(clone, image=images["idle"], state="normal")
            if effect == "gesture" and len(images) == 1:
                feet -= int(12 * math.sin(math.pi * min(1, elapsed / 1.16)))
            canvas.coords(mascot, x, feet)
            timer = canvas.after(33, tick)

        def show(_event):
            nonlocal timer
            if timer is None:
                timer = canvas.after(6500, begin)

        def hide(_event):
            nonlocal timer, playing
            playing = False
            if timer is not None:
                canvas.after_cancel(timer)
                timer = None
            if canvas.winfo_exists():
                clear()

        def activate(_event):
            if playing or not images:
                return
            if timer is not None:
                canvas.after_cancel(timer)
            begin()

        canvas.tag_bind(mascot, "<Button-1>", activate)
        canvas.tag_bind(mascot, "<Enter>", lambda _event: canvas.configure(cursor="hand2"))
        canvas.tag_bind(mascot, "<Leave>", lambda _event: canvas.configure(cursor=""))
        canvas.bind("<Map>", show, add="+")
        canvas.bind("<Unmap>", hide, add="+")
        canvas.bind("<Destroy>", hide, add="+")

        def restart():
            nonlocal next_attack
            hide(None)
            next_attack = 0
            if canvas.winfo_ismapped():
                show(None)

        return restart

    def _show_home_mascot(self):
        if self.home_mascot is not None:
            if self._background_only or self.play_view_open or self.history_view is not None or self.store_view is not None:
                self.home_mascot.place_forget()
            else:
                self.home_mascot.place(x=92, rely=1, y=-32, anchor="sw", width=220, height=290)

    def _keyboard_menu(self, event):
        self._controls.show("keyboard")
        if self.ranked_queue.consume_repeat(event):
            return "break"
        key = {"F1": "options", "F2": "profile", "F3": "social", "F5": "refresh", "Up": "up", "Down": "down", "Left": "left", "Right": "right",
               "Return": "accept", "KP_Enter": "accept", "Escape": "back"}.get(event.keysym)
        if (self.profile_inventory or self.store_view or self.history_view or
                isinstance(self.extra_view, RankedPanel) and self.extra_view.board) and not isinstance(event.widget, ttk.Entry):
            key = {"q": "previous", "e": "next"}.get(event.keysym.lower(), key)
        if self.ranked_queue.prompt:
            return self._menu_key(key)
        if not key or self._other_grab():
            return
        if self._ninja:
            if key in ("left", "right") and event.widget == self._ninja.entry:
                return
            return self._menu_key(key)
        if self._options or key in ("options", "profile", "refresh", "social"):
            return self._menu_key(key)
        widget = event.widget
        if (self.profile_inventory or self.store_view) and isinstance(widget, ttk.Entry) and key in ("accept", "back", "up", "down"):
            self.focus_set()
            return "break"
        if widget.winfo_ismapped():
            if widget.winfo_class() in ("Entry", "TEntry", "TCombobox", "Text", "Spinbox", "TSpinbox"):
                return
            if isinstance(widget, ttk.Treeview) and key in ("up", "down"):
                return  # Native row selection has already run.
        return self._menu_key(key)

    def _other_grab(self):
        grab = self.tk.call("grab", "current", self)
        return bool(grab) and str(grab) not in (str(self._options), str(self._ninja), str(self.ranked_queue.prompt))

    def control_form(self, dialog, controls):
        """Keep keyboard and controller focus inside a transient form."""
        self._form = dialog
        index = 0

        def point(n):
            nonlocal index
            index = n % len(controls)
            for i, widget in enumerate(controls):
                if isinstance(widget, PillButton):
                    widget.configure(highlightthickness=2, highlightbackground=ACCENT if i == index else PANEL)
            controls[index].focus_set()

        def navigate(key):
            widget = controls[index]
            if key == "back":
                dialog.destroy()
            elif key == "accept" and isinstance(widget, PillButton):
                widget.invoke()
            elif key in ("up", "down", "accept"):
                point(index + (-1 if key == "up" else 1))
            elif key in ("left", "right"):
                delta = 1 if key == "right" else -1
                if isinstance(widget, ttk.Combobox):
                    widget.current((widget.current() + delta) % len(widget.cget("values")))
                    widget.event_generate("<<ComboboxSelected>>")
                elif isinstance(widget, ttk.Spinbox):
                    try:
                        widget.set(min(32, max(2, int(widget.get()) + delta)))
                    except ValueError:
                        widget.set(8)
            return "break"

        def clear(event):
            if event.widget == dialog:
                self._form = None
                self.focus_set()

        dialog.bind("<Destroy>", clear, add="+")
        for i, widget in enumerate(controls):
            widget.bind("<FocusIn>", lambda e, n=i: point(n), add="+")
            for sym, key in (("Up", "up"), ("Down", "down"), ("Left", "left"), ("Right", "right"),
                             ("Return", "accept"), ("Escape", "back")):
                if widget.winfo_class() == "TEntry" and key in ("left", "right"):
                    continue
                widget.bind("<" + sym + ">", lambda e, k=key: navigate(k))
        dialog.bind("<Escape>", lambda e: navigate("back"))
        dialog.bind("<FocusIn>", lambda e: point(index) if e.widget == dialog else None, add="+")
        dialog.navigate = navigate
        dialog.grab_set()
        point(0)

    def _poll_menu_pad(self):
        # Native dialogs can own a Tcl grab without a corresponding Python widget.
        focused = self.tk.call("focus", "-displayof", self)
        top = str(self.tk.call("winfo", "toplevel", focused)) if focused else ""
        child = next((w for w in (self._form, self._zt_settings, self.dialog, self.console_window)
                      if w and top == str(w) and hasattr(w, "navigate")), None)
        in_settings = child and str(self.tk.call("grab", "current", self)) in ("", str(child))
        # While the launcher itself has focus, FT3 can be stopped with the pad.
        if ((self.backend.running and not self.ranked_queue.trial)
                or (not in_settings and (top != self._w or self._other_grab()))):
            self._pad_input.reset()
        else:
            key = self._pad_input.step(self._menu_pad.poll(), time.monotonic())
            if self._menu_pad.layout is None:
                self._controls.show("keyboard")
            elif key:
                self._controls.show(self._menu_pad.layout)
                if in_settings:
                    child.navigate(key)
                else:
                    self._menu_key(key)
        self.after(32, self._poll_menu_pad)

    def _menu_key(self, key):
        queue = self.ranked_queue
        if queue.prompt:
            queue.prompt.navigate(key)
            return "break"
        if time.monotonic() < queue.guard:
            return "break"
        if key == "refresh" and queue.ticket:
            queue.cancel()
            return "break"
        if self._ninja:
            self._ninja.navigate(key)
            return "break"
        if isinstance(self._options, PlayerMenu):
            self._options.navigate(key)
            return "break"
        if self.profile_inventory and not self._options and key != "options":
            if key in ("back", "profile"):
                self._close_profile_inventory()
            else:
                self.profile_inventory.navigate(key)
            return "break"
        if key == "profile" and self.history_view and not self._options:
            self._destroy_history()
            return "break"
        if key == "profile":
            if self._options:
                self._options.close()
            if not self.backend.running:
                self.open_account()
            return "break"
        if self._options:
            self._options.navigate(key)
            return "break"
        if key == "options":
            if not self.backend.running:
                self._options = OptionsMenu(self)
            return "break"
        if key == "social":
            if self.players_panel.winfo_ismapped() and self.players_panel.players:
                self.players_panel.navigate("left" if self.players_panel.focused else "right")
            return "break"
        if key == "refresh":
            if self.history_view:
                self.history_view.refresh.invoke()
            elif self.profile_view:
                if not self.profile_view.public:
                    self.profile_view.load_stats(True)
            elif self.store_view:
                self.store_view.navigate("refresh")
            elif isinstance(self.extra_view, RankedPanel):
                self.extra_view.activate()
            elif self.extra_view and self.extra_view.background_file == "misiones.png" and self.backend.session:
                self.extra_view.targets[0].invoke()
            elif self.play_view_open:
                if self.section.get() == "tournaments":
                    self.tournaments.refresh()
                elif self.section.get() == "koth":
                    self.koth_panel.refresh()
                else:
                    self._rooms_refresh()
            return "break"
        if key in ("previous", "next"):
            if self.history_view:
                key = "left" if key == "previous" else "right"
            elif isinstance(self.extra_view, RankedPanel) and self.extra_view.board and not self.profile_view:
                self.extra_view.navigate(key)
                return "break"
            elif not self.store_view or self.profile_view:
                return "break"
        if self.history_view:
            if key == "back":
                self._destroy_history()
            else:
                self.history_view.navigate(key)
            return "break"
        if self.profile_view:
            if key == "back" and self.profile_view.edit is None:
                self._close_profile()
            else:
                self.profile_view.navigate(key)
            return "break"
        if self.extra_view or self.store_view:
            if key == "back":
                self._close_play()
            else:
                (self.extra_view or self.store_view).navigate(key)
            return "break"
        if not self._home_nav.winfo_ismapped():
            if self.play_view_open and self.section.get() == "casual":
                panel = self.players_panel
                if panel.winfo_ismapped() and panel.players and (
                        panel.focused or (key == "right" and self.battle_step == "connection")):
                    panel.navigate(key)
                    return "break"
                if not (self.backend.running or self._after_sync or self._after_allow):
                    self._navigate_battle(key)
            elif self.play_view_open and self.section.get() == "koth":
                self.koth_menu.navigate(key)
            elif self.play_view_open and self.section.get() == "tournaments" and key != "back":
                self.tournaments.navigate(key)
                return "break"
            elif key == "back" and self.close_play_btn.winfo_ismapped() and not self.backend.running:
                self._close_play()
            return
        if self.players_panel.players and (key == "right" or self.players_panel.focused):
            self.players_panel.navigate(key)
        else:
            self._home_nav.navigate(key)
        return "break"

    @staticmethod
    def _kunai(master):
        # Pixel art at native size, with a wrapped grip and a two-tone blade.
        icon = tk.PhotoImage(master=master, width=40, height=20)
        def rect(color, x, y, w, h):
            icon.put(color, to=(x, y, x + w, y + h))
        for y in range(20):
            for x in range(10):
                if 5 <= (x - 4.5) ** 2 + (y - 9.5) ** 2 <= 22:
                    rect("#dde8f7" if y < 10 else "#8191ae", x, y, 1, 1)
        rect("#8a3920", 9, 7, 12, 6)
        for x in range(9, 20, 3):
            rect("#ffac52", x, 8, 2, 2)
            rect("#f07127", x + 1, 10, 2, 2)
        for x in range(20, 40):
            half = min(2 + (x - 20) * 2, 1 + (39 - x) // 2)
            rect("#bfcee5", x, 10 - half, 1, half)
            rect("#566886", x, 10, 1, half)
            rect("#ffffff", x, 10 - half, 1, 1)
        return icon

    def _accordion(self, parent, entries):
        panel = tk.Frame(parent, bg=PANEL, highlightthickness=1,
                                          highlightbackground=BORDER)
        viewport = tk.Canvas(panel, width=300, height=1, bg=PANEL, bd=0, highlightthickness=0)
        scroll = ttk.Scrollbar(panel, orient="vertical", command=viewport.yview)
        viewport.configure(yscrollcommand=scroll.set, yscrollincrement=1)
        viewport.pack(side="left", fill="both", expand=True)
        bar = tk.Frame(viewport, bg=PANEL)
        viewport.create_window(0, 0, window=bar, width=300, anchor="nw")

        def resize(_event):
            height = bar.winfo_reqheight()
            viewport.configure(height=height, scrollregion=(0, 0, 300, height))
            if height > parent.winfo_height() - 24:
                scroll.pack(side="right", fill="y")
            else:
                scroll.pack_forget()
                viewport.yview_moveto(0)

        bar.bind("<Configure>", resize)
        parent.bind("<Configure>", resize, add="+")

        buttons = []
        selected = None

        def select(button, scroll_to=True):
            nonlocal selected
            if selected is not button:
                if selected is not None:
                    selected.configure(image=self._spacer, bg=selected.base_color)
                selected = button
                self._preview_menu("accordion", button.menu_key)
                button.configure(image=self._pointer, bg=BORDER)
            if scroll_to and button.winfo_ismapped():
                top = button.winfo_rooty() - viewport.winfo_rooty()
                bottom = top + button.winfo_height() - viewport.winfo_height()
                viewport.yview_scroll(min(0, top) or max(0, bottom), "units")

        pointer_position = bar.winfo_pointerxy()

        def hover(event):
            nonlocal pointer_position
            position = (event.x_root, event.y_root)
            if pointer_position != position:
                pointer_position = position
                select(event.widget, False)

        def navigate(key):
            nonlocal pointer_position
            pointer_position = bar.winfo_pointerxy()
            visible = [b for b in buttons if b.winfo_ismapped()]
            if not visible:
                return
            if selected not in visible:
                select(visible[0])
            if key in ("up", "down"):
                index = visible.index(selected) + (1 if key == "down" else -1)
                target = visible[index % len(visible)]
                select(target)
                target.focus_set()
            elif key == "accept":
                selected.invoke()
            elif key in ("back", "left"):
                for header, content, _ in groups:
                    if content.winfo_manager():
                        header.invoke()
                        break
            elif key == "right":
                for header, content, _ in groups:
                    if selected == header:
                        if not content.winfo_manager():
                            header.invoke()
                        bar.after_idle(lambda frame=content: select(frame.winfo_children()[0]))
                        break

        panel.navigate = navigate

        def action(container, label, command, *, child=False):
            def activate():
                select(button)
                command()

            button = tk.Button(container, text=tr(label), command=activate, anchor="w", justify="left",
                               bg=BG if child else PANEL, fg=TEXT, activebackground=ACCENT,
                               activeforeground=ON_ACCENT, font=("Segoe UI", 10 if child else 11,
                               "normal" if child else "bold"), cursor="hand2", wraplength=216, image=self._spacer, compound="left",
                               padx=16 if child else 8, pady=6 if child else 9, bd=0, relief="flat",
                               highlightbackground=BG if child else PANEL, highlightcolor=ACCENT,
                               highlightthickness=1, takefocus=True)
            if label == "menu.ranked":
                self.ranked_label = button
            buttons.append(button)
            button.menu_key = label
            button.base_color = BG if child else PANEL
            button.bind("<Motion>", hover)
            button.bind("<FocusIn>", lambda _e: select(button))
            button.bind("<Button-4>", lambda _e: viewport.yview_scroll(-40, "units"))
            button.bind("<Button-5>", lambda _e: viewport.yview_scroll(40, "units"))
            button.bind("<MouseWheel>", lambda e: viewport.yview_scroll(-40 if e.delta > 0 else 40, "units"))
            return button

        groups = []

        def group(title, entries):
            section = tk.Frame(bar, bg=PANEL)
            section.pack(fill="x")

            def toggle():
                opening = not items.winfo_manager()
                for header, content, name in groups:
                    content.pack_forget()
                    header.configure(text="▸   " + name, fg=TEXT)
                if opening:
                    button.configure(text="▾   " + tr(title), fg=ACCENT_HI)
                    items.pack(fill="x")

            button = action(section, title, toggle)
            button.configure(text="▸   " + tr(title))
            button.pack(fill="x")
            items = tk.Frame(section, bg=BG)
            groups.append((button, items, tr(title)))
            for label, command in entries:
                action(items, label, command, child=True).pack(fill="x")

        for label, command in entries:
            if isinstance(command, list):
                group(label, command)
            else:
                action(bar, label, command).pack(fill="x")
        select(buttons[0])
        return panel

    def _preview_menu(self, style, key):
        if self.menu_selection[style] != key:
            self.menu_selection[style] = key
            self._redraw_background()

    def _menu_background(self):
        if self.profile_inventory:
            return "inventario.png"
        if self.profile_view:
            return "menu1.png"
        if self.extra_view:
            return self.extra_view.background_file
        if self.store_view:
            return "inventario.png" if self.store_view.owned else "tienda.png"
        if self.play_view_open:
            if self.section.get() == "tournaments":
                return "Torneo_2.png" if self.tournaments.category.get() == "casual" else "torneo_1.png"
            return "monte_myoboku.png" if self.section.get() == "koth" else "menu1.png"
        return {"menu.ranked": RankedPanel.background_file, "nav.koth": "monte_myoboku.png", "nav.tournaments": "torneo_1.png",
                "menu.missions": "misiones.png", "menu.collection": "coleccion.png",
                "store.nav": "tienda.png", "menu.inventory": "inventario.png",
                "menu.games": "juegos.png"}.get(self.menu_selection[self.v["menu_style"].get()], "menu1.png")

    def _navigation(self, parent):
        entries = [
            ("menu.pvp", lambda: self._open_play("casual")),
            ("menu.ranked", self.open_ranked),
            ("nav.koth", lambda: self._open_play("koth")),
            ("nav.tournaments", lambda: self._open_play("tournaments")),
            ("menu.missions", self.open_missions),
            ("menu.collection", [
                ("store.nav", self._open_store),
                ("menu.inventory", lambda: self._open_store(owned=True)),
                ("menu.games", self.open_games),
            ]),
        ]
        self._pointer = self._kunai(parent)
        self._spacer = tk.PhotoImage(master=parent, width=40, height=20)
        self._storm = ModeMenu(parent, lambda: entries, self._pointer,
                               lambda key: self._preview_menu("storm", key))
        self._classic = self._accordion(parent, entries)
        self._home_nav = self._storm if self.v["menu_style"].get() == "storm" else self._classic
        self.close_play_btn = PillButton(parent, text="× " + tr("nav.close_view"), style="Small.TButton",
                                        command=self._close_play)
        self._sync_navigation()

    def _change_menu(self):
        self._home_nav.pack_forget()
        self._home_nav = self._storm if self.v["menu_style"].get() == "storm" else self._classic
        self._sync_navigation()
        self._redraw_background()
        core.save_config({**self.raw(), "ignore_desync": False})

    def _sync_navigation(self):
        back_only = bool(self.profile_view and self.profile_view.public and not self.profile_view.favorites())
        in_view = bool(self.profile_view or self.play_view_open or self.extra_view or self.store_view)
        self._controls.show(self._controls.layout, back_only)
        if in_view:
            self._home_nav.pack_forget()
            views = self.close_play_btn.master.pack_slaves()
            if self.close_play_btn not in views:
                self.close_play_btn.pack(anchor="e", padx=22, before=views[0] if views else None)
        else:
            self.close_play_btn.pack_forget()
            if self._home_nav is self._storm:
                self._home_nav.pack(fill="both", expand=True)
            else:
                self._home_nav.pack(side="left", anchor="n", padx=22, pady=12)

        self.players_panel.sync()
        if hasattr(self, "_redraw_background"):
            self._redraw_background()

    def _open_history(self):
        if not self.backend.account or not self.backend.session:
            return
        if self.profile_view and not self.profile_view.public and not self.history_view:
            self.profile_view.pack_forget()
            self.history_view = FightHistory(self.session_view.master, self)
            self.history_view.pack(fill="both", expand=True, padx=22, pady=12)
            self.history_view.focus_set()

    def _destroy_history(self):
        if self.history_view is not None:
            self.history_view.destroy()
            self.history_view = None
            if self.profile_view:
                self.profile_view.pack(fill="both", expand=True)
                self.profile_view.focus_set()

    def _profile_inventory(self, category):
        self.profile_view.pack_forget()
        self.profile_inventory = StoreView(self.session_view.master, self, True)
        self.profile_inventory.select(category)
        self.profile_inventory.pack(fill="both", expand=True, padx=22, pady=12)
        self.focus_set()
        self._redraw_background()

    def _close_profile_inventory(self):
        self.profile_inventory.destroy()
        self.profile_inventory = None
        self.profile_view.pack(fill="both", expand=True)
        self.profile_view.update_artwork()
        self.profile_view.focus_set()
        self._redraw_background()

    def _open_store(self, owned=False):
        if not self.backend.account or not self.backend.session:
            self.open_account()
            return
        if self.store_view:
            return
        self.store_view = StoreView(self.session_view.master, self, owned)
        self._pack_store()
        self.focus_set()
        self._sync_navigation()

    def _pack_store(self):
        self.store_view.pack(side="left", fill="both", expand=True,
                             padx=(22, max(22, self.winfo_width() // 5)), pady=12)

    def _destroy_store(self):
        if self.store_view is not None:
            self.store_view.destroy()
            self.store_view = None

    def _open_play(self, section):
        if self.ranked_queue.ticket:
            self.ranked_queue.notice(tr("queue.block"))
            return
        self.focus_set()
        self._destroy_store()
        self._destroy_history()
        self.play_view_open = True
        self._show_home_mascot()
        self.section.set(section)
        if section == "koth" and not self.koth_panel._connected():
            self.koth_menu.step = "category"
            self.koth_menu.cursor = self.koth_category.get()
            self.koth_menu.render()
        if section == "tournaments":
            self.tournaments.categories.select("official")
            self.tournaments.point(self.tournaments.categories)
        if section == "casual":
            self.match_viewport.after(10, self.match_viewport.yview_moveto, 0)
            if not (self.backend.running or self._after_sync or self._after_allow):
                self.battle_step = "connection"
                self.transport_expanded = False
                self.transport_cursor = self.casual_transport.get()
            self._point_battle()
        self._select_section()
        self.session_view.pack(fill="both", expand=True)
        self._sync_navigation()
        self.match_card.after(40, self.match_card.refresh)

    def _close_play(self):
        if self.profile_inventory:
            self._close_profile_inventory()
            return
        if self.history_view:
            self._destroy_history()
            return
        if self.profile_view and self.profile_view.edit is not None:
            self.profile_view.adjust("back")
            return
        if self.profile_view:
            self._close_profile()
            return
        if isinstance(self.extra_view, RankedPanel) and self.extra_view.board:
            self.extra_view.back()
            return
        if self.extra_view:
            self.extra_view.destroy()
            self.extra_view = None
        self.focus_set()
        if self.section.get() == "casual":
            self._close_zerotier_rooms()
            self._watch_target = self._watch_details = None
            self.rooms_tree.selection_remove(*self.rooms_tree.selection())
        self._destroy_store()
        self._destroy_history()
        self.play_view_open = False
        self.session_view.pack_forget()
        self._sync_navigation()
        self._show_home_mascot()
        self._redraw_background()

    def _side_panel(self, title, background, width):
        panel = self.extra_view = SidePanel(self.session_view.master, tr(title), background, width)
        panel.pack(anchor="nw", padx=22, pady=12)
        self.focus_set()
        self._sync_navigation()
        return panel

    def open_ranked(self):
        self.extra_view = RankedPanel(self)
        self.extra_view.pack(anchor="nw", padx=22, pady=12)
        self.focus_set()
        self._sync_navigation()

    def open_missions(self):
        panel = self._side_panel("menu.missions", "misiones.png", 365)
        panel.session = self.backend.session
        body = panel.body
        status = tk.Label(body, bg=PANEL, fg=TEXT, wraplength=340, justify="left")
        status.pack(anchor="w", pady=8)
        if not self.backend.session:
            login = PillButton(body, text=tr("acct.login"), command=self.open_account)
            login.pack(fill="x")
            panel.controls([login])
            return
        bars = {}
        for key, goal in (("total", 3), ("wins", 5)):
            label = tk.Label(body, bg=PANEL, fg=TEXT, font=("Segoe UI", 11, "bold"))
            label.pack(anchor="w", pady=(10, 4))
            progress = ttk.Progressbar(body, maximum=goal)
            progress.pack(fill="x", pady=(0, 10))
            bars[key] = label, progress, goal

        def done(stats, error):
            if not panel.winfo_exists():
                return
            refresh.configure(state="normal")
            status.configure(text=tr("history.error" if error else "missions.progress"))
            if not error:
                for key, (label, progress, goal) in bars.items():
                    value = min(stats[key], goal)
                    label.configure(text=f"{tr('stats.' + key)}   {value} / {goal}", fg=GREEN if value == goal else TEXT)
                    progress.configure(value=value)

        def load(force=True):
            refresh.configure(state="disabled")
            status.configure(text=tr("history.loading"))
            self.profile_cache.load(self, done, force)

        refresh = PillButton(body, text=tr("store.refresh"), command=load)
        refresh.pack(fill="x", pady=8)
        panel.controls([refresh])
        load(False)

    def open_games(self):
        window = self._side_panel("menu.games", "juegos.png", 565)
        content = window.body
        buttons = {}
        for crc, game in core.GAMES.items():
            card = RoundFrame(content, radius=14, padx=14, pady=10)
            card.pack(fill="x", pady=(0, 8))
            inner = card.inner
            self._label(inner, tr(f"menu.{game}"))
            self._note(inner, tr("games.details", crc=crc), wrap=530)
            actions = tk.Frame(inner, bg=PANEL)
            actions.pack(fill="x", pady=(8, 0))
            rom = PillButton(actions, text=tr("games.download"), style="Small.TButton", state="disabled")
            bios = PillButton(actions, text=tr("games.bios_link"), style="Small.TButton", state="disabled")
            rom.pack(side="left", padx=(0, 8))
            bios.pack(side="left")
            buttons[game] = rom, bios

        catalog_status = tk.StringVar(window, value=tr("games.loading_links"))
        tk.Label(content, textvariable=catalog_status, bg=BG, fg=DIM, anchor="w", justify="left",
                 wraplength=550).pack(fill="x", pady=(0, 8))

        def apply_links(links, error):
            if error is not None:
                catalog_status.set(tr("games.links_failed"))
                return
            pending = False
            for game, (rom, bios) in buttons.items():
                urls = links.get(game, {})
                rom_url, bios_url = urls.get("rom_url"), urls.get("bios_url")
                if rom_url:
                    rom.configure(state="normal", command=lambda url=rom_url: webbrowser.open(url))
                if bios_url:
                    bios.configure(state="normal", command=lambda g=game, url=bios_url, b=bios:
                                   self._download_bios(window, g, url, b, catalog_status))
                pending |= not (rom_url and bios_url)
            catalog_status.set(tr("games.pending_links") if pending else "")

        self._window_task(window, lambda: game_downloads(DEFAULT_URL), apply_links)

        status = tk.StringVar(window, value=tr("games.open_pcsx2"))
        validate = PillButton(content, text=tr("games.validate"), style="Small.TButton",
                              command=lambda: self._validate_catalog(window, validate, status))
        validate.pack(anchor="w", pady=(4, 0))
        tk.Label(content, textvariable=status, bg=BG, fg=TEXT, anchor="w", justify="left",
                 wraplength=550).pack(fill="x", pady=(8, 0))

        window.controls([b for pair in buttons.values() for b in pair] + [validate])

    def _download_bios(self, window, game, url, button, status):
        def automatic():
            folder = Path.home() / "Downloads"
            try:
                folder.mkdir(exist_ok=True)
                path = folder / f"{game.upper()}-BIOS.bin"
                suffix = 1
                while path.exists():
                    path = folder / f"{game.upper()}-BIOS-{suffix}.bin"
                    suffix += 1
            except OSError as exc:
                status.set(tr("games.bios_failed", error=exc))
                return
            self._save_catalog_bios(window, game, url, button, status, path)

        def choose():
            filename = filedialog.asksaveasfilename(parent=window, title=tr("games.bios_save"),
                                               initialfile=f"{game.upper()}-BIOS.bin", defaultextension=".bin",
                                               filetypes=[("BIOS", "*.bin"), ("*", "*")])
            if filename:
                self._save_catalog_bios(window, game, url, button, status, filename)

        self._options = ActionPrompt(self, tr("games.bios_save"), [
            (tr("games.save_default"), automatic), (tr("games.save_as"), choose)])

    def _save_catalog_bios(self, window, game, url, button, status, filename):
        button.configure(state="disabled")
        status.set(tr("games.bios_downloading", game=game.upper()))

        def finished(_value, error):
            button.configure(state="normal")
            if error is not None:
                status.set(tr("games.bios_failed", error=error))
            else:
                status.set(tr("games.bios_saved", path=filename))

        self._window_task(window, lambda: save_bios(url, Path(filename)), finished)

    def _validate_catalog(self, window, button, status):
        if self.backend.running or self._koth_pending:
            status.set(tr("err.busy"))
            return

        status.set(tr("run.testing_pine"))
        button.configure(state="disabled")
        def finished(value, error):
            game, crc = value if error is None else (None, None)
            if error is not None:
                message = tr("dlg.game_pine", exc=error)
            elif game is None:
                message = tr("log.game_unknown", crc=crc or "?")
            else:
                message = tr("games.valid", game=tr(f"menu.{game}"), crc=crc)
            status.set(message)
            button.configure(state="normal")

        self._window_task(window, lambda: core.detect_game(core.FIXED["pine_slot"]), finished)

    def _window_task(self, window, work, done):
        result = queue.SimpleQueue()

        def run():
            try:
                result.put((work(), None))
            except Exception as exc:
                result.put((None, str(exc)))

        def poll():
            if not window.winfo_exists():
                return
            try:
                value, error = result.get_nowait()
            except queue.Empty:
                self.after(80, poll)
                return
            done(value, error)

        threading.Thread(target=run, daemon=True).start()
        self.after(80, poll)

    def _build_background(self, head, body, *columns, sidebar_mascot=None):
        self._redraw_background = lambda: None
        previews = [(self.rooms_preview, self.rooms_tree), (self.koth_panel.list_background, self.koth_panel.tree)]
        for tree in (self.tournaments.listing, self.tournaments.bracket):
            preview = self._tree_preview(tree)
            previews.append((preview, tree))
            # Rows can arrive asynchronously after the background is already visible.
            scroll = tree.scrollbar
            def changed(first, last, t=tree, p=preview, bar=scroll):
                bar.set(first, last)
                self._sync_tree_preview(p, t)
            tree.configure(yscrollcommand=changed)
        if Image is None:
            return
        backdrop_canvases = [canvas for canvas in (self.brand, self.account_banner, self._storm, self.home_mascot, sidebar_mascot)
                            if canvas is not None]
        assets = Path(__file__).with_name("assets")
        default_path = assets / "Banner_Menu" / "menu1.png"
        fallback_path = assets / "background" / "background1.png"
        artwork = None
        loaded_id = None
        layers = []
        for frame in (head, *head.artwork_columns, body, *columns):
            layer = tk.Label(frame, bd=0, highlightthickness=0, bg=BG)
            layer.place(x=0, y=0, relwidth=1, relheight=1, bordermode="outside")
            layer.lower()
            layers.append((frame, layer))

        pending = None

        def redraw():
            nonlocal pending, artwork, loaded_id
            pending = None
            body_top = body.winfo_y() - head.winfo_y()
            width, height = body.winfo_width(), body_top + body.winfo_height()
            if min(width, height) <= 1:
                return
            source_key = self._menu_background()
            if source_key != loaded_id:
                loaded_id, artwork = source_key, None
                candidates = [assets / "Banner_Menu" / source_key, default_path, fallback_path]
                for path in candidates:
                    try:
                        with Image.open(path) as source:
                            background = Image.new("RGBA", source.size, BG)
                            background.alpha_composite(source.convert("RGBA"))
                    except OSError:
                        continue
                    if path == fallback_path:
                        background = background.crop((0, 28, background.width, background.height))
                    background = background.convert("RGB")
                    artwork = Image.blend(background, Image.new("RGB", background.size, BG), 0.22)
                    break
            if artwork is None:
                return
            resample = getattr(Image, "Resampling", Image).LANCZOS
            profile = self.profile_view
            if profile and profile.winfo_ismapped() and profile.scene is not None:
                fitted = fit_scene(profile.scene, (width, height), profile.layout)
            else:
                fitted = ImageOps.fit(artwork, (width, height), method=resample)
            def crop(frame):
                x = frame.winfo_rootx() - head.winfo_rootx()
                y = frame.winfo_rooty() - head.winfo_rooty()
                return fitted.crop((x, y, x + frame.winfo_width(), y + frame.winfo_height()))

            if profile and profile.winfo_ismapped():
                profile.backdrop(crop(profile))
            for frame, layer in layers:
                if frame.winfo_ismapped():
                    layer.background_image = ImageTk.PhotoImage(crop(frame), master=body)
                    layer.configure(image=layer.background_image)

            for canvas in backdrop_canvases:
                if canvas.winfo_ismapped():
                    canvas.background_image = ImageTk.PhotoImage(crop(canvas), master=body)
                    canvas.itemconfigure("backdrop", image=canvas.background_image)
            for preview, tree in previews:
                wrap = preview.master
                if wrap.winfo_ismapped() and min(wrap.winfo_width(), wrap.winfo_height()) > 1:
                    image = crop(wrap)
                    preview.artwork = Image.blend(image, Image.new("RGB", image.size, PANEL), 0.22)
                    preview.bounds = None
                    self._sync_tree_preview(preview, tree)

        def schedule(_event=None):
            nonlocal pending
            if pending is not None:
                body.after_cancel(pending)
            pending = body.after(40, redraw)

        def cancel(_event):
            if pending is not None:
                body.after_cancel(pending)

        for frame, _layer in layers:
            frame.bind("<Configure>", schedule, add="+")
            frame.bind("<Map>", schedule, add="+")
        for preview, _tree in previews:
            for event in ("<Configure>", "<Map>"):
                preview.master.bind(event, schedule, add="+")
        for canvas in backdrop_canvases:
            canvas.bind("<Configure>", schedule, add="+")
            canvas.bind("<Map>", schedule, add="+")
        body.bind("<Destroy>", cancel, add="+")
        self._redraw_background = schedule
        schedule()

    @staticmethod
    def _fetch_header_poster(kind, item_id=None):
        maximum = 1024 * 1024
        url = f"{DEFAULT_URL}/api/netplay/store/news/header/{kind}/"
        if item_id is not None:
            url += f"?id={item_id}"
        request = Request(url, headers={"User-Agent": UA})
        opener = build_opener(NoRedirect(), HTTPSHandler(context=ssl_context()))
        with opener.open(request, timeout=8) as response:
            if response.headers.get("X-Netplay-News-Kind") != kind:
                return None
            data = response.read(maximum + 1)
        if len(data) > maximum:
            return None
        with Image.open(io.BytesIO(data), formats=("JPEG",)) as source:
            if source.width <= 960 and source.height <= 600:
                return source.copy()
        return None

    def _rotate_header_news(self, poster, show_image):
        league = ("league", None)
        entries = []
        cache = {}
        pending = set()
        current = None
        rotation_job = refresh_job = None
        press_x = None

        def stop_rotation():
            nonlocal rotation_job
            if rotation_job is not None:
                poster.after_cancel(rotation_job)
                rotation_job = None

        def schedule_rotation():
            nonlocal rotation_job
            stop_rotation()
            if len(entries) > 1 and press_x is None:
                rotation_job = poster.after(8000, lambda: move(1))

        def fetch(entry, direction):
            if entry in pending:
                return
            pending.add(entry)

            def downloaded(image, _error):
                pending.remove(entry)
                if entry not in entries:
                    return
                if image is not None:
                    cache[entry] = image
                if entry == current:
                    show_image(image, direction)

            self._window_task(poster, lambda: self._fetch_header_poster(*entry), downloaded)

        def select(entry, direction=0):
            nonlocal current
            current = entry
            if entry in cache:
                show_image(cache[entry], direction)
            else:
                show_image(None)
                fetch(entry, direction)
            schedule_rotation()
            if len(entries) > 1:
                index = entries.index(entry)
                for neighbor in (entries[(index + 1) % len(entries)], entries[index - 1]):
                    if neighbor not in cache:
                        fetch(neighbor, 0)

        def move(direction):
            if len(entries) > 1:
                select(entries[(entries.index(current) + direction) % len(entries)], direction)

        def press(event):
            nonlocal press_x
            press_x = event.x_root
            stop_rotation()

        def release(event):
            nonlocal press_x
            if press_x is not None:
                direction = -1 if event.x_root - press_x <= -16 else 1
                press_x = None
                move(direction)

        def fetch_catalog():
            result = api_call(DEFAULT_URL, "GET", "/api/netplay/store/news/header/update/list/",
                              follow_redirects=False)
            try:
                image = self._fetch_header_poster(*league)
            except HTTPError as error:
                if error.code != 404:
                    raise
                image = None
            ids = [item_id for item_id in result["ids"] if type(item_id) is int and item_id > 0]
            return image, ids

        def refresh():
            nonlocal refresh_job
            refresh_job = None
            self._window_task(poster, fetch_catalog, refreshed)

        def refreshed(catalog, error):
            nonlocal current, refresh_job
            refresh_job = poster.after(8000, refresh)
            if error is not None:
                return
            image, ids = catalog
            previous_league = cache.get(league)
            entries[:] = ([league] if image is not None else []) + [("update", item_id) for item_id in ids]
            for entry in cache.keys() - set(entries):
                del cache[entry]
            if image is not None:
                cache[league] = image
            poster.configure(cursor="hand2" if len(entries) > 1 else "")
            if not entries:
                stop_rotation()
                current = None
                show_image(None)
            elif current not in entries:
                select(entries[0])
            else:
                if current == league and image != previous_league:
                    show_image(image)
                if len(entries) < 2 or rotation_job is None:
                    schedule_rotation()

        def stop(_event):
            stop_rotation()
            if refresh_job is not None:
                poster.after_cancel(refresh_job)

        poster.bind("<ButtonPress-1>", press, add="+")
        poster.bind("<ButtonRelease-1>", release, add="+")
        poster.bind("<ButtonRelease-3>", lambda _event: move(-1), add="+")
        poster.bind("<Destroy>", stop, add="+")
        refresh()

    def _header(self):
        head = tk.Frame(self, bg=BG, padx=22, pady=34)
        head.pack(fill="x")
        head.artwork_columns = ()
        brand_parent = account_parent = head
        poster = None
        self._brand_logo = None
        if Image is not None:
            logo_path = Path(__file__).with_name("assets") / "logo_naruto.png"
            try:
                with Image.open(logo_path) as source:
                    logo = source.convert("RGBA")
                logo = logo.crop(logo.getbbox())
                logo.thumbnail((80, 64), getattr(Image, "Resampling", Image).LANCZOS)
                self._brand_logo = ImageTk.PhotoImage(logo, master=head)
            except OSError:
                pass
            head.configure(height=132)
            brand_parent = tk.Frame(head, bg=BG)
            account_parent = tk.Frame(head, bg=BG)
            head.artwork_columns = (brand_parent, account_parent)
            poster = tk.Canvas(head, bg=BG, bd=0, highlightthickness=0)
            poster.image = poster.artwork = None
            slide_job = None

            def layout_header(_event=None):
                available = max(0, head.winfo_width() - 44)
                brand_width = self.brand.winfo_reqwidth()
                if _event is not None and poster.artwork is not None:
                    set_poster(poster.artwork)
                    return
                news_width = poster.image.width() + 32 if poster.image else 0
                if news_width and available >= brand_width + news_width + 320:
                    poster.place(x=22 + brand_width + 16, rely=.5, anchor="w", bordermode="outside")
                else:
                    poster.place_forget()
                    news_width = 0
                brand_parent.place_configure(relwidth=0, width=brand_width)
                account_parent.place_configure(relwidth=0, width=max(1, available - brand_width - news_width))

            def stop_slide(_event=None):
                nonlocal slide_job
                if slide_job is not None:
                    poster.after_cancel(slide_job)
                    slide_job = None

            def set_poster(artwork, direction=0):
                stop_slide()
                poster.artwork = artwork
                if artwork is None:
                    poster.delete("all")
                    poster.image = None
                    poster.place_forget()
                    layout_header()
                    return
                resample = getattr(Image, "Resampling", Image).LANCZOS
                room = head.winfo_width() - 44 - self.brand.winfo_reqwidth() - 32 - 350
                scale = min(124 / artwork.height, max(90, min(room, 280)) / artwork.width)
                size = (max(1, round(artwork.width * scale)), max(1, round(artwork.height * scale)))
                previous = poster.image
                poster.image = ImageTk.PhotoImage(artwork.resize(size, resample), master=poster)
                poster.configure(width=size[0], height=size[1])
                poster.delete("all")
                center_x, center_y = size[0] / 2, size[1] / 2
                incoming = poster.create_image(center_x, center_y, image=poster.image)
                if previous is not None and direction:
                    outgoing = poster.create_image(center_x, center_y, image=previous)
                    poster.tag_raise(incoming)
                    distance = -direction * (size[0] + previous.width()) / 2
                    started = time.monotonic()

                    def slide():
                        nonlocal slide_job
                        progress = min(1.0, (time.monotonic() - started) / 0.36)
                        remaining = (1 - progress) ** 3
                        poster.coords(outgoing, center_x - distance * (1 - remaining), center_y)
                        poster.coords(incoming, center_x + distance * remaining, center_y)
                        if progress < 1:
                            slide_job = poster.after(16, slide)
                        else:
                            slide_job = None
                            poster.delete(outgoing)

                    slide()
                layout_header()

            poster.bind("<Destroy>", stop_slide, add="+")

            brand_parent.place(x=22, rely=.5, anchor="w", relwidth=.5, width=-22, height=64,
                               bordermode="outside")
            account_parent.place(relx=1, x=-22, rely=.5, anchor="e", relwidth=.5, width=-22,
                                 height=64, bordermode="outside")
        if self._brand_logo is None and hasattr(self, "_app_icon"):
            self._brand_logo = self._app_icon.subsample(8, 8)
        self.brand = self._make_brand(brand_parent)
        self.brand.pack(side="left")
        if poster is not None:
            head.bind("<Configure>", layout_header, add="+")
            self._rotate_header_news(poster, set_poster)
        self._home_account = self._account_strip(account_parent)
        return head

    def _make_brand(self, parent):
        font = tkfont.Font(font=("Segoe UI", 21, "bold"))
        subtitle = tkfont.Font(font=("Segoe UI", 11, "bold"))
        title_x = self._brand_logo.width() + 16 if self._brand_logo else 18
        width = title_x + font.measure(APP_NAME) + 4
        brand = tk.Canvas(parent, width=width, height=64, bg=BG, bd=0, highlightthickness=0)
        brand.create_image(0, 0, anchor="nw", tags="backdrop")
        if self._brand_logo:
            brand.create_image(0, 32, image=self._brand_logo, anchor="w")
        else:
            brand.create_rectangle(0, 10, 5, 54, fill=ACCENT, outline="")
        for text, y, face, color, tag in (
            (APP_NAME, 20, font, TEXT, "title"),
            (APP_SUBTITLE, 50, subtitle, ACCENT_HI, "subtitle"),
        ):
            for offset, fill in ((1, BG), (0, color)):
                brand.create_text(title_x + offset, y + offset, text=text, anchor="w",
                                  font=face, fill=fill, tags=tag)
        brand.fonts = font, subtitle
        return brand

    # ---- faixa da conta (cabecalho)
    def _account_strip(self, parent):
        self.account_banner = None
        if self._build_account_banner(parent):
            return self.account_banner
        strip = RoundFrame(parent, radius=16, padx=12, pady=7, stretch=False)
        strip.pack(side="right")
        inner = strip.inner
        self.acct_av = AvatarView(inner, 30, bg=PANEL)
        self.acct_av.pack(side="left")
        box = tk.Frame(inner, bg=PANEL)
        box.pack(side="left", padx=(10, 0))
        self.acct_name = tk.Label(box, text=tr("acct.guest"), bg=PANEL, fg=TEXT, font=("Segoe UI", 10, "bold"),
                                  anchor="w")
        self.acct_name.pack(anchor="w")
        self.acct_sub = tk.Label(box, text=tr("acct.login"), bg=PANEL, fg=ACCENT, font=("Segoe UI", 8, "bold"),
                                 anchor="w")
        self.acct_sub.pack(anchor="w")
        for w in (strip, inner, self.acct_av, box, self.acct_name, self.acct_sub):
            w.configure(cursor="hand2")
            w.bind("<Button-1>", lambda _e: self.open_account())
        return strip

    def _load_banner_frames(self, path, parent):
        frames = []
        try:
            with Image.open(path) as source:
                shade = Image.new("RGBA", (410, 60), BG)
                mask = Image.new("L", (410, 1))
                mask.putdata([max(0, min(170, (260 - x) * 2)) for x in range(410)])
                mask = mask.resize(shade.size)
                for frame in ImageSequence.Iterator(source):
                    artwork = frame.convert("RGBA")
                    red, green, blue, alpha = artwork.split()
                    lowest_channel = ImageChops.darker(ImageChops.darker(red, green), blue)
                    white = lowest_channel.point(lambda value: 255 if value >= 225 else 0)
                    # Remove only near-white pixels connected to the outside of the artwork.
                    exterior = ImageOps.expand(white, border=1, fill=255)
                    ImageDraw.floodfill(exterior, (0, 0), 128)
                    exterior = exterior.crop((1, 1, artwork.width + 1, artwork.height + 1))
                    artwork.putalpha(ImageChops.multiply(alpha, exterior.point(
                        lambda value: 0 if value == 128 else 255
                    )))
                    artwork = artwork.resize((410, 60), getattr(Image, "Resampling", Image).LANCZOS)
                    alpha = artwork.getchannel("A")
                    artwork = Image.composite(shade, artwork, mask)
                    artwork.putalpha(alpha)
                    frames.append((ImageTk.PhotoImage(artwork, master=parent),
                                   max(20, frame.info.get("duration", 100))))
        except (OSError, ValueError):
            return []

        return frames

    def _selected_banner_frames(self, parent):
        selected = self._banner_path(self.v["banner_id"].get(), self.v["banner_version"].get())
        if selected is not None and selected.is_file():
            return self._load_banner_frames(selected, parent)
        return []

    def _reload_account_banner(self):
        if self.account_banner is not None:
            self.account_banner.show_frames(self._selected_banner_frames(self.account_banner))

    def _build_account_banner(self, parent):
        if Image is None:
            return False
        width, height = 410, 60
        canvas = self.account_banner = self.acct_av = AvatarView(
            parent, 27, bg=BG, origin=(12, (height - 38) // 2), transparent=True
        )
        canvas.configure(width=width, height=height, cursor="hand2")
        canvas.pack(side="right")
        canvas.create_image(0, 0, anchor="nw", tags="backdrop")
        banner = canvas.create_image(0, 0, anchor="nw")
        canvas.tag_lower(banner, "avatar")
        canvas.tag_lower("backdrop")
        canvas.create_text(60, height // 2 - 8, anchor="w", fill=TEXT,
                           font=("Segoe UI", 10, "bold"), tags="account_name")
        canvas.create_text(60, height // 2 + 10, anchor="w", fill=ACCENT_HI,
                           font=("Segoe UI", 8, "bold"), tags="account_sub")
        canvas.create_image(0, 32, anchor="e", tags="village_band")
        canvas.create_image(0, 30, anchor="e", tags="country_flag")
        self._account_text(tr("acct.guest"), tr("acct.login"))
        canvas.bind("<Button-1>", lambda _event: self.open_account())

        timer = None
        frames = []

        def animate(index):
            nonlocal timer
            photo, delay = frames[index]
            canvas.itemconfigure(banner, image=photo)
            if len(frames) > 1:
                timer = canvas.after(delay, animate, (index + 1) % len(frames))

        def stop(_event=None):
            nonlocal timer
            if timer is not None:
                canvas.after_cancel(timer)
                timer = None

        def show_frames(sequence):
            nonlocal frames
            stop()
            frames = sequence
            canvas.has_artwork = bool(frames)
            self._layout_origin_banner(canvas.winfo_width())
            canvas.itemconfigure("default_banner", state="hidden" if frames else "normal")
            if frames:
                animate(0)
            else:
                canvas.itemconfigure(banner, image="")

        def resize(event):
            self._layout_origin_banner(event.width)
            canvas.delete("default_banner")
            _pill(canvas, event.width, height, PANEL, BORDER, tag="default_banner")
            canvas.tag_lower("default_banner", banner)
            canvas.tag_raise("default_banner", "backdrop")
            if frames:
                canvas.itemconfigure("default_banner", state="hidden")

        canvas.show_frames = show_frames
        canvas.bind("<Configure>", resize, add="+")
        canvas.bind("<Destroy>", stop, add="+")
        self._reload_account_banner()
        return True

    def _show_origin_banner(self):
        canvas = self.account_banner
        if canvas is None:
            return
        canvas.badge_images = []
        for index, tag in enumerate(("village_band", "country_flag")):
            image = ""
            if self.backend.account and len(self.ninja_badges) > index:
                item = self.ninja_badges[index]
                image = tk.PhotoImage(master=canvas, data=item.get("band", item["icon"]))
                canvas.badge_images.append(image)
            canvas.itemconfigure(tag, image=image)
        canvas.small_badges = [image.subsample(2) for image in canvas.badge_images]
        self._layout_origin_banner(canvas.winfo_width())

    def _layout_origin_banner(self, width):
        canvas = self.account_banner
        custom = getattr(canvas, "has_artwork", False)
        images = getattr(canvas, "small_badges" if custom else "badge_images", ())
        # Leave the right side of illustrated banners clear for the character.
        edge = min(width - 15, 245) if custom else width - 15
        gap = 6 if custom else 9
        reserved = sum(image.width() + gap for image in images)
        for tag in ("account_name", "account_sub"):
            text = getattr(canvas, tag, "")
            font = tkfont.Font(font=canvas.itemcget(tag, "font"))
            limit = max(20, edge - 60 - (0 if custom and tag == "account_name" else reserved))
            if font.measure(text) > limit:
                while text and font.measure(text + "…") > limit:
                    text = text[:-1]
                text += "…"
            canvas.itemconfigure(tag, text=text)

        right = edge
        if custom:
            subtitle = canvas.bbox("account_sub")
            right = (subtitle[2] if subtitle else 60) + reserved
        for tag, image in zip(("village_band", "country_flag"), images):
            canvas.itemconfigure(tag, image=image)
            canvas.coords(tag, right, 41 if custom else (32 if tag == "village_band" else 30))
            right -= image.width() + gap

    def _account_text(self, name=None, subtitle=None):
        if self.account_banner is not None:
            if name is not None:
                self.account_banner.account_name = name
            if subtitle is not None:
                self.account_banner.account_sub = subtitle
            self._layout_origin_banner(self.account_banner.winfo_width())
        else:
            if name is not None:
                self.acct_name.configure(text=name)
            if subtitle is not None:
                self.acct_sub.configure(text=subtitle)

    def open_account(self, public=None):
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.lift()
            return
        if not self.backend.account:
            self.dialog = DiscordDialog(self)
            return
        if self.profile_view and self.profile_view.public and not public:
            self._close_profile()
        if self.profile_view or self.backend.running:
            return
        for view in (self.extra_view, self.store_view, self.session_view):
            if view:
                view.pack_forget()
        self.profile_view = ProfileView(self.session_view.master, self, public)
        self.profile_view.pack(fill="both", expand=True)
        self.profile_view.focus_set()
        self._sync_navigation()

    def _close_profile(self):
        if self.profile_inventory:
            self._close_profile_inventory()
        self._destroy_history()
        self.profile_view.destroy()
        self.profile_view = None
        self.focus_set()
        if self.extra_view:
            self.extra_view.pack(anchor="nw", padx=22, pady=12)
        elif self.store_view:
            self._pack_store()
        elif self.play_view_open:
            self.session_view.pack(fill="both", expand=True)
        self._sync_navigation()
        self._redraw_background()

    def set_store_balance(self, points, session):
        if self.backend.account and session == self.backend.session and self.store_view is not None:
            self.store_view.set_balance(points)

    def _refresh_account(self):
        acc, png = self.backend.account, self.backend.avatar_png
        if self._home_nav is self._storm:
            self._home_nav.draw()
        self._sync_navigation()
        self._account_text(acc["nick"] if acc else tr("acct.guest"),
                           tr("acct.profile") if acc else tr("acct.login"))
        self._show_origin_banner()
        self.acct_av.set(png if acc else None, acc["nick"][:1] if acc else "?")
        self._nick_hint()
        self._sync_admin()
        self._set_buttons(self.backend.running)           # PREPARE so existe para o dono

    def _on_acct(self, op, ok, err):
        if self.profile_cache.session != self.backend.session:
            self.profile_cache.clear()
        if not self.backend.account or (ok and op in ("login", "restore")):
            self.social_session = self.backend.session if self.backend.account else None
            if isinstance(self._options, PlayerMenu):
                self._options.close()
            self.players_panel.sync()
        if self.profile_view:
            self.profile_view.on_result(op, ok, err)
        if isinstance(self.extra_view, RankedPanel) and self.extra_view.session != self.backend.session:
            self.extra_view.reload()
        if self.extra_view and self.extra_view.background_file == "misiones.png" and self.extra_view.session != self.backend.session:
            self.extra_view.destroy()
            self.extra_view = None
            if not self.profile_view:
                self.open_missions()
        view = self.history_view or self.store_view
        if view is not None and (not self.backend.account or view.session != self.backend.session):
            self._close_play()
        if not self.backend.account or (op == "login" and ok):
            self.ninja_badges = []
        self._refresh_account()
        if op == "restore":
            if ok:
                self._log(tr("log.signed_in", nick=self.backend.account["nick"]), "success")
            else:
                self._log(tr("log.login_not_restored", err=err), "warn")
        elif op == "logout":
            self._log(tr("log.signed_out"), "info")
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.on_result(op, ok, err)
        if self._ninja and self._ninja.session != self.backend.session:
            self._ninja.close()
        if ok and op in ("restore", "login"):
            self._load_ninja()
            self.profile_cache.load(self)

    def _load_ninja(self, edit=False):
        session = self.backend.session
        if not session or not self.backend.account:
            return

        request = self._ninja_request = object()

        def ready(data, error, retries=2):
            if (request is not self._ninja_request or session != self.backend.session
                    or not self.backend.account or self._ninja):
                return
            if error or not isinstance(data, dict):
                self._log(tr("ninja.error"), "warn")
                if edit:
                    messagebox.showwarning(tr("ninja.review"), tr("ninja.error"), parent=self)
                return
            self.ninja_badges = data.get("badges", [])
            self._show_origin_banner()
            if data.get("complete") and not edit:
                if self.profile_view:
                    self.profile_view.show_badges()
                return
            if not all(data.get(field) for field in ("villages", "countries", "icons")):
                self._log(tr("ninja.error"), "warn")
                return
            if (self._options or self.dialog or self.backend.running or self._other_grab()
                    or (self.play_view_open and not edit)):
                self.after(800, lambda: ready(data, None, retries))
                return
            panel = NinjaOrigin(self, data, session)
            self._ninja = panel
            try:
                panel.present()
            except tk.TclError as exc:
                # Tk can reject the grab while another window is closing.
                panel.close()
                if retries:
                    self.after(200, lambda: ready(data, None, retries - 1))
                else:
                    self._log(f"{tr('ninja.error')} ({exc})", "warn")
                    messagebox.showwarning(tr("ninja.review"), tr("ninja.error"), parent=self)
            except Exception:
                panel.close()
                raise

        self._window_task(self, lambda: ninja_request(session, edit=edit), ready)

    def _card(self, parent, number, title):
        card = RoundFrame(parent, radius=18, padx=16, pady=14)
        card.pack(fill="x", pady=(0, 13))
        inner = card.inner
        head = tk.Frame(inner, bg=PANEL)
        head.pack(fill="x", pady=(0, 6))
        tk.Label(head, text=number, bg=ACCENT, fg=ON_ACCENT, font=("Segoe UI", 9, "bold"), width=2).pack(side="left")
        tk.Label(head, text=title, bg=PANEL, fg=TEXT, font=("Segoe UI", 11, "bold")).pack(side="left", padx=(9, 0))
        return inner

    def _label(self, parent, text):
        tk.Label(parent, text=text, bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(7, 3))

    def _note(self, parent, text, wrap=300):
        tk.Label(parent, text=text, bg=PANEL, fg=DIM, font=("Segoe UI", 8), wraplength=wrap,
                 justify="left").pack(anchor="w", pady=(5, 0))

    # ---- card unico: jogador + partida + executar (o nick vem do Discord: nao ha campo)
    def _scroll_match_card(self, event):
        widget = event.widget
        if self.profile_view and str(widget).startswith(str(self.profile_view)):
            direction = -1 if event.num == 4 or event.delta > 0 else 1
            self.profile_view.navigate("left" if direction < 0 else "right")
            return "break"
        while widget is not None:
            if widget == self.match_viewport:
                step = -1 if event.num == 4 or event.delta > 0 else 1
                widget.yview_scroll(step, "units")
                return
            widget = getattr(widget, "master", None)

    def _card_main(self, parent):
        viewport = self.match_viewport = tk.Canvas(parent, bg=BG, bd=0, highlightthickness=0, height=1)
        scroll = ttk.Scrollbar(parent, orient="vertical", command=viewport.yview)
        viewport.configure(yscrollcommand=scroll.set)
        viewport.pack(fill="x")
        card = self.match_card = RoundFrame(viewport, radius=18, padx=16, pady=8)
        window = viewport.create_window(0, 0, anchor="nw", window=card, width=360)

        def fit_card(_event):
            height = card.winfo_reqheight()
            if height > parent.winfo_height():
                scroll.pack(side="right", fill="y", before=viewport)
            else:
                scroll.pack_forget()
                viewport.yview_moveto(0)
            width = viewport.winfo_width()
            viewport.itemconfigure(window, width=width)
            viewport.configure(height=height, scrollregion=(0, 0, width, height))

        for widget in (card, parent, viewport):
            widget.bind("<Configure>", fit_card, add="+")
        inner = card.inner
        self.match_title = tk.Label(inner, bg=PANEL, fg=TEXT, font=("Segoe UI", 11, "bold"))
        self.match_title.pack(anchor="w", pady=(0, 6))

        tk.Label(inner, text=tr("playing_as"), bg=PANEL, fg=ACCENT, font=("Segoe UI", 8, "bold")).pack(anchor="w",
                                                                                                     pady=(2, 3))
        self.nick_hint = tk.Label(inner, text="", bg=PANEL, fg=TEXT, font=("Segoe UI", 10, "bold"), anchor="w",
                                  justify="left", wraplength=300)
        self.nick_hint.pack(anchor="w")
        self.nick_sub = tk.Label(inner, text="", bg=PANEL, fg=DIM, font=("Segoe UI", 8), anchor="w",
                                 justify="left", wraplength=300)
        self.nick_sub.pack(anchor="w", pady=(2, 0))

        self.transport_headers = tk.Frame(inner, bg=PANEL)
        self.transport_headers.pack(fill="x", pady=(4, 0))
        self.transport_cursor = self.casual_transport.get()
        self.transport_buttons = {}
        self.battle_step = "action" if self.backend.running else "connection"
        self.transport_expanded = self.battle_step != "connection"
        self.action_cursor = "create"
        self._watch_target = self._watch_details = None
        self._watch_retry = 0
        for key, name in (("netplay", "Netplay"), ("p2p", "P2P"), ("zerotier", "ZeroTier")):
            button = tk.Button(self.transport_headers, anchor="w", relief="flat", bd=0,
                               highlightthickness=1, highlightbackground=PANEL, highlightcolor=ACCENT,
                               activebackground=ACCENT_HI, activeforeground=ON_ACCENT,
                               font=("Segoe UI", 10, "bold"), cursor="hand2", padx=7, pady=2,
                               compound="left", image=self._spacer, command=lambda k=key: self._toggle_transport(k))
            button.pack(fill="x", pady=1)
            self.transport_buttons[key] = (button, name)

        self.match_details = tk.Frame(self.transport_headers, bg=PANEL)
        self.casual_box = tk.Frame(self.match_details, bg=PANEL)
        self.casual_box.pack(fill="x")
        if self.v["pvp_game"].get() not in ("UN5", "UN6"):
            self.v["pvp_game"].set(core.DEFAULTS["pvp_game"])
        self.game_cursor = self.v["pvp_game"].get()
        self._label(self.casual_box, tr("koth.game"))
        self.battle_buttons = {}
        self.battle_actions = tk.Frame(self.casual_box, bg=PANEL)
        for key in ("UN5", "UN6", "create", "search"):
            game = key in ("UN5", "UN6")
            command = self._choose_game if game else self._battle_action
            button = tk.Button(self.casual_box if game else self.battle_actions, anchor="w",
                               text=key if game else tr("battle." + key), image=self._spacer,
                               compound="left", padx=14, pady=4, bg=BG if game else BORDER,
                               fg=TEXT, activebackground=ACCENT, activeforeground=ON_ACCENT,
                               highlightthickness=0, bd=0, cursor="hand2", font=("Segoe UI", 10, "bold"),
                               command=lambda k=key, fn=command: fn(k))
            button.pack(fill="x", pady=1)
            self.battle_buttons[key] = button
        auto = tk.Button(self.battle_actions, image=self._spacer, compound="left", anchor="w",
                         bg=BG, fg=TEXT, activebackground=ACCENT, activeforeground=ON_ACCENT,
                         bd=0, highlightthickness=0, cursor="hand2", padx=14, pady=5,
                         font=("Segoe UI", 10, "bold"), command=self._toggle_auto_boot)
        auto.pack(fill="x", pady=(4, 1))
        self.battle_buttons["auto"] = auto
        self._point_battle()

        self.mode_box = tk.Frame(self.match_details, bg=PANEL)
        self.mode_box.pack(fill="x")
        self.koth_box = tk.Frame(self.mode_box, bg=PANEL)
        self.koth_menu = KothMenu(self.koth_box, self)
        self.koth_menu.pack(fill="x")
        self.koth_controls = tk.Frame(self.koth_box, bg=PANEL)
        self.koth_hint = tk.Label(self.koth_controls, text=tr('koth.pick'), bg=PANEL, fg=TEXT, wraplength=300,
                                  justify='left', anchor='w', font=('Segoe UI', 10, 'bold'))
        self.koth_hint.pack(fill='x', pady=(8, 0))
        self.tournament_box = tk.Frame(self.mode_box, bg=PANEL)

        self.match_divider = tk.Frame(self.match_details, bg=BORDER, height=1)
        self.match_divider.pack(fill="x", pady=(6, 6))

        self.play_actions = tk.Frame(self.match_details, bg=PANEL)
        self.play_actions.pack(fill="x")
        self.start_btn = PillButton(self.play_actions, text=tr("btn.start_host"), style="Accent.TButton", command=self.start)
        self.start_btn.pack(fill="x", pady=(0, 6))
        self.stop_btn = PillButton(self.play_actions, text=tr("btn.stop"), style="Danger.TButton", command=self.stop,
                                   state="disabled")
        self.stop_btn.pack(fill="x")
        self.restart_panel = tk.Frame(self.play_actions, bg=PANEL)
        self.restart_message = tk.Label(self.restart_panel, bg=PANEL, fg=TEXT, wraplength=268)
        self.restart_buttons = {}
        for action in ('request', 'accept', 'reject'):
            self.restart_buttons[action] = PillButton(
                self.restart_panel, text=tr('restart.' + action), command=lambda action=action: self._restart_action(action))
        self.restart_status = {}
        self.restart_dialog = None
        self.pvp_watch_pending = False
        if not hasattr(self, 'pvp_allow_spectators'):
            self.pvp_allow_spectators = tk.BooleanVar(self, value=True)
        self.pvp_spectator_panel = tk.Frame(self.play_actions, bg=PANEL)
        self.pvp_spectator_panel.pack(fill='x', pady=(6, 0))
        self.pvp_allow_button = ttk.Checkbutton(self.pvp_spectator_panel, text=tr('pvp_watch.allow'),
                                               variable=self.pvp_allow_spectators)
        self.pvp_allow_button.pack(anchor='w')
        self.pvp_watch_button = PillButton(self.pvp_spectator_panel, text=tr('battle.invite'), command=self.watch_pvp_invitation)
        self.pvp_watch_button.pack(side='left', fill='x', expand=True)
        self.pvp_copy_button = PillButton(self.pvp_spectator_panel, text=tr('pvp_watch.copy'), command=self.copy_pvp_invite)

        # PREPARAR PARTIDA e Ferramentas: so para o dono (ver _sync_admin)
        self.admin_box = tk.Frame(inner, bg=PANEL)
        self.prepare_btn = PillButton(self.admin_box, text=tr("btn.prepare"), command=self.prepare)
        self.prepare_btn.pack(fill="x", pady=(6, 0))
        self.tools_open = False
        self.tools_toggle = tk.Label(self.admin_box, text="▸ " + tr("tools"), bg=PANEL, fg=ACCENT,
                                     font=("Segoe UI", 9, "bold"), cursor="hand2")
        self.tools_toggle.pack(anchor="w", pady=(11, 0))
        self.tools_toggle.bind("<Button-1>", lambda _e: self._toggle_tools())
        self.tools = tk.Frame(self.admin_box, bg=PANEL)
        self.load_btn = PillButton(self.tools, text=tr("btn.load"), command=self.load_state)
        self.load_btn.pack(fill="x", pady=(8, 6))
        row = tk.Frame(self.tools, bg=PANEL)
        row.pack(fill="x", pady=(0, 6))
        self.solo_btn = PillButton(row, text=tr("btn.solo"), command=self.solo)
        self.solo_btn.pack(side="left")
        ctl = Segmented(row, [("p1", "P1"), ("p2", "P2"), ("both", "BOTH")], self.v["control"])
        ctl.configure(width=170, height=Segmented.HEIGHT)
        ctl.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.pine_btn = PillButton(self.tools, text=tr("btn.pine"), command=self.test_pine)
        self.pine_btn.pack(fill="x", pady=(0, 6))
        self.release_btn = PillButton(self.tools, text=tr("btn.release"), command=self.release_game)
        self.release_btn.pack(fill="x")
        self._note(self.tools, tr("note.tools"))

    def _sync_admin(self):
        # o servidor decide quem e o dono (campo admin da conta); aqui o bloco so aparece/some
        if not hasattr(self, "admin_box"):
            return
        if self.backend.is_admin():
            self.admin_box.pack(fill="x")
        else:
            self.admin_box.pack_forget()

    def _toggle_tools(self):
        self.tools_open = not self.tools_open
        self.tools_toggle.configure(text=("▾ " if self.tools_open else "▸ ") + tr("tools"))
        (self.tools.pack(fill="x") if self.tools_open else self.tools.pack_forget())

    def _rooms_panel(self, parent):
        """As salas: o painel principal da janela (ocupa todo o espaco livre da coluna direita)."""
        panel = RoundFrame(parent, radius=20, padx=16, pady=14, grow=True)
        self.rooms_panel = panel
        panel.pack(side="top", fill="both", expand=True, pady=(0, 13))
        inner = panel.inner

        top = tk.Frame(inner, bg=PANEL)
        top.pack(fill="x", pady=(0, 8))
        self.rooms_title = tk.Label(top, bg=PANEL, fg=TEXT, font=("Segoe UI", 14, "bold"),
                                    image=self._pointer, compound="left")
        self.rooms_title.pack(side="left")
        PillButton(top, text=tr('nat.title'), style='Small.TButton',
                   command=self._nat_dialog).pack(side='left', padx=8)
        self.zt_room_actions = tk.Frame(top, bg=PANEL)
        self.zt_ip_button = PillButton(self.zt_room_actions, text=tr("rooms.zt_by_ip"), style="Small.TButton",
                                       command=self._join_zerotier_ip)
        self.zt_ip_button.pack(side="right")
        PillButton(self.zt_room_actions, text=tr("koth.refresh"), style="Small.TButton",
                   command=self._refresh_zerotier_rooms).pack(side="right", padx=(0, 6))
        self.ipv6_button = PillButton(top, text='IPv6', style='Small.TButton', command=self._ipv6_session)
        self.private_button = PillButton(top, text='Prueba P2P', style='Small.TButton',
                                         command=self._private_test)
        self.rooms_status = tk.Label(top, text="", bg=PANEL, fg=DIM, font=("Segoe UI", 9), anchor="e",
                                     justify="right")
        self.rooms_status.pack(side="right")

        wrap = tk.Frame(inner, bg=PANEL)
        wrap.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(wrap, orient="vertical")
        cols = (("guest", tr("col.guest"), 200, 150), ("ping", tr("col.ping"), 76, 70),
                ("status", tr("col.status"), 120, 110), ("time", tr("col.time"), 64, 60),
                ("game", tr("col.game"), 64, 56))
        self.rooms_tree = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="tree headings", height=8,
                                       selectmode="browse",
                                       yscrollcommand=lambda lo, hi: self._rooms_scrolled(sb, lo, hi))
        sb.configure(command=self.rooms_tree.yview)
        self.rooms_tree.heading("#0", text=tr("col.host"), anchor="w")   # a coluna #0 leva o avatar + o nome do host
        self.rooms_tree.column("#0", width=230, anchor="w", stretch=True)
        for key, text, width, minw in cols:
            self.rooms_tree.heading(key, text=text, anchor="w")
            self.rooms_tree.column(key, width=width, minwidth=minw, anchor="w", stretch=False)
        sb.pack(side="right", fill="y")
        self.rooms_tree.pack(side="left", fill="both", expand=True)
        self.rooms_preview = self._tree_preview(self.rooms_tree)
        self.rooms_tree.bind("<<TreeviewSelect>>", lambda _e: self.pick_room())
        for ev in ("<<TreeviewSelect>>", "<Configure>", "<B1-Motion>", "<ButtonRelease-1>"):
            self.rooms_tree.bind(ev, lambda _e: self.after_idle(self._place_guest_avs), add="+")

        footer = tk.Frame(inner, bg=PANEL)
        footer.pack(fill="x", pady=(8, 0))
        self.rooms_hint = tk.Label(footer, bg=PANEL, fg=DIM, font=("Segoe UI", 8),
                                   anchor="w", justify="left", wraplength=380)
        self.rooms_hint.pack(side="left", fill="x", expand=True)
        self._room_hint = ""
        self.join_btn = PillButton(footer, text=tr("rooms.join"), style="Small.TButton",
                                   command=self._enter_room, state="disabled")
        self.join_btn.pack(side="right", before=self.rooms_hint)

    def open_console(self):
        if self.console_window is not None:
            self.console_window.deiconify()
            self.console_window.lift()
            return
        window = self.console_window = tk.Toplevel(self, bg=BG)
        window.title(tr("menu.logs"))
        window.geometry("720x360")
        window.minsize(460, 200)
        window.protocol("WM_DELETE_WINDOW", self._close_console)

        panel = RoundFrame(window, radius=18, padx=14, pady=10)
        panel.pack(fill="both", expand=True, padx=10, pady=10)
        inner = panel.inner
        top = tk.Frame(inner, bg=PANEL)
        top.pack(fill="x", pady=(0, 6))
        PillButton(top, text=tr("btn.clear"), style="Small.TButton", command=self.clear).pack(side="right")
        PillButton(top, text=tr("btn.copy"), style="Small.TButton", command=self.copy_console).pack(side="right",
                                                                                                   padx=(0, 6))
        PillButton(top, text=tr("btn.copy_cmd"), style="Small.TButton", command=self.copy_command).pack(
            side="right", padx=(0, 6))
        self.console_status = tk.Label(inner, anchor='w', bg=PANEL, font=('Segoe UI', 9, 'bold'))
        self.console_status.pack(fill='x', pady=(0, 4))
        box = RoundFrame(inner, fill="#070a10", border=BORDER, radius=12, padx=6, pady=6, bg=PANEL)
        box.pack(fill="both", expand=True)
        wrap = box.inner
        sb = ttk.Scrollbar(wrap, orient="vertical")
        self.console = tk.Text(wrap, bg="#070a10", fg="#c8d6ea", insertbackground=TEXT, selectbackground="#2a4a72",
                               relief="flat", wrap="word", font=("Cascadia Mono", 8), padx=8, pady=4, height=7,
                               state="disabled", yscrollcommand=sb.set, highlightthickness=0, bd=0)
        sb.configure(command=self.console.yview)
        sb.pack(side="right", fill="y")
        self.console.pack(side="left", fill="both", expand=True)
        for tag, color in (("error", "#ff8497"), ("success", "#62e2ac"), ("info", "#80b9ff"), ("warn", WARN),
                           ("dim", DIM)):
            self.console.tag_configure(tag, foreground=color)
        self._set_status(self.status_key, self.status_color)
        for text, tag in self._history:
            self._write(text, tag)
        buttons = list(reversed(top.pack_slaves()))
        index = 0

        def navigate(key):
            nonlocal index
            if key == "back":
                self._close_console()
                return "break"
            if key == "accept":
                buttons[index].invoke()
            elif key in ("left", "right"):
                index = (index + (1 if key == "right" else -1)) % len(buttons)
            elif key in ("up", "down"):
                self.console.yview_scroll(3 if key == "down" else -3, "units")
            for i, button in enumerate(buttons):
                button.configure(highlightthickness=2, highlightbackground=ACCENT if index == i else PANEL)
            return "break"

        window.navigate = navigate
        for symbol, key in (("Up", "up"), ("Down", "down"), ("Left", "left"), ("Right", "right"),
                            ("Escape", "back"), ("Return", "accept")):
            window.bind("<" + symbol + ">", lambda e, k=key: navigate(k))
        window.focus_set()
        navigate(None)

    def _close_console(self):
        self.console_window.destroy()
        self.console_window = self.console = self.console_status = None
        self.focus_set()

    # ================================================================ dicas
    def _nick_hint(self):
        acc = self.backend.account
        if acc:
            shown = core.account_game_nick(acc)
            self.nick_hint.configure(text=acc["nick"], fg=TEXT)
            self.nick_sub.configure(text=tr("nick.sub_game", shown=shown) if shown else tr("nick.sub_default"))
        else:
            self.nick_hint.configure(text=tr("nick.none"), fg=MUTED)
            self.nick_sub.configure(text=tr("nick.none_sub"))

    def _select_section(self):
        section = self.section.get()
        mode = 'host' if section == 'casual' else section
        self.v['mode'].set(mode)
        self._sync_mode()

    def _nat_dialog(self):
        dialog = tk.Toplevel(self, bg=PANEL)
        dialog.title(tr('nat.title'))
        dialog.transient(self)
        dialog.grab_set()
        result = tk.Label(dialog, text=tr('nat.hint'), bg=PANEL, fg=TEXT, justify='left',
                          wraplength=390, width=46, height=12, anchor='w')
        result.pack(padx=20, pady=10)
        replies = queue.Queue()

        def collect():
            try:
                report = replies.get_nowait()
            except queue.Empty:
                dialog.after(100, collect)
                return
            result.configure(text=report.text(i18n.get_lang()) if report else tr('nat.error'))
            button.configure(state='normal')

        def worker():
            try:
                replies.put(nat_check.check())
            except Exception:
                replies.put(None)

        def run():
            button.configure(state='disabled')
            result.configure(text=tr('nat.running'))
            threading.Thread(target=worker, daemon=True).start()
            dialog.after(100, collect)

        tk.Checkbutton(dialog, text=tr('nat.reserve'), variable=self.reserve_p2p_port,
                       wraplength=370, justify='left', bg=PANEL, fg=TEXT, selectcolor=BG,
                       activebackground=PANEL, activeforeground=TEXT).pack(padx=20, pady=(0, 14))
        button = PillButton(dialog, text=tr('nat.check'), command=run)
        button.pack(pady=(0, 18))

    def _battle_step(self, step):
        if self.battle_step == "rooms" and step != "rooms":
            self.focus_set()
        self.battle_step = step
        if self.play_view_open:
            self.players_panel.leave()
            self.players_panel.sync()
        self.transport_expanded = step != "connection"
        if step != "rooms":
            self.rooms_tree.selection_remove(*self.rooms_tree.selection())
            self._watch_target = self._watch_details = None
            self._close_zerotier_rooms()
        self._sync_mode()
        self.match_card.after(40, self.match_card.refresh)
        self._point_battle()
        if step == "rooms":
            self._rooms_refresh()
            if not self.rooms_tree.selection():
                self._select_battle_room()
                self.pick_room()
            self.rooms_tree.after_idle(self.rooms_tree.focus_set)

    def _choose_game(self, game):
        self.game_cursor = game
        self.v["pvp_game"].set(game)
        self.action_cursor = "create"
        self._battle_step("action")

    def _find_match(self):
        self.action_cursor = "search"
        self._battle_step("rooms")

    def _battle_action(self, key):
        if key == "search":
            self._find_match()
        else:
            self.action_cursor = "create"
            if self.battle_step == "rooms":
                self._battle_step("action")
            self.start("host")

    def _point_battle(self):
        step = self.battle_step
        cursor = {"connection": self.transport_cursor, "game": self.game_cursor,
                  "action": self.action_cursor, "rooms": "search"}[step]
        buttons = {k: b for k, (b, _) in self.transport_buttons.items()}
        buttons.update(self.battle_buttons)
        for key, b in buttons.items():
            b.configure(image=self._pointer if step != "rooms" and key == cursor else self._spacer)
        for key in ("UN5", "UN6"):
            active = step in ("action", "rooms") and key == self.v["pvp_game"].get()
            buttons[key].configure(fg=ACCENT_HI if active else TEXT)

        self._show_auto_boot()
        self._reveal_match_button(buttons[cursor])

    def _reveal_match_button(self, target):
        def reveal():
            viewport = self.match_viewport
            if not target.winfo_ismapped():
                return
            top = target.winfo_rooty() - viewport.winfo_rooty()
            bottom = top + target.winfo_height() - viewport.winfo_height()
            delta = min(0, top - 4) or max(0, bottom + 4)
            if delta:
                viewport.yview_moveto((viewport.canvasy(0) + delta) / max(1, viewport.bbox("all")[3]))

        self.match_viewport.after(30, reveal)

    def _navigate_battle(self, key):
        step = self.battle_step
        if key in ("back", "left"):
            if step == "connection":
                self._close_play()
            else:
                self._battle_step({"rooms": "action", "action": "game", "game": "connection"}[step])
            return
        if step == "rooms":
            if key == "accept":
                self._enter_room()
            elif key in ("up", "down", "right"):
                self.rooms_tree.focus_set()
                self._select_battle_room({"up": -1, "down": 1, "right": 0}[key])
            return
        if step == "action" and key == "right" and self.action_cursor == "search":
            self.battle_buttons["search"].invoke()
            return
        if key in ("up", "down"):
            choices = {"connection": tuple(self.transport_buttons), "game": ("UN5", "UN6"),
                       "action": ("create", "search", "auto")}[step]
            attr = {"connection": "transport_cursor", "game": "game_cursor", "action": "action_cursor"}[step]
            index = choices.index(getattr(self, attr)) + (1 if key == "down" else -1)
            setattr(self, attr, choices[index % len(choices)])
            self._point_battle()
        elif key == "accept" or (key == "right" and step != "action"):
            if step == "connection":
                self.transport_buttons[self.transport_cursor][0].invoke()
            elif step == "game":
                self.battle_buttons[self.game_cursor].invoke()
            else:
                self.battle_buttons[self.action_cursor].invoke()

    def _toggle_transport(self, key):
        collapse = key == self.casual_transport.get() and self.transport_expanded
        self.transport_cursor = key
        self.casual_transport.set(key)
        self.game_cursor = self.v["pvp_game"].get()
        self._battle_step("connection" if collapse else "game")

    def _layout_transports(self, casual):
        selected = self.casual_transport.get()
        self.match_details.pack_forget()
        for key, (button, name) in self.transport_buttons.items():
            if not casual:
                button.pack_forget()
                continue
            active = key == selected
            arrow = "▾" if active and self.transport_expanded else "▸"
            button.configure(text=f"{arrow}   {name}", bg=ACCENT if active else BORDER,
                             fg=ON_ACCENT if active else TEXT)
            button.pack(fill="x", pady=1)
        if not casual:
            self.match_details.pack(fill="x")
        elif self.transport_expanded:
            self.match_details.pack(fill="x", after=self.transport_buttons[selected][0], pady=(0, 2))

    def _sync_mode(self):
        if self._koth_pending or (self.backend.running and self.backend.session_role == 'hill'):
            self.v['mode'].set('koth')
        mode = self.v['mode'].get()
        casual = mode in ('host', 'guest')
        self.section.set('casual' if casual else mode)
        self.match_title.configure(text=tr("battle.title" if casual else "nav.koth" if mode == "koth" else "nav.tournaments"))
        self._refresh_spectator_controls()
        self._redraw_background()
        hill_live = mode == "koth" and self.koth_panel._connected()
        show_events = mode == "koth" and (hill_live or self.koth_menu.step == "events")
        if show_events:
            self.koth_controls.pack(fill="x")
        else:
            self.koth_controls.pack_forget()
        if hill_live:
            self.koth_menu.pack_forget()
        elif not self.koth_menu.winfo_manager():
            self.koth_menu.pack(fill="x", before=self.koth_controls if show_events else None)
        self._layout_transports(casual)
        if casual and self.battle_step in ("action", "rooms"):
            self.battle_actions.pack(fill="x", pady=(5, 0))
        else:
            self.battle_actions.pack_forget()
        if mode == "tournaments" or show_events or (casual and self.battle_step in ("action", "rooms")):
            self.play_actions.pack(fill="x")
        else:
            self.play_actions.pack_forget()
        if casual:
            self.casual_box.pack(fill='x', before=self.match_divider)
        else:
            self.casual_box.pack_forget()
        direct = casual and self.casual_transport.get() == 'zerotier'
        if mode == 'koth':
            self.koth_box.pack(fill='x')
        else:
            self.koth_box.pack_forget()
        if mode == 'tournaments':
            self.tournament_box.pack(fill='x')
        else:
            self.tournament_box.pack_forget()
        if casual:
            self.mode_box.pack_forget()
        else:
            self.mode_box.pack(fill='x', before=self.match_divider)
        self.start_btn.pack_forget()
        self._show_stop()
        if show_events and not hill_live:
            self.start_btn.pack(fill='x', pady=(0, 6))
        if mode == 'tournaments':
            self.tournaments.actions.pack(fill='x')
        else:
            self.tournaments.actions.pack_forget()
        panel = self.rooms_panel if casual else self.koth_panel if mode == 'koth' else self.tournaments
        for other in (self.rooms_panel, self.koth_panel, self.tournaments):
            if other != panel:
                other.pack_forget()
        if (casual and self.battle_step != "rooms") or (mode == "koth" and not show_events):
            panel.pack_forget()
        else:
            panel.pack(side='top', fill='both', expand=True, pady=(0, 13))
        if casual:
            self.rooms_title.configure(text=f'{tr("rooms.title")} · {self.v["pvp_game"].get()}')
        if show_events:
            self.koth_panel.render_events()
        if show_events or mode == "tournaments":
            panel.refresh()
        transport = self.casual_transport.get()
        rooms_hint = {'zerotier': 'rooms.zt_hint', 'p2p': 'rooms.p2p_hint'}.get(transport, 'rooms.join_hint')
        if mode == "koth":
            watching = self.koth_menu.intent == "watch"
            self.start_btn.configure(text=tr("koth.watch" if watching else "koth.join"),
                                     command=self.watch_hill if watching else self.start)
        self._room_hint = tr(rooms_hint)
        self.rooms_hint.configure(text=self._room_hint)
        if casual and transport == 'p2p':
            self.ipv6_button.pack(side='right', before=self.rooms_status, padx=4)
            self.private_button.pack(side='right', before=self.rooms_status, padx=(8, 0))
        else:
            self.ipv6_button.pack_forget()
            self.private_button.pack_forget()
        if direct:
            self.zt_room_actions.pack(side="right", before=self.rooms_status, padx=(10, 0))
        else:
            self.zt_room_actions.pack_forget()
            self._close_zerotier_rooms()

    def _show_stop(self):
        if not self.backend.running and not self._koth_pending:
            self.stop_btn.pack_forget()
        elif not self.stop_btn.winfo_manager():
            self.stop_btn.pack(fill='x', before=self.pvp_spectator_panel
                               if self.pvp_spectator_panel.winfo_manager() else None)

    def _poll_pvp_controls(self):
        try:
            self._refresh_restart()
            self._refresh_spectator_controls()
        finally:
            self.after(120, self._poll_pvp_controls)

    def _refresh_spectator_controls(self):
        if self.section.get() == 'casual':
            if not self.pvp_spectator_panel.winfo_manager():
                self.pvp_spectator_panel.pack(fill='x', pady=(6, 0))
            running = self.backend.running
            self.pvp_watch_button.configure(state='disabled' if running or self._after_sync or self.pvp_watch_pending else 'normal')
            self.pvp_allow_button.configure(state='disabled' if running else 'normal')
            invite = running and spectator.invitation_path(self.backend.stop_file).is_file()
            if invite and not self.pvp_copy_button.winfo_manager():
                self.pvp_copy_button.pack(side='left', fill='x', expand=True)
            elif not invite:
                self.pvp_copy_button.pack_forget()
        else:
            self.pvp_spectator_panel.pack_forget()

    def _refresh_restart(self):
        active_pvp = self.backend.running and self.backend.session_role in ('host', 'guest')
        status = self.backend.restart_state if active_pvp else {}
        if active_pvp and not status:
            status = pvp_restart.read(pvp_restart.paths(self.backend.stop_file)[0])
        if active_pvp and not status:
            status = {'phase': 'unavailable'}
        if status == self.restart_status:
            return
        phase = status.get('phase')
        if self.restart_dialog is not None:
            self.restart_dialog.destroy()
            self.restart_dialog = None
        if not phase:
            self.restart_panel.pack_forget()
            self.restart_status = status
            return
        self.restart_panel.pack(fill='x', pady=(6, 0), after=self.stop_btn)
        message = status.get('detail') or phase
        if phase == 'unavailable':
            message = phase
        if message in pvp_restart.MESSAGES or message == 'unavailable':
            self.restart_message.configure(text=tr('restart.' + message))
            self.restart_message.pack(fill='x')
        else:
            self.restart_message.pack_forget()
        for action, button in self.restart_buttons.items():
            button.pack_forget()
            if phase == 'incoming' and action != 'request':
                button.pack(side='left', fill='x', expand=True)
            elif phase in ('idle', 'unavailable', 'ready') and action == 'request':
                button.configure(state='normal' if phase == 'ready' else 'disabled')
                button.pack(side='left', fill='x', expand=True)

        self.restart_status = status
        if phase == 'incoming':
            self._show_restart_request()

    def _show_restart_request(self):
        dialog = tk.Toplevel(self, bg=PANEL, padx=18, pady=14)
        self.restart_dialog = dialog
        dialog.title(tr('restart.request'))
        dialog.transient(self)
        dialog.resizable(False, False)
        tk.Label(dialog, text=tr('restart.incoming'), bg=PANEL, fg=TEXT).pack(pady=(0, 10))
        buttons = tk.Frame(dialog, bg=PANEL)
        buttons.pack(fill='x')

        def dismiss():
            dialog.destroy()
            self.restart_dialog = None

        def respond(action):
            self._restart_action(action)
            dismiss()

        dialog.protocol('WM_DELETE_WINDOW', dismiss)
        for action in ('accept', 'reject'):
            PillButton(buttons, text=tr('restart.' + action),
                       command=lambda action=action: respond(action)).pack(side='left', fill='x', expand=True)
        dialog.lift()

    def copy_pvp_invite(self):
        try:
            invitation = spectator.read_pvp_invite(spectator.invitation_path(self.backend.stop_file))
        except (OSError, ValueError, KeyError) as error:
            return messagebox.showerror(tr('pvp_watch.watch'), str(error), parent=self)
        self.clipboard_clear()
        self.clipboard_append(invitation)
        messagebox.showinfo(tr('pvp_watch.copy'), tr('pvp_watch.copied'), parent=self)

    def watch_pvp_invitation(self):
        title = tr('pvp_watch.watch')
        address = simpledialog.askstring(title, tr('pvp_watch.address'), parent=self)
        if not address:
            return
        invitation = simpledialog.askstring(title, tr('pvp_watch.code'), parent=self)
        if not invitation:
            return
        try:
            details = spectator.parse_pvp_invitation(address, invitation)
        except ValueError as error:
            return messagebox.showerror(title, str(error), parent=self)
        self._begin_pvp_watch(details)

    def _begin_pvp_watch(self, details):
        if self.backend.running or self._after_sync:
            return
        title = tr('pvp_watch.watch')
        endpoint, game, tag, key = details
        if not self._ensure_state_dir() or not self._pick_game():
            return
        if game != self.game:
            return messagebox.showerror(title, tr('dlg.game_mismatch', room=game.upper(), mine=self.game.upper()))

        cfg = self.cfg()

        def launch():
            args = ['watch', '--connect', endpoint, '--follow-pvp', '--state', cfg['state_file'],
                    '--state-dir', cfg['state_dir'], '--load-slot', cfg['load_slot']]
            self._spawn(args, title, session_env={'UN5_SPECTATOR_KEY': key}, cfg=cfg)

        self._sync_for_match(launch, sync=lambda: self.backend.sync_zerotier_state(cfg, 'guest', tag))

    def _restart_action(self, action):
        status = self.restart_status
        expected_phase = 'ready' if action == 'request' else 'incoming'
        if status.get('phase') != expected_phase or not self.backend.running:
            return
        try:
            pvp_restart.command(self.backend.stop_file, action, status)
        except OSError as error:
            self._log(str(error), 'error')

    def _detect_game(self):
        """Le o CRC do jogo aberto no PCSX2 (PINE). Retorna "un5" / "un6", ou None (o aviso ja foi mostrado)."""
        try:
            game, crc = core.detect_game(core.FIXED["pine_slot"])
        except Exception as exc:                          # noqa: BLE001 - PCSX2 fechado, PINE desligado, etc.
            self._log(tr("log.game_pine", exc=exc), "error")
            messagebox.showerror(tr("dlg.game_title"), tr("dlg.game_pine", exc=exc))
            return None
        if game is None:
            self._log(tr("log.game_unknown", crc=crc or "?"), "error")
            messagebox.showerror(tr("dlg.game_title"),
                                 tr("dlg.game_unknown", crc=crc or "?", un5=core.UN5_CRC, un6=core.UN6_CRC))
            return None
        self._log(tr("log.game_ok", game=game.upper(), crc=crc), "info")
        return game

    def _pick_game(self) -> bool:
        """Detecta o jogo e guarda em self.game (usado por cfg(): save state e symbols de cada jogo)."""
        game = self._detect_game()
        if game is None:
            return False
        self.game = game
        return True

    def _show_auto_boot(self):
        checked = "☑" if self.v["auto_pcsx2"].get() else "☐"
        self.battle_buttons["auto"].configure(text=f"{checked}  {tr('boot.auto')}")

    def _toggle_auto_boot(self):
        self.action_cursor = "auto"
        if self.battle_step == "rooms":
            self._battle_step("action")
        auto = self.v["auto_pcsx2"]
        auto.set(not auto.get())
        self._point_battle()
        self._save_boot_options()
        if auto.get():
            game = self.v["pvp_game"].get().lower()
            def checked(command, error):
                if (error and auto.get() and self.play_view_open and self.section.get() == "casual"
                        and not self._options and not self._other_grab() and not self._boot_cancel
                        and not self.backend.running and self.v["pvp_game"].get().lower() == game):
                    self._boot_settings(self.focus_set, required=game, reason=error)
            cfg = self.raw()
            self._window_task(self.battle_actions, lambda: core.pcsx2_command(cfg, game), checked)

    def _save_boot_options(self):
        core.save_config({**self.raw(), "ignore_desync": False})

    def _boot_settings(self, restore, *, required=None, reason=None, resume=None):
        window = tk.Toplevel(self, bg=PANEL, padx=18, pady=16)
        window.title(tr("boot.paths"))
        window.transient(self)
        window.columnconfigure(1, weight=1)
        fields = {}

        controls = []
        browser = tk.Frame(window, bg=PANEL)
        folder = tk.Label(browser, bg=PANEL, fg=TEXT, wraplength=490)
        folder.pack(fill="x")
        files = tk.Listbox(browser, height=11, bg=BG, fg=TEXT, selectbackground=ACCENT,
                           selectforeground=ON_ACCENT, exportselection=False, activestyle="none")
        PillButton(browser, text=tr("boot.cancel"), command=lambda: window.navigate("back")).pack(side="bottom")
        files.bind("<Tab>", lambda e: "break")
        files.bind("<Shift-Tab>", lambda e: "break")
        scroll = ttk.Scrollbar(browser, command=files.yview)
        files.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        files.pack(fill="both", expand=True)

        def choose(name):
            field = fields[name]
            start = Path(field.get()).expanduser().parent if field.get() else Path.home()
            previous = window.focus_get()

            def finish():
                browser.grid_remove()
                window.navigate = form_navigation
                (previous or controls[0]).focus_set()

            def show(directory):
                try:
                    entries = sorted(directory.iterdir(), key=lambda f: (not f.is_dir(), f.name.casefold()))
                except OSError as exc:
                    folder.configure(text=str(exc), fg=RED)
                    return
                folder.configure(text=str(directory), fg=TEXT)
                paths = [directory.parent, *entries]
                if os.name == "nt" and directory.parent == directory:
                    paths = [Path(f"{letter}:/") for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                             if Path(f"{letter}:/").is_dir()] + entries
                files.delete(0, "end")
                for path in paths:
                    label = ".." if path == directory.parent and directory != directory.parent else path.name or str(path)
                    files.insert("end", ("[ " + label + " ]") if path.is_dir() else label)

                def navigate(key):
                    index = files.curselection()[0] if files.curselection() else 0
                    if key == "back":
                        finish()
                    elif key == "accept":
                        path = paths[index]
                        if path.is_dir():
                            show(path)
                        else:
                            field.set(str(path))
                            finish()
                    elif key in ("up", "down", "left", "right"):
                        delta = {"up": -1, "down": 1, "left": -10, "right": 10}[key]
                        point(max(0, min(len(paths)-1, index + delta)))
                    return "break"

                def point(index):
                    files.selection_clear(0, "end")
                    files.selection_set(index)
                    files.activate(index)
                    files.see(index)

                window.navigate = navigate
                point(0)
                files.focus_set()

            browser.grid(row=0, column=0, columnspan=4, rowspan=5, sticky="nsew")
            browser.lift()
            show(start if start.is_dir() else Path.home())
            if window.navigate is form_navigation:
                finish()

        for sym, key in (("Return", "accept"), ("Escape", "back"), ("Up", "up"), ("Down", "down"),
                         ("Left", "left"), ("Right", "right")):
            files.bind("<" + sym + ">", lambda e, k=key: window.navigate(k))
        files.bind("<Double-Button-1>", lambda e: window.navigate("accept"))

        for row, (name, label) in enumerate((("pcsx2_exe", "PCSX2"), ("disc_un5", "UN5"), ("disc_un6", "UN6"))):
            fields[name] = tk.StringVar(window, value=self.v[name].get())
            tk.Label(window, bg=PANEL, fg=TEXT, text=label).grid(row=row, column=0, sticky="w", padx=6)
            entry = ttk.Entry(window, width=56, textvariable=fields[name])
            entry.grid(row=row, column=1, sticky="ew", pady=4)
            entry.xview_moveto(1)
            browse = PillButton(window, text="…", style="Small.TButton", command=lambda k=name: choose(k))
            browse.grid(row=row, column=2, padx=6)
            clear = PillButton(window, text="×", style="Small.TButton", command=lambda f=fields[name]: f.set(""))
            clear.grid(row=row, column=3)
            controls.extend((entry, browse, clear))
        hint = tk.Label(window, bg=PANEL, fg=MUTED, text=tr("boot.hint"), wraplength=520,
                 justify="left")
        hint.grid(row=3, columnspan=3, sticky="w", pady=10)

        saved = False
        if reason:
            hint.configure(text=reason, fg=ACCENT)

        def save():
            nonlocal saved
            for name, field in fields.items():
                path = field.get().strip()
                if path and not Path(path).expanduser().is_file():
                    hint.configure(text=tr("boot.invalid", path=path), fg=RED)
                    controls[3 * list(fields).index(name)].focus_set()
                    return
            if required and not fields["disc_" + required].get().strip():
                hint.configure(text=tr("boot.disc_missing", game=required.upper()), fg=RED)
                controls[3 * list(fields).index("disc_" + required)].focus_set()
                return
            for name, field in fields.items():
                self.v[name].set(field.get().strip())
            self._save_boot_options()
            saved = True
            window.destroy()

        save_button = PillButton(window, text=tr("boot.save"), command=save)
        save_button.grid(row=4, columnspan=3, sticky="e")
        controls.append(save_button)
        self.control_form(window, controls)
        form_navigation = window.navigate
        def closed(event):
            if event.widget == window:
                self.after_idle(resume if saved and resume else restore)
        window.bind("<Destroy>", closed, add="+")

    def _boot_before_match(self, game, continue_match):
        cfg = self.raw()
        section = self.section.get()
        self._close_emulator()
        session = self._emulator = core.EmulatorSession()
        self._boot_cancel = session.cancelled
        dialog = tk.Toplevel(self, bg=PANEL, padx=22, pady=16)
        dialog.title("PCSX2")
        dialog.transient(self)
        tk.Label(dialog, bg=PANEL, fg=TEXT, text=tr("boot.wait", game=game.upper())).pack(pady=8)

        def cancel():
            if self._emulator is session:
                self._close_emulator()
            self._boot_cancel = None
            dialog.destroy()

        def work():
            try:
                return core.ensure_pcsx2(cfg, game, session.cancelled, session=session)
            except ValueError as exc:
                return exc

        def ready(result, error):
            if result != game or not self.play_view_open or self.section.get() != section:
                cancel()
                if isinstance(result, ValueError):
                    self._boot_settings(self.focus_set, required=game, reason=str(result),
                                        resume=lambda: self._boot_before_match(game, continue_match))
                elif error:
                    self._options = ActionPrompt(self, error, [])
                return
            self._boot_cancel = None
            dialog.destroy()
            self.game = game
            self.after(250, self._watch_emulator, session)
            continue_match()

        dialog.protocol("WM_DELETE_WINDOW", cancel)
        button = PillButton(dialog, text=tr("boot.cancel"), command=cancel)
        button.pack()
        self.control_form(dialog, [button])
        dialog.navigate = lambda key: cancel() if key in ("back", "accept") else None
        dialog.bind("<Escape>", lambda e: cancel())
        button.bind("<Escape>", lambda e: cancel() or "break")
        self._window_task(dialog, work, ready)

    def _close_emulator(self):
        session, self._emulator = self._emulator, None
        if session:
            try:
                session.close()
            except OSError as exc:
                self._log(str(exc), "error")

    def _watch_emulator(self, session):
        if self._emulator is not session:
            return
        if self.backend.running:
            if session.process is not None and session.process.poll() is not None:
                self._close_emulator()
                self._log(tr("boot.closed"), "info")
                self.stop()
                return
        elif not (self._after_sync or self._after_allow or self._koth_pending):
            self._close_emulator()
            return
        self.after(250, self._watch_emulator, session)

    def _ensure_state_dir(self) -> bool:
        """A pasta de save do PCSX2 e achada sozinha. So se isso falhar o launcher pergunta (uma vez, fica salva)."""
        if Path(self.cfg()["state_dir"] or "?").is_dir():
            return True
        messagebox.showinfo(tr("dlg.sstates_title"), tr("dlg.sstates_body"))
        path = filedialog.askdirectory(title=tr("dlg.sstates_pick"), initialdir=str(Path.home()))
        if not path:
            return False
        self.v["state_dir"].set(path)
        return True

    # ================================================================ salas
    def _avatar_image(self, url):
        """PhotoImage do avatar (baixado em segundo plano pelo backend) ou um espaco transparente enquanto isso."""
        img = self._avimgs.get(url)
        if img is not None:
            return img
        if url:
            img = make_avatar(self.backend.avatar_for(url))
            if img is not None:
                self._avimgs[url] = img
                return img
        return self.blank_av

    def _room_row(self, r):
        """(nome do host, avatar, valores das demais colunas, tag de cor) de uma sala."""
        players = r.get("players") or {}
        host = players.get("host") or {}
        guest = players.get("guest") or {}
        playing = r.get("status") in ("playing", "full")
        if playing:
            phase_key = "phase." + str(r.get("phase"))
            status = tr(phase_key) if has(phase_key) else tr("room.in_match")
        else:
            status = tr("room.open")
        ping = r.get("ping")
        ping_txt = f"{ping} ms" if (playing and ping is not None) else "—"
        elapsed = r.get("elapsed")
        if playing and elapsed is not None:               # o servidor manda o tempo no instante da resposta
            s = int(elapsed + time.monotonic() - r.get("fetched", time.monotonic()))
            time_txt = f"{s // 60:02d}:{s % 60:02d}"
        else:
            time_txt = "—"
        values = (GUEST_PAD + (guest.get("nick") or "—"), ping_txt, status.upper(), time_txt,
                  str(r.get("game") or "—").upper())
        name = host.get("nick") or r.get("nick") or "?"
        if is_p2p_room(r):
            name = nat_check.room_label(r, name, i18n.get_lang())
        return (name, self._avatar_image(host.get("avatar_url")), values, ())

    def _guest_img(self, r):
        """Avatar do guest da sala, ou None se a sala nao tem guest."""
        guest = (r.get("players") or {}).get("guest") or {}
        if not guest.get("nick"):
            return None
        return self._avatar_image(guest.get("avatar_url"))

    def _rooms_scrolled(self, sb, lo, hi):
        sb.set(lo, hi)
        self.after_idle(self._place_guest_avs)
        self.after_idle(self._sync_rooms_preview)

    def _place_guest_avs(self):
        """O Treeview so mostra imagem na coluna #0: o avatar do guest e um Label colocado sobre a celula GUEST
        (o texto da celula tem um recuo para deixar o espaco do avatar)."""
        tree = self.rooms_tree
        style = ttk.Style(self)
        normal = style.lookup("Treeview", "background") or PANEL
        picked = style.lookup("Treeview", "background", ("selected",)) or normal
        selected = set(tree.selection())
        height = tree.winfo_height()
        for iid, img in self.guest_imgs.items():
            box = tree.bbox(iid, "guest") if (img is not None and tree.exists(iid)) else ""
            lab = self.guest_labels.get(iid)
            if not box or box[1] + box[3] > height:
                if lab is not None:
                    lab.place_forget()
                continue
            x, y, _w, h = box
            if lab is None:
                lab = tk.Label(tree, bd=0, highlightthickness=0)
                lab.bind("<Button-1>", lambda _e, i=iid: tree.selection_set(i))
                self.guest_labels[iid] = lab
            lab.configure(image=img, bg=picked if iid in selected else normal)
            lab.image = img
            lab.place(x=x + 4, y=y + max(0, (h - ROW_AV) // 2))
        for iid in [i for i in self.guest_labels if i not in self.guest_imgs]:
            self.guest_labels.pop(iid).destroy()

    def _rooms_tick(self):
        try:
            self._rooms_refresh()
        except Exception as exc:                          # noqa: BLE001 - a lista nunca derruba o loop
            self._log(tr("log.rooms_err", exc=exc), "error")
        finally:
            self.after(500, self._rooms_tick)

    def _sync_rooms_preview(self):
        self._sync_tree_preview(self.rooms_preview, self.rooms_tree)

    @staticmethod
    def _tree_preview(tree):
        preview = tk.Label(tree.master, bg=PANEL, bd=0, highlightthickness=0)
        preview.artwork = None
        preview.bind("<MouseWheel>", lambda event: tree.event_generate(
            "<MouseWheel>", delta=event.delta, state=event.state))
        for button in (4, 5):
            sequence = f"<Button-{button}>"
            preview.bind(sequence, lambda _event, seq=sequence: tree.event_generate(seq))
        return preview

    def _sync_tree_preview(self, preview, tree):
        if preview.artwork is None:
            preview.place_forget()
            return
        artwork = preview.artwork
        rows = tree.get_children()
        if rows:
            last = tree.bbox(rows[-1])
            if not last or last[1] + last[3] >= tree.winfo_height():
                preview.place_forget()
                return
            x = tree.winfo_x()
            top = tree.winfo_y() + last[1] + last[3]
            right = min(artwork.width, x + tree.winfo_width())
            bottom = min(artwork.height, tree.winfo_y() + tree.winfo_height())
        else:
            x, top = tree.winfo_x(), tree.winfo_y()
            right, bottom = x + tree.winfo_width(), top + tree.winfo_height()
            if tree in (self.tournaments.listing, self.tournaments.bracket):
                # Keep column labels visible when the list is empty.
                top += tkfont.nametofont("TkHeadingFont").metrics("linespace") + 9
        if right <= x or bottom <= top:
            preview.place_forget()
            return
        bounds = (x, top, right, bottom)
        if preview.bounds != bounds:
            preview.background_image = ImageTk.PhotoImage(artwork.crop(bounds), master=preview)
            preview.configure(image=preview.background_image)
            preview.bounds = bounds
        preview.place(x=x, y=top, width=right - x, height=bottom - top)
        preview.lift()

    def _select_battle_room(self, delta=0, previous=None):
        tree = self.rooms_tree
        rows = tree.get_children()
        if not rows:
            return
        selected = tree.selection()
        current = previous or (selected[0] if selected else None)
        if current in rows:
            row = rows[(rows.index(current) + delta) % len(rows)]
        else:
            row = next((rid for rid in rows if self.rooms_data[rid].get("status") == "waiting"
                        and not self.rooms_data[rid].get("is_local")), rows[0])
        tree.selection_set(row)
        tree.focus(row)
        tree.see(row)

    def _rooms_refresh(self):
        if self.v['mode'].get() == 'koth':
            if self.koth_panel._connected() or (self.play_view_open and self.koth_menu.step == 'events'):
                self.koth_panel.tick()
            return
        if not self.play_view_open or self.section.get() != 'casual' or self.battle_step != 'rooms':
            return
        game = self.v["pvp_game"].get().lower()
        direct = self.casual_transport.get() == 'zerotier'
        if direct:
            address = self.v['zerotier_address'].get().strip()
            found, error = self._local_rooms(address)
        else:
            self.backend.poll_rooms(game)
            found, error = self.backend.online_rooms, self.backend.online_error
            p2p = self.casual_transport.get() == 'p2p'
            found = [room for room in found if is_p2p_room(room) == p2p]
        found = [room for room in found if room.get("game") == game]
        self.rooms_data = {r["id"]: r for r in found}
        ids = [r["id"] for r in found]
        tree = self.rooms_tree
        if ids != list(tree.get_children()):              # so reconstroi se o conjunto de salas mudou
            selected = tree.selection()
            tree.delete(*tree.get_children())
            for r in found:
                tree.insert("", "end", iid=r["id"], text="")
            self._select_battle_room(previous=selected[0] if selected else None)
        for r in found:                                   # atualiza no lugar: nao pisca nem perde a selecao
            name, img, values, tags = self._room_row(r)
            tree.item(r["id"], text="  " + name, image=img, values=values, tags=tags)
        self.guest_imgs = {r["id"]: self._guest_img(r) for r in found}
        self._place_guest_avs()
        if error:
            text = tr("rooms.server_err", err=error)
        elif found:
            text = tr("rooms.count", n=len(found))
        else:
            text = tr("rooms.zt_no_address" if direct and not address else "rooms.zt_none" if direct else "rooms.none")
        self.rooms_status.configure(text=text, fg=RED if error else DIM)
        self._sync_rooms_preview()
        self.pick_room()

    def _local_rooms(self, address):
        if not address:
            return [], None
        if self.zerotier_rooms is not None and self.zerotier_rooms.zerotier_address != address:
            self._close_zerotier_rooms()
        if self.zerotier_rooms is None:
            self.zerotier_rooms = RoomListener(zerotier_address=address)
        self._poll_django_zerotier_rooms(address)
        rooms = {(room['ip'], room['port']): room for room in self.zerotier_discovery}
        rooms.update(((room['ip'], room['port']), room) for room in self.zerotier_rooms.poll())
        return [
            {**room, 'id': f"zt:{room['ip']}:{room['port']}", 'is_local': room['ip'] == address}
            for room in sorted(rooms.values(), key=lambda room: (room['nick'].lower(), room['ip']))
            if room.get('game') and room['port'] == int(core.HOST_PORT)
            and (self.backend.running if room['ip'] == address else uses_interface(room['ip'], address))
        ], self.zerotier_rooms.error

    def _poll_django_zerotier_rooms(self, address):
        session = self.backend.session
        if session != self.zerotier_discovery_session:
            self.zerotier_discovery = []
            self.zerotier_discovery_session = session
            self.zerotier_discovery_at = 0
        now = time.monotonic()
        if not session or self.zerotier_discovery_pending or now < self.zerotier_discovery_at:
            return
        listener = self.zerotier_rooms
        self.zerotier_discovery_pending = True
        self.zerotier_discovery_at = now + 3

        def done(found, _error):
            self.zerotier_discovery_pending = False
            if listener is self.zerotier_rooms and session == self.backend.session:
                self.zerotier_discovery = found or []

        self._window_task(self, lambda: django_rooms(DEFAULT_URL, session, address, int(core.HOST_PORT)), done)

    def _close_zerotier_rooms(self):
        if self.zerotier_rooms is not None:
            self.zerotier_rooms.close()
            self.zerotier_rooms = None
        self.zerotier_discovery = []
        self.zerotier_discovery_at = 0

    def _refresh_zerotier_rooms(self):
        if self.zerotier_rooms is not None and self.zerotier_rooms.error:
            self._close_zerotier_rooms()
        self._rooms_refresh()

    def _join_zerotier_ip(self):
        local_address = self._saved_zerotier_address()
        if not local_address:
            return
        prefix = local_address.rsplit(".", 1)[0] + "."
        previous = self.v["zerotier_host"].get()
        remembered = previous[len(prefix):] if previous.startswith(prefix) else previous
        address = simpledialog.askstring(tr("rooms.zt_by_ip"), tr("rooms.zt_host_ip", prefix=prefix),
                                         parent=self, initialvalue=remembered)
        if address is not None:
            address = address.strip()
            self.start("guest", host_ip=prefix + address if address and "." not in address else address)

    def _selected_battle_room(self):
        if self.battle_step != "rooms" or not self.play_view_open or self.section.get() != "casual":
            return None
        selected = self.rooms_tree.selection()
        room = self.rooms_data.get(selected[0]) if selected else None
        game = self.v["pvp_game"].get().lower()
        if room and not room.get("is_local") and room.get("game") == game:
            return room
        return None

    def _watch_key(self, room):
        if not room or room.get("status") not in ("playing", "full"):
            return None
        return (self.casual_transport.get(), room["id"], room.get("tag"), room["game"])

    def pick_room(self):
        busy = self.backend.running or self._after_sync or self._after_allow or self._koth_pending
        self.zt_ip_button.configure(state="disabled" if busy else "normal")
        room = self._selected_battle_room()
        target = self._watch_key(room)
        if target != self._watch_target:
            self._watch_target = target
            self._watch_details = None
            self._watch_retry = 0
        label = "rooms.join"
        enabled = bool(self._picked_room())
        if target:
            if not busy and not self.pvp_watch_pending and time.monotonic() >= self._watch_retry:
                self._check_stream(room, target)
            enabled = self._watch_details is not None
            label = "pvp_watch.watch" if enabled else "battle.checking" if self.pvp_watch_pending else "battle.unavailable"
        self.rooms_hint.configure(text="" if target else self._room_hint)
        self.join_btn.configure(text=tr(label), state="normal" if enabled and not busy else "disabled")

    def _check_stream(self, room, target):
        from netlink import Api
        self.pvp_watch_pending = True
        address = self.v["zerotier_address"].get().strip()

        def resolve():
            return spectator.selected_pvp_room(room, direct=target[0] == "zerotier",
                                               api=Api(core.SERVER_URL), zerotier_address=address)

        def done(details, error):
            self.pvp_watch_pending = False
            if target == self._watch_target:
                self._watch_details = details if not error and details and details[1] == target[3] else None
                self._watch_retry = time.monotonic() + (20 if self._watch_details else 8)
            self.pick_room()

        self._window_task(self.rooms_tree, resolve, done)

    def _enter_room(self):
        if self.backend.running or self._after_sync or self._after_allow or self._koth_pending:
            return
        room = self._selected_battle_room()
        if self._picked_room():
            self.start("guest")
        elif self._watch_details and self._watch_key(room) == self._watch_target:
            self._begin_pvp_watch(self._watch_details)

    def _picked_room(self):
        room = self._selected_battle_room()
        return room if room and room.get("status") == "waiting" else None

    # ================================================================ console / status
    def _write(self, text, tag=None):
        if self.console_window is None:
            return
        self.console.configure(state="normal")
        self.console.insert("end", text.rstrip() + "\n", tag or ())
        self.console.see("end")
        self.console.configure(state="disabled")

    def _log(self, text, tag=None):
        self._history.append((text, tag))
        if len(self._history) > 2000:
            del self._history[:500]
        self._write(text, tag)

    def clear(self):
        self._history.clear()
        if self.console_window is None:
            return
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")

    def _clip(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)

    def copy_console(self):
        if self.console_window is not None:
            self._clip(self.console.get("1.0", "end"))

    def copy_command(self):
        self._clip(self.backend.last_cmd or tr("log.nothing_run"))

    def _set_status(self, text, color):
        """`text` e a chave do status (READY, IN MATCH, ...); o rotulo mostrado vem do idioma atual."""
        color = COLORS.get(color, color)                  # aceita nome do backend ou hex
        self.status_key, self.status_color = text, color
        if self.console_window is not None:
            label = tr("st." + text)
            if text == "IN MATCH" and self.match_connection:
                label += " · " + self.match_connection
            self.console_status.configure(text=label, fg=color)

    def _set_buttons(self, running):
        if (self.section.get() == "koth" and not self.koth_panel._connected()
                and not self.koth_menu.winfo_manager()):
            self._sync_mode()
        self._show_stop()
        self.tournaments.sync_connect()
        running = running or self._koth_pending
        state = "disabled" if running else "normal"
        for b in (self.load_btn, self.start_btn, self.solo_btn, self.pine_btn, self.release_btn):
            b.configure(state=state)
        for button, _ in self.transport_buttons.values():
            button.configure(state=state)
        for button in self.battle_buttons.values():
            button.configure(state=state)
        if running:
            self.join_btn.configure(state="disabled")
            self.zt_ip_button.configure(state="disabled")
        else:
            self.pick_room()
        # PREPARE: so o dono (o servidor decide quem e o dono; o launcher so esconde o botao)
        self.prepare_btn.configure(state="normal" if (not running and self.backend.is_admin()) else "disabled")
        self.stop_btn.configure(state="normal" if running and not self._koth_pending else "disabled")

    # ================================================================ acoes
    def _spawn(self, args, label, allow_missing_symbols=False, session_env=None, *, cfg=None):
        session = self._emulator
        if session and session.process is not None and session.process.poll() is not None:
            self._close_emulator()
            self._set_buttons(False)
            self._set_status("READY", MUTED)
            self._options = ActionPrompt(self, tr("boot.closed"), [])
            return
        reserve = (('--p2p-auto' in args or (args[:1] == ['host'] and '--private-test' in args))
                   and self.reserve_p2p_port.get())
        if reserve:
            args = [*args, '--nat-pmp']
        try:
            self.backend.spawn(cfg if cfg is not None else self.cfg(), args, allow_missing_symbols,
                               session_env=session_env)
        except RuntimeError as exc:
            return messagebox.showwarning(tr("dlg.busy"), str(exc))
        except ValueError as exc:
            return messagebox.showerror(tr("dlg.cannot_start"), str(exc))
        except OSError as exc:
            return self._log(tr("log.could_not_launch", exc=exc), "error")
        if reserve:
            self.reserve_p2p_port.set(False)
        self._log(f"\n▶ {label}", "info")
        self.match_connection = ""
        self._set_status("STARTING", BLUE)
        self._set_buttons(True)
        self._refresh_restart()

    def _args(self, action, state=None):
        try:
            return core.make_args(self.cfg(), action, state)
        except ValueError as exc:
            messagebox.showerror(tr("dlg.cannot_continue"), str(exc))
            return None

    def _zerotier_picker(self, dialog, initial, address_var=None):
        from zerotier_networks import discover
        tk.Label(dialog, text=tr("hill.address"), bg=PANEL, fg=TEXT).pack(anchor="w", pady=(8, 3))
        selected_network = tk.StringVar(value=initial)
        networks = {}
        disabled_label = tr('hill.zt.choose')
        network_box = ttk.Combobox(dialog, textvariable=selected_network, width=65, values=(disabled_label,))
        network_box.pack(fill='x')
        if selected_network.get() == '0.0.0.0':
            selected_network.set(disabled_label)
        network_status = tk.Label(dialog, text='', bg=PANEL, fg=MUTED, wraplength=480, justify='left')
        network_status.pack(anchor='w', pady=(4, 0))
        network_controls = tk.Frame(dialog, bg=PANEL)
        network_controls.pack(fill='x', pady=(6, 0))
        scan_results = queue.Queue()
        scan_buttons = []
        scan_job = [None]

        def cancel_scan_poll(event):
            if event.widget is dialog and scan_job[0] is not None:
                dialog.after_cancel(scan_job[0])
                scan_job[0] = None

        dialog.bind('<Destroy>', cancel_scan_poll, add='+')

        def address_for(choice):
            if choice == disabled_label:
                return '0.0.0.0'
            return networks.get(choice, choice).strip() or '0.0.0.0'

        if address_var is None:
            address_var = tk.StringVar()
        tk.Label(dialog, text=tr('zt.selected_ip'), bg=PANEL, fg=TEXT).pack(anchor='w', pady=(8, 3))
        ttk.Entry(dialog, textvariable=address_var, state='readonly').pack(fill='x')

        def update_address(*_):
            import ipaddress
            try:
                address = ipaddress.IPv4Address(address_for(selected_network.get()))
                address_var.set('' if address.is_unspecified else str(address))
            except ValueError:
                address_var.set('')

        selected_network.trace_add('write', update_address)
        update_address()

        def refresh_networks(allow_admin=False):
            initial_choice = selected_network.get()
            previous_address = address_for(initial_choice)
            network_status.configure(text=tr('hill.zt.scanning'))
            for button in scan_buttons:
                button.configure(state='disabled')

            def work():
                try:
                    scan_results.put(discover(allow_admin=allow_admin,
                                              cache_path=core.DATA_DIR / 'zerotier-networks.json'))
                except Exception:
                    scan_results.put(([], 'hill.zt.unavailable'))

            def poll():
                scan_job[0] = None
                if not dialog.winfo_exists():
                    return
                try:
                    choices, status = scan_results.get_nowait()
                except queue.Empty:
                    scan_job[0] = dialog.after(100, poll)
                    return
                labels = {}
                current_choice = selected_network.get()
                current_address = address_for(current_choice)
                was_detected = current_choice in networks
                for choice in choices:
                    label = f"{choice['name']} — {choice['address']}"
                    if label in labels:
                        label += f" ({choice['id']})"
                    labels[label] = choice['address']
                networks.clear()
                networks.update(labels)
                network_box.configure(values=(disabled_label, *labels))
                if selected_network.get() == initial_choice:
                    matching = next((label for label, ip in labels.items() if ip == previous_address), None)
                    if matching:
                        selected_network.set(matching)
                    elif previous_address == '0.0.0.0' and len(labels) == 1:
                        selected_network.set(next(iter(labels)))
                    else:
                        selected_network.set(disabled_label if previous_address == '0.0.0.0' else previous_address)
                elif was_detected:
                    matching = next((label for label, ip in labels.items() if ip == current_address), None)
                    selected_network.set(matching or current_address)
                network_status.configure(text=tr(status))
                for button in scan_buttons:
                    button.configure(state='normal')

            threading.Thread(target=work, daemon=True).start()
            scan_job[0] = dialog.after(100, poll)

        scan_buttons.append(ttk.Button(network_controls, text=tr('hill.zt.refresh'), command=refresh_networks))
        scan_buttons[0].pack(side='left')
        if os.name != 'nt' and shutil.which('pkexec'):
            button = ttk.Button(network_controls, text=tr('hill.zt.names'), command=lambda: refresh_networks(True))
            button.pack(side='left', padx=(8, 0))
            scan_buttons.append(button)
        scan_job[0] = dialog.after(0, refresh_networks)
        return (lambda: address_for(selected_network.get())), network_box, scan_buttons

    def configure_zerotier(self):
        parent = self.dialog or self
        dialog = tk.Toplevel(parent, bg=PANEL, padx=20, pady=16)
        dialog.title(tr('zt.settings'))
        dialog.transient(parent)
        get_address, network_box, scans = self._zerotier_picker(dialog, self.v['zerotier_address'].get())

        def save():
            address = get_address()
            if address != '0.0.0.0':
                try:
                    core.zerotier_args({'zerotier_address': address}, 'host')
                except ValueError as error:
                    return messagebox.showerror(tr('zt.settings'), str(error), parent=dialog)
            self.v['zerotier_address'].set('' if address == '0.0.0.0' else address)
            core.save_config({**self.raw(), 'ignore_desync': False})
            self._close_zerotier_rooms()
            self._rooms_refresh()
            dialog.destroy()

        save_button = PillButton(dialog, text=tr('zt.save'), command=save)
        save_button.pack(fill='x', pady=(12, 0))
        hint = tk.Label(dialog, bg=PANEL, fg=ACCENT, font=("Segoe UI", 10, "bold"))
        hint.pack(pady=(8, 0))
        targets = [network_box, *scans, save_button]
        names = ["◀   " + tr("hill.address") + "   ▶", *(b.cget("text") for b in scans), tr("zt.save")]
        cursor = 0

        def navigate(key):
            nonlocal cursor
            if key == "back":
                dialog.destroy()
                return
            if key in ("up", "down"):
                cursor = (cursor + (1 if key == "down" else -1)) % len(targets)
            elif cursor == 0 and key in ("left", "right", "accept"):
                count = len(network_box.cget("values"))
                network_box.current((network_box.current() + (-1 if key == "left" else 1)) % count)
            elif key == "accept":
                targets[cursor].invoke()
                return
            hint.configure(text="▸  " + names[cursor])

        def clear(event):
            if event.widget is dialog:
                self._zt_settings = None

        dialog.bind("<Destroy>", clear, add="+")
        dialog.bind("<Escape>", lambda e: dialog.destroy())
        dialog.navigate = navigate
        navigate(None)
        dialog.grab_set()
        self._zt_settings = dialog
        network_box.focus_set()

    def _saved_zerotier_address(self):
        address = self.v['zerotier_address'].get().strip()
        try:
            core.zerotier_args({'zerotier_address': address}, 'host')
        except ValueError:
            messagebox.showinfo(tr('zt.settings'), tr('rooms.zt_no_address'), parent=self)
            return None
        return address

    def zerotier(self, *, fixture, round_robin=False, preference=None):
        if self.backend.running or self._koth_pending or self._after_sync or self._after_allow:
            return
        if round_robin and preference is None:
            dialog = tk.Toplevel(self, bg=PANEL, padx=20, pady=16)
            dialog.title(tr('hill.transport'))
            dialog.transient(self)
            tk.Label(dialog, text=tr('hill.transport'), bg=PANEL, fg=TEXT).pack(anchor='w', pady=(0, 6))
            network = ttk.Combobox(dialog, values=('ZeroTier', 'Netplay'), state='readonly')
            network.current(0)
            network.pack(fill='x')

            def connect():
                selection = 'relay' if network.get() == 'Netplay' else 'zerotier'
                dialog.destroy()
                self.zerotier(fixture=fixture, round_robin=True, preference=selection)

            ttk.Button(dialog, text=tr('hill.connect'), command=connect).pack(fill='x', pady=(10, 0))
            dialog.grab_set()
            return
        address = '0.0.0.0' if preference == 'relay' else self._saved_zerotier_address()
        if not address or not self._ensure_state_dir() or not self._pick_game():
            return
        match = KOTH_STATES.get(fixture.get('match_state'))
        if match and match[0] != self.game:
            return messagebox.showerror(tr('zt.title'),
                                        tr('dlg.game_mismatch', room=match[0].upper(), mine=self.game.upper()))
        role = 'host' if fixture['role'] == 'p1' else 'guest'
        title = tr('bracket.match_role', p1=fixture['p1']['name'], p2=fixture['p2']['name'],
                   role=fixture['role'].upper())
        cfg = {**self.cfg(), 'transport': 'zerotier', 'zerotier_address': address,
               'fixture': fixture, 'game': self.game, 'hill_url': self.tournaments.url,
               'round_robin': round_robin, 'fixture_transport': preference or 'direct-only'}
        self._start_direct(cfg, role, title, fixture_login=self.backend.session)

    def _start_direct(self, cfg, role, title, *, fixture_login=None, announced_tag=None):
        def launch():
            if cfg.get('fixture') and self.backend.session != fixture_login:
                self._log(tr('bracket.login'), 'error')
                self._set_status('READY', MUTED)
                return
            try:
                args = core.make_args(cfg, role, cfg['state_file'])
            except ValueError as error:
                self._set_status('READY', MUTED)
                return messagebox.showerror(tr('zt.title'), str(error))
            if role == 'host' and not cfg.get('fixture') and self.pvp_allow_spectators.get():
                args += ['--pvp-spectators', self.game]
            session = fixture_login if cfg.get('fixture') else self.backend.session
            env_key = 'UN5_FIXTURE_LOGIN' if cfg.get('fixture') else 'UN5_SCOREBOARD_SESSION'
            spawn_cfg = {**cfg, 'zerotier_host': self.v['zerotier_host'].get()}
            self._spawn(args, title, session_env={env_key: session} if session else None, cfg=spawn_cfg)

        if cfg.get('fixture'):
            match = KOTH_STATES.get(cfg['fixture'].get('match_state'))
            sync = (lambda: self.backend.sync_zerotier_state(cfg, 'host')) if match else None
            self._sync_for_match(launch, sync=sync)
        else:
            self._sync_for_match(launch, sync=lambda: self.backend.sync_zerotier_state(cfg, role, announced_tag))

    def watch_hill(self):
        event = self.koth_panel.selected_event()
        if event is None:
            return messagebox.showinfo(tr('hill.title'), tr('koth.pick'))
        if not self.backend.session:
            return messagebox.showinfo(tr('hill.title'), tr('koth.casual_login'))
        return self.hill(event, observe=True)

    def hill(self, event=None, *, observe=False):
        if self.backend.running or self._koth_pending or self._after_sync or self._after_allow or self.koth_panel.leave_busy:
            return
        if self._boot_cancel is not None or not self._ensure_state_dir():
            return
        expected = KOTH_STATES.get((event or {}).get('match_state'))
        game = expected[0] if expected else self.koth_menu.game
        automatic = self.v["auto_pcsx2"].get()
        if not automatic:
            if not self._pick_game():
                return
            if game != self.game:
                return messagebox.showerror(tr('hill.title'),
                                            tr('dlg.game_mismatch', room=game.upper(), mine=self.game.upper()))

        def join(address, code, **options):
            def proceed():
                self._join_hill(DEFAULT_URL, address, code, event, **options)
            if automatic:
                self._boot_before_match(game, proceed)
            else:
                proceed()

        ticket = self.v['hill_ticket'].get().strip()
        if observe:
            return join('0.0.0.0', ticket, observe=True)

        dialog = tk.Toplevel(self, bg=PANEL, padx=20, pady=16)
        dialog.title(tr('hill.title'))
        dialog.transient(self)

        def field(label, initial, *, secret=False):
            tk.Label(dialog, text=tr(label), bg=PANEL, fg=TEXT).pack(anchor='w', pady=(8, 3))
            value = tk.StringVar(master=dialog, value=initial)
            ttk.Entry(dialog, textvariable=value, width=65, show='*' if secret else '').pack(fill='x')
            return value

        if event:
            tk.Label(dialog, text=event['name'], bg=PANEL, fg=ACCENT,
                     font=('Segoe UI', 12, 'bold')).pack(anchor='w')
            entry = 'koth.linked_entry' if self.backend.session else 'koth.guest_entry'
            tk.Label(dialog, text=tr(entry), bg=PANEL, fg=MUTED,
                     wraplength=480, justify='left').pack(anchor='w', pady=(6, 0))
            name_field = field('koth.player_name', self.v['hill_player_name'].get() or self.cfg().get('nick', ''))
        else:
            ticket_field = field('hill.ticket', ticket, secret=True)

        tk.Label(dialog, text=tr('hill.transport'), bg=PANEL, fg=TEXT).pack(anchor='w', pady=(8, 3))
        networks = {'Auto (P2P → ZeroTier → Netplay)': 'auto', 'ZeroTier': 'zerotier', 'Netplay': 'relay'}
        network = ttk.Combobox(dialog, values=tuple(networks), state='readonly')
        network.set(next((label for label, key in networks.items() if key == self.v['hill_transport'].get()),
                         next(iter(networks))))
        network.pack(fill='x')
        Switch(dialog, tr('hill.spectators'), self.v['hill_spectators']).pack(anchor='w', pady=(10, 0))
        if event and self.backend.session:
            tk.Label(dialog, text=tr('koth.address_rule'), bg=PANEL, fg=MUTED,
                     wraplength=480, justify='left').pack(anchor='w', pady=(0, 8))

        def connect():
            try:
                code = ticket if event else ticket_field.get().strip()
                name = name_field.get().strip() if event else ''
                if event and not name:
                    raise ValueError(tr('koth.player_name'))
                if not event and not code:
                    raise ValueError(tr('hill.ticket'))
            except ValueError as error:
                return messagebox.showerror(tr('hill.title'), str(error), parent=dialog)
            if name:
                self.v['hill_player_name'].set(name)
            transport = networks[network.get()]
            if transport == 'auto':
                from hill import optional_zerotier
                address = optional_zerotier(self.v['zerotier_address'].get())
            else:
                address = '0.0.0.0' if transport == 'relay' else self._saved_zerotier_address()
            if not address:
                return
            self.v['hill_transport'].set(transport)
            dialog.destroy()
            join(address, code, name=name, transport=transport)

        ttk.Button(dialog, text=tr('hill.connect'), command=connect).pack(fill='x', pady=(8, 0))
        dialog.grab_set()

    def _join_hill(self, url, address, ticket, event, *, name='', observe=False, transport='zerotier'):
        self.v['hill_url'].set(url)
        core.save_config({**self.raw(), 'ignore_desync': False})
        netplay_session = self.backend.session
        if event:
            self._koth_pending = True
            self.koth_live_event = event
            self.v['mode'].set('koth')
            self._sync_mode()
            self._set_buttons(True)
            self.stop_btn.configure(state='disabled')
            self.koth_panel.display(event, reason=tr('koth.loading' if observe else 'koth.registering'))

            def enroll():
                from koth_client import MembershipStore, enroll as enroll_event, watch_ticket
                kind = 'koth_watch' if observe else 'koth_enroll'
                try:
                    if observe:
                        result = watch_ticket(url, netplay_session, event['id'])
                    else:
                        result = enroll_event(url, event, name, MembershipStore(core.DATA_DIR/'koth-memberships.json'), ticket,
                                              netplay_session=netplay_session, address=address if netplay_session and transport == 'zerotier' else '')
                    self.backend.q.put((kind, url, address, transport, result, ''))
                except Exception as error:
                    self.backend.q.put((kind, url, address, transport, None, str(error)))

            threading.Thread(target=enroll, daemon=True).start()
        else:
            self._koth_pending = True
            self._set_buttons(True)
            self.stop_btn.configure(state='disabled')

            def resolved(match_event, error):
                if error:
                    self._koth_pending = False
                    self._set_buttons(False)
                    return messagebox.showerror(tr('hill.title'), error)
                self._begin_hill(url, address, ticket, match_event, personal_code=True, transport=transport)

            self._window_task(self, lambda: event_for_ticket(url, ticket), resolved)

    def _begin_hill(self, url, address, ticket, event=None, *, observe=False, personal_code=False, transport='zerotier'):
        match = KOTH_STATES.get((event or {}).get('match_state'))
        if match and match[0] != self.game:
            self._koth_pending = False
            self._set_buttons(False)
            return messagebox.showerror(tr('hill.title'),
                                        tr('dlg.game_mismatch', room=match[0].upper(), mine=self.game.upper()))
        self.koth_live_ticket = '' if observe else ticket
        self.koth_observing = observe
        if not observe:
            self.v['hill_ticket'].set(ticket)
        self.v['hill_url'].set(url)
        if event:
            self.v['hill_event_id'].set(str(event['id']))
        self.koth_live_event = event
        self.koth_live_state = {}
        self._koth_pending = True
        self.v['mode'].set('koth')
        core.save_config({**self.raw(), 'ignore_desync': False})
        self._sync_mode()
        self._set_buttons(True)
        self.stop_btn.configure(state='disabled')
        self.koth_panel.display(event, reason=tr('koth.loading'))

        cfg = self.cfg()

        def launch():
            match_cfg = cfg if match else self.cfg()
            args = ['hill', '--api-url', url, '--address', address, '--game', self.game,
                    '--delay', core.MATCH_DELAY, '--auto-delay', '--transport', transport,
                    '--state', match_cfg['state_file'], '--state-dir', match_cfg['state_dir'], '--load-slot', match_cfg['load_slot'],
                    '--nick', match_cfg.get('nick', '')]
            if personal_code:
                args.append('--personal-code')
            if observe:
                args.append('--observe')
            elif not self.v['hill_spectators'].get():
                args.append('--no-spectators')
            self._koth_pending = False
            self._spawn(args, tr('hill.title'), session_env={'UN5_HILL_TICKET': ticket,
                        'UN5_NETPLAY_SESSION': '' if observe else self.backend.session}, cfg=match_cfg)
            if not self.backend.running:
                self._set_buttons(False)
            self.koth_panel.display(event)

        self._after_sync = launch
        self._log('\n▶ '+tr('run.checking'), 'info')
        self._set_status('LOADING', BLUE)
        if match:
            self.backend.sync_zerotier_state(cfg, 'host')
        else:
            self.backend.sync_default(self.game)

    def prepare(self):
        if not self.backend.is_admin():
            return messagebox.showinfo(tr("dlg.prepare"), tr("dlg.prepare_owner"))
        if not self._ensure_state_dir():
            return
        if not self._pick_game():
            return
        args = self._args("prepare")
        if args:
            self._spawn(args, tr("run.prepare"))

    def load_state(self):
        if not self._ensure_state_dir():
            return
        if not self._pick_game():
            return
        args = self._args("load", self.cfg()["state_file"])
        if args:
            self._spawn(args, tr("run.load"))

    def start(self, role="host", *, host_ip=None):
        if self._boot_cancel is not None or self._koth_pending or self.backend.running or self._after_sync or self._after_allow:
            return
        section = self.section.get()
        direct = self.casual_transport.get() == 'zerotier'
        if host_ip is not None and (section != 'casual' or not direct or role != 'guest'):
            return
        if section == 'tournaments':
            return
        if section == 'koth':
            event = self.koth_panel.selected_event()
            if event is None:
                return messagebox.showinfo(tr('hill.title'), tr('koth.pick'))
            return self.hill(event)

        address = self.v["zerotier_address"].get().strip()
        if direct and not address:
            return messagebox.showinfo(tr('zt.settings'), tr('rooms.zt_no_address'))
        room = self._picked_room() if role == "guest" and host_ip is None else None
        if role == "guest" and room is None and host_ip is None:
            return messagebox.showinfo(tr("dlg.rooms"), tr("dlg.pick_room"))
        direct_settings = None
        if direct:
            direct_settings = {'transport': 'zerotier', 'zerotier_address': address,
                               'zerotier_host': room['ip'] if room else host_ip or '',
                               'announce_zerotier': True, 'game': self.game}
            try:
                core.zerotier_args(direct_settings, role)
            except ValueError as error:
                return messagebox.showerror(tr('zt.settings'), str(error), parent=self)
            if host_ip is not None and host_ip != self.v["zerotier_host"].get():
                self.v["zerotier_host"].set(host_ip)
                core.save_config({**self.raw(), "ignore_desync": False})
        room_game = room.get("game") if room else None
        expected_game = room_game if room_game in ("un5", "un6") else self.v["pvp_game"].get().lower()
        if not self._ensure_state_dir():
            return
        if self.v["auto_pcsx2"].get():
            def resume():
                if room and (not self._picked_room() or self._picked_room()["id"] != room["id"]):
                    messagebox.showinfo(tr("dlg.rooms"), tr("dlg.pick_room"), parent=self)
                    return
                self._start_battle(role, room, direct_settings)

            self._boot_before_match(expected_game, resume)
            return
        if not self._pick_game():
            return
        if expected_game != self.game:
            key = "dlg.game_mismatch" if room_game in ("un5", "un6") else "dlg.pvp_game_mismatch"
            return messagebox.showerror(tr("dlg.game_title"),
                                        tr(key, room=expected_game.upper(), mine=self.game.upper()))

        self._start_battle(role, room, direct_settings)

    def _start_challenge(self, invite, role):
        if self.ranked_queue.ticket:
            self.ranked_queue.notice(tr("queue.block"))
            return
        if self.backend.running or self._after_sync or self._after_allow or self._boot_cancel or self._koth_pending:
            return
        if self.profile_view:
            self._close_profile()
        game = invite["game"].lower()
        session = self.backend.session
        self.casual_transport.set("p2p")
        self._open_play("casual")
        self._choose_game(invite["game"])
        if not self._ensure_state_dir():
            return

        def launch():
            if session != self.backend.session or self.backend.running:
                return
            cfg = self.cfg()
            try:
                args = core.make_args(dict(cfg, transport="challenge", test_code=invite["code"]),
                                      role, cfg["state_file"])
            except ValueError as error:
                self._set_status("READY", MUTED)
                return messagebox.showerror(tr("dlg.cannot_continue"), str(error), parent=self)
            self._spawn(args, tr("social.challenge"), cfg=cfg)

        def sync():
            self.v["mode"].set(role)
            self._sync_for_match(launch, sync=lambda: self.backend.sync_default(game))

        if self.v["auto_pcsx2"].get():
            self._boot_before_match(game, sync)
        elif self._pick_game():
            if self.game == game:
                sync()
            else:
                messagebox.showerror(tr("dlg.game_title"), tr("dlg.pvp_game_mismatch",
                                     room=game.upper(), mine=self.game.upper()), parent=self)

    def _start_battle(self, role, room, direct_settings):
        self.v["mode"].set(role)
        if direct_settings is not None:
            cfg = {**self.cfg(), **direct_settings, 'game': self.game}
            return self._start_direct(cfg, role, tr('zt.title'), announced_tag=room.get('tag') if room else None)

        self.v["room_id"].set(room["id"] if room else "")
        transport = self.casual_transport.get()
        self._sync_for_match(lambda: self._launch(role, transport), sync=lambda: self.backend.sync_default(self.game))

    def _ipv6_session(self):
        import ipv6_link
        if self.backend.running or self._after_sync or self._after_allow or self._koth_pending:
            return
        if not self._ensure_state_dir() or not self._pick_game():
            return
        title = 'P2P · IPv6'
        host = messagebox.askyesnocancel(title, '¿Crear una partida como P1?\nElige No para unirte como P2.',
                                         parent=self)
        if host is None:
            return
        try:
            if host:
                address = simpledialog.askstring(title, 'Tu IPv6 para P1. Las direcciones fe80 solo funcionan '
                                                 'en la misma red local.', initialvalue=ipv6_link.suggested(), parent=self)
                if address is None:
                    return
                invitation = ipv6_link.create(address)
            else:
                invitation = simpledialog.askstring(title, 'Pega la invitación IPv6 de P1.', parent=self)
                if invitation is None:
                    return
                ipv6_link.parse(invitation)
        except ValueError as error:
            return messagebox.showerror(title, str(error), parent=self)

        def launch():
            cfg = dict(self.cfg(), transport='ipv6')
            try:
                args = core.make_args(cfg, 'host' if host else 'guest', cfg['state_file'])
            except ValueError as error:
                self._set_status('READY', MUTED)
                return messagebox.showerror(title, str(error), parent=self)
            self._spawn(args, title, session_env={'UN5_IPV6_INVITE': invitation}, cfg=self.cfg())
            if host and self.backend.running:
                self.clipboard_clear()
                self.clipboard_append(invitation)
                messagebox.showinfo(title, 'Invitación copiada. Compártela solo con P2.\n\n' + invitation,
                                    parent=self)
        self._sync_for_match(launch)

    def _private_test(self):
        from secrets import token_hex
        if self.backend.running or self._after_sync or self._after_allow or self._koth_pending:
            return
        if not self._ensure_state_dir() or not self._pick_game():
            return
        code = token_hex(6)
        if not messagebox.askokcancel('Prueba P2P', f'Código para Android P2\n\n{code}\n\n'
                                      'Anótalo antes de aceptar. Dispones de 90 s para conectar. '
                                      'Sin Discord, clasificación ni sala pública.', parent=self):
            return

        def launch():
            cfg = dict(self.cfg(), transport='private-test', test_code=code)
            try:
                args = core.make_args(cfg, 'host', cfg['state_file'])
            except ValueError as error:
                self._set_status('READY', MUTED)
                return messagebox.showerror('Prueba P2P', str(error))
            self._spawn(args, 'Prueba P2P', cfg=self.cfg())
        self._sync_for_match(launch, sync=lambda: self.backend.sync_default(self.game))

    def _sync_for_match(self, launch, *, sync=None):
        self._after_sync = launch
        self._log("\n▶ " + tr("run.checking"), "info")
        self._set_status("LOADING", BLUE)
        self._set_buttons(True)
        self.stop_btn.configure(state="disabled")
        if sync is None:
            self.backend.sync_default(self.game)
        else:
            sync()

    def _launch(self, role, transport='netplay'):
        if role == "guest":                               # the server decides first (same IP / same account)
            self._log(tr("run.permission"), "info")
            self._set_status("LOADING", BLUE)
            self._set_buttons(True)
            self.stop_btn.configure(state="disabled")
            self._after_allow = lambda: self._launch_now(role, transport)
            self.backend.check_join(self.v["room_id"].get())
            return
        self._launch_now(role, transport)

    def _launch_now(self, role, transport='netplay'):
        cfg = dict(self.cfg(), transport=transport)
        try:
            args = core.make_args(cfg, role, cfg["state_file"])
        except ValueError as error:
            self._set_status("READY", MUTED)
            return messagebox.showerror(tr("dlg.cannot_continue"), str(error))
        if self.pvp_allow_spectators.get():
            args += ['--pvp-spectators', self.game]
            address = self.v['zerotier_address'].get().strip()
            if address:
                args += ['--pvp-spectator-address', address]
        label = tr("run.host") if role == "host" else tr("run.guest")
        if role == "host" and self.v["ignore_desync"].get():
            label += tr("run.ignore_on")
        # A sessao de Discord vai so para o placar (scoreboard.py) enviar o resultado ao site; UN5_NETPLAY_SESSION
        # nao e usado aqui para nao ligar presenca/allow do netplay casual.
        session = getattr(self.backend, 'session', '') or ''
        self._spawn(args, label, allow_missing_symbols=(role == "guest"),
                    session_env={'UN5_SCOREBOARD_SESSION': session} if session else None, cfg=cfg)

    def solo(self):
        if not self._pick_game():
            return
        args = self._args("solo")
        if args:
            self._spawn(args, tr("run.solo", c=self.v["control"].get()))

    def stop(self):
        if not self.backend.running:
            return
        try:
            self.backend.request_stop()
        except OSError as exc:
            self._log(tr("log.stopfile", exc=exc), "error")
        self._log(tr("log.stopping"), "info")
        self.stop_btn.configure(state="disabled")
        self.after(15000 if self.backend.session_role == 'hill' else 4500,
                   lambda proc=self.backend.proc: self._force(proc))

    def _force(self, expected_proc):
        if self.backend.proc is not expected_proc:
            return
        if self.backend.force_stop():
            self._log(tr("log.forced"), "warn")
            self.after(600, self.release_game)

    def release_game(self):
        if self.backend.running:
            return
        self._oneshot(["stop"], tr("run.releasing"), "release")

    def _oneshot(self, args, label, token):
        try:
            self.backend.oneshot(self.cfg(), args, token)
        except ValueError as exc:
            return messagebox.showerror(tr("dlg.cannot_run"), str(exc))
        self._log(f"\n▶ {label}", "info")
        self._set_buttons(True)
        self.stop_btn.configure(state="disabled")

    def test_pine(self):
        if self.backend.running:
            return
        try:
            self.backend.test_pine(self.cfg())
        except ValueError as exc:
            return messagebox.showerror(tr("dlg.pine_missing"), str(exc))
        self.pine_btn.configure(state="disabled")
        self._log("\n▶ " + tr("run.testing_pine"), "info")

    # ================================================================ eventos do backend
    def _drain(self):
        try:
            while True:
                ev = self.backend.q.get_nowait()
                kind = ev[0]
                if kind == "line":
                    self._on_line(ev[1])
                elif kind == 'koth_events':
                    if ev[1] is self.koth_panel:
                        self.koth_panel.update_events(*ev[2:])
                elif kind == 'koth_access':
                    if ev[1] is self.koth_panel:
                        self.koth_panel.update_management_access(*ev[2:])
                elif kind == 'koth_management':
                    if ev[1] is self.koth_panel:
                        self.koth_panel.management_updated(*ev[2:])
                elif kind == 'koth_state':
                    if ev[2] is self.backend.proc and self.backend.session_role == 'hill':
                        state = ev[1]
                        self.koth_live_state = state
                        self.koth_live_event = state['event']
                        self.v['hill_event_id'].set(str(state['event']['id']))
                        self.koth_panel.display(state['event'], state.get('role'), state.get('reason'))
                elif kind in ('koth_enroll', 'koth_watch'):
                    _, url, address, transport, result, error = ev
                    if error:
                        self._koth_pending = False
                        self._set_buttons(False)
                        self.koth_panel.display(self.koth_live_event)
                        self.koth_panel.status.configure(text=error, fg=RED)
                        messagebox.showerror(tr('hill.title'), error)
                    else:
                        if result.get('address_changed'):
                            self._log(tr('koth.address_changed', deducted=result['points_deducted'],
                                         points=result['points']), 'info')
                        self._begin_hill(url, address, result['ticket'], result['event'], observe=kind == 'koth_watch',
                                         transport=transport)
                elif kind == "exit":
                    self._on_exit(ev[1])
                elif kind == "avatar":
                    pass                                  # a lista de salas pega o avatar pronto no proximo refresh
                elif kind == "pine":
                    ok = ev[1]
                    self._log(tr("log.pine_ok" if ok else "log.pine_fail") + (ev[2] or ""),
                              "success" if ok else "error")
                    self.pine_btn.configure(state="normal")
                elif kind == "acct":
                    self._on_acct(ev[1], ev[2], ev[3])
                elif kind == "sync":
                    cont, self._after_sync = self._after_sync, None
                    self._set_buttons(False)
                    if ev[1]:
                        if cont:
                            cont()
                    else:
                        self._koth_pending = False
                        self._set_buttons(False)
                        self.koth_panel.display(self.koth_live_event)
                        self._set_status("READY", MUTED)
                        self._log(ev[2], "error")
                        if self.ranked_queue.trial and cont == self.ranked_queue.trial.synced:
                            self.ranked_queue.trial.fail(ev[2])
                        else:
                            messagebox.showerror(tr("dlg.default_state"), ev[2])
                elif kind == "allow":
                    cont, self._after_allow = self._after_allow, None
                    self._set_buttons(False)
                    if ev[1]:
                        if cont:
                            cont()
                    else:
                        self._set_status("READY", MUTED)
                        self._log(ev[2], "error")
                        messagebox.showerror(tr("dlg.cannot_join"), ev[2])
                elif kind == "publish":
                    self._log(tr("log.published") if ev[1] else tr("log.publish_fail", msg=ev[2]),
                              "success" if ev[1] else "error")
                elif kind == "oneshot":
                    self._log(ev[2] or tr("log.no_output"), "success" if ev[1] == 0 else "error")
                    self._set_buttons(False)
                    if ev[3] == "release":
                        self._set_status("READY", MUTED)
        except queue.Empty:
            pass
        except Exception as exc:                          # noqa: BLE001 - nunca derruba o loop
            self._log(tr("log.ui_err", exc=exc), "error")
        self.after(80, self._drain)

    def _on_line(self, line):
        if line.startswith('connection: '):
            path = line.removeprefix('connection: ').strip()
            self.match_connection = {
                'direct': 'P2P', 'P2P directo': 'P2P', 'IPv6 directo': 'P2P (IPv6)',
                'relay': 'Netplay', 'Netplay (relay)': 'Netplay', 'ZeroTier': 'ZeroTier',
            }.get(path, '')
            if self.status_key == 'IN MATCH':
                self._set_status(self.status_key, self.status_color)
            state = self.koth_live_state
            if (self.backend.session_role == 'hill' and state.get('role') in ('host', 'guest')
                    and path in ('P2P directo', 'ZeroTier', 'Netplay (relay)')):
                state['reason'] = path
                self.koth_panel.display(state['event'], state['role'], path)
        if line.startswith('PVP_RESTART '):
            phase = line.split()[-1]
            if sys.platform == 'win32':
                print(f'PvP restart worker: {phase}', flush=True)
            if phase == 'incoming':
                self.bell()
            return
        tag, status = core.classify(line)
        self._log(line, tag)
        if status:
            self._set_status(*status)
        m = re.search(r"state saved: (.+\.p2s)\s*$", line)
        if m:
            self._adopt_saved_state(Path(m.group(1).strip()))

    def _adopt_saved_state(self, saved: Path):
        """O estado que o PREPARE acabou de salvar vira UN5-partida.p2s na pasta de saves do AppData e, se a conta
        logada for a do dono, e publicado no servidor como o save state padrao."""
        dest = core.game_paths(self.game)[0]
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(saved, dest)
        except OSError as exc:
            return self._log(tr("log.copy_fail", dest=dest, exc=exc), "error")
        self._log(tr("log.copied", dest=dest), "success")
        if self.backend.is_admin():
            self._log(tr("log.publishing"), "info")
            self.backend.publish_default(self.game)

    def _on_exit(self, code):
        self._close_emulator()
        self.profile_cache.clear()
        self.match_connection = ""
        self._log(tr("log.finished", code=code), "success" if code in (0, None) else "error")
        self.backend.on_exit()
        self._koth_pending = False
        self.koth_live_ticket = ''
        self.koth_observing = False
        self.koth_panel.display(self.koth_live_event)
        self._set_buttons(False)
        if code not in (0, None) and self.status_key != "DESYNC":
            self._set_status("FAILED", RED)
        elif self.status_key not in ("DESYNC", "FROZEN"):
            self._set_status("READY", MUTED)

    def destroy(self):
        self.ranked_queue.disconnect()
        self._close_emulator()
        core.save_config({**self.raw(), "ignore_desync": False})   # o switch de debug nunca e salvo como ON
        self._close_zerotier_rooms()
        if self._menu_pad:
            self._menu_pad.close()
        self.backend.shutdown()
        super().destroy()


if __name__ == "__main__":
    Launcher().mainloop()
