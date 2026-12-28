"""Local protocol checks. Neither Android nor an emulator is launched."""
import argparse
import time
import unittest
from unittest.mock import patch

import netplay
import node
import wire
from mobile.host import GAMES, session_arguments


class SyntheticCore:
    def __init__(self, player, match):
        self.inputs = {0: {}, 1: {}}
        self.frames = {f: (bytes([player, match, f]).ljust(wire.RAW, b"\0"), f)
                       for f in range(1, 121)}

    def captured(self, first, limit):
        return {f: self.frames[f] for f in range(first, min(first + limit, 121))}

    def publish(self, slot, frames):
        self.inputs[slot].update(frames)

    def hashes(self, first, limit):
        end = min(map(len, self.inputs.values()))
        return {f: int.from_bytes(self.inputs[0][f][0][:3], 'little') ^
                int.from_bytes(self.inputs[1][f][0][:3], 'big')
                for f in range(first, min(first + limit, end))}


class CrossplayTests(unittest.TestCase):
    def test_mobile_arguments_with_shared_parser(self):
        # Stop at the parser boundary before any command can start a session.
        parse = argparse.ArgumentParser.parse_args

        class Parsed(Exception):
            pass

        def stop(parser, argv):
            raise Parsed(parse(parser, argv))

        for game in GAMES:
            for role in ('host', 'guest', 'watch'):
                for transport in (('direct',) if role == 'watch' else ('direct', 'p2p', 'server')):
                    with self.subTest(game=game, role=role, transport=transport):
                        argv = session_arguments(dict(directory='local', game=game, role=role,
                            transport=transport, pine_slot=28011, stop_file='stop',
                            host_ip='192.168.1.2', endpoint='192.168.1.2:47401', room_id='local'))
                        with patch.object(argparse.ArgumentParser, 'parse_args', stop), self.assertRaises(Parsed) as result:
                            netplay.main(argv)
                        args = result.exception.args[0]
                        self.assertEqual(args.cmd, role)
                        self.assertIn(game, args.state)
                        if role == 'watch':
                            self.assertTrue(args.follow_pvp)
                        else:
                            self.assertEqual(args.p2p_auto, transport == 'p2p')
                            self.assertEqual(args.relay_only, transport == 'server')
                            self.assertEqual(args.zerotier, transport == 'direct')

    def test_udp_restart_and_close(self):
        for leaving in (1, 2):
            with self.subTest(leaving=leaving):
                host = node.Node(SyntheticCore(1, 1), 1, 0, 0, [0, 1], bind='127.0.0.1', first_capture=1)
                self.addCleanup(host.sock.close)
                guest = node.Node(SyntheticCore(2, 1), 2, 1, 0, [0, 1], bind='127.0.0.1',
                                  host=host.sock.getsockname(), first_capture=1)
                self.addCleanup(guest.sock.close)
                self.exchange(host, guest)
                old = host.session
                host = host.restarted(SyntheticCore(1, 2), b'round002')
                guest = guest.restarted(SyntheticCore(2, 2), b'round002')
                self.assertNotEqual(host.session, old)
                guest.sock.sendto(wire.bye(2, old, 0, node.now_ms(), wire.BYE_DONE), host.sock.getsockname())
                self.exchange(host, guest)
                self.assertIsNone(host.closed_member)
                sender, receiver = (host, guest) if leaving == 1 else (guest, host)
                sender.close()
                deadline = time.monotonic() + 1
                while receiver.closed_member is None and time.monotonic() < deadline:
                    receiver.pump()
                    time.sleep(.001)
                self.assertEqual(receiver.closed_member, leaving)
                self.assertEqual(receiver.closed_reason, wire.BYE_DONE)

    def exchange(self, host, guest):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            host.pump()
            guest.pump()
            if host.checked >= 121 + host.delay:
                break
            time.sleep(.001)
        self.assertEqual(host.checked, 121 + host.delay)
        self.assertFalse(host.desync_log)
        for slot, source in enumerate((host, guest)):
            expected = {f + host.delay: value for f, value in source.core.frames.items()}
            for peer in (host, guest):
                self.assertEqual({f: peer.core.inputs[slot][f] for f in expected}, expected)
