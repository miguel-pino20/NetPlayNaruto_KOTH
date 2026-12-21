import unittest
from unittest.mock import Mock, patch

from un6_selection import (CURSORS, FIGHTERS, LEFT, RIGHT, STAGES,
                           UN6_ORIGINAL_STATE_TAG, LocalSelection,
                           support_inputs, support_move)


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.core = Mock()
        self.pine = Mock()
        self.pine.game_crc.return_value = '688C83D6'
        self.selector = LocalSelection(self.core, self.pine, UN6_ORIGINAL_STATE_TAG)

    def test_all_support_pairs(self):
        for first in range(34):
            for second in range(34):
                inputs = support_inputs((first, second))
                for slot, position in enumerate((first, second)):
                    presses = [pair[slot] for pair in inputs if pair[slot]]
                    self.assertEqual(len(presses), min(position, 34-position))
                    self.assertEqual((position + presses.count(RIGHT) - presses.count(LEFT)) % 34, 0)
                self.assertLess(len(inputs), 120)

    def test_unknown_cursor(self):
        for invalid in (-1, 34, None):
            with self.assertRaises(ValueError):
                support_move(invalid)

    def test_wrong_state(self):
        with self.assertRaises(ValueError):
            LocalSelection(self.core, self.pine, 'modified')

    def test_no_confirmation_when_stuck(self):
        values = {FIGHTERS[0]: 16, FIGHTERS[1]: 41, CURSORS[0]: 1, CURSORS[1]: 0}
        self.pine.read.side_effect = lambda addr, size: values.get(addr, 7)
        with patch.object(self.selector, '_send'), patch.object(self.selector, '_confirm') as confirm:
            with self.assertRaises(RuntimeError):
                self.selector.no_support((16, 41))
            confirm.assert_not_called()

    def test_allowed_stages_preserve_selection(self):
        self.pine.read.return_value = 9
        for stage in (10, 11, 19, 21, 24, 25):
            words = [7] + list(range(1, 14))
            self.core.selection_words.return_value = words.copy()
            with patch.object(self.selector, '_send'):
                self.selector.stage(stage)
            self.core.follow_selection.assert_called_with(words[:13] + [stage])
        self.assertEqual(len(STAGES), 6)

    def test_wrong_map_or_screen(self):
        with self.assertRaises(ValueError):
            self.selector.stage(0)
        self.pine.read.return_value = 7
        with self.assertRaises(RuntimeError):
            self.selector.stage(10)
        self.core.follow_selection.assert_not_called()

    def test_rejected_selection_releases_force(self):
        self.pine.read.return_value = 9
        self.core.selection_words.side_effect = lambda: [7] + [0] * 13
        with patch.object(self.selector, '_send'), self.assertRaises(RuntimeError):
            self.selector.stage(11)
        self.core.force_off.assert_called_once()

    def test_partial_move_corrected_before_confirming(self):
        self.pine.read.return_value = 7
        with patch.object(self.selector, '_read',
                          side_effect=[(16, 41), (16, 15), (0, 1), (0, 0)]), \
                patch.object(self.selector, '_send') as send, \
                patch.object(self.selector, '_confirm') as confirm:
            self.assertEqual(self.selector.no_support((16, 41)), (16, 15))
            self.assertEqual(send.call_count, 2)
            send.assert_called_with(support_inputs((0, 1)))
            confirm.assert_called_once_with(22)

    def test_wrong_character_never_moves(self):
        self.pine.read.return_value = 7
        with patch.object(self.selector, '_send') as send, self.assertRaises(RuntimeError):
            self.selector.no_support((16, 41))
        send.assert_not_called()

    def test_two_cores_same_stage(self):
        self.pine.read.return_value = 9
        guest = LocalSelection(Mock(), self.pine, UN6_ORIGINAL_STATE_TAG)
        for stage in STAGES:
            for client, start in ((self.selector, 0), (guest, 31)):
                current = [7, 27, 27, 1, 0, 27, 27] + [0] * 6 + [start]
                client.core.selection_words.side_effect = [current, current[:13] + [stage]]
                with patch.object(client, '_send'):
                    client.stage(stage)
            self.assertEqual(self.core.follow_selection.call_args, guest.core.follow_selection.call_args)


class PlanTests(unittest.TestCase):
    def test_invalid_plan(self):
        from un6_selection import validate_plan
        plan = [[i, 16, 41, stage] for i, stage in enumerate(list(STAGES)[:5], 1)]
        self.assertEqual(validate_plan(plan), plan)
        for bad in (plan[:4], None, [[1, 47, 41, 10]] + plan[1:], [[1, 16, 41, 11]] + plan[1:]):
            with self.assertRaises(ValueError):
                validate_plan(bad)

    def test_prepared_frames(self):
        from un6_selection import PreparedCore, pad, CROSS
        raw = Mock()
        core = PreparedCore(raw, 297)
        raw.pine.read.side_effect = [0x200000, 15]
        raw.captured.return_value = {301: (b'x', 7), 397: (pad(0), 8)}
        self.assertEqual(core.captured(4), {4: (pad(CROSS), 7), 100: (pad(0), 8)})
        raw.captured.assert_called_once_with(301, 64)
        core.publish(1, {0: (pad(0), 2)})
        raw.publish.assert_called_once_with(1, {297: (pad(0), 2)})
        raw.hashes.return_value = {298: 88}
        self.assertEqual(core.hashes(1), {1: 88})

    def test_competitive_gate_and_pause(self):
        from un6_selection import PreparedCore, pad
        raw = Mock()
        core = PreparedCore(raw, 297)
        held = pad(0x1008)[:12] + bytes([255])*12
        raw.pine.read.side_effect = [0, 0x200000, 9, 0x200000, 11, 0x200000, 15]
        for f in (100, 101, 102, 103, 104):
            raw.captured.return_value = {297+f: (held, 42)}
            expected = pad(0) if f < 103 else pad(0x1000)[:12] + held[12:]
            self.assertEqual(core.captured(f), {f: (expected, 42)})
        for slot in (0, 1):
            core.publish(slot, {104: (held, 42)})
            raw.publish.assert_called_with(slot, {401: (expected, 42)})
