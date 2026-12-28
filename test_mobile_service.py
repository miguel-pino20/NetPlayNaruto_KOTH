"""Run the foreground service with local files and simulated Android endpoints."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pvp_restart
import spectator
from mobile import backend, floating, host, mobile_locale, presence


@unittest.skipUnless(sys.platform.startswith('linux'), 'Android service uses flock')
class ServiceLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        stop = self.root / 'host.stop'
        self.paths = (*pvp_restart.paths(stop), spectator.invitation_path(stop))
        config = dict(directory=str(self.root), stop_file=str(stop), pine_slot=28011, community=True)
        self.enterContext(patch.dict(os.environ, PYTHON_SERVICE_ARGUMENT=json.dumps(config)))
        self.enterContext(patch.dict(sys.modules, backend=backend, mobile_locale=mobile_locale,
                                     host=host, floating=floating, presence=presence))
        from mobile import host_service
        self.service = host_service
        self.enterContext(patch.object(host_service, 'show_notification'))
        self.run_host = self.enterContext(patch.object(host, 'run_host'))
        self.overlay = self.enterContext(patch.object(floating, 'create_overlay')).return_value
        self.stop_presence = self.enterContext(patch.object(presence, 'start_presence')).return_value

    def test_p2p_route_and_lease_are_visible_together(self):
        config = json.loads(os.environ['PYTHON_SERVICE_ARGUMENT'])
        config.update(transport='p2p', role='guest', room_id='demo', nat_pmp=True)
        os.environ['PYTHON_SERVICE_ARGUMENT'] = json.dumps(config)
        snapshots = []

        def play(config, report):
            print('NAT-PMP: UDP 47400 reservado por 60 s.')
            print('connection: P2P directo')
            print('frame=60')
            snapshots.append(json.loads((self.root / 'host-status.json').read_text()))
            return 0

        self.run_host.side_effect = play
        self.service.main()
        self.assertEqual(snapshots[0]['phase'], 'playing')
        final = json.loads((self.root / 'host-status.json').read_text())
        self.assertEqual(final['route'], 'P2P directo')
        self.assertEqual(final['timeline'], ['starting', 'waiting', 'playing', 'stopped'])
        for value in ('P2P directo', 'NAT-PMP: UDP 47400', 'demo'):
            self.assertIn(value, snapshots[0]['message'])

    def test_close_only_the_game_launched_for_this_session(self):
        config = json.loads(os.environ['PYTHON_SERVICE_ARGUMENT'])
        with patch.object(self.service, 'finish_match_window') as finish:
            self.run_host.return_value = 0
            self.service.main()
            finish.assert_not_called()
            config['match_window'] = 'session-test'
            os.environ['PYTHON_SERVICE_ARGUMENT'] = json.dumps(config)
            for failure in (None, InterruptedError('cancel'), ConnectionError('disconnect')):
                finish.reset_mock()
                self.run_host.side_effect = failure
                self.service.main()
                finish.assert_called_once_with('session-test')
                self.assertTrue(self.overlay.close.called)

    def test_network_failure_cleanup_and_next_session(self):
        output = sys.stdout

        def disconnect(config, report):
            report('playing', 'connected')
            for path in self.paths:
                path.touch()
            raise ConnectionError('offline')

        self.run_host.side_effect = disconnect
        self.overlay.close.side_effect = RuntimeError('window gone')
        self.service.main()
        self.assertIs(sys.stdout, output)
        self.stop_presence.set.assert_called_once()
        self.overlay.close.assert_called_once()
        self.assertFalse(any(path.exists() for path in self.paths))
        status = self.root / 'host-status.json'
        self.assertEqual(json.loads(status.read_text())['phase'], 'error')
        self.run_host.side_effect = None
        self.run_host.return_value = 0
        self.service.main()
        self.assertEqual(json.loads(status.read_text())['phase'], 'stopped')
        self.assertEqual(self.run_host.call_count, 2)

    def test_duplicate_start_leaves_active_session_alone(self):
        import fcntl
        with (self.root / 'host.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            for path in self.paths:
                path.touch()
            self.service.main()
            self.run_host.assert_not_called()
            self.assertTrue(all(path.exists() for path in self.paths))
            self.stop_presence.set.assert_not_called()
