import os
import socket
import unittest
from unittest.mock import Mock, patch

import ipv6_link as link
import launcher_core
from mobile.host import session_arguments
import netplay


class IPv6Tests(unittest.TestCase):
    def test_invitation(self):
        for addr in ('2001:db8::12', 'fe80::4', 'fd22::8'):
            invite = link.create(addr)
            self.assertEqual(link.parse(invite)[0], addr)
            self.assertEqual(len(link.parse(invite)[1]), 16)
        for addr in ('127.0.0.1', '::', '::1', '::ffff:127.0.0.1', 'fe80::1%3', 'ff02::1'):
            with self.assertRaises(ValueError):
                link.create(addr)
        with self.assertRaises(ValueError):
            link.parse('fe80::1@abc')

    def test_scope_belongs_to_receiver(self):
        with patch.object(link, 'interfaces', return_value=[('fe80::23', 17)]):
            sock, addresses = link.open_link(link.create('fe80::99'), False)
            self.addCleanup(sock.close)
            self.assertEqual(addresses, [('fe80::99', 47400, 0, 17)])
        with patch.object(link, 'interfaces', return_value=[]), self.assertRaises(ValueError):
            link.open_link(link.create('fe80::99'), False)

    def test_authenticated_udp_both_directions(self):
        key = os.urandom(16)
        with link.SignedSocket(key, True) as host, link.SignedSocket(key, False) as guest, \
                link.SignedSocket(os.urandom(16), False) as other:
            for sock in (host, guest, other):
                sock.bind(('::1', 0))
                sock.settimeout(1)
            other.sendto(b'invalid', host.getsockname())
            self.assertFalse(host.recvfrom(2048)[0])
            guest.sendto(b'hello', host.getsockname())
            packet, sender = host.recvfrom(2048)
            self.assertEqual(packet, b'hello')
            host.sendto(b'reply', sender)
            self.assertEqual(guest.recvfrom(2048)[0], b'reply')
            self.assertEqual(host.family, socket.AF_INET6)

    def test_both_platforms_and_roles(self):
        invitation = link.create('2001:db8::3')
        for role in ('host', 'guest'):
            cfg = dict(transport='ipv6', ipv6_invite=invitation, directory='/private/mobile', game='un6',
                       role=role, pine_slot=28011, stop_file='stop', auto_load=False)
            for command in (launcher_core.make_args(cfg, role, __file__), session_arguments(cfg)):
                self.assertNotIn(invitation, command)
                with patch.dict(os.environ, UN5_IPV6_INVITE=invitation), \
                        patch('netplay.connect', return_value=(Mock(), Mock())), \
                        patch('netplay.play_connected', return_value=0) as play:
                    netplay.main(command)
                    args, host, server, *_ = play.call_args.args
                    self.assertEqual(host, role == 'host')
                    self.assertTrue(args.ipv6 and args.no_share_state and args.no_announce)
                    self.assertFalse(server or args.pvp_spectators)
