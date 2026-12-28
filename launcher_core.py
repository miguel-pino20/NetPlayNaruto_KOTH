#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UN5 Netplay - BACKEND (sem nenhuma dependencia de GUI).

Tudo aqui pode ser testado sem abrir janela: configuracao, deteccao de arquivos, montagem dos argumentos do
netplay.py, interpretacao da saida, processo da sessao, lista de salas do servidor online e conta (login com Discord).

Os dados do usuario ficam em %APPDATA%\\UN5 Netplay (ver appdata.py): preferencias, sessao do Discord, avatar em cache
e o estado da partida (saves\\UN5-partida.p2s).

SAVE STATE PADRAO: ele mora no servidor (pasta un5/save state/). So o dono (conta do Discord marcada como `admin`
pelo servidor) faz PREPARE e publica. Quem da host ou conecta como guest baixa o save (e o symbols.json) do servidor
antes de iniciar (`sync_default`).

SALAS AO VIVO: enquanto uma sessao de host/guest roda, o backend le a saida do netplay.py (`_observe`: fase da partida
e ping real, as linhas "frame=... rtt=...ms") e a cada 2 s avisa o servidor (`POST /presence`). E isso que a lista de
salas mostra: avatar de quem e host/guest, status real, ping real e tempo de partida.

Os caminhos (pasta do projeto, symbols.json, estado da partida, python, pasta de save do PCSX2) NAO sao mais
configuraveis na tela: `full_config()` completa a configuracao do usuario com tudo que e detectado sozinho.
O nick do jogo vem sempre do perfil do Discord (`account_game_nick`); nao ha campo de nick.
O input delay do launcher e fixado em 3 frames; o guest usa o delay publicado pela sala.
A mascara do hash e o resto do diagnostico ficam como estao no NetPad.c / netpad_core.h (nenhuma flag de
diagnostico e enviada ao netplay.py).

A interface (launcher.py) so le/escreve `Backend.q` e chama os metodos do `Backend`.
Eventos que o backend coloca em `Backend.q`:
    ("line", texto)                 uma linha de saida da sessao
    ("exit", codigo)                a sessao terminou
    ("pine", ok, texto)             resultado do teste do PINE
    ("oneshot", codigo, texto, tok) resultado de um comando curto (ex.: release)
    ("acct", op, ok, erro)          resultado de uma operacao de conta (login, logout, restore); erro e um
                                    AccountError ou None
    ("sync", ok, texto)             resultado do download do save state padrao do servidor
    ("publish", ok, texto)          resultado da publicacao do save state padrao (so o dono)
    ("avatar", url)                 um avatar de jogador terminou de baixar (a lista de salas se redesenha)
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import tempfile
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from i18n import tr
from netlink import DEFAULT_SERVER, DEFAULT_API_URL, UN6_ORIGINAL_STATE_TAG, UN6_ORIGINAL_SYMBOLS_TAG, default_file
from appdata import CONFIG_FILE, DATA_DIR, STATE_NAME, STATE_PATH, SYMBOLS_PATH, write_json      # noqa: F401
from discord_auth import (UA, ssl_context, AccountError, DiscordMixin, account_game_nick, api_call,   # noqa: F401
                          fetch_avatar)

HERE = Path(__file__).resolve().parent
SERVER_URL = DEFAULT_API_URL                           # API (salas, conta, save state): HTTPS pelo Caddy
SERVER_ADDR = DEFAULT_SERVER                           # UDP (descoberta e relay): NAO passa pelo Caddy
HOST_PORT = "47400"                                    # porta UDP local do host (fixa, sem campo na tela)
GUEST_BIND_PORT = "0"                                  # porta UDP local do guest (0 = automatica)
MATCH_DELAY = "3"                                      # delay inicial para pares de versões anteriores
SOLO_DELAY = "3"                                       # solo nao tem rede: nada para medir

STAT_RE = re.compile(r"frame=\s*(\d+)\s+([\d.]+)/s(?:\s+rtt=(\d+|None)ms)?\s+stalls=(\d+)")

# Fase da partida deduzida da saida do netplay.py. Linha de stat (frame=... rtt=...) = "fight". As demais fases entram
# aqui: (regex, fase). Fases aceitas pelo servidor: "fight" (na luta) e "select" (escolhendo personagem).
# A regra de "select" abaixo so funciona se o netplay.py imprimir uma linha assim; ver o aviso ao usuario.
PHASE_RULES = (
    (re.compile(r"^phase: select", re.I), "select"),
    (re.compile(r"^phase: fight", re.I), "fight"),
)
PRESENCE_EVERY = 2.0                                   # s entre avisos ao servidor
AVATAR_RETRY = 30.0                                    # s ate tentar baixar de novo um avatar que falhou

# O que o usuario realmente escolhe (e e salvo em %APPDATA%). state_dir so aparece se a pasta do PCSX2 nao for achada
# sozinha. A sessao do Discord NAO fica aqui: tem arquivo proprio (session.json).
# (chaves antigas salvas no json, como "nick", "delay" ou "session", sao ignoradas por load_config)
DEFAULTS = dict(mode="host", control="p1", room_id="", ignore_desync=False, state_dir="", lang="", menu_style="accordion", show_background=True,
                hill_url="", hill_address="", hill_ticket="", hill_event_id="", hill_player_name="", hill_spectators=True, hill_transport="auto",
                zerotier_address="", zerotier_host="", zerotier_role="host", background_id="",
                character_id="", character_version="", banner_id="", banner_version="", pvp_game="UN6",
                auto_pcsx2=False, pcsx2_exe="", disc_un5="", disc_un6="")

