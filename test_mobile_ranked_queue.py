import unittest
from unittest.mock import Mock, patch

from mobile.ranked_queue import Search
from ranked_protocol import RULES


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.jobs = []
        self.time = 0
        self.session = 'one'
        self.api = Mock()
        self.measure = Mock(return_value={'p2p': dict(rtt=9, lost=0, jitter=1, spread=2)})
        self.q = Search(lambda: self.session, lambda *job: self.jobs.append(job),
                        self.api, self.measure, lambda: self.time)
        self.season = dict(id=2, number=1, official=False, name='test', state='active',
                           winner=0, participant=0)
        self.q.tick()

    def reply(self, state='idle', **fields):
        data = dict(game='UN6', protocol=8, rules=RULES, simulation=True, season=self.season,
                    server_time='2026-12-20T00:00:02Z', counts={'searching': 1}, state=state)
        if state != 'idle':
            data.update(joined='2026-12-20T00:00:00Z')
        if state in ('measuring', 'checking', 'reserved', 'ready'):
            data.update(offer='match', deadline='2026-12-20T00:00:12Z', nonce='a',
                        methods=['p2p', 'netplay', 'zerotier'], reported=False)
        self.api.return_value = dict(data, **fields)
        job, done = self.jobs.pop()
        done(job(), None)
        return self.api.call_args.args[3]

    def test_mobile_default_without_zerotier(self):
        from mobile.ranked_queue import route_methods
        for value in ('', '0.0.0.0', '127.0.0.1', '8.8.8.8', 'bad'):
            self.assertEqual(route_methods(value), ['netplay', 'p2p'])

    def test_netplay_only_rejects_direct_offer(self):
        self.reply()
        self.assertTrue(self.q.join('10.1.2.3', automatic=False))
        body = self.reply('reserved', quality=dict(method='p2p', rtt=20))
        self.assertEqual(body['methods'], ['netplay'])
        self.assertEqual(self.q.state, 'cancelling')
        self.assertEqual(self.reply()['action'], 'cancel')

    def test_android_zerotier_uses_configured_socket(self):
        import launcher_probe
        from unittest.mock import MagicMock
        main, vpn = MagicMock(), MagicMock()
        vpn.__enter__.return_value.getsockname.return_value = ('10.1.2.3', 5678)
        info = dict(methods=['zerotier'], host='127.0.0.1', port=1234, permit='00'*16)
        with patch.dict('os.environ', ANDROID_ARGUMENT='app'), \
                patch('launcher_probe.zerotier_networks.discover') as discover, \
                patch('launcher_probe.socket.socket', side_effect=[main, vpn]):
            launcher_probe.direct(info, '10.1.2.3', Mock(is_set=lambda: True))
        discover.assert_not_called()
        vpn.__enter__.return_value.bind.assert_called_once_with(('10.1.2.3', 0))

    def test_direct_blocked_or_disabled(self):
        import launcher_probe
        from threading import Event
        sample = dict(rtt=35, lost=0, jitter=1, spread=2)
        with patch.object(launcher_probe, 'relay_leg', return_value=sample), \
                patch.object(launcher_probe, 'direct', side_effect=PermissionError) as direct:
            for methods in (['netplay'], ['netplay', 'p2p']):
                measured = launcher_probe.measure(dict(methods=methods), '', Event())
                self.assertEqual(measured, dict(netplay=sample))
                self.assertEqual(direct.call_count, int('p2p' in methods))

    def join(self, local=''):
        self.reply()
        self.assertTrue(self.q.join(local))
        self.assertFalse(self.q.join())

    def advance(self, seconds=1):
        self.time += seconds
        self.q.tick()

    def finish_probe(self, error=None):
        job, done = self.jobs.pop(0)
        done(None if error else job(), error)

    def test_protocol_and_measurement(self):
        self.join('10.1.2.3')
        body = self.reply('searching')
        self.assertEqual(body, dict(game='UN6', action='join', protocol=8, ticket=self.q.ticket,
                                    rules=RULES, season_id=2, mobile_priority=True, methods=['zerotier','netplay','p2p']))
        self.advance()
        self.reply('measuring')
        self.advance()
        self.reply('checking')
        self.assertEqual(len(self.jobs), 1)
        self.finish_probe()
        self.assertEqual(self.measure.call_args.args[1], '10.1.2.3')
        report = self.reply('reserved')
        self.assertEqual((report['action'], report['nonce'], report['offer']), ('report','a','match'))
        self.assertEqual(report['samples'], self.measure.return_value)
        self.assertEqual(self.q.state, 'reserved')
        self.assertEqual(self.jobs, [])

    def test_inactive_or_incompatible(self):
        self.reply(season=dict(self.season, state='closed'))
        self.assertFalse(self.q.join())
        self.advance(5)
        self.reply(rules='old')
        self.assertFalse(self.q.join())

    def test_session_change(self):
        self.join()
        old = self.q.ticket
        self.reply('measuring')
        self.session = 'two'
        self.finish_probe()
        self.assertIsNone(self.q.ticket)
        body = self.reply()
        self.assertEqual((body['action'], body['ticket']), ('cancel', old))
        self.assertEqual(self.api.call_args.kwargs['extra_headers']['X-Netplay-Session'], 'one')
        self.assertFalse(self.jobs)

    def test_cancel_during_join_and_retry(self):
        self.join()
        self.q.cancel()
        self.reply('measuring')
        self.assertEqual(len(self.jobs), 1)
        self.jobs.pop()[1](None, OSError())
        self.advance()
        self.assertEqual(self.reply()['action'], 'cancel')
        self.assertIsNone(self.q.ticket)

    def test_cancel_timeout_ignores_late_result(self):
        self.join()
        self.reply('searching')
        self.q.cancel()
        self.advance(26)
        self.reply('searching')
        self.assertEqual(self.q.error, 'cancel_timeout')
        self.assertIsNone(self.q.ticket)

    def test_new_nonce_during_poll(self):
        self.join()
        self.reply('measuring')
        self.advance()
        self.finish_probe()
        self.reply('checking', nonce='b')
        self.finish_probe(OSError())
        body = self.reply('checking', nonce='b', reported=True)
        self.assertEqual((body['nonce'], body['samples']), ('b', {}))
        self.assertFalse(self.jobs)

    def test_cancel_stops_probe(self):
        self.join()
        self.reply('measuring')
        stop = self.q.stop
        self.q.cancel()
        self.assertTrue(stop.is_set())
        self.finish_probe()
        self.assertEqual(self.reply()['action'], 'cancel')
        self.assertFalse(self.jobs)

    def test_retry_same_ticket_and_expired_probe(self):
        self.join()
        ticket = self.q.ticket
        self.jobs.pop()[1](None, OSError())
        self.advance()
        self.assertEqual(self.reply('measuring')['ticket'], ticket)
        self.time += 11
        self.finish_probe()
        self.assertFalse(self.jobs)

    def test_shared_probe_simulated_routes(self):
        from unittest.mock import patch
        import launcher_probe
        self.q.measure = launcher_probe.measure
        self.join()
        self.reply('measuring')
        leg = dict(rtt=12, lost=1, jitter=2, spread=4)
        with patch('launcher_probe.direct', return_value=self.measure.return_value) as direct, \
                patch('launcher_probe.relay_leg', return_value=leg):
            self.finish_probe()
        self.assertEqual(direct.call_args.args[0]['methods'], ['netplay', 'p2p'])
        self.assertEqual(self.reply('reserved')['samples'], dict(self.measure.return_value, netplay=leg))

    def reserve(self):
        self.join()
        self.reply('reserved', opponent_tier=3, quality={'method': 'p2p', 'rtt': 22})

    def test_accept_once_then_ready(self):
        self.reserve()
        self.assertEqual((self.q.opponent_tier, self.q.quality['rtt']), (3, 22))
        self.assertFalse(self.q.answer('old', True))
        self.assertTrue(self.q.answer('match', True))
        self.assertFalse(self.q.answer('match', False))
        body = self.reply('reserved', accepted=True)
        self.assertEqual(body, dict(game='UN6', action='accept', offer='match',
                                    ticket=self.q.ticket, protocol=8))
        self.assertEqual(self.q.state, 'waiting')
        self.advance()
        self.reply('ready', series={'role': 'p1'})
        self.assertEqual(self.q.series, {'role': 'p1'})
        self.assertFalse(self.q.answer('match', True))

    def test_reject_to_idle(self):
        self.reserve()
        self.assertTrue(self.q.answer('match', False))
        self.assertEqual(self.q.state, 'rejecting')
        self.assertEqual(self.reply()['action'], 'reject')
        self.assertIsNone(self.q.ticket)

    def test_expiry_at_boundary_and_retry(self):
        self.reserve()
        self.q.answer('match', True)
        self.jobs.pop()[1](None, OSError())
        self.advance(1)
        self.assertEqual(self.reply('reserved')['action'], 'accept')
        self.advance(9)
        self.assertEqual(self.q.state, 'expired')
        self.assertFalse(self.q.answer('match', False))
        self.reply('reserved')
        self.assertEqual(self.q.state, 'expired')

    def test_late_poll_does_not_transfer_click(self):
        self.reserve()
        self.advance()
        self.q.answer('match', True)
        self.reply('reserved', offer='other')
        self.assertFalse(self.jobs)
        self.assertFalse(self.q.answer('match', False))
        self.assertTrue(self.q.answer('other', False))
        self.assertEqual(self.reply()['offer'], 'other')

    def test_same_offer_after_poll(self):
        self.reserve()
        self.advance()
        self.q.answer('match', False)
        self.reply('reserved')
        self.assertEqual(self.reply()['action'], 'reject')

    def test_queued_answer_expires_before_poll_returns(self):
        self.reserve()
        self.advance()
        self.q.answer('match', True)
        self.time = 10
        self.reply('reserved')
        self.assertFalse(self.jobs)
        self.assertEqual(self.q.state, 'expired')

    def test_session_changed_before_answer(self):
        self.reserve()
        self.session = 'two'
        self.assertFalse(self.q.answer('match', True))
        self.assertEqual(self.reply()['action'], 'cancel')

    def test_stale_offer_refresh(self):
        self.reserve()
        self.q.answer('match', False)
        self.jobs.pop()[1]('stale_offer', None)
        self.assertEqual(self.q.state, 'expired')
        self.q.tick()
        self.assertEqual(self.reply('searching')['action'], 'poll')
        self.assertIsNone(self.q.offer)

    def test_expired_before_worker_runs(self):
        self.reserve()
        self.q.answer('match', True)
        self.time = 11
        self.api.reset_mock()
        job, done = self.jobs.pop()
        done(job(), None)
        self.api.assert_not_called()
        self.assertEqual(self.q.state, 'expired')

    def test_error_arrives_after_timeout(self):
        self.reserve()
        self.q.answer('match', False)
        self.advance(10)
        self.jobs.pop()[1](None, OSError())
        self.advance()
        self.assertEqual(self.reply()['action'], 'poll')

    def test_already_accepted_and_cancellation(self):
        self.reserve()
        self.q.answer('match', True)
        self.jobs.pop()[1]('already_accepted', None)
        self.assertEqual(self.q.state, 'waiting')
        self.assertFalse(self.q.answer('match', False))
        self.q.cancel()
        self.assertEqual(self.reply()['action'], 'cancel')

    def test_expand_during_poll_does_not_replace_offer(self):
        self.join()
        self.reply('searching', expand_after=2)
        self.advance()
        self.q.expand(True)
        self.reply('reserved')
        self.assertEqual(self.q.state, 'reserved')
        self.assertFalse(self.jobs)
        self.assertTrue(self.q.answer('match', True))

    def test_cancel_wins_over_incoming_offer(self):
        self.join()
        self.reply('searching')
        self.advance()
        self.q.cancel()
        self.reply('reserved')
        self.assertFalse(self.q.answer('match', True))
        self.assertEqual(self.reply()['action'], 'cancel')

    def test_keep_limits_once_per_ticket(self):
        self.join()
        self.reply('searching', expand_after=2)
        self.assertTrue(self.q.expand_due)
        self.q.expand(False)
        self.advance()
        self.reply('searching', expand_after=2)
        self.assertFalse(self.q.expand_due)

    def test_transfer_ticket_once(self):
        self.reserve()
        ticket = self.q.ticket
        self.q.answer('match', True)
        self.reply('ready', series=dict(role='p1', status='preparing'))
        self.assertEqual(self.q.take_series(), dict(ticket=ticket, offer='match',
                                                   series=dict(role='p1', status='preparing')))
        self.assertEqual(self.q.season, self.season)
        self.assertIsNone(self.q.take_series())
        self.q.cancel()
        self.advance(30)
        self.assertFalse(self.jobs)
