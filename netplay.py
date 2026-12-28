"""UN5 online, two PCs: delay-based lockstep over UDP (host = player 1, guest = player 2).

How a match starts (the game is frozen by the in-game filter, so nobody runs ahead):
  1. Creator, in a versus fight with both pads connected, at the moment the match should start:
         python netplay.py prepare --save-slot 1
     The filter is armed in HOLD: the game stalls at frame 0. The state saved NOW is a frozen, armed match.
     (If --save-slot does not work with your PCSX2, save it by hand with the save-state key while it is frozen.)
     Send the .p2s file of that slot to the other player (identical bytes on both PCs).
  2. Guest loads that state in PCSX2 (it freezes at frame 0 too). This tool can do it for you:
         python netplay.py load --state match.p2s --state-dir "C:\\...\\PCSX2\\sstates" --load-slot 9
     (it copies the match file over that PCSX2 slot and asks PCSX2, over PINE, to load the slot; the game must be
     running. Slot 9 gets OVERWRITTEN: use a slot you do not care about.)
  3. Both run, with the same --state file (the input delay is automatic, see below):
         host:   python netplay.py host  --state match.p2s --port 47400
         guest:  python netplay.py guest --state match.p2s --connect HOST_IP:47400
     Add  --state-dir DIR --load-slot 9  to either one and step 2 is done automatically before connecting.
     When both are connected the freeze is released and the fight starts on both screens.
  The host also SHARES its state file over TCP (same port number, 47400) and its symbols.json (TCP port + 2, 47402):
  a guest started with --fetch-state downloads them when its own files differ, so nobody has to send the .p2s or the
  symbols.json by hand (forward TCP 47400 and 47402 too). The match state carries the HOST's build of the game, so the
  guest must use the host's symbols.json: with --fetch-state the guest does not even need its own build.
  Over the internet the host needs UDP port 47400 reachable (port forward) - or use a VPN (Radmin / ZeroTier /
  Tailscale) and connect to the VPN address. Ctrl+C gives the real pads back.

  python netplay.py stop      gives the real pads back (also unfreezes a game that is stuck in the stall).

  INPUT DELAY (--delay N, default 0 = automatic):
     Before the game starts, compatible peers measure the host-to-guest round trip on the game path.
     The host picks 2..10 frames from the usual high ping and keeps that value for the session.
     Older peers use the initial room delay. A positive --delay forces a fixed delay unless
     --auto-delay is also set. For direct connections both peers need the same initial delay.

  RNG + selection sync (same on both PCs; the defaults are what you want):
     --rng-mode N       0 off, 1 reseed the game's RNG at the first live frame of every scene, 2 (default) = 1 + at
                        every frame. The seed comes from the match state tag, so both PCs use the same one.
     --rng-site N       1 (default): one private rand stream per call site, reseeded every frame: a cosmetic caller
                        (particles, camera ...) that is called a different number of times on each PC only disturbs
                        itself, never the logic. 0 = the old single shared stream. The SAME on both PCs.
     --sync-seed N      override that seed (the SAME on both PCs)
     --sync-hash WHAT   none | sel (default) | seq | both: extra terms mixed into the state hash. sel = the selection
                        (characters, skins, colours, map) each PC saw in the menus, so a different selection shows up
                        as a hash mismatch at once; seq = the sequence of "logical" rand calls (diagnosis: use it with
                        --ignore-desync on the host).
     --cos-range A:B    (repeatable, up to 8) return-address range of a function whose rand calls are purely
                        cosmetic: they use a private state of their own, so they cannot shift the shared one.
                        Example: --cos-range 0x743720:0x743900
     --rng-addr2 ...    (repeatable) extra 64-bit LCG state to reseed (only when it has the same format as 0x412B90)
     --no-force-sel     the guest does NOT follow the host's selection. By default the host sends the characters /
                        skins / colours / map it sees in the menus and the guest overwrites its own with them (only on
                        the character / stage selection screen, once its own selection has been stable for a moment).
                        A "SEL FORCED" line is printed on the guest every time that actually changes something.
     Every PC prints a "SEL ..." line when the fight starts (what it thinks was selected) and, when it stops, the
     table of rand call sites with their call counts: a call site that counts differently on the two PCs is a
     cosmetic caller (put its function in --cos-range).

  --tick-barrier       EXPERIMENTAL, off by default. The PC whose game tick is ahead parks for at most 150 ms (the game
                       drops the park by itself after ~3 s too). The lockstep is deterministic without it; it only
                       tries to keep the two game clocks close. Use the same setting on both PCs.

  Debugging a desync: add --ignore-desync to the HOST. Hash mismatches are printed but the match keeps going, so you can
  see whether the two screens really diverge or only the state hash differs. Diagnostic knobs (the SAME on both PCs):
     --hash-mask N      1 position, 2 0x68..0x80, 4 life/chakra, 8 timers, 16 RNG word, 32 extra RAM range
     --rng-addr 0x...   address of the game's RNG word (hashed with mask bit 16)
     --rng-resync       old NetPad.c flag: at the first live frame of every scene both PCs write the same value into the RNG
     --hash-range A:B   hash the RAM words in [A, B) too (at most 64 KB)
     --watch 0x...      the value of that RAM word travels with every frame: the TICK lines show it for both PCs
     --watch 10         (code, not an address) where each PC is in the battle flow: flow state / action / argument /
                        players present. --watch 9: action / argument / timer.
     --watch-log        print a WATCH line every time the watched value changes (host and guest side by side, decoded
                        for --watch 9 and 10). Use --watch 10 --watch-log on both PCs to see which screen each scene
                        transition belongs to.

  ONLINE mode, no Radmin / VPN / port forwarding: run relay_server.py on any machine with a public address (a free
  VM works) and give both PCs the same server:
         host:   python netplay.py host  --state match.p2s --server SERVER[:47500]       (publishes a room)
         guest:  python netplay.py guest --state match.p2s --server SERVER --room ID --fetch-state
  The server lists the rooms, hosts the DEFAULT match state and symbols.json published by the owner (host and guest download them), tells each PC the other's
  public address (UDP hole punching) and, when punching fails (CGNAT, symmetric NAT), relays the packets itself.
  The console prints "connection: direct" or "connection: relay".

Needs: the build with NetPad.o (symbols.json) and PCSX2 with PINE enabled.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time

import core_link
import netlink
import node as node_mod
import statesync
from pine import Pine, PineError

try:
    import rooms                                       # optional: without rooms.py the room list is simply not announced
except ImportError:
    rooms = None

GAME_SERIAL = 'SLES-55605'

SYNC_HASH_BITS = {'none': 0, 'sel': 4, 'seq': 8, 'both': 12}   # bits 2-3 of NpSync.rng_mode (see netpad_core.h)
RNG_SITE_BIT = 16                                              # bit 4 of NpSync.rng_mode: one rand stream per call site

LAN_DELAY = max(1, int(os.environ.get('UN5_LAN_DELAY', '2')))   # UN5_PATCH_DELAY
AUTO_DELAY_MIN, AUTO_DELAY_MAX = max(1, int(os.environ.get('UN5_DELAY_MIN', '2'))), 10   # UN5_PATCH_DELAY


def describe_watch(value, code):
    """Readable form of the aux word for --watch 9 / 10 (see NetPad.c np_aux_value); any other watch: hex."""
    v = int(value) & 0xFFFFFFFF
    if code == 9:
        if v == 0xFFFFFFFF:
            return 'no battle'
        return f'action={v >> 24} arg={(v >> 16) & 0xFF} timer={v & 0xFFFF}'
    if code == 10:
        flow = v >> 24
        return (f"flow={'none' if flow == 0xFF else format(flow, '#x')} action={(v >> 16) & 0xFF} "
                f"arg={(v >> 8) & 0xFF} players={v & 3}")
    return f'0x{v:08X}'


GAME_GP = 0x617EF0
FLOW_PHASES = {0x7: 'select', 0x9: 'select', 0xF: 'fight'}   # 0xB..0xE = loading: keeps the previous phase


class GameFlow:
    """Tells the launcher where the game is by printing "phase: select" / "phase: fight" when it changes.
    Same flow state the game's GetFreeBattleStatus reads: *(*(gp-0x1D0)) = 7 character selection, 9 stage selection,
    0xB..0xE loading, 0xF in battle. The launcher forwards it to the server (room list). Never raises."""
    def __init__(self, pine):
        self.pine, self.last, self.ok = pine, None, True

    def _u32(self, addr):
        return self.pine.read(addr, 4) & 0xFFFFFFFF

    def state(self):
        fb = self._u32(GAME_GP - 0x1D0)
        if not 0x100000 <= fb < 0x2000000 or fb & 3:
            return None
        return self._u32(fb) & 0xFF

    def report(self):
        if not self.ok:
            return
        try:
            phase = FLOW_PHASES.get(self.state())
        except AttributeError as error:
            self.ok = False
            print(f'note: phase reporting is off ({error}); the room list will show "in fight" only.')
            return
        except Exception:                              # noqa: BLE001 - a failed read must never stop a match
            return
        if phase and phase != self.last:
            self.last = phase
            print(f'phase: {phase}', flush=True)


class NetplaySession:
    """One PC's side of the match: the Node (network) + the PineCore (game). step() is non-blocking."""

    def __init__(self, core, node):
        self.core, self.node, self.released = core, node, False

    def step(self):
        self.node.pump()
        if self.node.started and not self.released:
            self.core.release()                       # the stall timeout counts again, the match is running
            self.released = True
        return self.node.desync, self.node.closed_reason


def state_tag(path):
    """First 16 hex digits of the sha256 of the match state: both PCs must hold byte-identical files, otherwise the
    session ids differ and the PCs never talk to each other."""
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()[:16]


def newest_state(directory, since):
    """The newest *.p2s of `directory` written after `since` (epoch seconds), or None."""
    import glob
    import os
    files = [f for f in glob.glob(os.path.join(directory, '*.p2s')) if os.path.getmtime(f) >= since]
    return max(files, key=os.path.getmtime) if files else None


def connect(args):
    pine = Pine(args.pine_slot)
    try:
        pine.connect()
        base, script_base, calls = core_link.resolve_base(pine, args.symbols)
    except (PineError, RuntimeError, KeyError, OSError) as error:
        pine.close()
        raise SystemExit(f'cannot reach the game: {error}')
    return pine, core_link.PineCore(base, pine=pine, serial=None)

