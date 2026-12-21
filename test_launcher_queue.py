import unittest
from unittest.mock import Mock, patch

from discord_auth import AccountError
from launcher_queue import RankedQueue, RULES, request


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.app = Mock()
        self.app.backend.session = "session"
        self.q = RankedQueue(self.app)
        self.q.bar = Mock()
        self.q.render = Mock()
        self.q.notice = Mock()
        self.q.sync()

    def test_ft3_completion_stops_backend_and_owned_emulator_once(self):
        from launcher_ft2 import Trial
        self.q.ticket = 'ticket'
        trial = self.q.trial = Trial(self.q, {})
        self.addCleanup(trial.files.cleanup)
        proc = trial.process = self.app.backend.proc
        proc.poll.return_value = None
        emulator = trial.emulator = Mock()
        self.q.series(dict(status='finished', score=[3, 2], role='p1',
                           receipt={'pc': 12, 'coins': 6}))
        self.q.finish()
        self.app.stop.assert_called_once_with()
        emulator.close.assert_called_once_with()
        self.assertFalse(trial.folder.exists())
        self.assertIsNone(self.q.trial)
        self.assertIsNone(self.q.ticket)
        self.q.notice.assert_called_once()

    def test_ft3_exit_during_preparation(self):
        from launcher_ft2 import Trial
        trial = self.q.trial = Trial(self.q, {})
        self.addCleanup(trial.files.cleanup)
        trial.process = Mock()
        trial.process.poll.return_value = 1
        self.assertEqual(trial.payload(), {'failure': 'closed'})
        self.q.series(dict(status='closed'))
        self.app.stop.assert_not_called()
        self.assertIsNone(self.q.trial)
        self.assertFalse(trial.folder.exists())

    def done(self, data=None, error=None):
        self.app._window_task.call_args.args[2](data, error)

    @patch("launcher_queue.api_call")
    def test_protocol_and_relative_times(self, api):
        api.return_value = dict(protocol=8, simulation=True, game="UN6", rules=RULES, counts=dict(searching=0),
                                state="reserved", offer="abc", methods=["p2p"],
                                joined="2026-12-20T11:59:50Z", server_time="2026-12-20T12:00:00Z",
                                deadline="2026-12-20T12:00:13Z")
        result = request("session", "accept", "ticket", "abc")
        self.assertEqual((result["joined"], result["deadline"]), (-10, 13))
        self.assertFalse(api.call_args.kwargs["follow_redirects"])
        self.assertEqual(api.call_args.kwargs["extra_headers"], {"X-Netplay-Session": "session"})
        self.assertEqual(api.call_args.args[3], dict(action="accept", protocol=8, ticket="ticket", game="UN6", offer="abc"))
        api.return_value = dict(simulation=False)
        self.assertEqual(request("session", "poll", "ticket"), "update")
        api.side_effect = AccountError("reason: stale_offer", 409)
        self.assertEqual(request("session", "accept", "ticket", "abc"), "stale_offer")

    def test_cancel_during_join_and_ignore_delayed_offer(self):
        self.q.join()
        self.q.cancel()
        self.assertEqual(self.q.pending, "cancel")
        self.done(dict(state="reserved"))
        self.assertEqual(self.q.busy, "cancel")
        self.done(dict(state="idle", counts=dict(searching=1)))
        self.assertIsNone(self.q.ticket)
        self.assertIsNone(self.q.prompt)

    def test_retry_same_ticket_and_preserve_queue_age(self):
        self.q.join()
        ticket = self.q.ticket
        self.done(error="offline")
        self.assertIsNone(self.q.count)
        self.assertEqual(self.q.pending, "join")
        self.q.due = 0
        self.q.pump()
        self.assertEqual(self.q.ticket, ticket)
        self.done(dict(state="searching", joined=-45, counts=dict(searching=3)))
        self.q.send("poll")
        self.done(error="offline")
        self.assertEqual(self.q.count, 3)
        self.assertTrue(self.q.failed)
        self.q.receive(dict(state="searching", joined=-60), 70)
        self.assertEqual(self.q.started, 10)

    def test_session_change_ignores_old_response(self):
        self.q.pump()
        self.app.backend.session = "new"
        self.q.sync()
        self.done(dict(counts=dict(searching=10)))
        self.assertIsNone(self.q.count)

    def test_ready_never_launches_a_game(self):
        self.q.join()
        self.done(dict(state="ready", joined=-12, offer="abc", deadline=19, counts=dict(searching=0)))
        self.assertIsNone(self.q.ticket)
        self.q.notice.assert_called_once()
        self.app.start.assert_not_called()
