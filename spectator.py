"""Read-only replay stream, isolated from the players' UDP lockstep.

The host only enqueues immutable records. TCP accept/send, slow readers and
history retention run in background threads and never enter Node.peers.
"""
from __future__ import annotations

import hmac
import json
import ipaddress
from pathlib import Path
import re
import queue
import socket
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor

FRAME = struct.Struct('<I24sI24sI14I')
MAX_HISTORY = 64 * 1024 * 1024
MAX_VIEWERS = 16
SELECTION_EVENT = 0x80000000
NAMES_EVENT = 0x40000000


def read_exact(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size-len(data))
        if not chunk:
            raise EOFError('La transmisión del combate terminó.')
        data.extend(chunk)
    return bytes(data)


def read_json(sock):
    size = struct.unpack('<I', read_exact(sock, 4))[0]
    if size > 2048:
        raise ValueError('Cabecera de espectador demasiado grande.')
    return json.loads(read_exact(sock, size))


def send_json(sock, data):
    payload = json.dumps(data).encode()
    sock.sendall(struct.pack('<I', len(payload)) + payload)


class ReplayServer:
    def __init__(self, port, key, tag, symbols, delay, bind='0.0.0.0', *, pvp=None):
        self.key, self.tag, self.symbols, self.delay = key, tag, symbols, delay
        self.pvp = pvp
        self.names = None
        self.pending = queue.Queue(maxsize=4096)
        self.history = []
        self.cursor = 0
        self.last_selection, self.last_event = None, 0.0
        self.done = threading.Event()
        self.changed = threading.Condition()
        self.viewers = threading.BoundedSemaphore(MAX_VIEWERS)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.sock.bind((bind, port))
            self.sock.listen(MAX_VIEWERS)
            self.sock.settimeout(0.2)
        except BaseException:
            self.sock.close()
            raise
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._archive, daemon=True).start()
        threading.Thread(target=self._accept, daemon=True).start()

    def capture(self, node):
        """Bounded, no socket operations or waiting on spectators in the game loop."""
        if self.done.is_set():
            return
        end = min(node.need[0], node.need[1], node.cap_next)
        # Limit work even after a long pause; Node normally advances 1 frame.
        if end-self.cursor > 128:
            self.done.set()
            return
        selection = tuple(node.sel_words or [0]*14)
        now = time.monotonic()
        if selection != self.last_selection or now-self.last_event >= 1:
            # Selection/heartbeat events also travel while the game's logical
            # frame counter is paused in menus and scene transitions.
            record = FRAME.pack(SELECTION_EVENT | self.cursor, bytes(24), 0, bytes(24), 0, *selection)
            if not self._enqueue(record):
                return
            self.last_selection, self.last_event = selection, now
        for frame in range(self.cursor, end):
            a, b = node.known[0].get(frame), node.known[1].get(frame)
            if a is None or b is None:
                self.done.set()
                return
            record = FRAME.pack(frame, a[0], a[1], b[0], b[1], *selection)
            if not self._enqueue(record):
                return
            self.cursor = frame+1

    def _enqueue(self, record):
        try:
            self.pending.put_nowait(record)
            return True
        except queue.Full:
            self.done.set()  # Disable viewing rather than slow down the fight.
            return False

    def _archive(self):
        while not self.done.is_set():
            try:
                record = self.pending.get(timeout=0.2)
            except queue.Empty:
                continue
            with self.changed:
                if len(self.history)*FRAME.size >= MAX_HISTORY:
                    self.done.set()
                else:
                    self.history.append(record)
                self.changed.notify_all()

    def _accept(self):
        while not self.done.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            if not self.viewers.acquire(blocking=False):
                conn.close()
                continue
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        try:
            conn.settimeout(2)
            hello = read_json(conn)
            if isinstance(hello, dict) and hello.get('action') == 'pvp-spectator':
                if self.pvp is not None and hello.get('room') == self.pvp['room'] and hello.get('tag') == self.tag:
                    send_json(conn, {'code': f"{self.pvp['game']}-{self.tag}-{self.key}"})
                return
            if (not isinstance(hello, dict) or not isinstance(hello.get('key'), str)
                    or not hmac.compare_digest(hello['key'], self.key)
                    or hello.get('tag') != self.tag or hello.get('symbols') != self.symbols):
                return
            send_json(conn, {'version': 1, 'tag': self.tag, 'symbols': self.symbols, 'delay': self.delay})
            index = 0
            last_names = None
            while not self.done.is_set():
                names = self.names
                if hello.get('player_names') is True and names is not None and names != last_names:
                    p1, p2 = (name.encode('ascii', 'replace')[:15] for name in names)
                    conn.sendall(FRAME.pack(NAMES_EVENT, p1, 0, p2, 0, *([0] * 14)))
                    last_names = names
                with self.changed:
                    # Condition.wait releases the lock while an idle viewer waits.
                    if index >= len(self.history):
                        self.changed.wait(timeout=0.2)
                        continue
                    records = self.history[index:index+32]
                conn.sendall(b''.join(records))
                index += len(records)
        except (OSError, EOFError, ValueError, TypeError):
            pass
        finally:
            conn.close()
            self.viewers.release()

    def close(self):
        self.done.set()
        self.sock.close()
        with self.changed:
            self.changed.notify_all()


