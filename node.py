"""Star-topology lockstep node: one host (member 1) and any number of guests.

The node talks to the game through a `core` object with three methods (see core_link.py for the PCSX2/PINE one,
FakeCore in test_loopback.py for tests):

    core.captured(first, limit)  -> {frame: (raw8, aux)}   this PC's pad captured by the game, contiguous from `first`
    core.publish(slot, frames)   -> None                   commit {frame: (raw8, aux)} for `slot` into the game
    core.hashes(first, limit)    -> {frame: int}           per-frame state hashes of this PC, contiguous from `first`

The game side (in-game hook) must STALL a frame until all slots' inputs for it were published.
Input delay: a pad captured at game frame f is used at frame f + delay on every PC; frames 0..delay-1 are neutral.

Host-authoritative selection: the host sends the selection it sees in the menus (SELX datagram, same socket and same
path as the game data) and the guest hands it to core.follow_selection(). A core without those methods (FakeCore) just
ignores it. Every SELX carries a sequence number (grows only when the selection changes): the guest drops packets
older than the newest one it applied, so a delayed / reordered datagram can never bring back an old selection.

Tick barrier (--tick-barrier, OFF by default): compares the game counters of both players on the same network frame and
parks the PC that is ahead for a short time. It is experimental; the lockstep is deterministic without it.
"""
import os
import random
import select
import socket
import struct
import time
import zlib

import netlink
import wire

NEUTRAL = (wire.IDLE_PAD, 0)

# State hash of netpad (np_state_hash) when BOTH player objects are missing (np_player() returns 0 for each):
# fnv(fnv(2166136261, 0xFFFFFFFF), 0xFFFFFFFF). A PC reporting it is between scenes (fight over / loading), so a
# mismatch against it is a scene change, not a divergence of the fight state.
NULL_STATE_HASH = 1823345245

# Optional casual score exchange. Older peers ignore these datagrams.
SCORE_REQUEST = struct.Struct('<4sI16s')
SCORE_REPLY = struct.Struct('<4sI16s16sI')

SEL_MAGIC = b'SELX'                  # host -> guest: the host's menu selection (NpSel, 14 words)
SEL_FMT = '<4sBII14I'                # magic | member | session crc | seq | 14 words
SEL_LEN = struct.calcsize(SEL_FMT)

TICK_HOLD_MAX = 0.15                 # seconds a tick-barrier hold (hold = 2) may last


FRAME_MS = 1000.0 / 30.0        # Ultimate Ninja 5 runs its fight logic at 30 frames per second (measured)


def delay_for_rtt(rtt_ms, frame_ms=FRAME_MS, margin=int(os.environ.get('UN5_DELAY_MARGIN', '0'))):  # UN5_PATCH_DELAY
    """Input delay in frames that hides half the round trip: one frame costs 33 ms here, so a 100 ms RTT needs 3."""
    import math
    return max(1, int(math.ceil(rtt_ms / 2.0 / frame_ms)) + margin)


def clean_nick(value, limit=15):
    """A nick that is safe to draw with the game's font: printable ASCII, no '<' or '>' (they start font tags)."""
    if isinstance(value, (bytes, bytearray)):
        value = bytes(value).split(b'\0')[0].decode('ascii', 'replace')
    value = str(value or '')
    out = ''.join(ch if 32 <= ord(ch) <= 126 and ch not in '<>' else '?' for ch in value).strip()
    return out[:limit]


def now_ms():
    return int(time.perf_counter() * 1000) & 0xFFFFFFFF


class Peer:
    def __init__(self, member, slot, addr):
        self.member, self.slot, self.addr = member, slot, addr
        self.ack = [0] * wire.SLOTS          # per slot: next frame this peer still needs
        self.hello = False
        self.name = ''                       # the nick it announced in its HELLO
        self.confirmed = False               # we got a DATA from it: it knows we are here
        self.last_t = 0                      # newest clock value received from this peer
        self.last_rx = 0                     # when (our clock) we received it
        self.frame = None                    # last capture frontier announced by this peer
        self.rtt = None
        self.hash_ack = 0                    # next hash frame this peer wants from us
        self.last_tx = 0
        self.seq = 0
        self.cands = []                      # online: extra addresses to try while punching (LAN addresses)
        self.strict = False                  # online: only accept direct packets from the expected IPs
        self.direct_rx = 0.0                 # when a packet last arrived straight from this peer
        self.relay_rx = 0.0                  # when a packet last arrived through the relay
        self.last_probe = 0.0                # when we last tried the direct path while on the relay
        self.t0 = time.perf_counter()        # when we started trying to reach this peer


# Public P2P and KOTH use the principal room for rendezvous and keeps its relay available.
# Confirm a round trip using probes or the timestamp echoed by a direct-only client.
ROUTE_PACKET = struct.Struct('<4sI12s')


