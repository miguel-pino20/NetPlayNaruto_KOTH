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
                self.assertTrue(args.p2p_auto and args.server)
                self.assertFalse(args.p2p_only)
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

    def test_auto_prefers_diagnostic_port_and_retries_busy(self):
        import errno
        from unittest.mock import call
        for requested in (0, 47400):
            with patch('netlink.open_socket', side_effect=[OSError(errno.EADDRINUSE, 'busy'), 'socket']) as bind:
                self.assertEqual(netlink.p2p_socket(requested), 'socket')
                self.assertEqual(bind.call_args_list, [call(47400), call(0)])
        with patch('netlink.open_socket', side_effect=OSError(errno.EMFILE, 'files')) as bind:
            with self.assertRaises(OSError):
                netlink.p2p_socket()
            bind.assert_called_once_with(47400)

    def test_auto_guest_mapping_is_optional_and_bound_to_47400(self):
        for port in (47400, 50001):
            with patch('netplay.online_guest_fetch', return_value=True), \
                    patch('netlink.p2p_socket') as bind, patch('nat_pmp.temporary_mapping') as lease, \
                    patch('netplay.start_emulator_session', return_value=0) as start:
                bind.return_value.getsockname.return_value = ('0.0.0.0', port)
                netplay.main(['guest', '--room', 'room', '--server', 'test', '--p2p-auto', '--nat-pmp'])
                self.assertEqual(lease.called, port == 47400)
                self.assertIs(start.call_args.args[0].mapped_socket, bind.return_value)

    def test_auto_recovers_from_different_advertised_port_in_either_role(self):
        for wrong_host in (True, False):
            core = Mock()
            core.captured.return_value = core.hashes.return_value = {}
            server = netlink.open_socket(0, '127.0.0.1')
            self.addCleanup(server.close)
            cfg = dict(generic=True, p2p_auto=True, bind='127.0.0.1',
                       relay=(server.getsockname(), b'12345678'), first_capture=1)
            host = node.Node(core, 1, 0, 0, [0, 1], **cfg)
            self.addCleanup(host.sock.close)
            guest = node.Node(core, 2, 1, 0, [0, 1], **cfg,
                              host=server.getsockname() if wrong_host else host.sock.getsockname())
            self.addCleanup(guest.sock.close)
            host.add_expected_peer(2, 1, guest.sock.getsockname() if wrong_host else server.getsockname())
            host.sel_sync = guest.sel_sync = False
            host.calibrate_delay = guest.calibrate_delay = True
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and not (host.started and guest.started):
                host.pump()
                guest.pump()
                time.sleep(.002)
            for player in (host, guest):
                self.assertTrue(player.started, player.startup_report())
                self.assertEqual(player.path_summary(), 'direct')
                self.assertGreater(player.route.replies, 0)
                self.assertEqual(player.route.relay_sent, 0)

    def test_one_way_probe_does_not_validate_route(self):
        player = node.Node(None, 1, 0, 0, [0, 1], p2p_auto=True, bind='127.0.0.1',
                           relay=(('127.0.0.1', 9999), bytes(8)))
        self.addCleanup(player.sock.close)
        peer = player.add_expected_peer(2, 1, ('127.0.0.1', 12345))
        packet = node.ROUTE_PACKET.pack(b'KHP1', player.session, bytes(12))
        with patch.object(player, '_sendto', return_value=True) as send:
            player.route.receive(player, peer, packet, peer.addr)
            self.assertIn('recibidas 1, respuestas 0', player.startup_report())
            self.assertIsNone(player.route.target)
            player.route.relay_at -= 6
            player._tx(peer, b'test')
            send.assert_called_with(netlink.wrap(bytes(8), b'test'), player.relay_addr)
            self.assertIn('relay enviado 1', player.startup_report())

    def test_auto_interoperates_with_direct_only_peer_in_both_roles(self):
        self.check_direct_compatibility(koth=False)

    def test_koth_auto_accepts_direct_only_in_both_roles(self):
        self.check_direct_compatibility(koth=True)

    def check_direct_compatibility(self, koth):
        for updated_host in (True, False):
            with self.subTest(updated_host=updated_host), patch('node.time.perf_counter') as clock, \
                    patch('node.time.monotonic') as monotonic:
                clock.return_value = monotonic.return_value = 100.0
                core = Mock()
                core.captured.return_value = core.hashes.return_value = {}
                addresses = [('192.0.2.1', 47400), ('192.0.2.2', 3669)]
                inbox = {addr: [] for addr in addresses}
                players = []
                for i, addr in enumerate(addresses):
                    updated = updated_host == (i == 0)
                    player = node.Node(core, i+1, i, 0, [0, 1], sock=Mock(), generic=True,
                                       relay=(('192.0.2.3', 47500), b'12345678'),
                                       host=addresses[0] if i else None, p2p_auto=updated and not koth,
                                       koth_auto='0.0.0.0' if updated and koth else None,
                                       epoch='round-2' if koth else 0,
                                       p2p_only=not updated, first_capture=1)
                    player.calibrate_delay = True
                    player.sel_sync = False
                    player.sock.sendto.side_effect = lambda data, dest, src=addr: (
                        inbox[dest].append((data, src)) if dest in inbox else None)
                    player._incoming = lambda addr=addr: (inbox[addr].pop(0) for _ in range(len(inbox[addr])))
                    players.append(player)
                players[0].add_expected_peer(2, 1, addresses[1])
                auto = players[0 if updated_host else 1]
                for step in range(160):
                    clock.return_value = monotonic.return_value = 100.0 + step * .05
                    for player in players:
                        player.pump()
                self.assertTrue(all(p.started for p in players), auto.startup_report())
                self.assertEqual(auto.path_summary(), 'direct')
                self.assertEqual(auto.route.relay_sent, 0)
                self.assertEqual(auto.route.replies, 0)

    def test_unconfirmed_direct_hello_does_not_block_relay(self):
        with patch('node.time.perf_counter', return_value=100.0) as clock:
            player = node.Node(None, 1, 0, 0, [0, 1], p2p_auto=True, sock=Mock(),
                               relay=(('192.0.2.3', 47500), bytes(8)))
            peer = player.add_expected_peer(2, 1, ('192.0.2.2', 47400))
            peer.direct_rx = 105.1
            clock.return_value = 105.1
            player._send_hello()
            self.assertEqual(player.sock.sendto.call_args.args[1], peer.addr)
            clock.return_value = 105.25
            player._send_hello()
            self.assertEqual(player.sock.sendto.call_args.args[1], player.relay_addr)
            self.assertIsNone(player.route.target)
            self.assertEqual(player.route.relay_sent, 1)
