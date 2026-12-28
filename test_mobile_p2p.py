"""Offline checks for Android P2P. No router changes or public rooms."""
import os
import sys
import unittest
from unittest.mock import Mock, call, patch

import nat_pmp
from mobile.host import session_arguments, supports_port_reservation


class AndroidP2PTests(unittest.TestCase):
    def test_arguments(self):
        for role in ('host', 'guest'):
            for game in ('un5', 'un6'):
                for mode in ('server', 'p2p', 'challenge'):
                    config = dict(directory='local', stop_file='stop', game=game, role=role,
                                  pine_slot=28011, room_id='local', test_code='abcdef123456', transport=mode)
                    self.assertNotIn('--nat-pmp', session_arguments(config))
                    args = session_arguments(dict(config, nat_pmp=True))
                    self.assertEqual('--nat-pmp' in args, mode == 'p2p' or mode == 'challenge' and role == 'host')
                    self.assertEqual('--p2p-auto' in args, mode == 'p2p')
        for overrides in (dict(role='watch'), dict(role='koth'), dict(trial_dir='test'),
                          dict(fixture=True), dict(ranked=True), dict(transport='direct'),
                          dict(transport='ipv6'), dict(transport='private-test')):
            self.assertFalse(supports_port_reservation(dict({'role': 'host', 'transport': 'p2p'}, **overrides)))

    def setUp(self):
        self.enterContext(patch.dict(os.environ, PYTHON_SERVICE_ARGUMENT='{}'))
        bridge = Mock()
        self.enterContext(patch.dict(sys.modules, jnius=bridge))
        types = bridge.autoclass.return_value
        types.TRANSPORT_WIFI, types.TRANSPORT_ETHERNET, types.TRANSPORT_VPN = 1, 3, 4
        self.manager = types.mService.getSystemService.return_value
        self.network = self.manager.getActiveNetwork.return_value
        self.network.getNetworkHandle.return_value = 42
        self.transports = {1}
        self.manager.getNetworkCapabilities.return_value.hasTransport.side_effect = self.transports.__contains__
        routes = self.manager.getLinkProperties.return_value.getRoutes.return_value
        routes.size.return_value = 2
        self.address = '192.168.1.1'
        def route(index):
            item = Mock()
            gateway = item.getGateway.return_value
            gateway.isAnyLocalAddress.return_value = False
            gateway.getHostAddress.return_value = self.address if index else 'fe80::1'
            return item
        routes.get.side_effect = route
        self.request = self.enterContext(patch('nat_pmp.request', side_effect=lambda ip, life: (47400, life)))

    def test_wifi_release(self):
        with nat_pmp.temporary_mapping():
            self.request.assert_called_once_with(self.address, 60)
        self.assertEqual(self.request.call_args_list, [call(self.address, 60), call(self.address, 0)])

    def test_change_of_network_does_not_touch_new_router(self):
        with nat_pmp.temporary_mapping():
            self.network.getNetworkHandle.return_value = 99
        self.request.assert_called_once_with(self.address, 60)

    def test_unsupported_routes_continue_without_mapping(self):
        for transports in ({0}, {1, 4}, {1}):
            self.transports.clear()
            self.transports.update(transports)
            self.address = '203.0.114.1'
            with nat_pmp.temporary_mapping():
                self.request.assert_not_called()
        self.manager.getActiveNetwork.side_effect = RuntimeError('no permissions')
        with nat_pmp.temporary_mapping():
            self.request.assert_not_called()
