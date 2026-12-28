"""Android service presence uses the same authenticated polls as desktop."""
import unittest
from unittest.mock import Mock, patch

from discord_auth import AccountError
from mobile.presence import announce_playing


class PresenceTests(unittest.TestCase):
    def setUp(self):
        self.session = self.enterContext(patch('appdata.load_session', return_value=('demo', {})))
        self.api = self.enterContext(patch('discord_auth.api_call'))
        self.stop = Mock()
        self.stop.is_set.return_value = False
        self.stop.wait.return_value = True

    def test_signed_in_session_reports_playing_and_stops(self):
        announce_playing(self.stop)
        self.api.assert_called_once()
        self.assertEqual(self.api.call_args.args[1:],
                         ('POST', '/api/netplay/social/', {'action': 'poll', 'playing': True}))
        self.assertEqual(self.api.call_args.kwargs['extra_headers'], {'X-Netplay-Session': 'demo'})
        self.assertFalse(self.api.call_args.kwargs['follow_redirects'])
        self.stop.wait.assert_called_once_with(6)

    def test_connection_recovers_without_interrupting_match(self):
        self.api.side_effect = [AccountError('offline'), {}]
        self.stop.wait.side_effect = [False, True]
        announce_playing(self.stop)
        self.assertEqual(self.api.call_count, 2)

    def test_no_guest_or_stopped_heartbeat(self):
        self.session.return_value = ('', None)
        announce_playing(self.stop)
        self.session.return_value = ('demo', {})
        self.stop.is_set.return_value = True
        announce_playing(self.stop)
        self.api.assert_not_called()

    def test_replaced_or_expired_session_is_not_reused(self):
        self.session.side_effect = [('demo', {}), ('other', {}), ('demo', {})]
        self.stop.wait.return_value = False
        announce_playing(self.stop)
        self.api.assert_called_once()
        self.api.side_effect = AccountError('expired', 401)
        announce_playing(self.stop)
        self.assertEqual(self.api.call_count, 2)
