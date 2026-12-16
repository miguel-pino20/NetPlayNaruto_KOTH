"""PvP restart consent on a pair of real UDP lockstep clients."""
from contextlib import ExitStack, redirect_stdout
import io
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import Mock, patch

import netlink
import node
import pvp_restart as restart


class RestartTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(redirect_stdout(io.StringIO()))
        self.directory = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.now = 10.
        self.stack.enter_context(patch('time.monotonic', lambda: self.now))
        self.stack.enter_context(patch('time.perf_counter', lambda: self.now))

    @staticmethod
    def core():
        core = Mock()
        core.captured.return_value = {}
        core.hashes.return_value = {}
        core.selection_words.return_value = []
        return core

    def connect(self, *, relay=False, legacy=False, quic=False, quic_local=False, force_quic_relay=False):
        route = None
        self.relay = None
        self.forwarded = []
        if relay or quic:
            self.relay = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.addCleanup(self.relay.close)
            self.relay.bind(('127.0.0.1', 0))
            self.relay.setblocking(False)
            route = (self.relay.getsockname(), b'testroom')
        host_link = guest_link = None
        if quic or quic_local:
            try:
                from quic_link import QuicLink
            except ModuleNotFoundError as error:
                self.skipTest(str(error))
            key = b'test invitation!' if quic_local or force_quic_relay else None
            host_link = QuicLink(True, key, local=quic_local)
            guest_link = QuicLink(False, key, local=quic_local)
        self.host = node.Node(self.core(), 1, 0, 0, [0, 1], relay=route, relay_only=relay, generic=True,
                              quic=host_link, quic_relay=force_quic_relay)
        self.addCleanup(self.host.sock.close)
        host_address = ('127.0.0.1', self.host.sock.getsockname()[1])
        guest_route = (route[0], b'guestkey') if quic else route
        self.guest = node.Node(self.core(), 2, 1, 0, [0, 1], host=host_address,
                               relay=guest_route, relay_only=relay, generic=True, quic=guest_link,
                               quic_relay=force_quic_relay)
        self.addCleanup(self.guest.sock.close)
        if relay or quic:
            self.host.add_expected_peer(2, 1, ('127.0.0.1', self.guest.sock.getsockname()[1]))
        self.paths = [self.directory / 'host.stop', self.directory / 'guest.stop']
        self.host_restart = restart.Restart(self.paths[0], self.host)
        self.guest_restart = None if legacy else restart.Restart(self.paths[1], self.guest)
        if force_quic_relay:
            for player in (self.host, self.guest):
                original_send = player._send_quic_udp
                player._send_quic_udp = lambda data, addr, send=original_send: (
                    send(data, addr) if addr == route[0] else None)
        self.run_for(6 if force_quic_relay else 2)
        self.assertTrue(self.host.started and self.guest.started)

    def forward(self):
        while self.relay:
            try:
                datagram, source = self.relay.recvfrom(2048)
            except BlockingIOError:
                return
            if not datagram.startswith(netlink.MAGIC + b'F'):
                continue
            from_host = source[1] == self.host.sock.getsockname()[1]
            sender, target = (self.host, self.guest) if from_host else (self.guest, self.host)
            self.assertEqual(datagram[5:13], sender.relay_token)
            self.forwarded.append(datagram[13:])
            self.relay.sendto(netlink.MAGIC + b'D' + datagram[13:], ('127.0.0.1', target.sock.getsockname()[1]))

    def run_for(self, seconds, *, reload=True):
        for _ in range(round(seconds / 0.05)):
            self.now += 0.05
            for name, control in (('host', self.host_restart), ('guest', self.guest_restart)):
                player = getattr(self, name)
                self.forward()
                player.pump()
                if control and control.step() == 'reload' and reload:
                    _, nonce, _ = control.transition
                    fresh = player.restarted(self.core(), nonce)
                    fresh.generic = True
                    control.attach(fresh)
                    setattr(self, name, fresh)

    def choose(self, index, action):
        path = self.paths[index]
        restart.command(path, action, restart.read(restart.paths(path)[0]))

    def test_guest_can_request_and_host_must_accept_even_if_commit_is_lost(self):
        self.connect()
        old_session = self.host.session
        self.choose(1, 'request')
        self.run_for(1)
        self.assertEqual(self.host_restart.phase, 'incoming')
        self.assertEqual(self.guest.session, old_session)
        self.assertIsNone(self.host_restart.transition)
        first_commit = []
        original = self.guest_restart.send

        def lose_one(kind, *args):
            if kind == restart.COMMIT and not first_commit:
                first_commit.append(kind)
            else:
                original(kind, *args)

        with patch.object(self.guest_restart, 'send', side_effect=lose_one):
            self.choose(0, 'accept')
            self.run_for(3)
        self.assertTrue(first_commit)
        self.assertNotEqual(old_session, self.host.session)
        self.assertEqual(self.host.session, self.guest.session)
        self.assertTrue(self.host.started and self.guest.started)
        self.assertEqual(self.host_restart.detail, 'restarted')
        self.assertEqual(self.guest_restart.detail, 'restarted')

    def test_quic_uses_encrypted_relay_when_direct_packets_are_blocked(self):
        self.connect(quic=True, force_quic_relay=True)
        self.assertEqual((self.host.path_summary(), self.guest.path_summary()), ('relay', 'relay'))
        self.assertTrue(self.forwarded)
        self.assertTrue(all(packet[16:17] in (b'P', b'Q') for packet in self.forwarded))

    def test_quic_local_accepts_guest_with_shared_invitation(self):
        self.connect(quic_local=True)
        self.assertIsNone(self.host.relay)
        self.assertEqual(self.host.peers[2].addr[1], self.guest.sock.getsockname()[1])
        self.assertEqual(self.host.path_summary(), 'direct')

    def test_quic_keeps_direct_route_after_restart(self):
        self.connect(quic=True)
        self.assertTrue(self.host.quic.ready and self.guest.quic.ready)
        self.assertNotEqual(self.host.relay_token, self.guest.relay_token)
        self.assertEqual(self.host.quic.key, self.guest.quic.key)
        self.assertEqual((self.host.path_summary(), self.guest.path_summary()), ('direct', 'direct'))
        old_session = self.host.session
        self.choose(0, 'request')
        self.run_for(1)
        self.choose(1, 'accept')
        self.run_for(3)
        self.assertNotEqual(self.host.session, old_session)
        self.assertEqual(self.host.session, self.guest.session)
        self.assertTrue(self.host.started and self.guest.started)
        self.assertEqual({packet[:4] for packet in self.forwarded}, {b'QK1?', b'QK1!'})

    def test_host_can_request_and_guest_accept_over_relay(self):
        self.connect(relay=True)
        old_session = self.host.session
        self.choose(0, 'request')
        self.run_for(1)
        self.assertEqual(self.guest_restart.phase, 'incoming')
        self.choose(1, 'accept')
        self.run_for(3)
        self.assertTrue(self.host.started and self.guest.started)
        self.assertNotEqual(self.host.session, old_session)
        self.assertEqual(self.host.session, self.guest.session)
        self.assertEqual(self.host.path_summary(), 'relay')

    def test_rejection_and_expiry_preserve_current_session(self):
        self.connect()
        old_session = self.host.session
        self.choose(0, 'request')
        self.run_for(1)
        self.choose(1, 'reject')
        self.run_for(2)
        self.assertEqual(self.host_restart.detail, 'rejected')
        self.choose(0, 'request')
        self.run_for(restart.REQUEST_SECONDS + 2)
        self.assertEqual(self.host_restart.detail, 'expired')
        self.assertEqual(self.host.session, old_session)
        self.assertEqual(self.guest.session, old_session)
        self.assertTrue(self.host.started and self.guest.started)

    def test_legacy_opponent_can_play_without_restart(self):
        self.connect(legacy=True)
        self.assertEqual(self.host_restart.phase, 'unavailable')

    def test_stale_confirmation_and_packet_from_unrelated_address_do_not_reload(self):
        self.connect()
        self.choose(0, 'request')
        self.run_for(1)
        stale = restart.read(restart.paths(self.paths[1])[0])
        self.choose(1, 'reject')
        self.run_for(1)
        self.choose(0, 'request')
        self.run_for(1)
        restart.command(self.paths[1], 'accept', stale)
        forged = restart.PACKET.pack(restart.MAGIC, self.host.session, self.guest.member,
                                     restart.ACCEPT, self.host_restart.pending)
        self.host_restart.receive(forged, ('127.0.0.1', 1), False)
        self.run_for(1)
        self.assertEqual(self.guest_restart.phase, 'incoming')
        self.assertIsNone(self.host_restart.transition)


if __name__ == '__main__':
    unittest.main()