class ReplayClient:
    def __init__(self, address, key, tag, symbols, delay):
        self.records = queue.Queue(maxsize=256)
        self.done = threading.Event()
        self.error = None
        self.names = None
        self.idle_timeout = 15 if delay else 120
        self.sock = socket.create_connection(address, timeout=3)
        try:
            send_json(self.sock, {'key': key, 'tag': tag, 'symbols': symbols, 'player_names': True})
            hello = read_json(self.sock)
            if (not isinstance(hello, dict) or hello.get('version') != 1 or hello.get('tag') != tag
                    or hello.get('symbols') != symbols or type(hello.get('delay')) is not int
                    or not 0 <= hello['delay'] <= 10 or (delay and hello['delay'] != delay)):
                raise ValueError('La transmisión usa otro juego, estado o delay.')
            self.sock.settimeout(1)
        except BaseException:
            self.sock.close()
            raise
        threading.Thread(target=self._receive, daemon=True).start()

    def _receive(self):
        try:
            # Preserve partially received frames across socket timeouts.
            data = bytearray()
            last = time.monotonic()
            while not self.done.is_set():
                try:
                    chunk = self.sock.recv(FRAME.size-len(data))
                except socket.timeout:
                    if time.monotonic()-last > self.idle_timeout:
                        raise EOFError('El host dejó de transmitir.')
                    continue
                if not chunk:
                    raise EOFError('El host cerró la transmisión.')
                last = time.monotonic()
                data.extend(chunk)
                if len(data) == FRAME.size:
                    record = FRAME.unpack(data)
                    data.clear()
                    if record[0] == NAMES_EVENT:
                        from node import clean_nick
                        names = (record[index].split(b'\0', 1)[0].decode('ascii', 'replace') for index in (1, 3))
                        self.names = tuple(clean_nick(name) for name in names)
                        continue
                    while not self.done.is_set():
                        try:
                            self.records.put(record, timeout=0.2)
                            break
                        except queue.Full:
                            continue
        except (OSError, EOFError, ValueError) as error:
            if not self.done.is_set():
                self.error = str(error)

    def close(self):
        self.done.set()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


