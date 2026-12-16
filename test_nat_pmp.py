import socket
import struct
import unittest
from unittest.mock import patch, call
import nat_pmp
import netplay


class TemporaryPortTests(unittest.TestCase):
    router = '192.168.68.1'

    def test_mapping_format(self):
        with patch('nat_pmp.socket.socket') as factory:
            sock = factory.return_value.__enter__.return_value
            sock.recv.return_value = struct.pack('!BBHIHHI', 0, 129, 0, 100, 47400, 47400, 60)
            self.assertEqual(nat_pmp.request(self.router, 60), (47400, 60))
            sock.connect.assert_called_once_with((self.router, 5351))
            sock.send.assert_called_once_with(struct.pack('!BBHHHI', 0, 1, 0, 47400, 47400, 60))
            sock.recv.side_effect = socket.timeout()
            with self.assertRaises(OSError):
                nat_pmp.request(self.router, 60)

    def test_release_even_if_game_fails(self):
        with patch('nat_pmp.gateway', return_value=self.router), \
                patch('nat_pmp.request', side_effect=[(47400, 60), (0, 0)]) as req:
            with self.assertRaises(RuntimeError), nat_pmp.temporary_mapping():
                raise RuntimeError('game stopped')
            self.assertEqual(req.call_args_list, [call(self.router, 60), call(self.router, 0)])

    def test_renew_then_release(self):
        with patch('nat_pmp.gateway', return_value=self.router), \
                patch('nat_pmp.request', side_effect=[(47400, 60), (47400, 60), (0, 0)]) as req, \
                patch('nat_pmp.threading.Thread') as thread:
            with nat_pmp.temporary_mapping():
                renew = thread.call_args.kwargs['target']
                with patch('nat_pmp.threading.Event.wait', side_effect=[False, True]) as wait:
                    renew()
                    self.assertEqual(wait.call_args_list, [call(30), call(30)])
            self.assertEqual(req.call_args_list, [call(self.router, 60), call(self.router, 60), call(self.router, 0)])

    def test_refusal_still_allows_direct(self):
        with patch('nat_pmp.gateway', return_value=self.router), \
                patch('nat_pmp.request', side_effect=OSError('unsupported')) as req:
            with nat_pmp.temporary_mapping():
                pass
            req.assert_called_once_with(self.router, 60)

    def test_no_mapping_for_other_modes(self):
        with patch('netplay.netlink.open_socket') as bind, patch('nat_pmp.temporary_mapping') as lease:
            self.assertEqual(netplay.main(['host', '--nat-pmp', '--server', '']), 1)
            lease.assert_not_called()
            bind.assert_not_called()

    def test_host_uses_bound_socket(self):
        with patch('netplay.netlink.open_socket') as bind, patch('nat_pmp.temporary_mapping') as lease, \
                patch('netplay.start_emulator_session', return_value=0) as start:
            netplay.main(['host', '--server', '', '--private-test', 'abcdef123456', '--nat-pmp'])
            bind.assert_called_once_with(47400)
            lease.assert_called_once_with()
            self.assertIs(start.call_args.args[0].mapped_socket, bind.return_value)
            lease.return_value.__exit__.assert_called_once()
