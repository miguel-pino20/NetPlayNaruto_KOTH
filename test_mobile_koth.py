import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from mobile import koth


class MobileKothTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.stop = self.root / 'parent.stop'
        self.state, self.symbols = self.root / 'match.p2s', self.root / 'symbols.json'
        for path in (self.state, self.symbols):
            path.touch()
        self.config = {'directory': directory.name, 'stop_file': str(self.stop), 'url': 'https://events.test',
                       'koth_ticket': 'ticket', 'game': 'un6', 'pine_slot': 28011,
                       'event_name': 'P5', 'address': '10.1.2.4', 'nick': 'Android'}
        self.snapshot = {'round_id': 'round', 'session_epoch': 'epoch', 'status': 'running', 'ready': True,
                         'host': {'address': '10.1.2.3', 'port': 47400, 'spectator_port': 47401, 'delay': 3},
                         'guest': {'address': '10.1.2.4'}, 'spectator_key': 'key', 'transport': 'zerotier'}

    @patch('appdata.load_session', return_value=('mobile-session', {}))
    @patch('mobile.koth.play', return_value=0)
    def test_auto_with_no_configured_zerotier(self, play, load_session):
        config = dict(self.config, address='', koth_transport='auto')
        host = dict(self.snapshot['host'], relay_room='main-room')
        for role in ('host', 'guest'):
            snapshot = dict(self.snapshot, role=role, transport='relay', host=host,
                            guest=None, spectator_key=None)
            koth.play_round(config, snapshot, self.state, self.symbols, self.root / 'round.stop')
            argv = play.call_args.args[0]
            self.assertEqual(argv[argv.index('--koth-auto') + 1], '0.0.0.0')
            self.assertIn('--koth-relay', argv)
            self.assertNotIn('--relay-only', argv)

    def test_consecutive_rounds_release_single_emulator_connection(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        import netplay

        args = SimpleNamespace(server='', delay=3, connect='10.1.2.3:47400')
        clients = []
        def connect(_):
            if clients:
                clients[-1].close.assert_called_once()
            clients.append(Mock())
            return clients[-1], Mock()

        with patch('netplay.connect', side_effect=connect), patch(
                'netplay.play_connected', side_effect=[0, OSError('rival desconectado'), 0]):
            self.assertEqual(netplay.cmd_play(args, False), 0)
            with self.assertRaises(OSError):
                netplay.cmd_play(args, True)
            self.assertEqual(netplay.cmd_play(args, False), 0)
        clients[-1].close.assert_called_once()

    @patch('mobile.koth.play', return_value=0)
    def test_role_launch_passes_shared_round_and_endpoint(self, play):
        for role, command, expected in (
            ('host', 'host', ['--expect-guest-ip', '10.1.2.4']),
            ('guest', 'guest', ['--connect', '10.1.2.3:47400']),
            ('spectator', 'watch', ['--connect', '10.1.2.3:47401']),
        ):
            with self.subTest(role=role):
                snapshot = {**self.snapshot, 'role': role, 'players': {'p1': {'name': 'Primero'}, 'p2': {'name': 'Segundo'}}}
                koth.play_round(self.config, snapshot, self.state, self.symbols, self.root / 'round.stop')
                argv = play.call_args.args[0]
                self.assertEqual(argv[8], command)
                self.assertEqual(argv[argv.index('--nick') + 1], {'host': 'Primero', 'guest': 'Segundo', 'spectator': 'Android'}[role])
                self.assertEqual(argv[argv.index('--session-epoch') + 1], 'epoch')
                self.assertEqual(argv[argv.index(expected[0]):][:2], expected)
                self.assertEqual('--preloaded-state' in argv, role == 'spectator')

    def test_both_android_players_enable_score_reporting(self):
        reports = []
        def play(args):
            reports.append(os.environ.get('UN5_KOTH_RESULT_FILE'))
            return 0

        with patch('mobile.koth.play', side_effect=play):
            for role in ('guest', 'host', 'spectator', 'host'):
                koth.play_round(self.config, dict(self.snapshot, role=role), self.state,
                                self.symbols, self.root / 'round.stop')
                self.assertNotIn('UN5_KOTH_RESULT_FILE', os.environ)
        result = str(self.root / 'result.json')
        self.assertEqual(reports, [result, result, None, result])

    @patch('appdata.load_session', return_value=('mobile-session', {}))
    @patch('mobile.koth.play', return_value=0)
    def test_android_relay_host_and_guest_use_the_principal_room(self, play, load_session):
        host = dict(self.snapshot['host'], relay_room='main-room')
        for role in ('host', 'guest'):
            snapshot = dict(self.snapshot, role=role, transport='relay', host=host,
                            guest=None, spectator_key=None)
            koth.play_round(self.config, snapshot, self.state, self.symbols, self.root / 'round.stop')
            argv = play.call_args.args[0]
            self.assertIn('--relay-only', argv)
            self.assertNotIn('--bind-address', argv)
            flag = '--room-file' if role == 'host' else '--room'
            self.assertEqual(argv[argv.index(flag) + 1],
                             str(self.root / 'room.json') if role == 'host' else 'main-room')

    def test_heartbeat_reports_django_roles_and_disconnects(self):
        roles = iter((None, 'guest', 'host', 'spectator'))
        messages = []
        requests = []

        def heartbeat(url, ticket, body):
            requests.append(dict(body))
            if body.get('offline'):
                return {}
            role = next(roles)
            if role == 'spectator':
                self.stop.touch()
            return {**self.snapshot, 'ready': False, 'role': role}

        with (patch('mobile.koth.prepare_files', return_value=(self.state, self.symbols)),
              patch('mobile.koth.wait_for_match') as prepare,
              patch('mobile.koth.release_game'),
              patch('mobile.koth.sync', side_effect=heartbeat),
              patch('mobile.koth.time.sleep')):
            koth.run_koth(self.config, lambda _, message: messages.append(message))

        self.assertEqual([message.splitlines()[0] for message in messages[1:]],
                         [f'KOTH · P5 · {role}' for role in ('En espera', 'P2', 'P1', 'Espectador')])
        prepare.assert_called_once_with(self.config, unittest.mock.ANY)
        self.assertTrue(requests[0]['available'])
        self.assertTrue(requests[-1]['offline'])

    def test_live_board_tracks_turns_without_exposing_credentials(self):
        self.config.update(koth_event_id=5, spectators=False)
        boards = []
        def heartbeat(url, ticket, body):
            if body.get('offline'):
                return {}
            self.assertFalse(body['spectators_enabled'])
            if boards:
                self.stop.touch()
            player = dict(name='Ana', points=len(boards), ticket='private')
            return dict(self.snapshot, role='guest', ready=False,
                        event=dict(id=5, name='Copa', current_match={'ticket': 'private'}, queue=[player]))
        def report(state, message):
            if state == 'waiting':
                boards.append(self.config['koth_board'])
        with (patch('mobile.koth.prepare_files', return_value=(self.state, self.symbols)),
              patch('mobile.koth.wait_for_match'), patch('mobile.koth.release_game'),
              patch('mobile.koth.sync', side_effect=heartbeat), patch('mobile.koth.time.sleep')):
            koth.run_koth(self.config, report)
        self.assertEqual([b['queue'][0]['points'] for b in boards], [0, 1])
        self.assertNotIn('private', str(boards))

    def test_watch_never_joins_as_player(self):
        self.config.update(observing=True)
        with (patch('mobile.koth.prepare_files', return_value=(self.state, self.symbols)),
              patch('mobile.koth.wait_for_match'), patch('mobile.koth.release_game'),
              patch('mobile.koth.sync', return_value=dict(self.snapshot, role='host')),
              patch('mobile.koth.play_round') as play, self.assertRaises(koth.HillError)):
            koth.run_koth(self.config, lambda *_: None)
        play.assert_not_called()

    def test_turn_notice_only_once_per_round(self):
        from concurrent.futures import Future
        from unittest.mock import Mock
        worker = Mock()
        worker.submit.return_value = Future()
        roles = iter(('guest', 'guest', 'guest'))
        def heartbeat(url, ticket, body):
            if body.get('offline'):
                return {}
            role = next(roles)
            if worker.submit.called:
                self.stop.touch()
                worker.submit.return_value.set_result(0)
            return dict(self.snapshot, role=role)
        notices = []
        with (patch('mobile.koth.prepare_files', return_value=(self.state, self.symbols)),
              patch('mobile.koth.wait_for_match'), patch('mobile.koth.release_game'),
              patch('mobile.koth.sync', side_effect=heartbeat), patch('mobile.koth.time.sleep'),
              patch('mobile.koth.ThreadPoolExecutor') as pool):
            pool.return_value.__enter__.return_value = worker
            koth.run_koth(self.config, lambda *_: None, notices.append)
        self.assertEqual(notices, ['Tu turno · P5 · P2'])