class ReplayPlayer:
    """Feed both pad slots from the stream; local captured inputs are never read."""
    def __init__(self, core, records):
        self.core, self.records = core, records
        self.next = 0
        self.pending = None

    def step(self):
        # Only feed the frame the game is waiting for, to keep selections timed
        # and avoid overwriting PCSX2's 128-entry input rings during catch-up.
        if self.pending is None:
            try:
                self.pending = self.records.get_nowait()
            except queue.Empty:
                return False
        frame, raw0, aux0, raw1, aux1, *selection = self.pending
        current = self.core.get('frame')
        if frame & SELECTION_EVENT:
            if (frame & ~SELECTION_EVENT) > current:
                return False
            if selection[0]:
                self.core.follow_selection(selection)
            self.pending = None
            return True
        if current <= frame:
            return False
        if frame != self.next:
            raise ValueError('La transmisión perdió el orden de los frames.')
        if selection[0]:
            self.core.follow_selection(selection)
        self.core.publish(0, {frame: (raw0, aux0)})
        self.core.publish(1, {frame: (raw1, aux1)})
        self.next += 1
        self.pending = None
        return True


def connect_best_source(sources, key, tag, symbols, delay):
    """Measure authenticated TCP setup concurrently, outside either player's loop.

    Keep the fastest connection; closing unused probes never enters UDP lockstep.
    Sources offer the same round and complete input history, not live video.
    """
    def probe(source):
        start = time.monotonic()
        try:
            client = ReplayClient((source['address'], int(source['port'])), key, tag, symbols, delay)
            return time.monotonic()-start, client, source
        except (OSError, EOFError, ValueError):
            return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(probe, sources[:2]))
    results = sorted((r for r in results if r is not None), key=lambda r: r[0])
    if not results:
        raise OSError('No se pudo abrir ninguna transmisión de la pareja.')
    for _, client, _ in results[1:]:
        client.close()
    return results[0]


PVP_PORT = 47401


def invitation_path(stop_file):
    return Path(stop_file).with_suffix('.spectator.json')


def save_pvp_invite(path, game, tag, key):
    from appdata import write_json
    write_json(path, {'code': f'{game}-{tag}-{key}'}, private=True)


def read_pvp_invite(path):
    with path.open(encoding='utf-8') as file:
        return json.load(file)['code']


def parse_pvp_invitation(address, invitation):
    try:
        host = ipaddress.IPv4Address(address.strip())
        if host.is_unspecified or host.is_loopback or host.is_multicast:
            raise ValueError
    except ValueError:
        raise ValueError('Introduce una IPv4 del anfitrión accesible desde tu red.') from None
    match = re.fullmatch(r'(un[56])-([0-9a-f]{16})-([0-9a-f]{32})', invitation.strip().lower())
    if not match:
        raise ValueError('El código de espectador no es válido.')
    game, tag, key = match.groups()
    return f'{host}:{PVP_PORT}', game, tag, key


def zerotier_sources(room_id, tag, address):
    from rooms import RoomListener, uses_interface

    listener = RoomListener(zerotier_address=address)
    try:
        deadline = time.monotonic() + 1.2
        while not listener.error:
            hosts = [room['ip'] for room in listener.poll()
                     if room.get('spectator_room') == room_id and room['tag'] == tag
                     and room['port'] == PVP_PORT and room['ip'] != address
                     and uses_interface(room['ip'], address)]
            if hosts or time.monotonic() >= deadline:
                return hosts
            time.sleep(0.1)
        return []
    finally:
        listener.close()


def selected_pvp_room(room, *, direct, api=None, zerotier_address=""):
    """Resolve a listed PvP room without occupying a player slot."""
    room_id = '' if direct else room['id']
    if not direct:
        from netlink import DEFAULT_API_URL, is_quic_room, quic_room_api
        if is_quic_room(room):
            api = quic_room_api(DEFAULT_API_URL)
    details = room if direct else api.get_room(room_id)
    tag = details['tag']
    if direct:
        addresses = [room['ip']]
    else:
        from rooms import uses_interface

        host = details.get('host') or {}
        guest = details.get('guest') or {}
        public = [host.get('addr') or details.get('addr'), guest.get('addr')]
        local = [*(host.get('lan') or []), *(guest.get('lan') or [])]
        addresses = [entry[0] for entry in [*local, *public]
                     if isinstance(entry, (list, tuple)) and entry and isinstance(entry[0], str)]
        ip = details.get('ip') or room.get('ip')
        if isinstance(ip, str):
            addresses.append(ip)
        if zerotier_address:
            addresses.sort(key=lambda addr: not uses_interface(addr, zerotier_address))
            addresses = zerotier_sources(room_id, tag, zerotier_address) + addresses
    for address in dict.fromkeys(addresses):
        try:
            with socket.create_connection((str(ipaddress.IPv4Address(address)), PVP_PORT), timeout=1.5) as conn:
                send_json(conn, {'action': 'pvp-spectator', 'room': room_id, 'tag': tag})
                response = read_json(conn)
            endpoint, game, state, key = parse_pvp_invitation(address, response['code'])
            if state == tag and details.get('game', game) == game:
                return endpoint, game, state, key
        except (OSError, ValueError, EOFError, KeyError, TypeError):
            continue
    raise ValueError('No se pudo abrir la transmisión de esta sala. El anfitrión debe permitir espectadores y tener el TCP 47401 accesible.')