BOOT_KEYS = ("auto_pcsx2", "pcsx2_exe", "disc_un5", "disc_un6")

# Valores fixos (antes eram campos na tela).
FIXED = dict(pine_slot="28011", save_slot="1", load_slot="9", auto_copy=True, auto_load=True, fetch_state=True)


# ======================================================================================================================
# Configuracao
# ======================================================================================================================
# ---- jogos suportados (CRC do disco, lido do PCSX2 via PINE)
UN5_CRC = "C071D4C1"                                   # UN5 original
UN6_CRC = "688C83D6"                                   # UN6 (mod do UN5), ultima versao
GAMES = {UN5_CRC: "un5", UN6_CRC: "un6"}


def game_paths(game: str):
    """(estado da partida, symbols.json) locais de cada jogo. O UN5 usa os arquivos de sempre; o UN6 tem os proprios."""
    if game == "un6":
        return STATE_PATH.with_name("UN6-partida.p2s"), SYMBOLS_PATH.with_name("symbols_un6.json")
    return STATE_PATH, SYMBOLS_PATH


def game_q(game: str) -> str:
    """Parametro de URL que escolhe o save state / symbols do jogo no servidor (UN5 = padrao, sem parametro)."""
    return "?game=un6" if game == "un6" else ""


def detect_game(pine_slot):
    """Le o CRC do jogo aberto no PCSX2 (PINE). Retorna (jogo, crc): jogo = "un5" | "un6" | None (desconhecido).
    Levanta PineError / OSError se o PCSX2 nao responder."""
    from pine import Pine
    client = Pine(int(pine_slot), timeout=3.0)
    try:
        client.connect()
        crc = client.game_crc()
    finally:
        client.close()
    return GAMES.get(crc), crc


