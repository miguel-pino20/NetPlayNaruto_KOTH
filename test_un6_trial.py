import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import launcher_ft2
import netlink
from un6_trial import Recorder


class TrialTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.pine = Mock(game_crc=lambda: '688C83D6')
        self.tags = (netlink.UN6_ORIGINAL_STATE_TAG, netlink.UN6_ORIGINAL_SYMBOLS_TAG)
        self.state = self.directory / 'state'
        self.state.touch()
        self.cfg = dict(state_file=str(self.state), state_dir=str(self.directory), load_slot='9',
                        zerotier_address='10.42.0.1', nick='Player')
        self.offer = str(uuid4())

    def test_reload_keeps_sparse_local_results(self):
        r = Recorder(self.directory, self.pine, *self.tags)
        r.prepared([1, 16, 41, 10, 297], 1)
        core = Mock()
        core.get.return_value = 1
        configure = Mock()
        fight = [2, 6, 18, 25]
        with patch('un6_selection.prepare_fight', return_value=fight + [291]):
            new, wrapped = r.reload(core, self.pine, self.tags[0], fight, configure, lambda: False)
        self.pine.load_state.assert_called_once_with(9)
        configure.assert_called_once_with(core)
        self.assertEqual(wrapped.offset, 291)
        new.connected = True
        new.record('p2')
        new.record('p2')
        self.assertEqual(new.progress['epoch'], 2)
        self.assertEqual(new.progress['fights'], [2])
        self.assertEqual(new.progress['rounds'], ['p2'])

    def test_un6_a35_intermediate_screen_preserves_hp_without_awarding_early(self):
        for end, expected in (([0x13, 0x14], ['p1']), ([0x14], ['p1']), ([3], [])):
            with self.subTest(end=end):
                r = Recorder(self.directory, self.pine, *self.tags)
                r.prepared([1, 16, 41, 21, 297], 2)
                states = [0x0F, 0x10, 0x11, 0x12] + end
                r.detector._status = Mock(side_effect=states)
                r.detector._hp = Mock(return_value=(1., 0.))
                for i in range(len(states)):
                    r.detector.next_poll = 0
                    r.tick(True, None, False)
                    if i < 4:
                        self.assertEqual(r.progress['rounds'], [])
                self.assertEqual(r.progress['rounds'], expected)
                self.assertEqual(r.progress['fights'], [2] if expected else [])

    def test_transient_battle_exit_keeps_pad_live_until_results(self):
        from un6_selection import PreparedCore, pad, CROSS
        r = Recorder(self.directory, self.pine, *self.tags)
        r.prepared([1, 16, 41, 10, 297], 2)
        core = PreparedCore(Mock(), 297)
        core.in_battle = True
        core.core.captured.return_value = {497: (pad(CROSS), 7)}
        states = [3, 0x0f, 0x10, 0x11, 0x12, 0x0f, 0x10, 0x11, 0x13]
        r.detector._status = Mock(side_effect=states)
        r.detector._hp = Mock(side_effect=[(.8, .8), (0., .7)])
        for i in range(len(states)):
            r.detector.next_poll = 0
            r.tick(True, None, False)
            core.result_locked = r.result_at is not None
            finished = i == len(states)-1
            self.assertEqual(core.result_locked, finished)
            self.assertEqual(core.captured(200)[200], (pad(0 if finished else CROSS), 7))
            self.assertEqual(r.progress['rounds'], ['p2'] if finished else [])

    def test_timeout_draw_only_when_tied(self):
        for hp, expected in [((1., 1.), ['draw']), ((1., 0.), [])]:
            r = Recorder(self.directory, self.pine, *self.tags)
            r.prepared([1, 16, 41, 10, 297], 1)
            # UN6 A35 visits 0x16 before returning to the menu on a timed draw.
            states = [0x0F, 0x10, 0x11, 0x16, 3]
            r.detector._status = Mock(side_effect=states)
            r.detector._hp = Mock(return_value=hp)
            for _ in states:
                r.detector.next_poll = 0
                r.tick(True, None, False)
            self.assertEqual(r.progress['rounds'], expected)
            self.assertIsNotNone(r.result_at)

    def test_remote_score_only_updates_display(self):
        trial = Recorder(self.directory, self.pine, *self.tags)
        (self.directory / 'score.json').write_text('[0, 1]')
        self.assertEqual(trial.display_score(), (0, 1))
        self.assertEqual(trial.score, (0, 0))
        self.assertEqual(trial.progress['rounds'], [])

    def test_official_build_only(self):
        with self.assertRaises(ValueError):
            Recorder(self.directory, self.pine, self.tags[0], 'wrong')
        self.pine.game_crc = lambda: 'AAAA0000'
        with self.assertRaises(ValueError):
            Recorder(self.directory, self.pine, *self.tags)

    def test_memory_events_once_and_no_casual(self):
        with patch('scoreboard.DjangoSink') as casual:
            trial = Recorder(self.directory, self.pine, *self.tags)
            trial.record('p2')
            self.assertFalse(trial.path.exists())
            detector = trial.detector
            detector._status = Mock(side_effect=[15, 17, 19, 20]*6)
            detector._hp = Mock(side_effect=[(1.,0.),(0.,1.),(1.,0.),(0.,1.),(1.,0.),(0.,1.)])
            for _ in range(24):
                detector.next_poll = 0
                trial.tick(True, None, False)
            self.assertEqual(json.loads(trial.path.read_text())['rounds'], ['p1','p2','p1','p2','p1'])
            self.assertEqual(trial.score, (3,2))
            trial.tick(True, 42, False)
            self.assertEqual(json.loads(trial.path.read_text())['failure'], 'desync')
            casual.assert_not_called()

    def test_short_result_screen_and_skipped_fight(self):
        trial = Recorder(self.directory, self.pine, *self.tags)
        detector = trial.detector
        detector._status = Mock(side_effect=[15, 17, 3, 15, 17, 19, 3])
        detector._hp = Mock(return_value=(0., 1.))
        for tick in range(7):
            with patch('scoreboard.time.monotonic', return_value=tick * .025):
                trial.tick(True, None, False)
        trial.record('p2')
        self.assertEqual(trial.progress['fights'], [2])
        self.assertEqual(trial.progress['rounds'], ['p2'])

    def test_both_roles_same_session(self):
        for method in ('p2p', 'netplay', 'zerotier'):
            commands = []
            for role in ('p1','p2'):
                data = dict(method=method, role=role, endpoint='10.42.0.2')
                with patch('netlink.via_zerotier', return_value=True):
                    cmd = launcher_ft2.command(self.cfg, data, self.offer, self.directory)
                commands.append(cmd)
                self.assertNotIn('--fetch-state', cmd)
                self.assertNotIn('--ignore-desync', cmd)
                self.assertIn('--load-slot', cmd)
                self.assertIn({'p2p':'--private-test', 'netplay':'--relay-only',
                               'zerotier':'--bind-address'}[method], cmd)
            key = '--private-test' if method == 'p2p' else '--session-epoch'
            self.assertEqual(len({cmd[cmd.index(key)+1] for cmd in commands}), 1)

    def test_guest_rejects_non_virtual_host(self):
        with patch('netlink.via_zerotier', return_value=False), self.assertRaises(ValueError):
            launcher_ft2.command(self.cfg, dict(method='zerotier',role='p2',endpoint='10.0.0.8'),
                                 self.offer, self.directory)


class SelectionGateTests(unittest.TestCase):
    def test_release_only_after_agreement(self):
        from launcher_ft2 import Trial
        from unittest.mock import Mock
        plan = [[i, 16, 41, m] for i, m in enumerate([10, 11, 19, 21, 25], 1)]
        series = dict(epoch=1, plan=plan, fight=plan[0], score=[0, 0], confirmed=False)
        trial = Trial(Mock(), series)
        self.addCleanup(trial.files.cleanup)
        trial.launch()
        gate = trial.folder / 'confirmed-1'
        self.assertFalse(gate.exists())
        series['confirmed'] = True
        trial.launch()
        self.assertTrue(gate.exists())
        series.update(epoch=2, confirmed=False)
        trial.launch()
        self.assertFalse((trial.folder / 'confirmed-2').exists())
        self.assertEqual(json.loads((trial.folder / 'fight-2.json').read_text()), plan[0])
        series['confirmed'] = True
        trial.launch()
        self.assertTrue((trial.folder / 'confirmed-2').exists())
        series['plan'] = plan[:-1] + [[5, 16, 41, 24]]
        trial.launch()
        self.assertEqual(trial.failure, 'boot')