def cmd_watch(args, prepare=None):
    from netplay import stop_requested
    while not stop_requested(args):
        if prepare is not None and not prepare():
            return 1
        result = watch_once(args)
        if result != 2 or not getattr(args, 'follow_pvp', False):
            return result
        print('Espectador: esperando una nueva transmisión del anfitrión…', flush=True)
    return 0


def watch_once(args):
    from hill import file_tag
    from netplay import apply_config, connect, load_match_state, stop_requested
    import os

    key = os.environ.get('UN5_SPECTATOR_KEY', '')
    if not key:
        print('Falta la autorización de espectador.', flush=True)
        return 1
    if not getattr(args, 'preloaded_state', False) and not load_match_state(args):
        return 1
    pine, core = connect(args)
    client = None
    try:
        if not core.frozen():
            raise ValueError('El save state del espectador no está congelado.')
        tag = file_tag(args.state)
        apply_config(args, core, tag)
        symbol_tag = file_tag(args.symbols)
        ip, _, port = args.connect.rpartition(':')
        sources = json.loads(os.environ.get('UN5_SPECTATOR_SOURCES', '[]'))
        if not sources:
            sources = [{'address': ip, 'port': int(port), 'name': 'P1'}]
        # The host may still be loading its state when Django announces ready.
        deadline = time.monotonic()+45
        while not stop_requested(args):
            try:
                latency, client, selected = connect_best_source(sources, key, tag, symbol_tag, args.delay)
                print(f"Espectador: fuente {selected.get('name', selected['address'])} "
                      f"({selected['address']}:{selected['port']}), respuesta TCP {latency*1000:.0f} ms.", flush=True)
                break
            except (OSError, EOFError):
                if time.monotonic() >= deadline:
                    raise OSError('No se pudo abrir la transmisión de ningún jugador.') from None
                time.sleep(0.2)
        if client is None:
            return 0
        print('ESPECTADOR: reproduciendo desde el inicio. Tu mando no participa en el combate.', flush=True)
        player = ReplayPlayer(core, client.records)
        last_progress = time.monotonic()
        shown_names = None
        # Keep HOLD=1: missing spectator data may freeze this PC indefinitely,
        # but cannot abort the match or send anything to its UDP participants.
        while not stop_requested(args):
            if client.names is not None and client.names != shown_names:
                from core_link import PING_UNKNOWN
                shown_names = client.names
                core.set_info(shown_names, (PING_UNKNOWN, PING_UNKNOWN))
            if player.step():
                last_progress = time.monotonic()
            if client.error and client.records.empty() and (player.pending is None or time.monotonic()-last_progress > 2):
                print(f'Espectador: {client.error}', flush=True)
                return 2 if getattr(args, 'follow_pvp', False) else 1
            time.sleep(0.001)
        return 0
    except (OSError, EOFError, ValueError) as error:
        print(f'Espectador: {error}', flush=True)
        return 1
    finally:
        if client:
            client.close()
        try:
            core.put('hold', 0)
            core.stop()
        finally:
            pine.close()