class AutoRoute:
    def __init__(self, peer, local_zt):
        self.direct = [peer.addr]
        self.zt = []
        for addr in peer.cands:
            if netlink.via_zerotier(local_zt, addr):
                self.zt.append(addr)
            elif addr not in self.direct:
                self.direct.append(addr)
        # Retain the public IP in the allowlist after switching to a VPN address.
        if peer.addr not in peer.cands:
            peer.cands.append(peer.addr)
        self.target = None
        self.direct_received = 0
        self.hello_times = {}
        self.next_direct_hello = 0
        self.compatible = False
        self.probes_sent = self.probes_received = self.replies = 0
        self.relay_sent = self.relay_received = 0
        self.pending = {}
        self.next_probe = self.next_reflexive = 0
        self.last_reply = 0
        self.relay_at = peer.t0 + 5

    def offer_hello(self, node, peer, packet, stamp):
        # Older P2P peers only understand wire.HELLO. Reply to a validated
        # direct greeting at its observed source port, even after relay timeout.
        if self.target or peer.relay_rx:
            return False
        now = time.perf_counter()
        # Two automatic KOTH clients can both be waiting for a greeting
        # if only the probe format is blocked. Initiate HELLO before fallback.
        if not peer.direct_rx:
            if not node.koth_auto or now - peer.t0 < 1 or now >= self.relay_at:
                return False
        elif now - peer.direct_rx >= 2:
            return False
        # Leave distinct HELLO timestamps for relay attempts, so a relay
        # echo cannot be mistaken for a successful direct round trip.
        if now >= self.relay_at and now < self.next_direct_hello:
            return False
        self.next_direct_hello = now + .25
        self.hello_times = {t: info for t, info in self.hello_times.items() if now - info[1] < 2}
        if node._sendto(packet, peer.addr):
            self.hello_times[stamp] = (peer.addr, now)
        return True

    def direct_packet(self, message, addr, now):
        self.direct_received += 1
        if message['kind'] not in (wire.HELLO, wire.DATA):
            return
        if self.compatible and addr == self.target:
            self.last_reply = now
        elif not self.target:
            reply = self.hello_times.pop(message['echo'], None)
            if reply and reply[0] == addr and now - reply[1] < 2:
                self.target = addr
                self.last_reply = now
                self.compatible = True
                self.hello_times.clear()

    def tick(self, node, peer):
        now = time.perf_counter()
        if self.target and now - self.last_reply >= 2:
            self.pending.clear()
            self.compatible = False
            self.target = None
            self.relay_at = now
            self.next_probe = now
        if self.compatible or now < self.next_probe:
            return
        self.next_probe = now + (.5 if self.target else 1 if now >= self.relay_at else .2)
        self.pending = {key: item for key, item in self.pending.items() if now - item[1] < 2}
        if self.target:
            addresses = [self.target]
        else:
            addresses = self.direct + (self.zt if now - peer.t0 >= 3 else [])
        for addr in addresses:
            self.probe(node, addr, now)

    def probe(self, node, addr, now):
        nonce = os.urandom(12)
        if node._sendto(ROUTE_PACKET.pack(b'KHP1', node.session, nonce), addr):
            self.pending[nonce] = (addr[0], now)
            self.probes_sent += 1

    def receive(self, node, peer, data, addr):
        if len(data) != ROUTE_PACKET.size:
            return
        if not node._known_ip(peer, addr):
            node.startup_unexpected_ip = True
            return
        kind, session, nonce = ROUTE_PACKET.unpack(data)
        if session != node.session:
            node.startup_mismatched_session = True
            return
        if kind == b'KHP1':
            self.probes_received += 1
            node._sendto(ROUTE_PACKET.pack(b'KHA1', session, nonce), addr)
            # A NAT may send from a different port than the one seen by the room.
            # Confirm that endpoint with our own challenge before using it.
            now = time.perf_counter()
            if (not self.target and addr not in self.direct and addr not in self.zt
                    and now >= self.next_reflexive):
                self.next_reflexive = now + .2
                self.probe(node, addr, now)
            return
        sent = self.pending.pop(nonce, None)
        now = time.perf_counter()
        if not sent or sent[0] != addr[0] or now - sent[1] >= 2:
            return
        self.replies += 1
        if self.target is None or addr == self.target:
            self.compatible = False
            self.target = peer.addr = addr
            self.last_reply = now

    def path(self, peer):
        if self.target:
            return 'zerotier' if self.target in self.zt else 'direct'
        return 'relay' if peer.relay_rx or time.perf_counter() >= self.relay_at else 'connecting'


