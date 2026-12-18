import time
import unittest
from unittest.mock import Mock, patch

import netlink
import node


class KothAutoTests(unittest.TestCase):
    def pair(self, alternate=False):
        relay = netlink.open_socket(0, '127.0.0.1')
        self.addCleanup(relay.close)
        core = Mock()
        core.captured.return_value = core.hashes.return_value = {}
        opts = dict(bind='127.0.0.1', generic=True, koth_auto='10.1.2.3',
                    relay=(relay.getsockname(), b'12345678'), epoch='round')
        a = node.Node(core, 1, 0, 0, [0, 1], **opts)
        self.addCleanup(a.sock.close)
        with patch('netlink.via_zerotier', return_value=alternate):
            b = node.Node(core, 2, 1, 0, [0, 1], **opts,
                          host=relay.getsockname() if alternate else a.sock.getsockname(),
                          cands=[a.sock.getsockname()] if alternate else [])
            self.addCleanup(b.sock.close)
            a.add_expected_peer(2, 1, relay.getsockname() if alternate else b.sock.getsockname(),
                                [b.sock.getsockname()] if alternate else [])
        a.sel_sync = b.sel_sync = False
        return a, b, relay

    def connect(self, a, b):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and not (a.started and b.started):
            a.pump()
            b.pump()
            time.sleep(.002)
        self.assertTrue(a.started and b.started)

    def test_direct_and_fallback_on_silence(self):
        a, b, relay = self.pair()
        self.connect(a, b)
        self.assertEqual((a.path_summary(), b.path_summary()), ('direct', 'direct'))
        a.route.last_reply -= 3
        with patch.object(a, '_send_relay') as send:
            a.route.tick(a, a.peers[2])
            a._tx(a.peers[2], b'game')
            send.assert_called_once_with(b'game')
        self.assertEqual(a.path_summary(), 'relay')

    def test_zerotier_after_public_timeout(self):
        a, b, _ = self.pair(alternate=True)
        for p in (a, b):
            p.pump()
            self.assertEqual(p.path_summary(), 'connecting')
            next(iter(p.peers.values())).t0 -= 3.1
            p.route.next_probe = 0
        self.connect(a, b)
        self.assertEqual((a.path_summary(), b.path_summary()), ('zerotier', 'zerotier'))

    def test_no_reply_uses_relay_only_after_deadline(self):
        a, b, _ = self.pair()
        peer = a.peers[2]
        a.pump()
        nonce = next(iter(a.route.pending))
        for session, token in [(a.session ^ 1, nonce), (a.session, bytes(12))]:
            msg = node.ROUTE_PACKET.pack(b'KHA1', session, token)
            a.route.receive(a, peer, msg, peer.addr)
        with patch.object(a, '_send_relay') as send:
            a._tx(peer, b'waiting')
            send.assert_not_called()
            a.route.relay_at -= 6
            a._tx(peer, b'fallback')
            send.assert_called_once_with(b'fallback')

    def test_unrelated_private_addresses_are_not_probed(self):
        peer = dict(addr=['203.0.113.1', 1234], lan=[['10.0.0.2', 5555]])
        self.assertEqual(netlink.peer_candidates(peer, '203.0.113.2'), [])
        with patch('netlink.socket.socket') as sock:
            local = sock.return_value.__enter__.return_value
            local.getsockname.return_value = ('192.168.1.10', 4567)
            self.assertEqual(netlink.peer_candidates(peer, '203.0.113.2', '10.0.0.1'), [])
            local.getsockname.return_value = ('10.0.0.1', 4567)
            self.assertEqual(netlink.peer_candidates(peer, '203.0.113.2', '10.0.0.1'), [('10.0.0.2', 5555)])

    def test_relay_starts_game_with_direct_udp_blocked(self):
        a, b, relay = self.pair()
        relay.setblocking(False)
        for player in (a, b):
            player.route.direct = [relay.getsockname()]  # relay ignores raw probes
            player.route.relay_at -= 6
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and not (a.started and b.started):
            a.pump()
            b.pump()
            while True:
                try:
                    data, source = relay.recvfrom(2048)
                except BlockingIOError:
                    break
                if data.startswith(netlink.MAGIC + b'F12345678'):
                    dest = a if source == b.sock.getsockname() else b
                    relay.sendto(netlink.MAGIC + b'D' + data[13:], dest.sock.getsockname())
            time.sleep(.002)
        self.assertTrue(a.started and b.started)
        self.assertEqual((a.path_summary(), b.path_summary()), ('relay', 'relay'))
        for player in (a, b):
            player.route.direct = [next(iter(player.peers.values())).addr]
            player.route.next_probe = 0
        for _ in range(5):
            a.pump()
            b.pump()
        self.assertEqual((a.path_summary(), b.path_summary()), ('direct', 'direct'))

    def test_two_auto_clients_when_only_probes_are_blocked(self):
        a, b, _ = self.pair()
        for player in (a, b):
            next(iter(player.peers.values())).t0 -= 1.1
            send = player._sendto
            player._sendto = lambda data, addr, send=send: (
                False if data[:4] in (b'KHP1', b'KHA1') else send(data, addr))
        self.connect(a, b)
        for player in (a, b):
            self.assertTrue(player.route.compatible)
            self.assertEqual(player.path_summary(), 'direct')
            self.assertEqual(player.route.relay_sent, 0)