def stop_requested(args):
    return any(path and os.path.isfile(path) for path in
               (getattr(args, 'stop_file', None), getattr(args, 'parent_stop_file', None)))

def _fine_timer(on):
    """Windows: sleep(0.001) can really sleep ~15 ms. Ask for a 1 ms timer while a session runs (inputs arrive sooner)."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        (ctypes.windll.winmm.timeBeginPeriod if on else ctypes.windll.winmm.timeEndPeriod)(1)
    except Exception:                                  # noqa: BLE001 - purely an optimisation
        pass


def auto_delay(sock, server_addr, samples=3):
    """Input delay (frames) chosen from the ping to the server. The host<->guest ping is estimated as 2x the host's
    ping to the server (the guest is assumed to be about as far from the server as the host)."""
    best = None
    for _ in range(samples):
        t = time.perf_counter()
        try:
            netlink.whoami(sock, server_addr)
        except Exception:                              # noqa: BLE001 - a lost answer just costs one sample
            continue
        ms = (time.perf_counter() - t) * 1000.0
        best = ms if best is None else min(best, ms)
    if best is None:
        return LAN_DELAY
    return max(AUTO_DELAY_MIN, min(AUTO_DELAY_MAX, node_mod.delay_for_rtt(best * 2)))


# ---- loading the match state into PCSX2 ------------------------------------------------------------------------
def pine_load_state(pine, state_slot):
    """PINE MsgLoadState (pine.py: Pine.load_state). Raises PineError when PCSX2 refuses."""
    pine.load_state(state_slot)


def load_match_state(args):
    """Put args.state into PCSX2: copy it over the file of save slot args.load_slot, ask PCSX2 to load that slot over
    PINE, then wait until the game sits frozen at frame 0 of the armed match. True on success."""
    state = getattr(args, 'state', None)
    sdir = getattr(args, 'state_dir', None)
    slot = getattr(args, 'load_slot', None)
    if slot is None:
        slot = 9
    if not state or not os.path.isfile(state):
        print('cannot load: the match state file (.p2s) was not found.')
        return False
    if not sdir or not os.path.isdir(sdir):
        print("cannot load: PCSX2's save-state folder is not set (Settings > Folders in PCSX2; launcher: Advanced).")
        return False
    try:
        pine = Pine(args.pine_slot).connect()
    except (PineError, OSError) as error:
        print(f'cannot reach the game: {error}')
        return False
    try:
        try:
            serial, crc = pine.game_id().strip(), pine.game_crc()
        except (PineError, OSError) as error:
            print(f'failed: could not identify the game in PCSX2 ({error}).')
            return False
        if not re.fullmatch(r'[a-zA-Z0-9_-]+', serial) or not re.fullmatch(r'[0-9A-F]{8}', crc):
            print('failed: PCSX2 did not report a serial and CRC. Is the game running?')
            return False
        temporary = None
        try:
            if crc == '688C83D6':
                if state_tag(state) != netlink.UN6_ORIGINAL_STATE_TAG:
                    print('failed: UN6 requiere el estado original.')
                    return False
                slot = 9
            target = os.path.join(sdir, f'{serial} ({crc}).{slot:02d}.p2s')
            if os.path.abspath(state) != os.path.abspath(target):
                with tempfile.NamedTemporaryFile(dir=sdir, suffix='.part', delete=False) as output:
                    temporary = output.name
                    with open(state, 'rb') as source:
                        shutil.copyfileobj(source, output)
                os.replace(temporary, target)
                temporary = None
        except OSError as error:
            print(f'failed: could not install the state in {sdir}: {error}')
            return False
        finally:
            if temporary:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass
        print(f'loading {os.path.basename(state)} into PCSX2 (slot {slot}) ...')
        try:
            pine_load_state(pine, slot)
        except Exception as error:                     # noqa: BLE001
            print(f'failed: PCSX2 did not load slot {slot} ({error}). Load it by hand (PCSX2 hotkey, slot {slot}).')
            return False
    finally:
        try:
            pine.close()
        except Exception:                              # noqa: BLE001
            pass
    time.sleep(1.5)                                    # PCSX2 loads on its own thread: do not read the OLD state
    deadline = time.time() + 25
    while time.time() < deadline:
        time.sleep(0.5)
        if stop_requested(args):
            return False
        try:
            p2 = Pine(args.pine_slot).connect()
            try:
                base, _, _ = core_link.resolve_base(p2, args.symbols)
                if core_link.PineCore(base, pine=p2, serial=None).frozen():
                    print('FROZEN at frame 0 (match state loaded).')
                    return True
            finally:
                p2.close()
        except (PineError, RuntimeError, KeyError, OSError):
            pass
    print('failed: the state was loaded but the game is not frozen at frame 0. Is this the file made by PREPARE?')
    return False


def fetch_host_state(args):
    """Guest: make sure args.state is the host's match state (download it when the tag differs). Falls back to the
    local file, with a warning, when the host's state server cannot be reached and a local file exists."""
    ip, _, port = args.connect.rpartition(':')
    port = int(port or 47400)
    if not args.state:
        print('cannot download: no path for the match state.')
        return False
    have = state_tag(args.state) if os.path.isfile(args.state) else None
    print(f'checking the host match state at {ip}:{port} (TCP) ...')
    try:
        result, tag = statesync.fetch(ip, port, args.state, have, say=print)
    except statesync.StateError as error:
        if have:
            print(f'warning: could not check the host state ({error}). Using your file {have}; if it differs from '
                  f'the host\'s, the PCs will not connect.')
            return True
        print(f'failed: {error}')
        return False
    if result == 'same':
        print(f'your match state is the same as the host\'s ({tag}).')
    else:
        print(f'match state downloaded from the host ({tag}) -> {args.state}')
    return True


# ---- sharing symbols.json (host serves it, guest downloads it) -------------------------------------------------
# The match state carries the HOST's patched game code in RAM, so the addresses in symbols.json (where g_np lives,
# ...) must be the host's too. Protocol, one short TCP connection per check, on SYMBOLS_PORT_OFFSET + the room port
# (the state server already uses the room port itself):
#     client -> "SYM1 <tag or ->\n"          tag = first 16 hex digits of the sha256 of the guest's file
#     server -> "SAME <tag>\n"               identical files
#               "DATA <size> <tag>\n" + bytes  the host's file
#               "NONE\n"                      the host has no readable symbols.json
SYMBOLS_PORT_OFFSET = 2
SYMBOLS_MAX_SIZE = 8 * 1024 * 1024
SYMBOLS_TIMEOUT = 8.0


class SymbolsError(Exception):
    pass


def symbols_port(port):
    """TCP port of the symbols server for a room port. Both sides use this same function."""
    port = int(port)
    return port + SYMBOLS_PORT_OFFSET if port + SYMBOLS_PORT_OFFSET <= 65535 else port - SYMBOLS_PORT_OFFSET


def _bytes_tag(data):
    return hashlib.sha256(data).hexdigest()[:16]


def symbols_tag(path):
    with open(path, 'rb') as f:
        return _bytes_tag(f.read())


def _sym_read_line(sock, limit=128):
    """One line, byte by byte (never reads past the newline: the payload follows it)."""
    out = bytearray()
    while len(out) < limit:
        b = sock.recv(1)
        if not b:
            break
        if b == b'\n':
            return out.decode('ascii', 'replace').strip()
        out += b
    raise SymbolsError('no valid answer from the other side')


def _sym_read_exact(sock, size):
    chunks, left = [], size
    while left > 0:
        chunk = sock.recv(min(65536, left))
        if not chunk:
            raise SymbolsError('the connection closed before the file was complete')
        chunks.append(chunk)
        left -= len(chunk)
    return b''.join(chunks)


