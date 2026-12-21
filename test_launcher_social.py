import unittest
from unittest.mock import Mock, patch

import launcher_core
import netplay
from launcher_social import PlayerMenu, request


class ChallengeTests(unittest.TestCase):
    def test_both_roles_enter_same_private_match(self):
        cfg = dict(transport='challenge', test_code='12abcd345678', auto_load=False)
        for role in ('host', 'guest'):
            args = launcher_core.make_args(cfg, role, __file__)
            self.assertNotIn('--fetch-state', args)
            with patch.object(netplay, 'start_emulator_session', return_value=0) as start:
                self.assertEqual(netplay.main(list(map(str, args))), 0)
                options, host, public, _ = start.call_args.args
                self.assertEqual(host, role == 'host')
                self.assertFalse(public)
                self.assertEqual(options.session_epoch, cfg['test_code'])

    @patch('launcher_social.api_call')
    def test_authenticated_command(self, api):
        request('session', 'send', target=7, game='UN6')
        self.assertFalse(api.call_args.kwargs['follow_redirects'])
        self.assertEqual(api.call_args.kwargs['extra_headers'], {'X-Netplay-Session': 'session'})
        self.assertEqual(api.call_args.args[3], {'action':'send', 'target':7, 'game':'UN6'})

    def test_only_active_players_can_be_challenged(self):
        for status, count in [('offline', 2), ('playing', 2), ('active', 3)]:
            menu = Mock(incoming=None, player=dict(status=status, name='Player'))
            menu.app.ranked_queue.ticket = None
            PlayerMenu.main(menu)
            self.assertEqual(len(menu.page.call_args.args[1]), count)

    def test_stale_poll_does_not_interrupt_new_challenge(self):
        menu = Mock(sending=False, incoming=None, pending='new')
        PlayerMenu.update_invite(menu, {'outgoing': None}, 'old')
        menu.message.assert_not_called()
        PlayerMenu.update_invite(menu, {'outgoing': None}, 'new')
        menu.message.assert_called_once_with('social.expired')
