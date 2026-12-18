import socket
import time
import unittest
from unittest.mock import Mock, patch

import launcher_core
import nat_check
import netlink
import netplay
import node
from mobile.host import session_arguments


class NatTests(unittest.TestCase):
    def test_mapping_and_mask(self):
        first = ('203.0.113.47', 25555)
        for second, result in [(first, 'stable'), ((first[0], 25556), 'variable'), (None, 'partial')]:
            report = nat_check.Report('100.64.3.4', 47400, first, second)
            self.assertEqual(report.result, result)
            self.assertIn('posible', report.text())
            for lang in ('es', 'en', 'pt'):
                self.assertNotIn(first[0], report.text(lang))
        self.assertEqual(nat_check.Report(port=47400, secondary=first).result, 'offline')

    def test_one_socket_and_partial_result(self):
        with netlink.open_socket(0) as sock, patch('netlink.open_socket', return_value=sock), \
                patch('nat_check._gateway_seen', return_value=False), \
                patch('netlink.whoami', side_effect=[('203.0.113.1', 1234), netlink.ServerError()]) as probe:
            self.assertEqual(nat_check.check().result, 'partial')
            self.assertEqual([call.args[0] for call in probe.call_args_list], [sock, sock])
            self.assertEqual(sock.fileno(), -1)

    def test_room_displays_only_mapping_estimate(self):
        public = ('203.0.113.47', 25555)
        for alternate, label in [(public, 'estable'), ((public[0], 25556), 'variable'), (None, '?')]:
            with patch('nat_check.observe', return_value=alternate):
                name = nat_check.room_nick(None, public, 'Jugador')
            self.assertTrue(netlink.is_p2p_room({'nick': name}))
            self.assertLessEqual(len(name), 15)
            self.assertEqual(nat_check.room_label({'nick': name}, name, 'es'), f'Jugador · NAT {label}')
        self.assertFalse(netlink.is_p2p_room({'nick': 'P2P-Luis'}))

    def test_port_in_use(self):
        with patch('netlink.open_socket', side_effect=OSError()):
            self.assertEqual(nat_check.check().result, 'busy')


class P2PTests(unittest.TestCase):
    def test_android_and_desktop_modes(self):
        for role in ('host', 'guest'):
            config = dict(transport='p2p', room_id='abc', role=role, directory='/private/mobile',
                          game='un6', pine_slot=28011, stop_file='stop', auto_load=False)
            for command in (session_arguments(config), launcher_core.make_args(config, role, __file__)):
                with patch('netplay.cmd_play') as play:
                    netplay.main(command)
                args, host = play.call_args.args
                self.assertEqual(host, role == 'host')
                self.assertTrue(args.p2p_only and args.server)
                self.assertFalse(args.relay_only)

    def test_private_session_without_public_room(self):
        config = dict(transport='private-test', role='guest', directory='/private/mobile',
                      game='un6', pine_slot=28011, stop_file='stop', auto_load=False,
                      test_code='123456abcdef', spectators=True)
        for command in (session_arguments(config), launcher_core.make_args(config, 'host', __file__)):
            with patch('netplay.connect', return_value=(Mock(), Mock())), \
                    patch('netplay.play_connected', return_value=0) as play, \
                    patch('netplay.online_guest_fetch') as fetch:
                netplay.main(command)
                fetch.assert_not_called()
                args, host, server, *_ = play.call_args.args
                self.assertFalse(server or args.server or args.pvp_spectators)
                self.assertEqual(args.session_epoch, config['test_code'])
                self.assertTrue(args.no_share_state and args.no_announce)
        with self.assertRaises(ValueError):
            session_arguments(dict(config, test_code=''))

    def test_private_coordinator(self):
        import hashlib
        code = '123456abcdef'
        key = hashlib.sha256(('UN5-test-' + code).encode()).hexdigest()[:24]
        sock = Mock()
        sock.getsockname.return_value = ("0.0.0.0", 47400)
        sock.recvfrom.return_value = (f'M {key} 1.1.1.1 47400'.encode(), netlink.TEST_COORDINATOR)
        with patch('netlink.lan_candidates', return_value=[]):
            peer, _ = netlink.test_peer(sock, code, False, lambda: False)
        self.assertEqual(peer, ('1.1.1.1', 47400))
        sock.sendto.assert_called_once_with(f'J {key} B'.encode(), netlink.TEST_COORDINATOR)

    def test_loopback_without_relay_even_after_deadline(self):
        core = Mock()
        core.captured.return_value = {}
        core.hashes.return_value = {}
        server = netlink.open_socket(0, '127.0.0.1')
        self.addCleanup(server.close)
        config = dict(generic=True, p2p_only=True, relay=(server.getsockname(), b'12345678'),
                      punch_s=0, bind='127.0.0.1', first_capture=1)
        host = node.Node(core, 1, 0, 0, [0, 1], **config)
        self.addCleanup(host.sock.close)
        guest = node.Node(core, 2, 1, 0, [0, 1], host=host.sock.getsockname(), **config)
        self.addCleanup(guest.sock.close)
        host.add_expected_peer(2, 1, guest.sock.getsockname())
        host.sel_sync = guest.sel_sync = False
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and not (host.started and guest.started):
            host.pump()
            guest.pump()
            time.sleep(.002)
        for player in (host, guest):
            self.assertTrue(player.started)
            self.assertEqual(player.path_summary(), 'direct')
            self.assertTrue(player.restarted(core, bytes(8)).p2p_only)
        server.settimeout(.05)
        for _ in range(2):
            self.assertEqual(server.recv(2048), netlink.keepalive(b'12345678'))
        with self.assertRaises(socket.timeout):
            server.recv(2048)

    def test_ignore_relay_packets(self):
        player = node.Node(None, 1, 0, 0, [0, 1], p2p_only=True, relay=(('127.0.0.1', 9999), bytes(8)))
        self.addCleanup(player.sock.close)
        player.restart = Mock()
        with patch.object(player, '_incoming', return_value=[(netlink.MAGIC + b'DRST1', player.relay_addr)]):
            player._recv()
        player.restart.receive.assert_not_called()

    def test_recover_advertised_endpoint_after_lan_silence(self):
        import wire
        host = node.Node(None, 1, 0, 0, [0, 1], bind='127.0.0.1', p2p_only=True)
        self.addCleanup(host.sock.close)
        public, lan = [netlink.open_socket(0, '127.0.0.1') for _ in range(2)]
        for sock in (public, lan):
            self.addCleanup(sock.close)
            sock.settimeout(.2)
        peer = host.add_expected_peer(2, 1, public.getsockname(), [lan.getsockname()])
        hello = wire.hello(2, host.session, 1, 1, delay=host.delay, tag=host.tag, slot=1)
        lan.sendto(hello, host.sock.getsockname())
        host._recv()
        self.assertEqual(peer.addr, lan.getsockname())
        host._tx(peer, b'healthy')
        peer.direct_rx -= 1.1
        host._tx(peer, b'retry')
        host._tx(peer, b'limited')
        self.assertEqual(public.recv(100), b'retry')
        public.sendto(hello, host.sock.getsockname())
        host._recv()
        self.assertEqual(peer.addr, public.getsockname())
        host._tx(peer, b'recovered')
        self.assertEqual(public.recv(100), b'recovered')
