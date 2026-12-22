import threading
import unittest
from unittest.mock import Mock, patch

from launcher_probe import measure, summarize
from launcher_queue import RankedQueue


class Measurements(unittest.TestCase):
    @patch('launcher_queue.QueuePrompt')
    def test_server_limits_and_fast_expansion(self, prompt):
        q = RankedQueue(Mock())
        q.send = Mock()
        data = dict(state='searching', joined=-59, expand_after=60, limit=250, mmr_window=400)
        q.receive(data, 0)
        self.assertEqual(q.search_limits, '±400 MMR · ≤250 ms')
        prompt.assert_not_called()
        q.receive(dict(data, joined=-60), 0)
        prompt.assert_called_once()
        q.send.assert_not_called()

    def test_lost_and_reordered(self):
        row = dict.fromkeys(range(20))
        for n in reversed(range(19)):
            row[n] = 50 + n
        self.assertEqual(summarize(row), dict(rtt=59, spread=18, lost=1, jitter=1))
        row[1] = None
        self.assertIsNone(summarize(row))

    def test_cancel_before_registration(self):
        stopped = threading.Event()
        stopped.set()
        self.assertEqual(measure(dict(host='127.0.0.1', port=47501, permit='00'*38,
                                      methods=['netplay']), '', stopped), {})

    def test_one_worker_per_nonce_and_cancel(self):
        app = Mock()
        q = RankedQueue(app)
        q.render = Mock()
        q.ticket, q.session, q.offer = 'ticket', 'session', 'offer'
        data = dict(nonce='abc', reported=False, state='measuring')
        q.probe(data)
        q.probe(data)
        app._window_task.assert_called_once()
        callback = app._window_task.call_args.args[2]
        q.cancel()
        callback({}, None)
        self.assertEqual(q.busy, 'cancel')
        self.assertIsNone(q.pending)

    @patch('launcher_queue.QueuePrompt')
    def test_expansion_requires_action(self, prompt):
        q = RankedQueue(Mock())
        q.send = Mock()
        q.receive(dict(state='searching', joined=-239), 0)
        prompt.assert_not_called()
        q.receive(dict(state='searching', joined=-240), 0)
        prompt.assert_called_once()
        q.send.assert_not_called()
        q.expand()
        q.send.assert_called_once_with('expand')
