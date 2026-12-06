"""Two-player consent and the launcher controls for a PvP state reload."""
from contextlib import contextmanager
import json
from pathlib import Path
import secrets
import struct
import threading
import time

MAGIC = b'RST1'
PACKET = struct.Struct('<4sIBB16s')
PROBE, REQUEST, ACCEPT, REJECT, COMMIT = range(5)
EMPTY = bytes(16)
REQUEST_SECONDS = 30
RECONNECT_SECONDS = 110
MESSAGES = {
    'incoming': 'Tu rival quiere reiniciar la partida.',
    'outgoing': 'Esperando confirmación del rival.',
    'accepted': 'Reinicio aceptado. Esperando al rival.',
    'reloading': 'Recargando el estado inicial…',
    'rejected': 'El rival rechazó el reinicio.',
    'expired': 'La solicitud de reinicio venció.',
    'restarted': 'Partida reiniciada.',
}


def paths(stop_file):
    base = Path(stop_file)
    return base.with_suffix('.restart-status.json'), base.with_suffix('.restart-command.json')


def read(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def command(stop_file, action, status):
    from appdata import write_json

    write_json(paths(stop_file)[1], {'action': action, 'id': status['id']}, private=True)


class Restart:
    def __init__(self, stop_file, node):
        self.status_file, self.command_file = paths(stop_file)
        self.node = node
        self.idle_id = secrets.token_bytes(16)
        self.pending = EMPTY
        self.phase = 'unavailable'
        self.detail = ''
        self.published = None
        self.deadline = 0
        self.peer_until = 0
        self.next_tick = 0
        self.previous = None
        self.transition = None
        self.resolved = {}
        self.command_file.unlink(missing_ok=True)
        node.restart = self

    def close(self):
        for path in (self.status_file, self.command_file):
            path.unlink(missing_ok=True)

    def control_id(self):
        return (self.pending if self.pending != EMPTY else self.idle_id).hex()

    def publish(self):
        status = {'phase': self.phase, 'id': self.control_id(), 'detail': self.detail}
        if status != self.published:
            from appdata import write_json

            write_json(self.status_file, status, private=True)
            self.published = status
            print('PVP_RESTART_STATE ' + json.dumps(status), flush=True)
            print('PVP_RESTART ' + self.phase, flush=True)

    def send(self, kind, nonce=EMPTY, session=None):
        node = self.node
        for peer in node.peers.values():
            if peer.hello or session is not None:
                node._tx(peer, PACKET.pack(MAGIC, node.session if session is None else session,
                                           node.member, kind, nonce))

    def clear(self, detail='', reply=None):
        if reply is not None:
            self.resolved[self.pending] = (reply, time.monotonic() + 2 * REQUEST_SECONDS)
        self.pending = EMPTY
        self.idle_id = secrets.token_bytes(16)
        self.phase = 'ready' if self.peer_until > time.monotonic() else 'unavailable'
        self.detail = detail

    def receive(self, data, addr, via_relay):
        if len(data) != PACKET.size:
            return
        _, session, member, kind, nonce = PACKET.unpack(data)
        node = self.node
        peer = node.peers.get(member)
        if (session != node.session or not node.started or not peer or not peer.confirmed
                or (not via_relay and addr != peer.addr)):
            return
        now = time.monotonic()
        if kind == PROBE:
            self.peer_until = now + 3
            return
        if self.transition is not None or nonce == EMPTY:
            return
        if kind == REQUEST:
            if nonce in self.resolved:
                reply, _ = self.resolved[nonce]
                self.send(reply, nonce)
            elif self.phase in ('ready', 'unavailable') or (self.phase == 'outgoing' and not node.is_host):
                self.pending, self.phase, self.deadline = nonce, 'incoming', now + REQUEST_SECONDS
                self.detail = ''
            return
        if nonce != self.pending or now >= self.deadline:
            return
        if self.phase == 'outgoing' and kind == REJECT:
            self.clear('rejected')
        elif self.phase == 'outgoing' and kind == ACCEPT:
            self.send(COMMIT, nonce)
            self.transition = (node.session, nonce, True)
        elif self.phase == 'accepted' and kind == COMMIT:
            self.transition = (node.session, nonce, False)

    @contextmanager
    def keep_route(self):
        """Keep NAT/relay state and retry the commit while PINE is loading."""
        done = threading.Event()
        session, nonce, initiator = self.transition

        def pulse():
            while not done.is_set():
                self.node._keepalive()
                if initiator:
                    self.send(COMMIT, nonce, session)
                done.wait(0.2)

        worker = threading.Thread(target=pulse, daemon=True)
        worker.start()
        try:
            yield nonce
        finally:
            done.set()
            worker.join()

    def attach(self, node):
        self.node = node
        node.restart = self
        self.previous, self.transition = self.transition, None
        self.peer_until = 0
        self.deadline = time.monotonic() + RECONNECT_SECONDS
        self.next_tick = 0

    def step(self):
        now = time.monotonic()
        if self.transition is not None:
            self.phase = 'reloading'
            self.publish()
            return 'reload'
        if now < self.next_tick:
            return None
        self.next_tick = now + 0.2
        self.resolved = {nonce: value for nonce, value in self.resolved.items() if value[1] > now}
        if self.previous:
            if self.node.started:
                self.previous = None
                self.clear('restarted')
            elif now >= self.deadline:
                return 'timeout'
            else:
                session, nonce, initiator = self.previous
                if initiator:
                    self.send(COMMIT, nonce, session)
                return None
        if self.pending != EMPTY and now >= self.deadline:
            self.clear('expired', REJECT if self.phase in ('incoming', 'accepted') else None)
        if self.phase in ('ready', 'unavailable'):
            self.phase = 'ready' if self.node.started and self.peer_until > now else 'unavailable'
        if self.node.started:
            self.send(PROBE)
        if self.command_file.exists():
            action = read(self.command_file)
            self.command_file.unlink(missing_ok=True)
            if action.get('id') == self.control_id():
                if self.phase == 'ready' and action.get('action') == 'request':
                    self.pending = secrets.token_bytes(16)
                    self.phase, self.detail, self.deadline = 'outgoing', '', now + REQUEST_SECONDS
                elif self.phase == 'incoming' and action.get('action') == 'accept':
                    self.phase = 'accepted'
                    self.deadline = now + REQUEST_SECONDS
                elif self.phase == 'incoming' and action.get('action') == 'reject':
                    self.send(REJECT, self.pending)
                    self.clear(reply=REJECT)
        if self.phase == 'outgoing':
            self.send(REQUEST, self.pending)
        elif self.phase == 'accepted':
            self.send(ACCEPT, self.pending)
        self.publish()
        return None