class SymbolsServer:
    """Host side: answers guests with the CURRENT content of `path` (read at every request)."""

    def __init__(self, path, port):
        self.path = path
        self.port = symbols_port(port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(('', self.port))
            self.sock.listen(4)
        except OSError:
            self.sock.close()
            raise
        self.sock.settimeout(0.5)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        try:
            conn.settimeout(SYMBOLS_TIMEOUT)
            parts = _sym_read_line(conn).split()
            if not parts or parts[0] != 'SYM1':
                return
            have = parts[1] if len(parts) > 1 else '-'
            try:
                with open(self.path, 'rb') as f:
                    data = f.read(SYMBOLS_MAX_SIZE + 1)
            except OSError:
                data = b''
            if not data or len(data) > SYMBOLS_MAX_SIZE:
                conn.sendall(b'NONE\n')
                return
            tag = _bytes_tag(data)
            if have == tag:
                conn.sendall(f'SAME {tag}\n'.encode('ascii'))
            else:
                conn.sendall(f'DATA {len(data)} {tag}\n'.encode('ascii') + data)
        except (OSError, SymbolsError):
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def close(self):
        self._stop.set()
        try:
            self.sock.close()
        except OSError:
            pass
        self._thread.join(timeout=2)


def fetch_symbols_file(ip, port, path):
    """Guest side: make `path` the host's symbols.json. Returns ('same' | 'downloaded', tag).
    Raises SymbolsError when the host cannot be reached or sends something unusable (the old file stays untouched).
    The download is checked (size limit, tag, valid JSON) and written atomically; the old file is kept as <path>.bak."""
    have = symbols_tag(path) if os.path.isfile(path) else '-'
    try:
        with socket.create_connection((ip, symbols_port(port)), timeout=SYMBOLS_TIMEOUT) as s:
            s.settimeout(SYMBOLS_TIMEOUT)
            s.sendall(f'SYM1 {have}\n'.encode('ascii'))
            header = _sym_read_line(s).split()
            if not header:
                raise SymbolsError('empty answer')
            if header[0] == 'SAME' and len(header) == 2:
                return 'same', header[1]
            if header[0] == 'NONE':
                raise SymbolsError('the host has no symbols.json to share')
            if header[0] != 'DATA' or len(header) != 3:
                raise SymbolsError('unexpected answer from the host')
            size, tag = int(header[1]), header[2]
            if not 0 < size <= SYMBOLS_MAX_SIZE:
                raise SymbolsError('the host file has an invalid size')
            data = _sym_read_exact(s, size)
    except (OSError, ValueError) as error:
        raise SymbolsError(str(error)) from None
    if _bytes_tag(data) != tag:
        raise SymbolsError('the download is corrupted (tag mismatch)')
    try:
        json.loads(data.decode('utf-8'))
    except ValueError:
        raise SymbolsError('the downloaded file is not valid JSON') from None
    path = os.path.abspath(path)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.isfile(path):
            shutil.copyfile(path, path + '.bak')
        tmp = path + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    except OSError as error:
        raise SymbolsError(f'could not write {path}: {error}') from None
    return 'downloaded', tag


def fetch_host_symbols(args):
    """Guest: make args.symbols the host's symbols.json. Falls back to the local file, with a warning, when the host
    cannot be reached and a local file exists."""
    ip, _, port = args.connect.rpartition(':')
    port = int(port or 47400)
    path = args.symbols
    have = symbols_tag(path) if os.path.isfile(path) else None
    print(f'checking the host symbols.json at {ip}:{symbols_port(port)} (TCP) ...')
    try:
        result, tag = fetch_symbols_file(ip, port, path)
    except SymbolsError as error:
        if have:
            print(f'warning: could not check the host symbols.json ({error}). Using your file {have}; if it comes '
                  f'from another build the game will not be found or will not sync.')
            return True
        print(f'failed: {error}')
        return False
    if result == 'same':
        print(f'your symbols.json is the same as the host\'s ({tag}).')
    else:
        print(f'symbols.json downloaded from the host ({tag}) -> {path} (the old one is kept as .bak)')
    return True


def cmd_load(args):
    return 0 if load_match_state(args) else 1


def cmd_stop(args):
    """Give the real pads back (also unfreezes a game that waits in the first stall)."""
    pine, core = connect(args)
    try:
        core.put('hold', 0)
        core.stop()
    finally:
        pine.close()
    print('stopped: the game reads the real pads again')
    return 0


# ---- diagnostic knobs -> in-game config ----------------------------------------------------------------------------
def _parse_range(text):
    a, _, b = str(text).partition(':')
    lo, hi = int(a, 0), int(b, 0)
    if not 0 < lo < hi:
        raise ValueError(text)
    return lo, hi


def apply_config(args, core, tag='00' * 8):
    num = lambda v: int(v, 0) if v else 0
    rng, watch = num(args.rng_addr), num(args.watch)
    start = end = 0
    if args.hash_range:
        a, _, b = args.hash_range.partition(':')
        start, end = num(a), num(b)
    mask = num(args.hash_mask)
    if not mask and (rng or end):
        mask = 0x0F | (16 if rng else 0) | (32 if end else 0)
    flags = 1 if args.rng_resync else 0
    if mask or rng or end or flags or watch:
        core.set_config(mask, rng, start, end, flags, watch)
        print(f'config: mask=0x{mask:X} rng=0x{rng:X} range=0x{start:X}:0x{end:X} resync={flags} watch=0x{watch:X}'
              f'  (must be the SAME on both PCs)')
    # RNG + selection sync (NpSync). The seed comes from the match-state tag unless given: both PCs hold the same file.
    mode = int(getattr(args, 'rng_mode', '2') or 0) & 3
    hash_bits = SYNC_HASH_BITS[getattr(args, 'sync_hash', 'sel')]
    site_bit = RNG_SITE_BIT if getattr(args, 'rng_site', '1') == '1' else 0
    seed = num(getattr(args, 'sync_seed', '')) or (int(tag[:8], 16) or 1)
    try:
        cos = [_parse_range(r) for r in (getattr(args, 'cos_range', None) or [])]
        extra = [int(a, 0) for a in (getattr(args, 'rng_addr2', None) or [])]
    except ValueError as error:
        raise SystemExit(f'bad --cos-range / --rng-addr2 value: {error}')
    core.set_sync(seed, mode | hash_bits | site_bit, rng_addrs=[0] + extra[:3], cos_mode=1 if cos else 0,
                  cos_ranges=cos)
    print(f'sync: seed=0x{seed:08X} rng-mode={mode} per-site={bool(site_bit)} '
          f'sync-hash={getattr(args, "sync_hash", "sel")} '
          f'cosmetic ranges={[(hex(a), hex(b)) for a, b in cos] or "none"}  (must be the SAME on both PCs)')


def print_rng_diag(core):
    """Rand call sites seen during the session and how often each was called (compare the two PCs)."""
    try:
        rows = core.rng_diag()
    except Exception:                                  # noqa: BLE001 - the game may already be gone
        return
    if not rows:
        print('rand call sites: none recorded (np_rand is not installed, or rand was never called)')
        return
    print('rand call sites (return address: calls). A site that counts differently on the two PCs is cosmetic:')
    for ra, n in sorted(rows, key=lambda r: -r[1]):
        print(f'    0x{ra:08X}: {n}')


def cmd_prepare(args):
    pine, core = connect(args)
    if core.frozen():
        # Arming again would zero the frame counter while the game waits inside its stall (its own copy of the frame
        # number is already 0): the saved state would be inconsistent. Only save.
        print('the game is ALREADY frozen at frame 0: not arming again, only saving.')
    else:
        print('arming the filter in HOLD (the game will freeze at frame 0) ...')
        core.arm()
        end = time.time() + 5
        while time.time() < end and not core.frozen():
            time.sleep(0.05)
        if not core.frozen():
            print('the game did not freeze: is it in a fight (not paused) with both pads connected?')
            core.stop()
            return 1
    print('FROZEN at frame 0. Save the state now.')
    t0 = time.time()
    if args.save_slot is not None:
        try:
            pine.save_state(args.save_slot)
            print(f'asked PCSX2 to save state slot {args.save_slot}.')
        except Exception as error:                     # noqa: BLE001 - depends on the PCSX2 build
            print(f'PINE could not save the state ({error}).')
    if args.state_dir:
        found = None
        for _ in range(60):                            # up to ~6 s for the file to show up
            found = newest_state(args.state_dir, t0 - 1)
            if found:
                break
            time.sleep(0.1)
        if found:
            print(f'state saved: {found}')
        else:
            print(f'NO new .p2s appeared in {args.state_dir}: PINE saving did not work on this PCSX2 build (or the '
                  f'folder is another one). Press the save-state hotkey (F1) in the PCSX2 window now - the game '
                  f'stays frozen - and look for the file there.')
    else:
        print('Check that a new .p2s exists (pass --state-dir FOLDER to let this tool verify it). If it does not, press '
              'the save-state hotkey (F1) in the PCSX2 window now: the game stays frozen.')
    print('The game stays frozen. Next: run "host" on this PC after the guest has loaded the same state.')
    return 0


def cmd_solo(args):
    """One PC, no network: leave the frozen match state like a real match would, feeding the game from your own pad."""
    pine, core = connect(args)
    if not core.frozen():
        print('the game is not frozen at frame 0 of an armed match. Load the match state first (F3).')
        return 1
    from selftest_netpad import Loopback
    lb = Loopback(core, args.delay, args.control, resume=True)
    lb.begin()
    print(f'match released from the frozen state (solo, delay {args.delay}, your pad 1 drives {args.control}). '
          f'Ctrl+C to stop.')
    last, last_frame = time.time(), core.get('frame')
    try:
        while not stop_requested(args):
            fed = lb.step()
            now = time.time()
            if now - last >= 1.0:
                h = core.health()
                print(f"frame={h['frame']:7d}  {(h['frame'] - last_frame) / (now - last):4.1f}/s  stalls={h['stalls']}  "
                      f"status={h['status']}  abort={h['abort']}")
                last, last_frame = now, h['frame']
                if h['abort']:
                    print('the game gave up waiting for inputs (stall timeout).')
                    return 2
            if not fed:
                time.sleep(0.001)
    except KeyboardInterrupt:
        pass
    finally:
        core.stop()
        print('stopped: the game reads the real pads again')
    return 0


# ---- online mode: rooms, state and symbols.json through the UN5 server (relay_server.py), UDP hole punching ---------
# --server HOST[:PORT] on the host publishes a room; --server HOST[:PORT] --room ID on the guest joins it. No port
# forwarding and no VPN: both PCs punch through their NATs, and when that fails the server relays the UDP packets.
def public_p2p(args):
    return getattr(args, 'p2p_only', False) or getattr(args, 'p2p_auto', False)


def online_guest_fetch(args):
    """Guest, online: read the room, take its input delay and download the host's match state and symbols.json from the
    server when they differ from yours (--fetch-state)."""
    try:
        api = netlink.Api(getattr(args, 'relay_api_url', None) or getattr(args, 'api_url', '') or args.server)
        room = api.get_room(args.room)
    except netlink.ServerError as error:
        print(f'failed: {error}')
        return False
    if netlink.is_p2p_room(room) != public_p2p(args):
        print('failed: selecciona el mismo modo P2P o Netplay que el anfitrión.')
        return False
    if room['status'] != 'waiting':
        print(f"failed: {room['nick']}'s room is already in a match.")
        return False
    if args.delay > 0 and args.delay != room['delay']:
        print(f"the room uses input delay {room['delay']}: using it (you had {args.delay}).")
    args.delay = room['delay']
    if not getattr(args, 'fetch_state', False):
        return True
    if (room['tag'] != netlink.UN6_ORIGINAL_STATE_TAG and args.state and os.path.isfile(args.state)
            and state_tag(args.state) == netlink.UN6_ORIGINAL_STATE_TAG):
        print('failed: UN6 requiere el estado original.')
        return False
    for label, tag, path in (('match state', room['tag'], args.state), ('symbols.json', room['sym'], args.symbols)):
        if not path:
            print(f'failed: no path for the {label}.')
            return False
        have = state_tag(path) if os.path.isfile(path) else None
        if have == tag:
            print(f"your {label} is the same as the host's ({tag}).")
            continue
        print(f"downloading the host {label} from the server ({tag}) ...")
        try:
            api.blob_get(tag, path, say=print, backup=(label == 'symbols.json'), json_check=(label == 'symbols.json'))
        except netlink.ServerError as error:
            if have:
                print(f"warning: could not download the host {label} ({error}). Using your file {have}; if it differs "
                      f"from the host's, the PCs will not connect.")
                continue
            print(f'failed: {error}')
            return False
        print(f'{label} downloaded ({tag}) -> {path}')
    return True


def report_online_presence(api_url, role, room_id, session_token):
    """Presence is cosmetic: a failure must not cancel an existing room."""
    from discord_auth import AccountError, api_call
    if not session_token:
        return
    try:
        api_call(api_url, 'POST', '/presence', {'role': role, 'room': room_id}, token=session_token, timeout=4)
    except AccountError as error:
        print(f'note: no se pudo actualizar la presencia de la sala {room_id} ({error}); la conexión continúa.', flush=True)


def online_open(args, core, is_host, tag, nick):
    """Open the UDP socket, learn our public address from the server, publish / join the room and build the Node.
    Returns (node, poller) or (None, None) after printing why."""
    from discord_auth import AccountError, api_call
    api = room = sock = None
    p2p = public_p2p(args)
    automatic = getattr(args, 'p2p_auto', False)
    try:
        api_url = getattr(args, 'relay_api_url', None) or getattr(args, 'api_url', '')
        api = netlink.Api(api_url or args.server)
        session_token = os.environ.get('UN5_FIXTURE_LOGIN' if getattr(args, 'fixture_relay', False)
                                       else 'UN5_NETPLAY_SESSION', '')
        if not is_host and (session_token or getattr(args, 'koth_relay', False)):
            api_call(api_url, 'POST', f'/rooms/{args.room}/allow', {}, token=session_token)
        server_addr = netlink.resolve(args.server)
        port = args.port if is_host else args.bind_port
        opener = netlink.p2p_socket if automatic else netlink.open_socket
        sock = getattr(args, 'mapped_socket', None) or opener(port)
        pub = netlink.whoami(sock, server_addr)
        local_port = sock.getsockname()[1]
        if p2p:
            import nat_check
            mapping = nat_check.mapping_code(sock, pub)
            label = {'S': 'estable', 'V': 'variable', 'U': 'sin confirmar'}[mapping]
            print(f"P2P: {'P1' if is_host else 'P2'} · UDP local {local_port} · NAT {label}", flush=True)
        lan = [] if getattr(args, 'relay_only', False) else netlink.lan_candidates(local_port)
        auto = getattr(args, 'koth_auto', None) if getattr(args, 'koth_relay', False) else None
        if auto and auto != '0.0.0.0':
            candidate = [auto, local_port]
            lan = [candidate, *(entry for entry in lan if entry != candidate)][:6]
        if getattr(args, 'pvp_spectators', None) and getattr(args, 'pvp_spectator_address', ''):
            from ipaddress import IPv4Address
            try:
                address = IPv4Address(args.pvp_spectator_address)
            except ValueError:
                address = None
            if address and not (address.is_unspecified or address.is_loopback or address.is_multicast):
                candidate = [str(address), local_port]
                lan = [candidate, *(entry for entry in lan if entry != candidate)][:6]
        print(f'online: the server sees this PC as {pub[0]}:{pub[1]} (UDP)')
        if is_host and args.delay <= 0 and not p2p:
            args.delay = auto_delay(sock, server_addr)
            print(f'input delay: {args.delay} frames (automatic, from your ping to the server)')
        if is_host:
            sym_tag = symbols_tag(args.symbols)
            room_nick = nick
            if p2p:
                room_nick = nat_check.room_nick(sock, pub, nick, mapping)
            elif room_nick.startswith(netlink.P2P_ROOM_PREFIX):
                room_nick = room_nick.lower()
            room = api.create_room(room_nick, args.delay, tag, sym_tag, pub, lan)
            report_online_presence(api_url, 'host', room['id'], session_token)
            publish_fixture_room = getattr(args, 'publish_fixture_room', None)
            if publish_fixture_room:
                api.poll(room['id'], room['token'], 'waiting')
                publish_fixture_room(room['id'])
            if getattr(args, 'room_file', None):
                from pathlib import Path
                # P2 can join as soon as Django receives this file.
                api.poll(room['id'], room['token'], 'waiting')
                path = Path(args.room_file)
                temporary = path.with_suffix('.tmp')
                temporary.write_text(json.dumps({'room_id': room['id'], 'delay': args.delay}), encoding='utf-8')
                temporary.replace(path)
            print(f"the server accepted your match state ({tag}).")
            poller = netlink.RoomPoller(api, room['id'], room['token'])
            poller.host_ip = pub[0]
            poller.koth_auto = auto
            relay = (server_addr, bytes.fromhex(room['token']))
            node = node_mod.Node(core, 1, 0, 0, [0, 1], delay=args.delay, tag=tag, name=nick, first_capture=1,
                                 sock=sock, relay=relay, koth_auto=auto, p2p_auto=automatic,
                                 p2p_only=p2p and not automatic, relay_only=getattr(args, 'relay_only', False),
                                 epoch=getattr(args, 'session_epoch', 0))
            print(f"host: room {room['id']} is open on the server (delay {args.delay} frames, state tag {tag}). "
                  f"Waiting for the guest ...")
            return node, poller
        room = api.join_room(args.room, nick, pub, lan)
        if room['tag'] != tag:
            print(f"failed: your match state ({tag}) is not the host's ({room['tag']}). Use --fetch-state, or the "
                  f"host's UN5-partida.p2s.")
            sock.close()
            return None, None
        report_online_presence(api_url, 'guest', args.room, session_token)
        host_addr = tuple(room['host']['addr'])
        cands = netlink.peer_candidates(room['host'], pub[0], auto)
        relay = (server_addr, bytes.fromhex(room['token']))
        node = node_mod.Node(core, 2, 1, 0, [0, 1], delay=room['delay'], tag=tag, name=nick, host=host_addr,
                             first_capture=1, sock=sock, relay=relay, cands=cands, koth_auto=auto,
                             p2p_auto=automatic, p2p_only=p2p and not automatic, relay_only=getattr(args, 'relay_only', False), epoch=getattr(args, 'session_epoch', 0))
        print(f"guest: joined room {args.room} ({room['host']['nick']}), connecting (delay {room['delay']} frames, "
              f"state tag {tag}) ...")
        return node, None
    except (netlink.ServerError, OSError, AccountError, KeyError, ValueError) as error:
        print(f'failed: {error}')
        if is_host and room is not None and api is not None:
            try:
                api.close_room(room['id'], room['token'])
            except netlink.ServerError:
                pass
        if sock is not None:
            sock.close()
        return None, None


def cmd_play(args, is_host, prepare_restart=None):
    server_mode = bool(getattr(args, 'server', ''))
    if getattr(args, 'koth_auto', None) and (not server_mode or not args.koth_relay
                                            or args.relay_only or public_p2p(args)):
        print('failed: el modo automático de KOTH necesita una sala de Netplay sin transporte forzado.')
        return 1
    if public_p2p(args) and (not server_mode or args.relay_only):
        print('failed: P2P requiere una sala online sin relay.')
        return 1
    if getattr(args, 'relay_only', False) and not server_mode:
        print('--relay-only necesita --server: no se iniciará una pelea por conexión directa.')
        return 1
    args.auto_delay = getattr(args, 'auto_delay', False) or args.delay <= 0
    if args.delay <= 0 and (not server_mode or public_p2p(args)):
        args.delay = LAN_DELAY                         # LAN / VPN: nothing to measure before connecting
    fixture = getattr(args, 'tournament_fixture', None)
    if fixture and (server_mode or (getattr(args, 'bind_address', '0.0.0.0') == '0.0.0.0'
                                    and getattr(args, 'fixture_transport', 'direct-only') != 'relay')):
        print('El cruce necesita una dirección local de ZeroTier o la selección de Netplay.')
        return 1
    private = getattr(args, 'private_test', None)
    ipv6 = getattr(args, 'ipv6', False)
    if private or ipv6:
        if server_mode or fixture or args.zerotier or getattr(args, 'fetch_state', False):
            print('failed: la prueba privada requiere una sesión independiente.')
            return 1
        args.no_share_state = args.no_announce = True
        args.pvp_spectators = args.spectator_port = None
        if ipv6:
            import ipv6_link
            try:
                if private:
                    raise ValueError('Selecciona solo un modo privado.')
                args.invitation = os.environ.get('UN5_IPV6_INVITE', '')
                _, key = ipv6_link.parse(args.invitation)
                args.session_epoch = key.hex()
            except ValueError as error:
                print(f'failed: {error}')
                return 1
        else:
            args.session_epoch = netlink.test_code(private)
    if not is_host and not ipv6 and not private and not server_mode and not args.connect and not fixture:
        print('guest: give --connect HOST_IP:PORT, or --server SERVER --room ID.')
        return 1
    if not is_host and server_mode:
        if not args.room:
            print('guest: --server needs --room ID (the room id shown in the room list).')
            return 1
        if not online_guest_fetch(args):
            return 1
    elif not is_host and getattr(args, 'fetch_state', False):
        if not fetch_host_state(args):
            return 1
        if not fetch_host_symbols(args):               # the state carries the host's build: use the host's symbols.json
            return 1
    if getattr(args, 'nat_pmp', False):
        port = args.port if is_host else args.bind_port
        if port not in (0, 47400) or not (public_p2p(args) or (private and is_host)):
            print('failed: NAT-PMP requiere P2P por UDP 47400.')
            return 1
        import nat_pmp
        try:
            sock = netlink.p2p_socket(port) if args.p2p_auto else netlink.open_socket(47400)
        except OSError as error:
            print(f'failed: UDP 47400 no disponible ({error}).')
            return 1
        if args.p2p_auto and sock.getsockname()[1] != 47400:
            with sock:
                args.mapped_socket = sock
                return start_emulator_session(args, is_host, server_mode, prepare_restart)
        with sock, nat_pmp.temporary_mapping():
            args.mapped_socket = sock
            return start_emulator_session(args, is_host, server_mode, prepare_restart)
    return start_emulator_session(args, is_host, server_mode, prepare_restart)


def start_emulator_session(args, is_host, server_mode, prepare_restart):
    if getattr(args, 'load_slot', None) is not None and args.state:
        if not load_match_state(args):                 # loads the match state into PCSX2 first (frozen at frame 0)
            return 1
    pine, core = connect(args)
    try:
        return play_connected(args, is_host, server_mode, pine, core, prepare_restart=prepare_restart)
    finally:
        # Android runs successive KOTH rounds in one process. ARMSX2 serves
        # one PINE client at a time, including when loading the next state.
        pine.close()


def tournament_fixture_row(bracket, fixture, number=None):
    if number is not None:
        return next((row for row in bracket['fixtures'] if row['number'] == number), None)
    players = fixture['p1']['name'], fixture['p2']['name']
    rows = [row for row in bracket['fixtures']
            if (row['player1__name'], row['player2__name']) == players]
    if len(rows) == 1:
        return rows[0]
    ready = [row for row in rows if row['status'] == 'ready']
    return ready[0] if len(ready) == 1 else None


def round_robin_remaining(bracket, player):
    own = [row for row in bracket['fixtures'] if row['stage'] == 'round_robin'
           and player in (row['player1__name'], row['player2__name'])]
    return bracket['status'] == 'running' and (
        not own or any(row['status'] not in ('finished', 'cancelled', 'bye') for row in own))


def run_tournament(args, prepare_fixture=None):
    from discord_auth import AccountError
    from koth_client import assigned_fixture, tournament_bracket

    event_id, fixture_id = args.tournament_fixture
    login = os.environ.get('UN5_FIXTURE_LOGIN')
    completed = set()
    prepared = False

    def pause():
        for _ in range(10):
            if stop_requested(args):
                return
            time.sleep(0.2)

    def prepare():
        nonlocal prepared
        prepared = True
        return prepare_fixture() if prepare_fixture else load_match_state(args)

    def read_bracket():
        try:
            return tournament_bracket(args.api_url, event_id)
        except AccountError as error:
            if error.code and error.code < 500:
                raise
            return None

    def score_of(row):
        return row['p1_wins'], row['p2_wins']

    def await_point(match, fixture, row_number, previous_score):
        point = getattr(match, 'fixture_point', None)
        if point is not None:
            return point
        baseline = getattr(match, 'fixture_start_score', previous_score)
        # A peer can close after its acknowledgement arrives but before ours.
        for attempt in range(3):
            if stop_requested(args):
                break
            bracket = read_bracket()
            row = tournament_fixture_row(bracket, fixture, row_number) if bracket else None
            if row and baseline is not None and sum(score_of(row)) > sum(baseline):
                return score_of(row), row['status'] == 'finished'
            if attempt < 2:
                pause()
        return None

    try:
        fixture = assigned_fixture(args.api_url, login, event_id, fixture_id=fixture_id)
        if not fixture:
            print('Torneo: el cruce inicial ya no está disponible. Actualiza el cuadro.', flush=True)
            return 1
        if stop_requested(args) or not prepare():
            return 0 if stop_requested(args) else 1

        previous_epoch = None
        while not stop_requested(args):
            is_host = fixture['role'] == 'p1'
            player = fixture[fixture['role']]['name']
            if previous_epoch is None:
                bracket = read_bracket()
                row = tournament_fixture_row(bracket, fixture) if bracket else None
                row_number = row['number'] if row else None
                previous_score = score_of(row) if row else None
                opponent = fixture['p2' if is_host else 'p1']['name']
                print(f'ZeroTier: rival: {opponent} · {fixture["role"].upper()}.', flush=True)

            match = argparse.Namespace(**vars(args))
            match.cmd = 'host' if is_host else 'guest'
            match.tournament_fixture = [event_id, fixture['fixture_id']]
            match.nick = player
            match.load_slot = None
            match.port = getattr(args, 'port', 47400)
            match.bind_port = getattr(args, 'bind_port', 0)
            match.no_announce = match.no_share_state = True
            match.connect = match.expect_guest_ip = ''
            match.reset_fixture = True
            match.previous_fixture_epoch = previous_epoch
            code = cmd_play(match, is_host)
            if code not in (0, 2) or stop_requested(args):
                return code

            point = await_point(match, fixture, row_number, previous_score)
            if stop_requested(args):
                return 0
            if point is None:
                print('Torneo: conexión cerrada antes de confirmar el punto.', flush=True)
                return code
            previous_score, finished = point
            print(f'ZeroTier: punto guardado. Marcador oficial {previous_score[0]}–{previous_score[1]}. '
                  'Recargando el estado…', flush=True)
            if not prepare():
                return 0 if stop_requested(args) else 1
            if not finished:
                previous_epoch = match.session_epoch
                print('ZeroTier: esperando al mismo rival para la siguiente pelea…', flush=True)
                continue
            if not getattr(args, 'round_robin', False):
                print('Torneo: serie completada.', flush=True)
                return 0

            completed.add(fixture['fixture_id'])
            previous_epoch = None
            fixture = None
            print('ZeroTier: esperando el siguiente cruce del Round Robin…', flush=True)
            while not stop_requested(args):
                try:
                    bracket = read_bracket()
                    if bracket and not round_robin_remaining(bracket, player):
                        print('Torneo: completaste tus cruces del Round Robin.', flush=True)
                        return 0
                    fixture = assigned_fixture(args.api_url, login, event_id, exclude=frozenset(completed))
                except AccountError as error:
                    if error.code and error.code < 500:
                        raise
                if fixture:
                    break
                pause()
        return 0
    except (AccountError, KeyError, OSError, ValueError) as error:
        print(f'No se pudo coordinar el cruce: {error}', flush=True)
        return 1
    finally:
        if prepared and prepare_fixture is None:
            try:
                cmd_stop(args)
            except (SystemExit, PineError, OSError) as error:
                print(f'Torneo: no se pudieron liberar los controles ({error}).', flush=True)


def fixture_udp_timeout(node):
    if node.ready():
        return 'Llegó el saludo UDP del rival, pero el intercambio inicial quedó incompleto.'
    if node.startup_mismatched_session:
        return 'Llegó tráfico UDP del rival para otra sesión. Ambos deben detener el cruce y volver a iniciarlo.'
    if node.startup_unexpected_ip:
        return 'Llegó tráfico UDP desde otra IP. Ambos deben seleccionar la red ZeroTier del torneo.'
    direction = 'P2 no llegó a P1' if node.is_host else 'P2 no recibió respuesta de P1'
    return f'{direction} por UDP. Revisen la red ZeroTier y el puerto UDP de P1.'


def play_connected(args, is_host, server_mode, pine, core, *, prepare_restart=None):
    if not core.frozen():
        print('the game is not frozen at frame 0 of an armed match. Load the match state (made with "prepare") first.')
        return 1
    if getattr(args, 'tournament_fixture', None):
        from koth_client import fixture_result_grant, wait_fixture
        from discord_auth import AccountError
        try:
            login = os.environ.get('UN5_FIXTURE_LOGIN')
            if not wait_fixture(args, is_host, login, lambda: stop_requested(args)):
                return 0
            if is_host and not args.fixture_result_grant:
                args.fixture_result_grant = fixture_result_grant(args, login)
            if getattr(args, 'fixture_relay', False):
                args.server, args.relay_api_url = netlink.DEFAULT_SERVER, netlink.DEFAULT_API_URL
                args.relay_only = server_mode = True
                if not is_host and not online_guest_fetch(args):
                    return 1
        except (AccountError, ValueError, KeyError, OSError) as error:
            print(f'No se pudo coordinar el cruce: {error}', flush=True)
            return 1
    tag = state_tag(args.state) if args.state else '00' * 8
    trial = None
    android_trial = getattr(args, 'android_trial', None)
    trial_dir = android_trial or os.environ.get('UN6_TRIAL_DIR')
    if trial_dir:
        from un6_trial import Recorder, keep_route
        trial = Recorder(trial_dir, pine, tag, symbols_tag(args.symbols))
    apply_config(args, core, tag)
    if trial:
        from un6_selection import PreparedCore, prepare_fight, validate_plan
        try:
            plan = validate_plan(json.loads(trial.path.with_name('plan.json').read_text(encoding='ascii')))
            selection = prepare_fight(core, pine, tag, plan[0])
            trial.prepared(selection, 1)
            core = PreparedCore(core, selection[-1])
        except (OSError, ValueError, RuntimeError, PineError) as error:
            print(f'UN6: {error}', flush=True)
            trial.progress['failure'] = 'boot'
            trial.publish()
            core.stop()
            return 1
    server = None
    sym_server = None
    discovery_game = getattr(args, 'announce_zerotier', None)
    if is_host and args.state and discovery_game and not server_mode and not getattr(args, 'share_zerotier_state', False):
        try:
            server = statesync.StateServer(args.state, args.port, bind=args.bind_address, metadata_only=True)
        except OSError as error:
            print(f'ZeroTier: no se pudo anunciar el estado para conexiones por IP ({error}).', flush=True)
    elif is_host and args.state and not getattr(args, 'no_share_state', False) and not server_mode:
        try:
            server = statesync.StateServer(args.state, args.port)
            print(f'sharing the match state on TCP {args.port}: guests can download it when theirs differs.')
        except OSError as error:
            print(f'state sharing is off (TCP {args.port}: {error}); send the .p2s to the guest by hand.')
    if is_host and not getattr(args, 'no_share_state', False) and not server_mode:
        try:
            sym_server = SymbolsServer(args.symbols, args.port)
            print(f'sharing symbols.json on TCP {symbols_port(args.port)}: guests download it when theirs differs.')
        except OSError as error:
            print(f'symbols sharing is off (TCP {symbols_port(args.port)}: {error}); the guest needs your symbols.json.')
    nick = node_mod.clean_nick(getattr(args, 'nick', '')) or ('Player1' if is_host else 'Player2')
    print(f'your nick: {nick}')
    poller = None
    private = getattr(args, 'private_test', None)
    ipv6 = getattr(args, 'ipv6', False)
    if ipv6:
        import ipv6_link
        try:
            sock, endpoints = ipv6_link.open_link(args.invitation, is_host)
        except (ValueError, OSError) as error:
            core.stop()
            print(f'failed: IPv6 no disponible para esta invitación ({error}).', flush=True)
            return 1
        node = node_mod.Node(core, 1 if is_host else 2, 0 if is_host else 1, 0, [0, 1],
                             delay=args.delay, tag=tag, name=nick, first_capture=1, sock=sock,
                             host=None if is_host else endpoints[0], epoch=args.session_epoch,
                             cands=endpoints[1:] if not is_host else (), p2p_only=True)
        if not is_host:
            node.peers[1].strict = True
        print('IPv6: esperando P2…' if is_host else 'IPv6: conectando con P1…', flush=True)
    elif private:
        sock = None
        try:
            print('Prueba P2P: esperando el código del rival…', flush=True)
            sock = getattr(args, 'mapped_socket', None) or netlink.open_socket(args.port if is_host else args.bind_port)
            peer, candidates = netlink.test_peer(sock, private, is_host, lambda: stop_requested(args))
            node = node_mod.Node(core, 1 if is_host else 2, 0 if is_host else 1, 0, [0, 1],
                                 delay=args.delay, tag=tag, name=nick, first_capture=1, sock=sock,
                                 host=None if is_host else peer, epoch=args.session_epoch,
                                 roster_locked=True, p2p_only=True)
            node.add_expected_peer(2 if is_host else 1, 1 if is_host else 0, peer, candidates)
            print('Prueba P2P: rival encontrado. Comprobando UDP…', flush=True)
        except (ValueError, OSError) as error:
            if sock is not None:
                sock.close()
            core.stop()
            print(f'failed: {error}', flush=True)
            return 1
    elif server_mode:
        node, poller = online_open(args, core, is_host, tag, nick)
        if node is None:
            return 1
    elif is_host:
        node = node_mod.Node(core, 1, 0, args.port, [0, 1], delay=args.delay, tag=tag, name=nick, first_capture=1,
                             epoch=getattr(args, 'session_epoch', 0), bind=getattr(args, 'bind_address', '0.0.0.0'))
        if getattr(args, 'expect_guest_ip', ''):
            node.add_expected_peer(2, 1, (args.expect_guest_ip, 0))
        print(f'host: waiting for the guest on UDP {args.port} (delay {args.delay} frames, state tag {tag}) ...')
    else:
        ip, _, port = args.connect.rpartition(':')
        node = node_mod.Node(core, 2, 1, args.bind_port, [0, 1], delay=args.delay, tag=tag, name=nick,
                             host=(ip, int(port or 47400)), first_capture=1, epoch=getattr(args, 'session_epoch', 0),
                             bind=getattr(args, 'bind_address', '0.0.0.0'))
        if str(getattr(args, 'session_epoch', '0')) != '0':
            node.peers[1].strict = True
        print(f'guest: connecting to {args.connect} (delay {args.delay} frames, state tag {tag}) ...')
    node.calibrate_delay = not is_host or getattr(args, 'auto_delay', False)
    if is_host and getattr(args, 'ignore_desync', False):
        node.desync_stop = False
        print('--ignore-desync: hash mismatches are only printed, the match keeps going.')
    node.watch_log = bool(getattr(args, 'watch_log', False))
    node.tick_barrier = bool(getattr(args, 'tick_barrier', False))
    if node.tick_barrier:
        print('--tick-barrier: EXPERIMENTAL, the PC whose game tick is ahead parks for up to 150 ms (use it on both PCs).')
    node.sel_sync = not getattr(args, 'no_force_sel', False)
    if not node.sel_sync:
        print('--no-force-sel: the guest keeps its own selection (the host selection is not sent / applied).')
    force_seen = 0
    try:
        watch_code = int(args.watch, 0) if args.watch else 0
    except ValueError:
        watch_code = 0
    if node.watch_log and watch_code not in (9, 10):
        print('note: --watch-log works best with --watch 10 (or 9); with a RAM address every change is printed.')
    announcer = None
    if is_host and rooms is not None and not getattr(args, 'no_announce', False):
        announcer = rooms.RoomAnnouncer(nick, args.port, args.delay, tag,
                                       bind_ip=args.bind_address if discovery_game else None, game=discovery_game)
        if announcer.routes:
            print(f"room announced on {', '.join(announcer.ips)} (UDP {announcer.dest_port}): others see it in the room list")
        else:
            print('room not announced: no usable network interface')
            announcer = None
    session = NetplaySession(core, node)
    invite = None
    pvp_key = None
    if (is_host or server_mode) and getattr(args, 'pvp_spectators', None) and args.stop_file:
        from secrets import token_hex
        from spectator import PVP_PORT, invitation_path
        invite = invitation_path(args.stop_file)
        pvp_key = token_hex(16)
        args.spectator_port = PVP_PORT

    def start_replay(current_node):
        if not getattr(args, 'spectator_port', 0):
            return None
        from spectator import ReplayServer, save_pvp_invite
        from hill import file_tag
        key = pvp_key or os.environ.get('UN5_SPECTATOR_KEY', '')
        if not key:
            return None
        try:
            room_id = (poller.room_id if poller else args.room) if server_mode else ''
            pvp = {'game': args.pvp_spectators, 'room': room_id} if pvp_key else None
            replay = ReplayServer(args.spectator_port, key, tag, file_tag(args.symbols), args.delay, pvp=pvp)
        except (OSError, ValueError, RuntimeError) as error:
            print(f'Espectadores no disponibles ({error}); el combate continúa.', flush=True)
            return None
        if invite is not None:
            try:
                save_pvp_invite(invite, args.pvp_spectators, tag, pvp_key)
            except OSError as error:
                print(f'Espectadores: no se pudo guardar la invitación ({error}).', flush=True)
                replay.close()
                return None
        current_node.replay = replay
        print(f'Espectadores: transmisión de solo lectura en TCP {replay.port}.', flush=True)
        return replay

    replay = start_replay(node)
    watch_announce = None
    if replay and pvp_key and server_mode and args.pvp_spectator_address and rooms is not None:
        watch_announce = rooms.RoomAnnouncer(
            nick, replay.port, args.delay, tag, interval=0.8, bind_ip=args.pvp_spectator_address,
            spectator_room=poller.room_id if poller else args.room)
    restart = None
    if (not trial and getattr(args, 'stop_file', None) and args.state and
            not getattr(args, 'tournament_fixture', None) and str(getattr(args, 'session_epoch', 0)) == '0'):
        if prepare_restart is None and getattr(args, 'load_slot', None) is not None:
            prepare_restart = lambda: load_match_state(args)
        if prepare_restart is not None:
            from pvp_restart import Restart
            restart = Restart(args.stop_file, node)
            initial_frame = core.get('frame')
    initial_pine = pine
    flow = GameFlow(pine)
    import scoreboard
    board = None if trial or private or ipv6 else scoreboard.start_for_session(args, pine, is_host,
                                         room=getattr(poller, 'room_id', '') if poller else '',
                                         online=server_mode, node=node)
    room_publisher = None
    if is_host and discovery_game and server is not None and rooms is not None and rooms.discovery_subnet(args.bind_address):
        sink = next((sink for sink in (board.sinks if board else ())
                     if isinstance(sink, scoreboard.DjangoSink) and sink.host_secret
                     and sink.room_url.startswith('https://')), None)
        if sink:
            packet = rooms.encode_room(nick, args.port, args.delay, tag, game=discovery_game)
            room_publisher = rooms.DjangoRoomPublisher(
                sink.room_url.removesuffix('/api/netplay/casual/rooms/'), sink.token, sink.session,
                args.bind_address, server, packet)
    fixture_results = next((sink for sink in (board.sinks if board else ())
                            if isinstance(sink, scoreboard.FixtureResults)), None)
    if fixture_results:
        args.fixture_start_score = fixture_results.start_score
    koth_scores = (None, None)
    if os.environ.get('UN5_KOTH_RESULT_FILE'):
        try:
            scores = json.loads(os.environ.get('UN5_KOTH_OVERLAY_SCORES', 'null'))
            if isinstance(scores, list) and len(scores) == 2:
                koth_scores = scores
        except ValueError:
            pass
    presence_stop = threading.Event()
    if server_mode and not getattr(args, 'fixture_relay', False) and os.environ.get('UN5_NETPLAY_SESSION'):
        def presence_loop():
            from discord_auth import AccountError, api_call
            while not presence_stop.is_set():
                body = {'role': 'host' if is_host else 'guest',
                        'room': poller.room_id if poller else args.room}
                if flow.last:
                    body['phase'] = flow.last
                try:
                    ping = node.rtt_ms()
                    if ping is not None:
                        body['ping'] = round(ping)
                    api_call(args.api_url, 'POST', '/presence', body,
                             token=os.environ['UN5_NETPLAY_SESSION'], timeout=4)
                except (AccountError, OSError, RuntimeError):
                    pass
                if presence_stop.wait(2):
                    break
        threading.Thread(target=presence_loop, daemon=True).start()
    _fine_timer(True)
    fixture_deadline = time.monotonic() + 40 if getattr(args, 'tournament_fixture', None) else None
    last, last_frame, t0 = time.time(), 0, time.time()
    seen = 0
    soft_seen = 0
    shift_seen = 0
    tick_seen = 0
    watch_seen = 0
    info_at = 0.0
    last_path = None
    if not (server_mode or private or ipv6) and getattr(args, 'bind_address', '0.0.0.0') != '0.0.0.0':
        print('connection: ZeroTier', flush=True)
    lost_said = False
    warned_need = None
    sel_seen = 0
    def wait_for_selection(recorder):
        deadline = time.monotonic() + 60
        while not recorder.path.with_name(f'confirmed-{recorder.epoch}').exists():
            if stop_requested(args) or time.monotonic() >= deadline:
                return False
            node._keepalive()
            time.sleep(.05)
        return True

    try:
        if trial and not wait_for_selection(trial):
            return 1
        while not stop_requested(args):
            if trial:
                try:
                    fight = trial.next_fight(plan)
                    if fight:
                        if replay is not None:
                            replay.close()
                            replay = node.replay = None
                        if android_trial:
                            if state_tag(args.state) != tag or symbols_tag(args.symbols) != trial.progress['symbols']:
                                raise ValueError('UN6: archivos de la serie modificados')
                        else:
                            target = os.path.join(args.state_dir, f'{pine.game_id().strip()} (688C83D6).09.p2s')
                            if state_tag(target) != tag:
                                raise ValueError('UN6: estado de la ranura 9 modificado')
                        node._release_hold()
                        with keep_route(node):
                            trial, core = trial.reload(core.core, pine, tag, fight,
                                                       lambda c: apply_config(args, c, tag),
                                                       lambda: stop_requested(args), android=bool(android_trial))
                        if not wait_for_selection(trial):
                            return 1
                        nonce = node.session.to_bytes(4, 'little') + bytes([trial.epoch])
                        node = node.restarted(core, nonce)
                        session = NetplaySession(core, node)
                        flow = GameFlow(pine)
                        replay = start_replay(node)
                        seen = soft_seen = shift_seen = tick_seen = watch_seen = sel_seen = force_seen = 0
                        last, last_frame = time.time(), 0
                except (OSError, ValueError, RuntimeError, PineError) as error:
                    print(f'UN6: {error}', flush=True)
                    trial.progress['failure'] = 'boot'
                    trial.publish()
                    return 1
            desync, closed = session.step()
            if restart and not closed:
                action = restart.step()
                if action == 'timeout':
                    print('PvP: el rival no volvió a sincronizar el estado.', flush=True)
                    return 1
                if action == 'reload':
                    if board is not None:
                        board.close()
                        board = None
                    if replay is not None:
                        replay.close()
                        replay = node.replay = None
                    with restart.keep_route() as nonce:
                        node._release_hold()
                        core.put('hold', 1)
                        pine.close()
                        core = None
                        if state_tag(args.state) != tag or not prepare_restart():
                            print('PvP: no se pudo recargar el estado inicial.', flush=True)
                            return 0 if stop_requested(args) else 1
                        pine, core = connect(args)
                        if not core.frozen() or core.get('frame') != initial_frame:
                            print('PvP: el emulador no quedó en el fotograma inicial.', flush=True)
                            return 1
                        apply_config(args, core, tag)
                    node = node.restarted(core, nonce)
                    restart.attach(node)
                    session = NetplaySession(core, node)
                    flow = GameFlow(pine)
                    board = scoreboard.start_for_session(
                        args, pine, is_host, room=getattr(poller, 'room_id', '') if poller else '',
                        online=server_mode, node=node)
                    replay = start_replay(node)
                    seen = soft_seen = shift_seen = tick_seen = watch_seen = sel_seen = force_seen = 0
                    last, last_frame = time.time(), 0
                    continue
            if ((node.p2p_only or node.p2p_auto) and not node.started and node.peers
                    and time.perf_counter() - min(p.t0 for p in node.peers.values()) >= 25):
                if trial:
                    trial.progress.update(failure='network', source='startup_timeout')
                    trial.publish()
                if ipv6:
                    print('failed: sin enlace IPv6 en 25 s. Comprueba la invitación, la red y UDP 47400 en P1.', flush=True)
                elif node.p2p_auto:
                    print('failed: P2P · 25 s sin iniciar. ' + node.startup_report(), flush=True)
                else:
                    print('failed: no se completó el enlace P2P en 25 s. Comprueba la NAT de ambos equipos o elige Netplay.', flush=True)
                return 1
            if fixture_deadline and not node.started and time.monotonic() >= fixture_deadline:
                if trial:
                    trial.progress.update(failure='network', source='startup_timeout')
                    trial.publish()
                print(f'ZeroTier: conexión agotada. {fixture_udp_timeout(node)}', flush=True)
                return 1
            if trial:
                trial.tick(node.started, desync, closed)
                core.result_locked = trial.result_at is not None
                if trial.result_at is not None:
                    if time.monotonic() - trial.result_at > 45:
                        print('UN6: Tourney no confirmó el resultado a tiempo.', flush=True)
                        trial.progress['failure'] = 'network'
                        trial.publish()
                        return 1
            if board is not None:
                board.tick()
            if fixture_results and fixture_results.confirmed_point is not None:
                args.fixture_point = fixture_results.confirmed_point
                return 0
            if server_mode or private or ipv6:
                path = node.path_summary()                  # direct (hole punched) or relay (through the server)
                if node.route and path == 'relay' and not node.route.relay_received:
                    path = 'connecting'
                if path != last_path:
                    mode = path
                    if getattr(args, 'koth_auto', None) or node.p2p_auto:
                        mode = {'direct': 'P2P directo', 'zerotier': 'ZeroTier', 'relay': 'Netplay (relay)'}.get(path, path)
                    if node.p2p_only and path == 'direct':
                        mode = 'IPv6 directo' if ipv6 else 'P2P directo'
                    print(f'connection: {mode}', flush=True)
                    last_path = path
            restarting = restart is not None and restart.previous is not None
            if watch_announce is not None and replay is not None:
                watch_announce.tick('playing' if node.started or restarting else 'waiting')
            if poller is not None:
                poller.status = 'playing' if node.started or restarting else 'waiting'
                guest = None if restarting else poller.take_guest()
                if guest:
                    node.add_expected_peer(2, 1, tuple(guest['addr']), poller.lan_cands(guest))
                    print(f"{guest.get('nick') or 'a guest'} joined the room: connecting ...")
                if poller.lost and not lost_said:
                    lost_said = True
                    print('warning: the server forgot this room (restart?): new guests cannot join it.')
            if room_publisher is not None and node.started:
                room_publisher.close()
                room_publisher = None
            if announcer is not None:
                if discovery_game and node.started:
                    names, pings = node.info()
                    announcer.tick('playing', guest=names[1], ping=pings[1] if pings[1] != 0xFFFFFFFF else None)
                else:
                    announcer.tick('playing' if node.started or restarting else 'waiting')
            if time.time() - info_at >= 0.5:                # nicks + ping for the on-screen display (Online.c)
                info_at = time.time()
                flow.report()
                try:
                    names, pings = node.info()
                    if replay is not None and node.ready():
                        replay.names = tuple(names)
                    if board is not None:
                        board.set_nicks(names)
                    scores = fixture_results.score if fixture_results else koth_scores
                    if trial is not None:
                        scores = trial.display_score()
                    core.set_info(names, pings, scores)
                except Exception:                           # noqa: BLE001 - purely cosmetic, never stop a match for it
                    pass
                try:                                        # the selection this PC locked when the fight started
                    sel_tag = core.sync_get('sel_final_tag')
                    if sel_tag != sel_seen:
                        sel_seen = sel_tag
                        print(f"SEL (frame {sel_tag - 1}): "
                              f"{core_link.format_selection(core.selection('final'))}")
                except Exception:                           # noqa: BLE001 - diagnostics only
                    pass
                if not is_host and node.sel_sync:           # the guest overwrote its selection with the host's
                    try:
                        fw = core.force_info()['writes']
                        if fw != force_seen:
                            print(f"SEL FORCED: the guest overwrote {fw - force_seen} slot field(s) with the "
                                  f"host's selection")
                            force_seen = fw
                    except Exception:                       # noqa: BLE001 - diagnostics only
                        pass
            while seen < len(node.desync_log):             # hash mismatches (host only; also printed with --ignore-desync)
                f, vals = node.desync_log[seen]
                seen += 1
                print(f"hash differs at frame {f}: {vals}  stalls={core.get('stalls')}")
            while soft_seen < len(node.soft_log):          # a PC without player objects (scene change): not a desync
                f, vals = node.soft_log[soft_seen]
                soft_seen += 1
                print(f"scene change at frame {f}: one PC has no fighters at this moment {vals} (keeps going)")
            while tick_seen < len(node.tick_log):          # the game's own tick counter, host vs guest, same net frame
                f, ta, tb, off = node.tick_log[tick_seen]
                tick_seen += 1
                print(f"TICK frame {f}: game counter host={ta} guest={tb} -> offset guest-host = {off:+d}")
            while watch_seen < len(node.watch_events):     # --watch-log: the watched value changed on one of the PCs
                f, ta, tb = node.watch_events[watch_seen]
                watch_seen += 1
                mark = '' if ta == tb else '   <-- DIFFERENT'
                print(f"WATCH frame {f}: host[{describe_watch(ta, watch_code)}] "
                      f"guest[{describe_watch(tb, watch_code)}]{mark}")
            while shift_seen < len(node.shift_log):        # is the mismatch a pure offset between the two PCs?
                f, k = node.shift_log[shift_seen]
                shift_seen += 1
                if k is None:
                    print(f"SHIFT? frame {f}: no offset of -16..+16 explains the mismatch (real divergence)")
                else:
                    print(f"SHIFT frame {f}: host(f{k:+d}) == guest(f) -> host {'BEHIND' if k > 0 else 'AHEAD'} "
                          f"by {abs(k)} tick(s)")
            if desync is not None:
                print(f'DESYNC at frame {desync}: the two games diverged. Stopping.')
                try:
                    print(f"SEL on this PC: {core_link.format_selection(core.selection('final'))}  "
                          f"(compare with the other PC's SEL line: a different selection explains a desync at the "
                          f"first frames)")
                except Exception:                           # noqa: BLE001
                    pass
                return 3
            if closed:
                print(f'the other side left (reason {closed}).')
                return 0
            now = time.time()
            if now - last >= 1.0:
                if session.node.started:
                    h = core.health()
                    rtt = session.node.rtt_ms()
                    fps = (h['frame'] - last_frame) / (now - last)
                    # idle = 1: no fighters right now, the frame counter is paused (scene barrier at work);
                    # seen = 1: the filter has seen the fighters alive, so the scene barrier is armed (new code runs).
                    print(f"frame={h['frame']:7d}  {fps:4.1f}/s  rtt={rtt if rtt is None else round(rtt)}ms  "
                          f"stalls={h['stalls']}  status={h['status']}  abort={h['abort']}  "
                          f"idle={h['idle']} seen={h['live_state'] & 1}  delay={node.delay}")
                    if rtt is not None and node_mod.delay_for_rtt(rtt) > node.delay:
                        need = node_mod.delay_for_rtt(rtt)
                        if need != warned_need:
                            warned_need = need
                            print(f'    (the connection would need delay {need}; you use {node.delay})')
                    last_frame = h['frame']
                    if h['abort']:
                        print('the game gave up waiting for inputs (stall timeout).')
                        return 2
                elif node.p2p_auto or node.koth_auto:
                    print('P2P: ' + node.startup_report(), flush=True)
                else:
                    print('waiting for the other PC ...')
                last = now
            time.sleep(0.001)
    except KeyboardInterrupt:
        pass
    finally:
        presence_stop.set()
        if invite is not None:
            invite.unlink(missing_ok=True)
        if restart is not None:
            restart.close()
        if room_publisher is not None:
            room_publisher.close()
        if board is not None:
            board.close()
        if replay is not None:
            replay.close()
        if server is not None:
            server.close()
        if sym_server is not None:
            sym_server.close()
        if announcer is not None:
            announcer.close()
        if watch_announce is not None:
            watch_announce.close()
        if poller is not None:
            poller.close()                             # deletes the room on the server
        try:
            node.close()
        finally:
            try:
                if core is not None:
                    print_rng_diag(core)
                    core.stop()
                else:
                    # Loading failed after closing the previous PINE connection.
                    try:
                        pine, core = connect(args)
                        core.stop()
                    except (SystemExit, OSError, PineError):
                        pass
            finally:
                if pine is not initial_pine:
                    pine.close()
                _fine_timer(False)
                print('stopped: the game reads the real pads again')
    return 0


def main(argv=None, *, prepare_fixture=None, prepare_restart=None, prepare_watch=None, android_trial=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--symbols', default='temp_build/build/symbols.json')
    ap.add_argument('--pine-slot', type=int, default=28011)
    ap.add_argument('--stop-file', default=None, help='file signal to stop the netplay session')
    ap.add_argument('--parent-stop-file', default=None, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest='cmd', required=True)
    hill = sub.add_parser('hill', help='Rey de la colina con Django y peleas por ZeroTier o Netplay')
    hill.add_argument('--api-url', required=True)
    hill.add_argument('--address', default='0.0.0.0', help='IPv4 de este PC en ZeroTier (obligatoria para conexión directa)')
    hill.add_argument('--game', required=True, choices=('un5', 'un6'))
    hill.add_argument('--state', required=True)
    hill.add_argument('--state-dir', required=True)
    hill.add_argument('--load-slot', type=int, default=9)
    hill.add_argument('--port', type=int, choices=range(1024, 65534), default=47400, metavar='PORT')
    hill.add_argument('--delay', type=int, choices=(0, *range(2, 11)), default=3)
    hill.add_argument('--auto-delay', action='store_true')
    hill.add_argument('--nick', default='')
    hill.add_argument('--transport', choices=('auto', 'zerotier', 'relay'), default='auto')
    hill.add_argument('--personal-code', action='store_true', help='use the tournament registration as the player identity')
    hill.add_argument('--observe', action='store_true', help='watch KOTH without joining the player queue')
    hill.add_argument('--no-spectators', action='store_true', help='disable watching and serving spectators')
    p = sub.add_parser('prepare', help='arm the filter and freeze the game at frame 0 (to save the match state)')
    p.add_argument('--save-slot', type=int, help='ask PCSX2 (PINE) to save the state in this slot')
    p.add_argument('--state-dir', help="PCSX2's save-state folder (Settings > Folders): the tool then checks the file appeared")
    sub.add_parser('stop', help='give the real pads back (unfreezes the game)')
    ld = sub.add_parser('load', help='load the match state (.p2s) into PCSX2 over PINE and wait for the freeze')
    ld.add_argument('--state', required=True, help='the match state file')
    ld.add_argument('--state-dir', required=True, help="PCSX2's save-state folder")
    ld.add_argument('--load-slot', type=int, default=9, help='PCSX2 slot that is OVERWRITTEN with the match state')
    so = sub.add_parser('solo', help='no network: leave the frozen state feeding the game from your own pad (a self test)')
    so.add_argument('--delay', type=int, default=3)
    so.add_argument('--control', choices=('p1', 'p2', 'both'), default='p1')
    env = os.environ.get
    for name in ('host', 'guest', 'watch'):
        q = sub.add_parser(name)
        q.add_argument('--state', help='the match state file (both PCs: identical bytes); makes the session id')
        q.add_argument('--delay', type=int, default=0,
                       help='initial input delay in frames (33 ms each), 0 = automatic')
        if name != 'watch':
            q.add_argument('--tournament-fixture', type=int, nargs=2, metavar=('EVENT', 'FIXTURE'))
            q.add_argument('--fixture-game', choices=('un5', 'un6'))
            q.add_argument('--round-robin', action='store_true')
            q.add_argument('--auto-delay', action='store_true',
                           help='measure peer RTT before play, using --delay as the compatible fallback')
        q.add_argument('--nick', default='', help='your name on the screen (up to 15 characters, ASCII)')
        q.add_argument('--session-epoch', default='0', help='unique match identity shared by both PCs')
        q.add_argument('--state-dir', default=None, help="PCSX2's save-state folder (needed with --load-slot)")
        q.add_argument('--load-slot', type=int, default=None,
                       help='load --state into this PCSX2 slot (OVERWRITTEN) and start from it, automatically')
        q.add_argument('--hash-mask', default=env('NP_HASH_MASK', ''),
                       help='1 position, 2 0x68..0x80, 4 life/chakra, 8 timers, 16 RNG, 32 extra range')
        q.add_argument('--rng-addr', default=env('NP_RNG_ADDR', ''), help='RAM address of the RNG word (0x...)')
        q.add_argument('--rng-resync', action='store_true', default=bool(env('NP_RNG_RESYNC')),
                       help='old flag: both PCs write the same value into the RNG at every scene start')
        q.add_argument('--rng-mode', choices=('0', '1', '2'), default=env('NP_RNG_MODE', '2'),
                       help='RNG sync: 0 off, 1 reseed at scene entry, 2 (default) = 1 + at every frame')
        q.add_argument('--rng-site', choices=('0', '1'), default=env('NP_RNG_SITE', '1'),
                       help='1 (default): one private rand stream per call site (cosmetic callers cannot shift the '
                            'logic); 0: the old single shared stream. The SAME on both PCs')
        q.add_argument('--no-force-sel', action='store_true',
                       help='do not make the guest follow the host selection (characters / skins / colours / map)')
        q.add_argument('--sync-seed', default=env('NP_SYNC_SEED', ''),
                       help='seed of the RNG sync (default: derived from the match state tag; the SAME on both PCs)')
        q.add_argument('--sync-hash', choices=tuple(SYNC_HASH_BITS), default=env('NP_SYNC_HASH', 'sel'),
                       help='extra state-hash terms: sel = menu selection (default), seq = rand call sequence, both')
        q.add_argument('--cos-range', action='append', default=None, metavar='A:B',
                       help='return-address range of a function whose rand calls are cosmetic (repeatable, up to 8)')
        q.add_argument('--rng-addr2', action='append', default=None, metavar='ADDR',
                       help='extra 64-bit LCG state to reseed (repeatable, up to 3; same format as 0x412B90)')
        q.add_argument('--hash-range', default=env('NP_HASH_RANGE', ''), help='START:END of extra RAM to hash (<= 64 KB)')
        q.add_argument('--watch', default=env('NP_WATCH', ''),
                       help='RAM word shown in the TICK lines (both PCs); or a code: 9 = action/arg/timer, '
                            '10 = flow state/action/arg/players')
        q.add_argument('--watch-log', action='store_true', default=bool(env('NP_WATCH_LOG')),
                       help='print a WATCH line every time the watched value changes (use with --watch 10)')
        q.add_argument('--tick-barrier', action='store_true', default=bool(env('NP_TICK_BARRIER')),
                       help='experimental: park the PC whose game tick is ahead, up to 150 ms (off by default)')
        q.add_argument('--server', default=env('NP_SERVER', ''), metavar='HOST[:PORT]',
                       help='online mode: UN5 server (relay_server.py) for rooms, files and relay; no VPN / port forward')
        q.add_argument('--api-url', default=env('NP_API_URL', ''), metavar='URL',
                       help='HTTP(S) address of the server API (e.g. https://un5netplay.duckdns.org); '
                            'default: http://--server. UDP (relay) always uses --server')
        q.add_argument('--ipv6', action='store_true', help='private IPv6 UDP invitation')
        q.add_argument('--private-test', help='private two-player UDP test code')
        p2p_modes = q.add_mutually_exclusive_group()
        p2p_modes.add_argument('--p2p-auto', action='store_true', help='public P2P room with relay fallback')
        p2p_modes.add_argument('--p2p-only', action='store_true', help='direct UDP only, without relay fallback')
        q.add_argument('--relay-only', action='store_true', help='send game packets only through the principal relay')
        q.add_argument('--koth-auto', metavar='ZT_IP', help=argparse.SUPPRESS)
        q.add_argument('--koth-relay', action='store_true', help=argparse.SUPPRESS)
        q.add_argument('--fixture-transport', choices=('direct-only', 'zerotier', 'relay'),
                       default='direct-only', help=argparse.SUPPRESS)
        q.add_argument('--zerotier', action='store_true', help='use casual ZeroTier score reporting with direct UDP')
        q.add_argument('--bind-address', default='0.0.0.0', help='local IPv4 for direct UDP connections')
        q.add_argument('--spectator-port', type=int, default=0, help='TCP port for read-only spectators (0 = off)')
        if name == 'watch':
            q.add_argument('--follow-pvp', action='store_true', help='reconnect when the host restarts the PvP match')
            q.add_argument('--preloaded-state', action='store_true', help=argparse.SUPPRESS)
        if name != 'watch':
            q.add_argument('--pvp-spectators', choices=('un5', 'un6'), help='enable PvP spectators')
            q.add_argument('--pvp-spectator-address', default='', help='configured ZeroTier IPv4 for PvP viewers')
            q.add_argument('--nat-pmp', action='store_true', help='temporary UDP 47400 mapping for P2P')
        if name == 'host':
            q.add_argument('--expect-guest-ip', default='', help=argparse.SUPPRESS)
            q.add_argument('--room-file', default=None, help=argparse.SUPPRESS)
            q.add_argument('--no-share-state', action='store_true',
                           help='do not serve the match state file and symbols.json to guests (TCP)')
            q.add_argument('--port', type=int, default=47400, help='UDP port to listen on')
            q.add_argument('--no-announce', action='store_true',
                           help='do not show this room in the room list of other players')
            q.add_argument('--announce-zerotier', choices=('un5', 'un6'), help=argparse.SUPPRESS)
            q.add_argument('--share-zerotier-state', action='store_true', help=argparse.SUPPRESS)
            q.add_argument('--ignore-desync', action='store_true',
                           help='debug: print hash mismatches but keep the match running')
        else:
            q.add_argument('--connect', default='', metavar='HOST_IP:PORT', help='LAN / VPN: the host address')
            q.add_argument('--room', default='', help='online: id of the room to join (with --server)')
            q.add_argument('--fetch-state', action='store_true',
                           help='download the host match state and symbols.json when they differ from yours')
            q.add_argument('--bind-port', type=int, default=0, help='local UDP port (0 = any)')
    args = ap.parse_args(argv)
    args.android_trial = android_trial
    if args.cmd == 'hill':
        import hill as hill_mode
        return hill_mode.command(args)
    if args.cmd == 'watch':
        from spectator import cmd_watch
        return cmd_watch(args, prepare_watch) if prepare_watch is not None else cmd_watch(args)
    if args.cmd == 'prepare':
        return cmd_prepare(args)
    if args.cmd == 'solo':
        return cmd_solo(args)
    if args.cmd == 'stop':
        return cmd_stop(args)
    if args.cmd == 'load':
        return cmd_load(args)
    can_reload = prepare_fixture is not None or args.load_slot is not None
    if args.round_robin and (not args.tournament_fixture or not can_reload):
        ap.error('--round-robin requiere un cruce y carga automática del estado.')
    if args.tournament_fixture and can_reload:
        return run_tournament(args, prepare_fixture)
    if prepare_restart is not None:
        return cmd_play(args, args.cmd == 'host', prepare_restart=prepare_restart)
    return cmd_play(args, args.cmd == 'host')


if __name__ == '__main__':
    sys.exit(main())
