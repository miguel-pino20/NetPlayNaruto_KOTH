"""Direct, room-authenticated QUIC datagrams over the PvP rendezvous socket."""
import hashlib
import hmac
import ssl
import time
from datetime import datetime, timedelta, timezone

from aioquic.buffer import Buffer
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.connection import QuicConnection
from aioquic.quic.events import ConnectionTerminated, DatagramFrameReceived, HandshakeCompleted
from aioquic.quic.packet import QuicPacketType, pull_quic_header
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, x25519

KEY_REQUEST = b"QK1?"
KEY_REPLY = b"QK1!"


class QuicLink:
    max_payload = 1100

    def __init__(self, host, token=None, *, local=False):
        self.local = local
        self.host = host
        self.key = self._derive_key(token) if token is not None else None
        self.exchange = x25519.X25519PrivateKey.generate() if token is None else None
        self.last_exchange = None
        self.config = QuicConfiguration(is_client=not host, alpn_protocols=['un5-pvp-quic/1'],
                                        max_datagram_frame_size=1200, idle_timeout=30)
        if host:
            key = ec.generate_private_key(ec.SECP256R1())
            name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'UN5 PvP')])
            now = datetime.now(timezone.utc)
            self.config.private_key = key
            self.config.certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                                       .public_key(key.public_key()).serial_number(x509.random_serial_number())
                                       .not_valid_before(now - timedelta(minutes=1))
                                       .not_valid_after(now + timedelta(days=1)).sign(key, hashes.SHA256()))
        else:
            # Each handshake packet is authenticated by the rendezvous room key.
            self.config.verify_mode = ssl.CERT_NONE
        self.connection = None
        self.address = None
        self.ready = False
        self.closed = False
        self.started_at = None
        self.last_probe = {}

    @staticmethod
    def _derive_key(secret):
        return hmac.digest(secret, b'un5-pvp-quic/1', hashlib.sha256)

    def ask_key(self, send):
        if self.exchange is None or self.host or self.key is not None:
            return
        now = time.monotonic()
        if self.last_exchange is None or now - self.last_exchange >= 0.5:
            self.last_exchange = now
            send(KEY_REQUEST + self.exchange.public_key().public_bytes_raw())

    def receive_key(self, data, send):
        if self.exchange is None or self.closed:
            return
        own_key = self.exchange.public_key().public_bytes_raw()
        if self.host and len(data) == 36 and data.startswith(KEY_REQUEST):
            public = data[4:]
            try:
                shared = self.exchange.exchange(x25519.X25519PublicKey.from_public_bytes(public))
            except ValueError:
                return
            key = self._derive_key(shared)
            if self.connection is None or self.key == key:
                self.key = key
                send(KEY_REPLY + public + own_key)
        elif (not self.host and self.key is None and len(data) == 68
              and data.startswith(KEY_REPLY + own_key)):
            try:
                shared = self.exchange.exchange(x25519.X25519PublicKey.from_public_bytes(data[36:]))
            except ValueError:
                return
            self.key = self._derive_key(shared)

    def _signature(self, direction, packet):
        return hmac.digest(self.key, direction + packet, hashlib.sha256)[:16]

    def _send(self, packet, addr, send):
        direction = b'H' if self.host else b'G'
        send(self._signature(direction, packet) + packet, addr)

    def _flush(self, now, send):
        for packet, addr in self.connection.datagrams_to_send(now):
            self._send(b'Q' + packet, addr, send)

    def send(self, data, addr, send):
        if self.closed:
            return
        now = time.monotonic()
        if self.started_at is None:
            self.started_at = now
        if self.key is None:
            return
        if self.ready and addr == self.address:
            self.connection.send_datagram_frame(data)
            self._flush(now, send)
        elif not self.ready and now - self.last_probe.get(addr, -1) >= 0.25:
            self.last_probe[addr] = now
            self._send(b'P', addr, send)

    def receive(self, data, addr, send, *, fallback=False):
        if self.closed or self.key is None:
            return
        signature, packet = data[:16], data[16:]
        direction = b'G' if self.host else b'H'
        if not packet or not hmac.compare_digest(signature, self._signature(direction, packet)):
            return
        if self.address is not None and addr != self.address:
            switch = (fallback and not self.ready
                      and ((self.host and packet[:1] == b'Q') or (not self.host and packet == b'P')))
            if not switch:
                return
            self.connection = None
            self.address = None
        now = time.monotonic()
        if packet == b'P':
            if self.host and self.local and self.connection is None:
                self.send(b'', addr, send)
            if not self.host and self.connection is None:
                self.address = addr
                self.connection = QuicConnection(configuration=self.config)
                self.connection.connect(addr, now)
                self._flush(now, send)
            return
        if packet[:1] != b'Q':
            return
        payload = packet[1:]
        if self.connection is None:
            if not self.host:
                return
            try:
                header = pull_quic_header(Buffer(data=payload), host_cid_length=self.config.connection_id_length)
            except ValueError:
                return
            if header.packet_type != QuicPacketType.INITIAL or header.version not in self.config.supported_versions:
                return
            self.connection = QuicConnection(configuration=self.config,
                                             original_destination_connection_id=header.destination_cid)
            self.address = addr
        self.connection.receive_datagram(payload, addr, now)
        self._flush(now, send)
        while event := self.connection.next_event():
            if isinstance(event, HandshakeCompleted):
                self.ready = True
            elif isinstance(event, ConnectionTerminated):
                self.ready = False
                self.closed = True
            elif isinstance(event, DatagramFrameReceived) and self.ready:
                yield event.data, addr

    def tick(self, send):
        if self.connection is None or self.closed:
            return
        now = time.monotonic()
        timer = self.connection.get_timer()
        if timer is not None and timer <= now:
            self.connection.handle_timer(now)
            self._flush(now, send)
            while event := self.connection.next_event():
                if isinstance(event, ConnectionTerminated):
                    self.ready = False
                    self.closed = True