class Node:
    def __init__(self, core, member, slot, bind_port, active, delay=3, tag='00' * 8, name='', host=None,
                 expect=None, loss=0.0, bind='0.0.0.0', first_capture=0, sock=None, relay=None, cands=None,
                 punch_s=2.5, relay_only=False, p2p_only=False, epoch=0, roster_locked=False, generic=False, koth_auto=None, p2p_auto=False):
        """member: 1 for the host, 2.. for guests.  slot: this PC's input slot.  active: slots that have a player.
        host: (ip, port) of the host when this PC is a guest, None for the host.
        Online mode (rendezvous server): sock = the UDP socket the server already saw (same NAT mapping), relay =
        ((server ip, port), 8-byte token): packets go straight to the peer and, when nothing comes back for punch_s
        seconds, through the server's relay. cands = extra direct addresses of the host (its LAN addresses)."""
        self.core, self.member, self.slot, self.active = core, member, slot, list(active)
        self.roster_locked, self.generic = roster_locked, generic
        self.delay, self.tag, self.name, self.loss = delay, tag, name, loss
        self.session_delay = delay
        self.calibrate_delay = False
        self.delay_chosen = None
        self.probe_started = None
        self.probe_times = set()
        self.delay_samples = []
        self.session = wire.session_id(tag, delay, epoch)
        self.is_host = host is None
        self.score_challenge = None
        self.score_secret = None
        self.score_round = 0
        self.last_score_request = 0.0
        if sock is None:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind((bind, bind_port))
        self.sock = sock
        self.sock.setblocking(False)
        self.relay = relay
        self.p2p_auto = p2p_auto
        self.koth_auto = koth_auto
        self.route = None
        self.relay_only = relay_only
        self.p2p_only = p2p_only
        self.relay_addr = tuple(relay[0]) if relay else None
        self.relay_token = relay[1] if relay else None
        self.punch_s = punch_s
        self.last_keep = -10.0
        self.peers = {} if self.is_host else {1: Peer(1, None, host)}
        if not self.is_host:
            self.peers[1].cands = [tuple(c) for c in (cands or [])]
            self.peers[1].strict = relay is not None
            if koth_auto or p2p_auto:
                self.route = AutoRoute(self.peers[1], koth_auto)
        self.expect = (len(self.active) - 1) if expect is None and self.is_host else (1 if expect is None else expect)
        self.first_capture = first_capture
        self._init_input_frames(delay)
        self.started = False
        self.startup_mismatched_session = False
        self.startup_unexpected_ip = False
        self.hash_local_next = 0
        self.reports = {}                                    # host: {member: {frame: hash}}
        self.hash_need = {}                                  # host: {member: next hash frame it needs}
        self.checked = 0
        self.desync = None
        self.desync_stop = True                              # False: only log hash mismatches, keep playing
        self.desync_log = []                                 # [(frame, {member: hash})] of every mismatch seen
        self.soft_log = []                                   # mismatches where one PC had no player objects
        self.shift_log = []                                  # [(frame, k)]  k: host(f+k) == guest(f); None = no offset explains it
        self._last_shift = None
        self.tick_log = []                                   # [(frame, host counter, guest counter, offset)] on every change
        self._tick_off = None
        self._tick_hold = False
        self.tick_barrier = False                            # --tick-barrier turns the (experimental) barrier on
        self._tick_base = None                               # first offset seen: the constant difference is ignored
        self._hold_t0 = 0.0                                  # when the current hold started
        self._hold_cool = 0.0                                # no new hold before this time
        self.watch_log = False                               # True: record every change of the watched aux word
        self.watch_events = []                               # [(frame, host value, guest value)] on every change
        self._watch_last = None
        self.last_hello = 0.0
        self.closed_reason = None
        self.closed_member = None
        self.sel_sync = True                                 # host-authoritative selection (--no-force-sel turns it off)
        self.restart = None
        self.replay = None                                  # optional read-only spectator archive; never a peer
        self.sel_seq = None
        self.sel_words = None
        self.sel_polled = 0.0
        self.sel_last_tx = 0.0
        self.sel_tx_seq = 0                                  # host: sequence number of the SELX packets
        self.sel_rx_seq = None                               # guest: newest sequence number applied
        self._sel_crc = zlib.crc32(repr(self.session).encode()) & 0xFFFFFFFF

    def _init_input_frames(self, delay):
        self.delay = delay
        self.tick_next = self.first_capture + delay
        self.known = {s: {f: NEUTRAL for f in range(delay)} for s in self.active}
        self.need = {s: delay for s in self.active}          # next frame not yet known (contiguous)
        self.published = {s: 0 for s in self.active}
        self.cap_next = self.first_capture
        for f in range(self.first_capture):                     # their captures are ignored (stale after a loaded state):
            if self.slot is not None:                      # those frames enter as the neutral pad
                self.known[self.slot][f + delay] = NEUTRAL
        if self.slot is not None:
            self._advance(self.slot)

    def _delay_hello(self, message):
        """Negotiate only while the game is frozen and before accepting any input."""
        if not self.calibrate_delay or self.delay_chosen is not None:
            return
        choice = message['auto_delay']
        if choice is None:  # legacy peer or a host configured for a fixed delay
            self.calibrate_delay = False
        elif self.is_host:
            if self.probe_started is None:
                self.probe_started = time.monotonic()
            echo = message['echo']
            if echo in self.probe_times:
                self.probe_times.remove(echo)
                elapsed = (now_ms() - echo) & 0xFFFFFFFF
                if message['hold'] <= elapsed < 5000:
                    self.delay_samples.append(elapsed - message['hold'])
        elif choice:
            self._choose_delay(choice)

    def _hello_choice(self, now):
        if not self.calibrate_delay:
            return None
        if not self.is_host or self.delay_chosen is not None or self.probe_started is None:
            return self.delay_chosen or 0
        if len(self.delay_samples) < 10 and time.monotonic() - self.probe_started < 4:
            self.probe_times.add(now)
            return 0
        delay = self.session_delay
        if self.delay_samples:
            samples = sorted(self.delay_samples)
            # Nearest-rank 90th percentile ignores one isolated spike in ten.
            delay = delay_for_rtt(samples[(9 * len(samples) - 1) // 10])
        self._choose_delay(max(2, min(10, delay)))
        return self.delay_chosen

    def _choose_delay(self, choice):
        self._init_input_frames(choice)
        self.delay_chosen = choice
        self.probe_times.clear()
        print(f'Input delay automático: {choice} frames.', flush=True)

    # ---- helpers -------------------------------------------------------------------------------------------------
    def _sendto(self, datagram, addr):
        if self.loss and random.random() < self.loss:
            return False
        try:
            self.sock.sendto(datagram, addr)
            return True
        except OSError:
            # Windows: an earlier datagram to a port nobody listens on (yet / any more) can make a later send fail with
            # WinError 10054 or "network unreachable". UDP is retransmitted by the protocol, so just drop this one.
            return False

    # ---- online transport: direct first, relay as the fallback ---------------------------------------------------
    def _send_direct(self, p, datagram):
        if p.addr:
            self._sendto(datagram, p.addr)
        if p.direct_rx and self.p2p_only and p.cands:
            # Retry known routes after silence, without duplicating every game packet.
            now = time.perf_counter()
            if now - p.direct_rx < 1.0 or now - p.last_probe < 0.5:
                return
            p.last_probe = now
        elif p.direct_rx:
            return
        if p.cands:
            for c in p.cands:
                if c != p.addr:
                    self._sendto(datagram, c)

    def _send_relay(self, datagram):
        if self._sendto(netlink.wrap(self.relay_token, datagram), self.relay_addr) and self.route:
            self.route.relay_sent += 1

    def _tx(self, p, datagram):
        """Send to a peer. LAN / VPN (no relay): straight to its address, as before. Online: straight while packets keep
        arriving straight; otherwise (after punch_s seconds, or as soon as the peer reached us through the relay)
        through the relay, with a direct probe every second so the match moves back to the direct path by itself."""
        if self.relay is None and not self.p2p_only:
            if p.addr:
                self._sendto(datagram, p.addr)
            return
        if self.route:
            if self.route.target:
                self._sendto(datagram, self.route.target)
            elif p.relay_rx or time.perf_counter() >= self.route.relay_at:
                self._send_relay(datagram)
            return
        if self.p2p_only:
            self._send_direct(p, datagram)
            return
        if self.relay_only:
            self._send_relay(datagram)
            return
        now = time.perf_counter()
        if p.direct_rx and now - p.direct_rx < 2.0:
            self._send_direct(p, datagram)
        elif p.relay_rx or now - p.t0 >= self.punch_s:
            self._send_relay(datagram)
            if now - p.last_probe >= 1.0:
                p.last_probe = now
                self._send_direct(p, datagram)
        else:
            self._send_direct(p, datagram)

    def _keepalive(self):
        """Tell the relay where we are (and keep the NAT mapping open) every few seconds."""
        if self.relay is None:
            return
        t = time.perf_counter()
        if t - self.last_keep >= 3.0:
            self.last_keep = t
            self._sendto(netlink.keepalive(self.relay_token), self.relay_addr)

    @staticmethod
    def _known_ip(peer, addr):
        ips = {c[0] for c in peer.cands}
        if peer.addr:
            ips.add(peer.addr[0])
        return addr[0] in ips

    def add_expected_peer(self, member, slot, addr, cands=()):
        """Host, online mode: the server told us who joined and from where. Start talking to it right away (our packets
        open the hole in our own NAT for its packets)."""
        p = self.peers.get(member)
        if p is None:
            p = self.peers[member] = Peer(member, slot, tuple(addr))
            self.hash_need[member] = 0
        p.cands = [tuple(c) for c in cands]
        p.strict = True
        p.t0 = time.perf_counter()
        if self.koth_auto or self.p2p_auto:
            self.route = AutoRoute(p, self.koth_auto)
        return p

    def startup_report(self):
        if not self.peers:
            return 'Esperando que el servidor anuncie a P2.'
        peer = next(iter(self.peers.values()))
        route = self.route
        if self.startup_mismatched_session:
            stage = 'Sesión distinta. Revisen el estado y la versión.'
        elif self.startup_unexpected_ip:
            stage = 'Paquetes descartados por IP inesperada.'
        elif route.relay_sent and not route.relay_received and not route.target:
            stage = 'Probando relay sin respuesta. Comprueben las versiones de ambos launchers'
        elif route.direct_received and not route.target and not route.relay_received:
            stage = 'Saludo directo recibido. Esperando eco del rival'
        elif peer.hello:
            stage = ('Midiendo el retardo' if self.calibrate_delay and self.delay_chosen is None
                     else 'Esperando confirmación del juego')
        elif route.target:
            stage = 'UDP confirmado. Esperando saludo del rival'
        elif route.probes_received:
            stage = 'Llegan sondas sin confirmar ida y vuelta'
        else:
            stage = 'Esperando respuesta UDP'
        return (f'{stage} · sondas enviadas {route.probes_sent}, recibidas {route.probes_received}, '
                f'respuestas {route.replies} · paquetes directos recibidos {route.direct_received} · relay enviado {route.relay_sent}, recibido {route.relay_received}')

    def path_summary(self):
        """'direct', 'relay' or 'connecting' (online mode): how the packets of the peers are travelling right now."""
        if self.relay is None and not self.p2p_only:
            return 'direct'
        now = time.perf_counter()
        if self.route:
            return self.route.path(next(iter(self.peers.values())))
        state = 'direct' if self.peers else 'connecting'
        for p in self.peers.values():
            if p.direct_rx and now - p.direct_rx < 2.0:
                continue
            if p.relay_rx and now - p.relay_rx < 3.0:
                state = 'relay'
            else:
                return 'connecting'
        return state

    def ready(self):
        return len(self.peers) >= self.expect and all(p.hello for p in self.peers.values())

    def info(self):
        """([nick of player 1, nick of player 2], [ping player 1, ping player 2]) for the on-screen display.
        Slot 0 is the host, slot 1 the guest. The ping of the player on THIS PC is 0; the ping of the OTHER player is
        the measured round trip (0xFFFFFFFF = not measured yet). So the host sees (0, rtt) and the guest (rtt, 0):
        the two values are no longer a copy of each other."""
        names = ['', '']
        if self.slot in (0, 1):
            names[self.slot] = clean_nick(self.name)
        for p in self.peers.values():
            if p.slot in (0, 1):
                names[p.slot] = p.name
        rtt = self.rtt_ms()
        value = int(round(rtt)) if rtt is not None else 0xFFFFFFFF
        pings = [0, 0]                                       # 0 = this PC
        if self.slot in (0, 1):
            pings[1 - self.slot] = value                     # the round trip belongs to the OTHER player
        return names, pings

    def rtt_ms(self):
        values = [p.rtt for p in self.peers.values() if p.rtt is not None]
        return max(values) if values else None

    def _advance(self, s):
        k, n = self.known[s], self.need[s]
        while n in k:
            n += 1
        self.need[s] = n

    # ---- receive -------------------------------------------------------------------------------------------------
    def _incoming(self):
        while select.select([self.sock], [], [], 0)[0]:
            try:
                data, addr = self.sock.recvfrom(2048)
            except ConnectionResetError:
                # Windows reports an ICMP "port unreachable" (the other side is not listening: closed, restarted or
                # not started yet) as an error on the NEXT recvfrom. It carries no data: ignore it and keep going.
                continue
            except OSError:
                break
            yield data, addr

    def _recv(self):
        for data, addr in self._incoming():
            via_relay = False
            if data[:4] == netlink.MAGIC:                    # online: something from the server
                if self.p2p_only or addr != self.relay_addr or data[4:5] != b'D':
                    continue                                 # (an old WHOAMI answer, a stranger ...)
                via_relay, data = True, data[5:]
            if self.relay_only and not via_relay:
                continue
            if self.route and not via_relay and data[:4] in (b'KHP1', b'KHA1'):
                self.route.receive(self, next(iter(self.peers.values())), data, addr)
                continue
            if data[:4] == b'RST1':
                if self.restart is not None:
                    self.restart.receive(data, addr, via_relay)
                continue
            if data[:4] in (b'SCQ1', b'SCR1'):
                self._receive_score(data, addr, via_relay)
                continue
            if data[:4] == SEL_MAGIC:                        # the host's menu selection (not a wire.py message)
                self._on_sel(data, addr, via_relay)
                continue
            try:
                m = wire.parse(data)
            except wire.ProtocolError:
                continue
            peer = self.peers.get(m['member'])
            if m['session'] != self.session:
                if not self.started and peer and peer.strict and self._known_ip(peer, addr):
                    self.startup_mismatched_session = True
                continue
            if peer is not None and not via_relay and peer.strict and not self._known_ip(peer, addr):
                if not self.started:
                    self.startup_unexpected_ip = True
                continue
            if m['kind'] == wire.HELLO:
                slot = m['slot']
                if m['delay'] != self.session_delay or m['tag'] != self.tag:
                    continue
                if peer is not None and peer.slot is not None and slot != peer.slot:
                    continue
                if peer is None and self.is_host and self.relay is None and not self.roster_locked:
                    taken = {p.slot for p in self.peers.values()} | {self.slot}
                    if slot is None or slot not in self.active or slot in taken or m['member'] == 1:
                        continue
                    peer = self.peers[m['member']] = Peer(m['member'], slot, addr)
                    self.hash_need[m['member']] = 0
                if peer is None:
                    continue
                peer.slot, peer.hello = slot, True
                peer.name = clean_nick(m.get('name'))
                self._delay_hello(m)
            elif peer is None or not peer.hello:
                continue
            now_t = time.perf_counter()
            if via_relay:
                peer.relay_rx = now_t
                if self.route:
                    self.route.relay_received += 1
            elif peer.strict and not self._known_ip(peer, addr):
                continue                                     # online: not from the player we expect
            else:
                # Keep the advertised endpoint even when the LAN route wins.
                if self.p2p_only and not peer.direct_rx and peer.addr and peer.addr[1] and peer.addr not in peer.cands:
                    peer.cands.append(peer.addr)
                if self.route:
                    self.route.direct_packet(m, addr, now_t)
                peer.addr, peer.direct_rx = addr, now_t      # follows the peer if its NAT port changed
            self._clock(peer, m)
            if m['kind'] == wire.DATA:
                if not self.calibrate_delay or self.delay_chosen is not None:
                    self._on_data(peer, m)
            elif m['kind'] == wire.BYE:
                self.closed_reason = m['reason']
                self.closed_member = peer.member

    def _receive_score(self, data, addr, via_relay):
        peer = self.peers.get(2 if self.is_host else 1)
        if not peer or not peer.hello or (not via_relay and addr != peer.addr):
            return
        if self.is_host and self.score_secret and len(data) == SCORE_REQUEST.size:
            magic, session, challenge = SCORE_REQUEST.unpack(data)
            if magic == b'SCQ1' and session == self.session:
                reply = SCORE_REPLY.pack(b'SCR1', session, challenge, self.score_secret, self.score_round)
                if via_relay:
                    self._send_relay(reply)
                else:
                    self._sendto(reply, addr)
        elif not self.is_host and self.score_challenge and len(data) == SCORE_REPLY.size:
            magic, session, challenge, secret, number = SCORE_REPLY.unpack(data)
            if (magic == b'SCR1' and session == self.session and challenge == self.score_challenge
                    and self.score_secret in (None, secret)):
                self.score_secret = secret
                self.score_round = max(self.score_round, number)

    def _request_score_round(self):
        peer = self.peers.get(1)
        now = time.monotonic()
        if peer and peer.hello and now - self.last_score_request >= 0.5:
            self.last_score_request = now
            self._tx(peer, SCORE_REQUEST.pack(b'SCQ1', self.session, self.score_challenge))

    def _clock(self, peer, m):
        now = now_ms()
        peer.last_t, peer.last_rx = m['t_send'], now
        if m['echo']:
            rtt = (now - m['echo'] - m['hold']) & 0xFFFFFFFF
            if rtt < 5000:
                peer.rtt = rtt if peer.rtt is None else 0.8 * peer.rtt + 0.2 * rtt

    def _on_data(self, peer, m):
        peer.confirmed = True
        peer.frame = max(peer.frame or 0, m['frame'])
        peer.ack = [max(a, b) for a, b in zip(peer.ack, m['acks'])]
        for slot, first, items in m['blocks']:
            if self.roster_locked and self.is_host and slot != peer.slot:
                continue                                  # a guest only owns its assigned input slot
            if slot == self.slot or slot not in self.known:
                continue
            k = self.known[slot]
            for i, item in enumerate(items):
                k.setdefault(first + i, item)               # first copy wins; duplicates are identical
            self._advance(slot)
        if self.is_host:
            reports = self.reports.setdefault(peer.member, {})
            for f, h in m['hashes']:
                reports.setdefault(f, h)
            n = self.hash_need.get(peer.member, 0)
            while n in reports:
                n += 1
            self.hash_need[peer.member] = n
        else:
            peer.hash_ack = m['hash_ack']

    # ---- host-authoritative selection ----------------------------------------------------------------------------
    def _sel_send(self):
        """HOST: send the selection this PC sees in the menus to the guests. One PINE read (sel_seq) every 20 ms; the
        words are re-read only when it changes, and re-sent every 250 ms because UDP can lose a packet. The sequence
        number of the packet grows only when the selection changes (repeats carry the same number)."""
        if not (self.is_host and self.sel_sync) or not hasattr(self.core, 'selection_words'):
            return
        t = time.perf_counter()
        if t - self.sel_polled < 0.02:
            return
        self.sel_polled = t
        seq = self.core.sync_get('sel_seq')
        changed = seq != self.sel_seq
        if changed:
            self.sel_seq = seq
            self.sel_words = self.core.selection_words('cur')
            self.sel_tx_seq = (self.sel_tx_seq + 1) & 0xFFFFFFFF
        if not self.sel_words or not self.sel_words[0]:
            return                                           # nothing selected yet
        if changed or t - self.sel_last_tx >= 0.25:
            self.sel_last_tx = t
            pkt = struct.pack(SEL_FMT, SEL_MAGIC, self.member, self._sel_crc, self.sel_tx_seq, *self.sel_words)
            for p in self.peers.values():
                if p.hello:
                    self._tx(p, pkt)

    def _on_sel(self, data, addr, via_relay):
        """GUEST: the host's selection arrived. Packets older than the newest one applied are dropped (reordering);
        follow_selection() ignores repeats; the in-game np_sel_poll writes it only on the right screen (state 7 / 9)
        and only after the local selection was stable."""
        if self.is_host or not self.sel_sync or len(data) != SEL_LEN:
            return
        magic, member, crc, seq, *words = struct.unpack(SEL_FMT, data)
        if crc != self._sel_crc:
            return
        peer = self.peers.get(member)
        if peer is None or not peer.hello:
            return
        if not via_relay and peer.strict and not self._known_ip(peer, addr):
            return
        if self.sel_rx_seq is not None:
            diff = (seq - self.sel_rx_seq) & 0xFFFFFFFF
            if diff >= 0x80000000:                           # older than what we already applied
                return
        self.sel_rx_seq = seq
        # Keep the host-authoritative selection for a read-only guest stream.
        self.sel_words = list(words)
        if hasattr(self.core, 'follow_selection'):
            try:
                self.core.follow_selection(words)
            except Exception:                                # noqa: BLE001 - never stop a match for it
                pass

    # ---- core <-> node -------------------------------------------------------------------------------------------
    def _capture(self):
        if self.slot is None:
            return
        for f, item in sorted(self.core.captured(self.cap_next, 64).items()):
            self.known[self.slot][f + self.delay] = item
            self.cap_next = f + 1
        self._advance(self.slot)

    def _publish(self):
        for s in self.active:
            if self.published[s] < self.need[s]:
                frames = {f: self.known[s][f] for f in range(self.published[s], self.need[s])}
                self.core.publish(s, frames)
                self.published[s] = self.need[s]

    def _detect_shift(self, f):
        """k such that the host's hash at f+k equals the guest's hash at f (k > 0: the host is k logic ticks BEHIND).
        Returns None when no offset in -16..+16 explains the mismatch (a real divergence)."""
        mine = self.reports.get(self.member, {})
        for m, r in self.reports.items():
            if m == self.member or f not in r:
                continue
            for k in [sign * n for n in range(1, 17) for sign in (1, -1)]:
                if mine.get(f + k) == r[f]:
                    return k
        return None

    def _tick_step(self):
        """Compare the game's own tick counter (the aux word of each captured pad) of the two players on the SAME net
        frame. A constant offset of 0 is a healthy match; a change of the offset marks the moment the two games got
        out of step (for example when a round restarts)."""
        if len(self.active) < 2:
            return
        a, b = self.active[0], self.active[1]
        ka, kb = self.known[a], self.known[b]
        while self.tick_next in ka and self.tick_next in kb:
            f = self.tick_next
            self.tick_next = f + 1
            ta, tb = ka[f][1], kb[f][1]
            if self.watch_log and (ta, tb) != self._watch_last:     # --watch-log: every change, on both PCs
                self._watch_last = (ta, tb)
                if len(self.watch_events) < 2000:
                    self.watch_events.append((f, ta, tb))
            if 0xFFFFFFFF in (ta, tb):
                continue
            off = (tb - ta) & 0xFFFFFFFF
            if off >= 0x80000000:
                off -= 1 << 32
            if off != self._tick_off:
                self._tick_off = off
                if len(self.tick_log) < 60:
                    self.tick_log.append((f, ta, tb, off))

    def _release_hold(self):
        if self._tick_hold:
            self.core.put('hold', 0)
            self._tick_hold = False

    def _tick_barrier(self):
        """Optional (--tick-barrier, off by default). Uses the offset measured by _tick_step, i.e. the game counters
        of the two players on the SAME network frame, relative to the first offset seen, so the constant difference
        between the two PCs does not matter. Only the PC that is ahead parks, for at most TICK_HOLD_MAX seconds; after a
        timeout the current offset becomes the new baseline and the barrier rests for a second. The in-game filter also
        drops a hold == 2 by itself (NP_HOLD2_LIMIT), so the game can never freeze forever because of it."""
        if (not self.tick_barrier or not self.started or len(self.active) < 2
                or self.slot not in self.active or self._tick_off is None):
            self._release_hold()
            return
        now = time.perf_counter()
        off = self._tick_off                                 # guest - host, same net frame
        if self._tick_base is None:
            self._tick_base = off
        dev = off - self._tick_base
        local_ahead = (dev < 0) if self.member == 1 else (dev > 0)
        if self._tick_hold:
            timed_out = now - self._hold_t0 >= TICK_HOLD_MAX
            if timed_out or not local_ahead:
                self._release_hold()
                self._hold_cool = now + 1.0
                if timed_out:
                    self._tick_base = off
            return
        if local_ahead and now >= self._hold_cool:
            self.core.put('hold', 2)
            self._tick_hold = True
            self._hold_t0 = now

    def _hash_step(self):
        if not self.is_host:
            return
        local = self.core.hashes(self.hash_local_next, 64)
        mine = self.reports.setdefault(self.member, {})
        for f, h in sorted(local.items()):
            mine[f] = h
            self.hash_local_next = f + 1
        if len(self.peers) < self.expect:
            return
        top = min([self.hash_local_next] + [self.hash_need.get(m, 0) for m in self.peers])
        while self.checked < top:
            vals = {m: self.reports[m].get(self.checked) for m in [self.member, *self.peers]}
            if len(set(vals.values())) > 1:
                if not self.generic and NULL_STATE_HASH in vals.values():
                    self.soft_log.append((self.checked, vals))
                else:
                    self.desync_log.append((self.checked, vals))
                    k = self._detect_shift(self.checked)
                    if k != self._last_shift or not self.shift_log:
                        self._last_shift = k
                        self.shift_log.append((self.checked, k))
                    if self.desync_stop and self.desync is None:
                        self.desync = self.checked
            self.checked += 1
            if self.desync is not None:
                break
        for r in self.reports.values():                      # keep memory bounded
            for f in [f for f in r if f < self.checked - 64]:
                del r[f]

    # ---- send ----------------------------------------------------------------------------------------------------
    def _send_hello(self):
        t = time.perf_counter()
        if t - self.last_hello < 0.1:
            return
        self.last_hello = t
        for p in self.peers.values():
            if p.confirmed:
                continue
            now = now_ms()
            pkt = wire.hello(self.member, self.session, p.seq, now, delay=self.session_delay, tag=self.tag,
                             name=self.name, slot=self.slot, auto_delay=self._hello_choice(now), echo=p.last_t,
                             hold=(now - p.last_rx) & 0xFFFFFFFF if p.last_t else 0)
            p.seq += 1
            if self.route and self.route.offer_hello(self, p, pkt, now):
                continue
            self._tx(p, pkt)

    def _send_data(self):
        now = now_ms()
        for p in self.peers.values():
            blocks = []
            for s in self.active:
                if s == p.slot:
                    continue                                  # a peer never needs its own inputs back
                if p.ack[s] < self.need[s]:
                    first = p.ack[s]
                    blocks.append((s, first, [self.known[s][f] for f in range(first, self.need[s])
                                              if f in self.known[s]]))
            hashes = []
            if not self.is_host:
                got = self.core.hashes(p.hash_ack, wire.MAX_HASHES)
                hashes = sorted(got.items())
            if not blocks and not hashes and (now - p.last_tx) & 0xFFFFFFFF < 30:
                continue
            pkt = wire.data(self.member, self.session, p.seq, now, frame=self.cap_next,
                            hash_ack=self.hash_need.get(p.member, 0), acks=[self.need.get(s, 0) for s in range(wire.SLOTS)],
                            blocks=blocks, hashes=hashes, echo=p.last_t, hold=(now - p.last_rx) & 0xFFFFFFFF)
            p.seq += 1
            p.last_tx = now
            self._tx(p, pkt)

    def _prune(self):
        for s in self.active:
            floor = self.published[s]
            for p in self.peers.values():
                if p.slot != s:
                    floor = min(floor, p.ack[s])
            for f in [f for f in self.known[s] if f < floor - 60]:
                del self.known[s][f]

    # ---- main entry ----------------------------------------------------------------------------------------------
    def pump(self):
        """Call in a loop (every 1-2 ms)."""
        self._keepalive()
        self._recv()
        if self.route:
            self.route.tick(self, next(iter(self.peers.values())))
        if self.score_challenge:
            self._request_score_round()
        self._send_hello()                                  # until every peer answered with DATA
        if not self.ready() or (self.calibrate_delay and self.delay_chosen is None):
            return
        # A negotiated guest sends DATA only after installing our choice. Repeat
        # the HELLO proposal until that DATA arrives, even if the proposal was lost.
        if self.calibrate_delay and self.is_host and not all(p.confirmed for p in self.peers.values()):
            return
        if not self.started:                                 # keep telling the peers we are here ...
            self._send_data()
            if all(p.confirmed for p in self.peers.values()):
                self.started = True                          # ... and go once every peer answered with DATA
            else:
                return
        self._capture()
        self._publish()
        if not self.generic:
            self._tick_step()
            self._tick_barrier()
        self._hash_step()
        self._send_data()
        self._sel_send()
        if self.replay is not None:
            try:
                self.replay.capture(self)
            except Exception:
                # Spectator recording must never end or park the players' game.
                self.replay.close()
                self.replay = None
        self._prune()

    def restarted(self, core, nonce):
        """Begin a fresh lockstep epoch on the same established network route."""
        old_peers = list(self.peers.values())
        node = Node(core, self.member, self.slot, 0, self.active, delay=self.delay, tag=self.tag,
                    name=self.name, host=None if self.is_host else old_peers[0].addr,
                    first_capture=self.first_capture, sock=self.sock, relay=self.relay,
                    relay_only=self.relay_only, p2p_only=self.p2p_only, koth_auto=self.koth_auto, p2p_auto=self.p2p_auto,
                    epoch=nonce.hex(), roster_locked=True)
        node.desync_stop, node.sel_sync = self.desync_stop, self.sel_sync
        node.tick_barrier, node.watch_log = self.tick_barrier, self.watch_log
        for peer in old_peers:
            node.add_expected_peer(peer.member, peer.slot, peer.addr, peer.cands)
            current = node.peers[peer.member]
            current.direct_rx, current.relay_rx = peer.direct_rx, peer.relay_rx
        if self.route:
            from copy import copy
            node.route = copy(self.route)
            node.route.pending = {}
            node.route.hello_times = {}
        return node

    def close(self, reason=wire.BYE_DONE):
        self._release_hold()
        for p in self.peers.values():
            self._tx(p, wire.bye(self.member, self.session, p.seq, now_ms(), reason))
        self.sock.close()