def pcsx2_command(cfg, game):
    """Build an argument vector, keeping disc names separate from command options."""
    disc = Path(cfg.get(f"disc_{game}", "")).expanduser()
    if not disc.is_file():
        raise ValueError(tr("boot.disc_missing", game=game.upper()))
    disc = disc.resolve()
    exe = cfg.get("pcsx2_exe", "").strip()
    if not exe and sys.platform.startswith("linux") and shutil.which("flatpak"):
        if subprocess.run(["flatpak", "info", "net.pcsx2.PCSX2"], timeout=8,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            return ["bash", str(HERE / "2 - PCSX2 Flatpak.sh"), "--netplay-disc", str(disc)]
    if not exe:
        exe = shutil.which("pcsx2-qt") or shutil.which("pcsx2")
    if not exe or not Path(exe).expanduser().is_file():
        raise ValueError(tr("boot.exe_missing"))
    return [str(Path(exe).expanduser().resolve()), "-batch", "-fastboot", "--", str(disc)]


def _pine_game():
    """None means no PINE listener. A connected but busy instance must not be duplicated."""
    from pine import Pine, PineError
    client = Pine(int(FIXED["pine_slot"]), timeout=1.5)
    try:
        try:
            client.connect()
        except PineError:
            return None
        status = client.status()
        return (status, client.game_crc() if status in (0, 1) else "")
    finally:
        client.close()


class EmulatorSession:
    """Own only the process started for this match, even if cancelled during Popen."""
    def __init__(self):
        self.cancelled = threading.Event()
        self.process = None
        self.lock = threading.Lock()

    def exited(self):
        if self.process is None:
            return False
        code = self.process.poll()
        # Called only after PINE confirmed the game. A Windows bootstrapper
        # may exit successfully and leave PCSX2 running. As with a reused
        # instance, let Netplay's existing PINE connection track the game.
        return code is not None and not (sys.platform == "win32" and code == 0)

    def attach(self, process):
        with self.lock:
            if not self.cancelled.is_set():
                self.process = process
                return
        self._close(process)

    def close(self):
        with self.lock:
            self.cancelled.set()
            process, self.process = self.process, None
        if process is not None:
            self._close(process)

    @staticmethod
    def _close(process):
        group = getattr(process, "_netplay_group", False) is True
        instance = getattr(process, "_netplay_instance", None)

        def stop(force=False):
            try:
                if group:
                    os.killpg(process.pid, signal.SIGKILL if force else signal.SIGTERM)
                elif process.poll() is None:
                    process.kill() if force else process.terminate()
            except ProcessLookupError:
                pass

        def reap():
            if instance is not None:
                with instance:
                    try:
                        token = os.pread(instance.fileno(), 64, 0).strip()
                        if token.isdigit() and process.poll() is None:
                            subprocess.run(["flatpak", "kill", token.decode("ascii")],
                                           timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
            stop()
            try:
                process.wait(timeout=6)
            except subprocess.TimeoutExpired:
                stop(True)
                process.wait()
            else:
                if group:
                    # A wrapper may exit before its child has finished shutting down.
                    try:
                        os.killpg(process.pid, 0)
                    except ProcessLookupError:
                        return
                    time.sleep(6)
                    stop(True)
        threading.Thread(target=reap, daemon=True).start()


def ensure_pcsx2(cfg, game, cancelled, timeout=60, *, session=None):
    """Called off the UI thread. Never stop a user's existing emulator."""
    from pine import PineError
    process = None
    state = _pine_game()
    if state is None:
        command = pcsx2_command(cfg, game)
        if cancelled.is_set():
            return
        env = os.environ.copy()
        if getattr(sys, "frozen", False) or "APPIMAGE" in env:
            for name in ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH", "QT_PLUGIN_PATH",
                         "QT_QPA_PLATFORM_PLUGIN_PATH", "APPIMAGE", "APPDIR", "ARGV0"):
                env.pop(name, None)
        group = session is not None and sys.platform.startswith("linux")
        instance = None
        options = {}
        if group and command[:2] == ["bash", str(HERE / "2 - PCSX2 Flatpak.sh")]:
            instance = tempfile.TemporaryFile()
            env["NETPLAY_INSTANCE_FD"] = str(instance.fileno())
            options["pass_fds"] = (instance.fileno(),)
        try:
            process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       start_new_session=group, **options)
        except OSError:
            if instance is not None:
                instance.close()
            raise
        process._netplay_group = group
        process._netplay_instance = instance
        if session is not None:
            session.attach(process)
    elif state[0] == 2:
        raise RuntimeError(tr("boot.idle"))
    deadline = time.monotonic() + timeout
    while not cancelled.is_set():
        if state is not None:
            status, crc = state
            if crc and crc not in ("0", "00000000"):
                if GAMES.get(crc) != game:
                    raise RuntimeError(tr("boot.wrong", game=game.upper(), crc=crc))
                if status == 0:
                    return game
        if process is not None and process.poll() is not None:
            if sys.platform != "win32" or process.returncode != 0:
                raise RuntimeError(tr("boot.exited", code=process.returncode))
        if time.monotonic() >= deadline:
            raise RuntimeError(tr("boot.timeout", game=game.upper()))
        if cancelled.wait(.4):
            return
        try:
            state = _pine_game()
        except (OSError, PineError):
            state = None


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:   # chaves antigas (project_dir, symbols_path, hash_mask, delay, session, nick, ...) sao ignoradas
        cfg.update({k: v for k, v in json.loads(CONFIG_FILE.read_text(encoding="utf-8")).items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    # Older launchers rewrite launcher.json on exit and drop unknown settings.
    try:
        boot = json.loads(CONFIG_FILE.with_name("pcsx2.json").read_text(encoding="utf-8"))
        if isinstance(boot, dict):
            for key in BOOT_KEYS:
                if isinstance(boot.get(key), type(DEFAULTS[key])):
                    cfg[key] = boot[key]
    except (OSError, ValueError):
        pass
    if cfg.get('hill_url'):
        from koth_client import site_url
        try:
            cfg['hill_url'] = site_url(cfg['hill_url'])
        except (ValueError, TypeError):
            pass
    return cfg


def save_config(cfg: dict):
    try:
        if all(k in cfg for k in BOOT_KEYS):
            write_json(CONFIG_FILE.with_name("pcsx2.json"), {k: cfg[k] for k in BOOT_KEYS}, private=True)
        write_json(CONFIG_FILE, {k: cfg[k] for k in DEFAULTS if k in cfg and k not in BOOT_KEYS}, private=True)
    except OSError:
        pass


def full_config(user: dict, admin: bool = False, game: str = "un5") -> dict:
    """Configuracao do usuario + tudo que e fixo ou detectado sozinho (pasta do projeto, symbols, estado, python,
    pasta de save do PCSX2). E o dicionario que o resto do backend espera.
    `admin` (o dono): usa o symbols.json do proprio build. Os demais usam sempre o que baixaram do servidor."""
    cfg = {**FIXED, **user}
    cfg["project_dir"] = str(HERE)
    cfg["python_exe"] = default_python()
    cfg["game"] = game
    state_p, sym_p = game_paths(game)
    if game == "un6":                                     # UN6: symbols e estado proprios
        own = next((p for p in (HERE / "symbols_un6.json", HERE / "symbols.json") if p.is_file()), None)
        cfg["symbols_path"] = str(own if (admin and own) else sym_p)
    elif not admin and SYMBOLS_PATH.is_file():
        cfg["symbols_path"] = str(SYMBOLS_PATH)           # o symbols.json do servidor
    else:
        cfg["symbols_path"] = str(find_symbols(HERE) or SYMBOLS_PATH)
    cfg["state_file"] = str(state_p if game == "un6" else (find_state(HERE) or STATE_PATH))
    sdir = str(user.get("state_dir", "")).strip()
    if not (sdir and Path(sdir).expanduser().is_dir()):
        found = find_sstates_dir()
        sdir = str(found) if found else ""
    cfg["state_dir"] = sdir
    return cfg


# ======================================================================================================================
# Deteccao de arquivos
# ======================================================================================================================
def default_python() -> str:
    """python.exe para rodar o netplay.py (nunca pythonw.exe: ele nao tem stdout para o console)."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        sibling = exe.with_name("python.exe")
        if sibling.is_file():
            return str(sibling)
    return str(exe)


def _unique(paths):
    seen, out = set(), []
    for p in paths:
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            out.append(Path(p))
    return out


def resolve_project(saved: str) -> Path:
    """Pasta salva (se tiver netplay.py) > pasta do launcher > pasta salva mesmo quebrada (para a UI mostrar)."""
    saved = (saved or "").strip()
    if saved:
        path = Path(saved).expanduser()
        if (path / "netplay.py").is_file():
            return path
    if (HERE / "netplay.py").is_file():
        return HERE
    return Path(saved).expanduser() if saved else HERE


def find_state(project: Path):
    """O estado da partida: primeiro o do AppData, depois os lugares antigos (compatibilidade)."""
    home = Path.home()
    for p in _unique([STATE_PATH, HERE / STATE_NAME, project / STATE_NAME, home / "Desktop" / STATE_NAME,
                      home / "Documents" / STATE_NAME, home / "Downloads" / STATE_NAME]):
        if p.is_file():
            return p
    return None


def find_symbols(project: Path):
    """symbols.json do build (host). Sem build, o do AppData (o que o guest baixa do servidor)."""
    desktop = Path.home() / "Desktop"
    cands = [project / "symbols.json", project / "temp_build" / "build" / "symbols.json",
             HERE / "symbols.json", HERE / "temp_build" / "build" / "symbols.json",
             desktop / "UN5 Online" / "temp_build" / "build" / "symbols.json"]
    if desktop.is_dir():
        cands += sorted(desktop.glob("*/temp_build/build/symbols.json"))
    cands.append(SYMBOLS_PATH)
    for p in _unique(cands):
        if p.is_file():
            return p
    return None


def find_sstates_dir():
    home = Path.home()
    for p in (Path(r"C:\Program Files (x86)\PCSX2 QT\sstates"), Path(r"C:\Program Files\PCSX2\sstates"),
              home / "Documents" / "PCSX2" / "sstates",
              home / ".var/app/net.pcsx2.PCSX2/config/PCSX2/sstates",
              home / ".config/PCSX2/sstates"):
        if p.is_dir():
            return p
    return None


def state_tag(path) -> str:
    """Mesmo id que o netplay.py deriva do arquivo (sha256[:16]): os dois PCs e o servidor devem mostrar o mesmo."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()[:16]


# ======================================================================================================================
# Interpretacao da saida do netplay.py
# ======================================================================================================================
def parse_stat(line: str):
    m = STAT_RE.search(line)
    if not m:
        return None
    rtt = m.group(3)
    return dict(frame=int(m.group(1)), fps=float(m.group(2)),
                rtt=int(rtt) if rtt and rtt.isdigit() else None, stalls=int(m.group(4)))


def classify(line: str):
    """(tag do console, (texto de status, cor) ou None). Cores sao nomes: red green blue warn muted."""
    low = line.lower()
    if low.startswith("zerotier: esperando"):
        return "info", ("WAITING FOR OPPONENT", "warn")
    if low.startswith("zerotier: reintentando"):
        return "warn", ("RETRYING", "warn")
    if low.startswith("zerotier: ambos jugadores"):
        return "success", ("CONNECTING", "blue")
    if low.startswith("no se pudo coordinar el cruce"):
        return "error", ("FAILED", "red")
    if "desync at frame" in low:
        return "error", ("DESYNC", "red")
    if "hash differs at frame" in low:             # "Ignore desync" ligado: a partida continua
        return "warn", None
    if STAT_RE.search(line):                       # toda linha de stat traz "abort=0": so e erro com abort=1
        return ("error" if "abort=1" in low else None), ("IN MATCH", "green")
    if any(k in low for k in ("cannot reach", "cannot load", "traceback", "error", "failed", "aborted", "gave up",
                              "not frozen", "did not freeze", "no new .p2s", "problem")):
        return "error", None
    if "frozen at frame 0" in low or "already frozen" in low:
        return "success", ("FROZEN", "blue")
    if "match released" in low:
        return "success", ("IN MATCH", "green")
    if low.startswith("connection:"):
        return "info", None
    if low.startswith(("config:", "sync:", "sel ", "rand call sites")) or low.startswith("    0x"):
        return "dim", None
    if low.startswith(("loading ", "downloading ", "checking the host")) or "asking pcsx2 to save" in low:
        return "info", ("LOADING", "blue")
    if "waiting for the" in low:
        return None, ("WAITING", "warn")
    if "state saved:" in low:
        return "success", None
    if "stopped:" in low or "game released" in low:
        return "success", ("READY", "muted")
    if low.startswith(("host:", "guest:")):
        return "info", ("CONNECTING", "blue")
    return None, None


# ======================================================================================================================
# Validacao e argumentos do netplay.py
# ======================================================================================================================
def int_in(value, label, lo, hi) -> str:
    try:
        n = int(str(value).strip())
    except ValueError:
        raise ValueError(tr("err.int", label=label)) from None
    if not lo <= n <= hi:
        raise ValueError(tr("err.range", label=label, lo=lo, hi=hi))
    return str(n)


def clean_nick(value: str) -> str:
    """Nick como o jogo desenha: 1-15 ASCII imprimiveis, sem '<' ou '>' (tags de fonte)."""
    nick = str(value or "").strip()
    if not nick:
        return ""
    if len(nick) > 15:
        raise ValueError(tr("err.nick_len"))
    if any(not 32 <= ord(ch) <= 126 or ch in "<>" for ch in nick):
        raise ValueError(tr("err.nick_chars"))
    return nick


def _need_state_dir(cfg):
    sdir = cfg.get("state_dir", "").strip()
    if not sdir or not Path(sdir).is_dir():
        raise ValueError(tr("err.state_dir"))
    return sdir


def zerotier_args(cfg, action):
    import ipaddress
    def ipv4(value):
        try:
            ip = ipaddress.IPv4Address(str(value).strip())
            if ip.is_unspecified or ip.is_loopback or ip.is_multicast or ip.is_reserved or int(ip) == 0xffffffff:
                raise ValueError
            return str(ip)
        except ValueError:
            raise ValueError(tr('zt.invalid_ip')) from None
    preference = cfg.get('fixture_transport', 'direct-only') if cfg.get('round_robin') and cfg.get('fixture') else 'direct-only'
    address = '0.0.0.0' if preference == 'relay' else ipv4(cfg.get('zerotier_address', ''))
    args = ['--server', '', '--bind-address', address]
    if cfg.get('fixture'):
        fixture = cfg['fixture']
        args += ['--tournament-fixture', str(fixture['event_id']), str(fixture['fixture_id']),
                 '--api-url', cfg['hill_url'], '--fixture-game', cfg['game']]
        if cfg.get('round_robin'):
            args += ['--round-robin', '--fixture-transport', preference]
        if action == 'guest':
            return args + ['--bind-port', GUEST_BIND_PORT]
    if action == 'host':
        args += ['--port', HOST_PORT, '--no-share-state']
        if cfg.get('announce_zerotier') and not cfg.get('fixture'):
            return args + ['--announce-zerotier', cfg['game']]
        return args + ['--no-announce']
    host = ipv4(cfg.get('zerotier_host', ''))
    if host == address:
        raise ValueError(tr('zt.same_ip'))
    return args + ['--connect', f'{host}:{HOST_PORT}', '--bind-port', GUEST_BIND_PORT]


def make_args(cfg: dict, action: str, state_path=None):
    """Argumentos depois das opcoes globais do netplay.py. `cfg` e o resultado de full_config() (+ `nick`, que o
    launcher tira do perfil do Discord). Levanta ValueError com o motivo. Nenhuma flag de diagnostico (mascara, rng,
    watch) e enviada: valem os padroes do NetPad.c / netpad_core.h e do netplay.py. O launcher mede o delay antes da partida."""
    missing_state = tr("err.no_state", name=STATE_NAME)
    if action == "prepare":
        args = ["prepare", "--save-slot", int_in(cfg["save_slot"], "Save slot", 0, 99)]
        if cfg.get("state_dir", "").strip():
            args += ["--state-dir", cfg["state_dir"].strip()]
        return args
    if action == "load":
        if not state_path or not Path(state_path).is_file():
            raise ValueError(missing_state)
        return ["load", "--state", str(state_path), "--state-dir", _need_state_dir(cfg),
                "--load-slot", int_in(cfg["load_slot"], "Load slot", 0, 99)]

    if action == "solo":                                 # sem rede nao ha ping para medir
        return ["solo", "--delay", SOLO_DELAY, "--control", cfg["control"]]
    if action not in ("host", "guest"):
        raise ValueError(f"unknown action {action}")

    delay = MATCH_DELAY                                  # o guest segue o valor publicado pelo host
    direct = cfg.get('transport') == 'zerotier'
    fetch = action == "guest" and bool(cfg.get("fetch_state", True)) and not direct and cfg.get("transport") not in ("ipv6", "challenge")
    if not state_path or (not Path(state_path).is_file() and not fetch):
        raise ValueError(missing_state)
    args = [action, "--state", str(state_path), "--delay", delay, "--auto-delay"]
    if fetch:
        args.append("--fetch-state")
    if cfg.get("auto_load", True):
        args += ["--state-dir", _need_state_dir(cfg), "--load-slot", int_in(cfg["load_slot"], "Load slot", 0, 99)]
    nick = clean_nick(cfg.get("nick", ""))
    if nick:
        args += ["--nick", nick]

    if direct:
        return args + zerotier_args(cfg, action)
    if cfg.get('transport') == 'ipv6':
        return args + ['--server', '', '--ipv6']
    if cfg.get('transport') == 'challenge':
        from netlink import test_code
        args += ['--server', '', '--private-test', test_code(cfg['test_code'])]
        if action == 'host':
            return args + ['--port', HOST_PORT, '--no-announce', '--no-share-state']
        return args + ['--bind-port', GUEST_BIND_PORT]
    if cfg.get('transport') == 'private-test':
        from netlink import test_code
        if action != 'host':
            raise ValueError('La prueba de escritorio requiere P1.')
        return args + ['--server', '', '--private-test', test_code(cfg['test_code']),
                       '--port', HOST_PORT, '--no-announce', '--no-share-state']
    args += ["--server", SERVER_ADDR, "--api-url", SERVER_URL]
    if cfg.get('transport') == 'p2p':
        args.append('--p2p-auto')
    if action == "host":
        if cfg.get("ignore_desync", False):              # so o host detecta desync
            args.append("--ignore-desync")
        return args + ["--port", HOST_PORT]
    room_id = cfg.get("room_id", "").strip()
    if not room_id:
        raise ValueError(tr("err.pick_room"))
    return args + ["--room", room_id, "--bind-port", GUEST_BIND_PORT]


# ======================================================================================================================
# Backend: processo da sessao, tarefas em thread, salas online, conta (DiscordMixin, ver discord_auth.py)
# ======================================================================================================================
class Backend(DiscordMixin):
    def __init__(self):
        self.q: queue.Queue = queue.Queue()
        self.proc: subprocess.Popen | None = None
        self.started_at: float | None = None
        self.last_cmd = ""
        self.session_role = ""
        self.restart_state = {}
        self.stop_file = Path(os.environ.get("TEMP", str(HERE))) / f"un5_stop_{os.getpid()}.flag"
        self.online_rooms: list = []
        self.online_error = ""
        self._online_game = None
        self._online_at = 0.0
        self._online_busy = False
        self.phase = ""                                  # fase real da partida (ver PHASE_RULES) ou "" = ainda nao sei
        self.ping = None                                 # ping real (rtt) da partida, em ms, ou None
        self.avatar_cache: dict = {}                     # url -> (png ou b"" se falhou, instante)
        self._avatar_busy: set = set()
        # conta do Discord: self.session / self.account / self.avatar_png (carregados do AppData)
        self._init_account(SERVER_URL)

    # ---------------------------------------------------------------- estado
    @property
    def running(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    @staticmethod
    def _flags():
        return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    @staticmethod
    def _env():
        return {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}

    def _unlink_stop_file(self):
        try:
            self.stop_file.unlink()
        except OSError:
            pass

    # ---------------------------------------------------------------- comando base
    def base_command(self, cfg: dict, allow_missing_symbols=False):
        project = resolve_project(cfg["project_dir"])
        script = project / "netplay.py"
        if not script.is_file():
            raise ValueError(tr("err.netplay_missing", project=project))
        symbols = Path(cfg["symbols_path"].strip() or "symbols.json").expanduser()
        if not symbols.is_absolute():
            symbols = project / symbols
        if not symbols.is_file() and not allow_missing_symbols:
            raise ValueError(tr("err.symbols_missing"))
        slot = int_in(cfg["pine_slot"], "PINE slot", 1, 65535)
        py = cfg["python_exe"].strip() or default_python()
        return project, [py, "-u", str(script), "--symbols", str(symbols.resolve()), "--pine-slot", slot,
                         "--stop-file", str(self.stop_file)]

    # ---------------------------------------------------------------- sessao
    def spawn(self, cfg: dict, args, allow_missing_symbols=False, session_env=None) -> str:
        """Inicia o netplay.py. Levanta ValueError (configuracao) ou OSError (nao abriu)."""
        if self.running:
            raise RuntimeError(tr("err.busy"))
        project, base = self.base_command(cfg, allow_missing_symbols)
        save_config(cfg)
        self._unlink_stop_file()
        from pvp_restart import paths as restart_paths
        from spectator import invitation_path
        for path in (*restart_paths(self.stop_file), invitation_path(self.stop_file)):
            path.unlink(missing_ok=True)
        args = [str(a) for a in args]
        cmd = base + args
        self.last_cmd = subprocess.list2cmdline(cmd)
        self.phase, self.ping = "", None
        self.restart_state = {}
        self.proc = subprocess.Popen(cmd, cwd=str(project), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                     bufsize=1, env={**self._env(), **(session_env or {})}, creationflags=self._flags())
        self.started_at = time.monotonic()
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()
        role = args[0] if args else ""
        self.session_role = role
        direct = '--server' in args and args[args.index('--server')+1] == ''
        if role in ("host", "guest") and not direct:
            room = args[args.index("--room") + 1] if "--room" in args[:-1] else ""
            threading.Thread(target=self._presence_loop, args=(self.proc, role, room), daemon=True).start()
        return self.last_cmd

    def _observe(self, line: str, proc=None):
        """Fase e ping reais da partida, lidos da saida do netplay.py."""
        if line.startswith('PVP_RESTART_STATE '):
            if proc is self.proc:
                try:
                    state = json.loads(line.removeprefix('PVP_RESTART_STATE '))
                    if isinstance(state, dict) and isinstance(state.get('id'), str):
                        self.restart_state = state
                except ValueError:
                    pass
            return True
        if line.startswith('KOTH_STATE '):
            try:
                state = json.loads(line[len('KOTH_STATE '):])
                if isinstance(state, dict) and isinstance(state.get('event'), dict):
                    self.q.put(('koth_state', state, proc))
            except ValueError:
                pass
            return True
        stat = parse_stat(line)
        if stat:
            if not self.phase:
                self.phase = "fight"
            if stat["rtt"] is not None:
                self.ping = stat["rtt"]
            return
        for rule, phase in PHASE_RULES:
            if rule.search(line):
                self.phase = phase
                return

    def _reader(self, proc):
        try:
            for line in proc.stdout:
                line = line.rstrip("\r\n")
                if self._observe(line, proc):
                    continue
                self.q.put(("line", line))
        except (OSError, ValueError):
            pass
        self.q.put(("exit", proc.wait()))

    def _presence_loop(self, proc, role, room):
        """Enquanto a sessao roda, conta ao servidor quem somos e o que a partida esta fazendo. Falhas (sala ainda nao
        criada, rede) sao ignoradas: tenta de novo em 2 s."""
        while proc.poll() is None:
            body = dict(role=role)
            if room:
                body["room"] = room
            if self.phase:
                body["phase"] = self.phase
            if self.ping is not None:
                body["ping"] = self.ping
            try:
                api_call(SERVER_URL, "POST", "/presence", body, token=self.session, timeout=4.0)
            except AccountError:
                pass
            try:
                proc.wait(timeout=PRESENCE_EVERY)
            except subprocess.TimeoutExpired:
                pass

    def request_stop(self):
        """Pede parada limpa (arquivo de stop). Levanta OSError se nao conseguir escrever."""
        self.stop_file.write_text("stop")

    def force_stop(self) -> bool:
        """Termina o processo se ainda estiver vivo. True se precisou forcar."""
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            return True
        return False

    def on_exit(self):
        self.proc, self.started_at = None, None
        self.phase, self.ping = "", None
        self._unlink_stop_file()

    # ---------------------------------------------------------------- comandos curtos
    def oneshot(self, cfg: dict, args, token=None):
        project, base = self.base_command(cfg)
        cmd = base + list(args)

        def work():
            try:
                r = subprocess.run(cmd, cwd=str(project), capture_output=True, text=True, timeout=25,
                                   env=self._env(), creationflags=self._flags())
                self.q.put(("oneshot", r.returncode, (r.stdout + r.stderr).strip(), token))
            except (OSError, subprocess.TimeoutExpired) as exc:
                self.q.put(("oneshot", -1, str(exc), token))
        threading.Thread(target=work, daemon=True).start()

    def test_pine(self, cfg: dict):
        project = resolve_project(cfg["project_dir"])
        script = project / "pine.py"
        if not script.is_file():
            raise ValueError(tr("err.pine_missing", project=project))
        cmd = [cfg["python_exe"].strip() or default_python(), "-u", str(script),
               cfg["pine_slot"].strip() or "28011"]

        def work():
            try:
                r = subprocess.run(cmd, cwd=str(project), capture_output=True, text=True, timeout=20,
                                   env=self._env(), creationflags=self._flags())
                self.q.put(("pine", r.returncode == 0, (r.stdout + r.stderr).strip()))
            except (OSError, subprocess.TimeoutExpired) as exc:
                self.q.put(("pine", False, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- salas do servidor online
    def poll_rooms(self, game=None):
        """Chame com frequencia: a cada 3 s consulta o servidor (em thread) e atualiza online_rooms/online_error.
        online_rooms e SUBSTITUIDA (nunca editada) a cada resposta: quem compara por identidade sabe que mudou.
        Cada sala traz {id, nick, delay, tag, status, players:{host, guest}, phase, ping, elapsed, fetched}."""
        if game not in (None, "un5", "un6"):
            raise ValueError(game)
        if self._online_busy:
            return
        if game != getattr(self, "_online_game", None):
            self._online_game = game
            self.online_rooms, self.online_error = [], ""
            self._online_at = float("-inf")
        if time.monotonic() - self._online_at < 3.0:
            return
        self._online_at, self._online_busy = time.monotonic(), True

        def work():
            try:
                path = f"/rooms?game={game}" if game else "/rooms"
                data = api_call(SERVER_URL, "GET", path, timeout=4.0)
                now = time.monotonic()
                self.online_rooms = [dict(r, fetched=now) for r in data.get("rooms", [])
                                     if isinstance(r, dict) and r.get("game", "un5") in ("un5", "un6")
                                     and (not game or r.get("game") == game)]
                self.online_error = ""
            except Exception as exc:                      # noqa: BLE001 - mostrado no card Rooms
                self.online_rooms, self.online_error = [], str(exc)
            finally:
                self._online_busy = False
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- avatares dos jogadores das salas
    def avatar_for(self, url):
        """PNG do avatar (bytes) se ja estiver baixado; senao comeca o download em segundo plano e devolve None.
        Quando terminar chega o evento ("avatar", url). Uma falha so e tentada de novo depois de AVATAR_RETRY s."""
        if not url:
            return None
        hit = self.avatar_cache.get(url)
        if hit is not None:
            png, at = hit
            if png or time.monotonic() - at < AVATAR_RETRY:
                return png or None
        if url in self._avatar_busy:
            return None
        self._avatar_busy.add(url)
        if len(self.avatar_cache) > 200:
            self.avatar_cache.clear()

        def work():
            try:
                png = fetch_avatar(url.replace("size=128", "size=64"))   # 64 px bastam para a lista
            except Exception:                              # noqa: BLE001 - rede ou arquivo invalido: so a inicial
                png = b""
            self.avatar_cache[url] = (png, time.monotonic())
            self._avatar_busy.discard(url)
            self.q.put(("avatar", url))
        threading.Thread(target=work, daemon=True).start()
        return None

    # ---------------------------------------------------------------- save state padrao (servidor)
    def check_join(self, room_id: str):
        """Guest: asks the server whether this player may join the room (not the same IP as the host, not the same
        account; the owner is exempt) and gets the ticket the join needs. Event: ("allow", ok, texto)."""
        token = self.session

        def work():
            try:
                api_call(SERVER_URL, "POST", f"/rooms/{room_id}/allow", {}, token=token, timeout=6.0)
                self.q.put(("allow", True, ""))
            except Exception as exc:                          # noqa: BLE001 - AccountError (server said no) or network
                self.q.put(("allow", False, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def is_admin(self) -> bool:
        """True se a conta logada e o dono do servidor (o servidor decide: campo `admin` de /accounts/me)."""
        return bool(self.account and self.account.get("admin"))

    @staticmethod
    def _download(url: str, dest: Path, want_tag: str):
        """Baixa a URL para `dest`, conferindo o sha256[:16]. Levanta AccountError."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        digest = hashlib.sha256()
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=30, context=ssl_context()) as resp, open(tmp, "wb") as f:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    digest.update(chunk)
                    f.write(chunk)
            if digest.hexdigest()[:16] != want_tag:
                raise AccountError(tr("err.corrupt"))
            os.replace(tmp, dest)
        except urllib.error.HTTPError as exc:
            raise AccountError(tr("err.dl_http", code=exc.code)) from None
        except (urllib.error.URLError, OSError) as exc:
            raise AccountError(tr("err.dl_fail", why=getattr(exc, "reason", exc))) from None
        finally:
            tmp.unlink(missing_ok=True)

    def sync_default(self, game="un5"):
        """Baixa o save state (e o symbols.json, se nao for o dono) do servidor quando o local for diferente.
        Roda em thread; evento: ("sync", ok, texto)."""
        admin = self.is_admin()

        def work():
            try:
                try:
                    info = {} if game == "un6" else api_call(SERVER_URL, "GET", "/default")
                except AccountError as exc:
                    if exc.code == 404:
                        raise AccountError(tr("err.no_default")) from None
                    raise
                state_p, sym_p = game_paths(game)
                wanted = [("state", state_p)] + ([] if admin and game != "un6" else [("symbols", sym_p)])
                for kind, dest in wanted:
                    url, want = default_file(SERVER_URL, game, kind, info)
                    if not want:
                        raise AccountError(tr("err.no_kind", kind=kind))
                    local = state_tag(dest) if dest.is_file() else ""
                    if local != want:
                        self.q.put(("line", tr("log.dl_default", kind=kind)))
                        self._download(url, dest, want)
                self.q.put(("sync", True, ""))
            except AccountError as exc:
                self.q.put(("sync", False, str(exc)))
            except OSError as exc:
                self.q.put(("sync", False, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def sync_zerotier_state(self, cfg, role, announced_tag=None):
        """Select a published state and verify local copies before downloading."""
        def work():
            from statesync import StateError, advertised_tag

            try:
                game = cfg['game']
                metadata = {} if game == 'un6' else api_call(SERVER_URL, 'GET', '/default')
                url, tag = default_file(SERVER_URL, game, 'state', metadata)
                room_tag = announced_tag
                if role == 'guest':
                    if room_tag is None:
                        try:
                            room_tag = advertised_tag(cfg['zerotier_host'], int(HOST_PORT))
                        except StateError:
                            pass
                    if room_tag is not None and room_tag != tag:
                        raise AccountError(tr('zt.original_required' if game == 'un6' else 'zt.state_unknown'))
                if not tag:
                    raise AccountError(tr("err.no_kind", kind="state"))
                state_p, symbols_p = game_paths(game)
                cached = state_p.with_name(f'{state_p.stem}-{tag}.p2s')
                local_states = [cached, state_p]
                state = next((path for path in local_states if path.is_file() and state_tag(path) == tag), None)
                if state is None:
                    self.q.put(("line", tr("log.dl_default", kind="state")))
                    self._download(url, cached, tag)
                    state = cached

                symbols_url, symbols_tag = default_file(SERVER_URL, game, 'symbols', metadata)
                if not symbols_tag:
                    raise AccountError(tr("err.no_kind", kind="symbols"))
                cached_symbols = symbols_p.with_name(f'{symbols_p.stem}-{symbols_tag}.json')
                local_symbols = [cached_symbols, symbols_p, Path(cfg['symbols_path'])]
                if game == 'un6':
                    local_symbols.append(HERE / 'symbols_un6.json')
                symbols = next((path for path in local_symbols
                                if path.is_file() and state_tag(path) == symbols_tag), None)
                if symbols is None:
                    self.q.put(("line", tr("log.dl_default", kind="symbols")))
                    self._download(symbols_url, cached_symbols, symbols_tag)
                    symbols = cached_symbols
                cfg.update(state_file=str(state), symbols_path=str(symbols))
                self.q.put(("sync", True, ""))
            except (AccountError, OSError) as error:
                self.q.put(("sync", False, str(error)))

        threading.Thread(target=work, daemon=True).start()

    def publish_default(self, game="un5"):
        """So o dono: sobe o symbols.json e o estado recem-criado para o servidor. Evento: ("publish", ok, texto)."""
        token = self.session
        state_p, sym_p = game_paths(game)
        if game == "un6":
            own = next((p for p in (HERE / "symbols_un6.json", HERE / "symbols.json") if p.is_file()), None)
            symbols = own if own else sym_p
        else:
            symbols = find_symbols(HERE) or SYMBOLS_PATH

        def work():
            try:
                if game == 'un6' and (state_tag(state_p) != UN6_ORIGINAL_STATE_TAG
                                      or state_tag(symbols) != UN6_ORIGINAL_SYMBOLS_TAG):
                    self.q.put(("publish", False, tr("zt.original_required")))
                    return
                for kind, path in (("symbols", symbols), ("state", state_p)):
                    req = urllib.request.Request(
                        f"{SERVER_URL}/default/{kind}{game_q(game)}", data=Path(path).read_bytes(), method="PUT",
                        headers={"User-Agent": UA, "Authorization": "Bearer " + token,
                                 "Content-Type": "application/octet-stream"})
                    with urllib.request.urlopen(req, timeout=180, context=ssl_context()) as resp:
                        resp.read()
                self.q.put(("publish", True, ""))
            except urllib.error.HTTPError as exc:
                try:
                    msg = json.loads(exc.read().decode("utf-8"))["error"]
                except Exception:                           # noqa: BLE001
                    msg = f"server error {exc.code}"
                self.q.put(("publish", False, msg))
            except (urllib.error.URLError, OSError) as exc:
                self.q.put(("publish", False, str(getattr(exc, "reason", exc))))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- encerramento
    def shutdown(self):
        self.acct_cancel_login()
        if self.running:
            try:
                self.request_stop()
                self.proc.wait(timeout=12 if self.session_role == 'hill' else 3)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.terminate()
