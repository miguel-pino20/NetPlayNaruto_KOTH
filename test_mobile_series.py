import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

import netlink
from mobile.host import session_arguments
from mobile.ranked_series import run_series, match_config, Series
from ranked_protocol import RULES
from un6_trial import Recorder


class MobileSeriesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.stop = self.root / 'host.stop'
        self.offer = str(uuid4())
        self.plan = [[n, 16, 41, stage] for n, stage in enumerate((10, 11, 19, 21, 24), 1)]
        self.config = dict(directory=folder.name, stop_file=str(self.stop), pine_slot=28011,
                           ranked=dict(ticket='test', offer=self.offer, series=self.round(0, 0)))
        self.owner = 'test-session'
        self.games = []
        self.actions = []
        self.report = Mock()
        self.clock = 0

    def round(self, a, b):
        return dict(status='playing', role='p1', method='p2p', plan=self.plan, epoch=a+b+1,
                    fight=self.plan[a+b], confirmed=True, score=[a, b])

    def game(self, match, report):
        self.games.append(match)
        path = Path(match['trial_dir'])
        while not self.stop.exists():
            time.sleep(.001)
        self.files = {p.name: p.read_text() for p in path.iterdir()}

    def run_fake(self, responses, **kwargs):
        def api(url, method, path, body, **options):
            self.actions.append(body['action'])
            if body['action'] == 'cancel':
                return {}
            self.assertEqual(body['offer'], self.offer)
            self.assertEqual(options['extra_headers']['X-Netplay-Session'], 'test-session')
            data = next(responses)
            if isinstance(data, Exception):
                raise data
            return dict(game='UN6', rules=RULES, protocol=8, simulation=True, state='ready',
                        counts={'searching': 0}, joined='2026-12-20T00:00:00Z',
                        server_time='2026-12-20T00:00:02Z', deadline='2026-12-20T00:01:02Z',
                        methods=['p2p'], offer=self.offer, series=data)
        def sleep(seconds):
            self.clock += seconds
        return run_series(self.config, self.report, api, lambda: self.owner,
                          play=self.game, sleep=kwargs.get('sleep', sleep), now=lambda: self.clock)

    def test_service_rejects_session_replaced_before_launch(self):
        from mobile.ranked_series import service_series, session_id
        config = dict(self.config, ranked_owner=session_id(self.owner))
        api = Mock()
        with self.assertRaises(InterruptedError):
            service_series(config, self.report, api, lambda: ('replacement', {}))
        api.assert_not_called()

    def test_five_fights_one_worker(self):
        result = self.run_fake(iter([self.round(1, 0), self.round(1, 1),
                                     self.round(1, 2), self.round(2, 2),
                                     dict(status='finished', role='p1', score=[3, 2],
                                          receipt=dict(pc=14, coins=6))]))
        self.assertIn('3–2', result)
        self.assertEqual(len(self.games), 1)
        self.assertEqual(self.actions, ['play'] * 5)
        self.assertFalse(Path(self.games[0]['trial_dir']).exists())
        for n in range(1, 6):
            self.assertIn(f'confirmed-{n}', self.files)
            self.assertEqual(json.loads(self.files[f'fight-{n}.json']), self.plan[n-1])

    def test_three_fights_and_retry(self):
        result = self.run_fake(iter([OSError(), self.round(0, 1), self.round(0, 2),
                                     dict(status='finished', role='p1', score=[0, 3],
                                          receipt=dict(pc=-10, coins=0))]))
        self.assertIn('0–3', result)
        self.assertEqual(len(self.games), 1)

    def test_stop_during_match(self):
        with self.assertRaises(InterruptedError):
            self.run_fake(iter([self.round(1, 0)]), sleep=lambda _: self.stop.touch())
        self.assertEqual(self.actions, ['play', 'cancel'])

    def test_session_change(self):
        with self.assertRaises(InterruptedError):
            self.run_fake(iter([self.round(0, 1)]), sleep=lambda _: setattr(self, 'owner', 'other'))
        self.assertEqual(self.actions[-1], 'cancel')

    def test_network_timeout(self):
        with self.assertRaises(RuntimeError):
            self.run_fake(iter([OSError()] * 20))
        self.assertEqual(self.clock, 18)
        self.assertEqual(self.actions[-1], 'cancel')

    def test_no_unconfirmed_winner(self):
        with self.assertRaises(RuntimeError):
            self.run_fake(iter([dict(status='review')]))
        self.assertEqual(self.actions[-1], 'cancel')

    def test_reject_jump_and_invalid_result(self):
        series = Series(self.root, self.round(0, 0))
        series.apply(self.round(0, 0))
        with self.assertRaises(ValueError):
            series.apply(self.round(1, 1))
        with self.assertRaises(ValueError):
            series.result(dict(status='finished', role='p1', score=[3, 0], receipt=dict(pc=2, coins=1)))

    def test_routes_and_room(self):
        for role in ('p1', 'p2'):
            data = dict(self.round(0, 0), role=role)
            args = session_arguments(match_config(self.config, data, self.root))
            self.assertIn(self.offer.replace('-', '')[:12], args)
            data.update(method='netplay', endpoint='abc')
            match = match_config(self.config, data, self.root)
            args = session_arguments(match)
            self.assertIn('--relay-only', args)
            self.assertNotIn('--fetch-state', args)
            self.assertIn(self.offer.replace('-', ''), args)
            if role == 'p1':
                (self.root / 'room.json').write_text('{"room_id":"abc"}')
                series = Series(self.root, data)
                self.assertEqual(series.progress(match, True)['endpoint'], 'abc')
            else:
                self.assertIn('abc', args)
            data.update(method='zerotier', endpoint='10.1.1.1')
            self.config['address'] = '10.1.1.2'
            with patch('mobile.ranked_series.via_zerotier', return_value=True):
                args = session_arguments(match_config(self.config, data, self.root))
            self.assertIn('--zerotier', args)

    def test_android_reload_slot_one_and_signature(self):
        pine, core = Mock(), Mock()
        pine.game_crc.return_value = '688C83D6'
        core.get.return_value = 1
        tag = netlink.UN6_ORIGINAL_STATE_TAG
        recorder = Recorder(self.root, pine, tag, netlink.UN6_ORIGINAL_SYMBOLS_TAG)
        recorder.prepared(self.plan[0] + [210], 1)
        pine.read.return_value = 0
        with self.assertRaises(ValueError):
            recorder.reload(core, pine, tag, self.plan[1], Mock(), lambda: False, android=True)
        pine.read.return_value = 0x0C07FA84
        with patch('un6_selection.prepare_fight', return_value=self.plan[1] + [210]):
            nxt, _ = recorder.reload(core, pine, tag, self.plan[1], Mock(), lambda: False, android=True)
        self.assertEqual(nxt.epoch, 2)
        self.assertEqual([c.args for c in pine.load_state.call_args_list], [(0,), (0,)])

    def test_service_hands_trial_to_netplay_and_releases(self):
        from mobile import host
        import netplay
        config = match_config(self.config, self.round(0, 0), self.root)
        state, symbols = host.paths(self.root, 'un6')
        state.parent.mkdir(parents=True)
        state.touch()
        symbols.touch()
        def prepare(config, report, on_loaded):
            on_loaded()
        with patch.object(host, 'wait_for_match', side_effect=prepare), \
                patch.object(host, 'release_controls') as release, \
                patch.object(netplay, 'cmd_play', return_value=0) as play:
            self.assertEqual(host.run_host(config, self.report), 0)
        args = play.call_args.args[0]
        self.assertEqual(args.android_trial, str(self.root))
        self.assertIsNone(args.load_slot)
        self.assertFalse(args.pvp_spectators)
        release.assert_called_once()
