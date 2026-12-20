import unittest
from unittest.mock import Mock, patch

from launcher import Launcher
from launcher_account import ninja_request, search_key


class NinjaOriginTests(unittest.TestCase):
    def test_search_ignores_case_and_accents(self):
        self.assertEqual(search_key('México'), 'mexico')

    @patch('launcher_account.api_call')
    def test_request_uses_session_without_redirect(self, api):
        ninja_request('session', edit=True)
        self.assertIn('edit=1', api.call_args.args[2])
        selection = {'country': 'EC', 'village': 'konohagakure'}
        ninja_request('session', selection=selection)
        self.assertEqual(api.call_args.args[1:], ('POST', '/api/netplay/ninja/', selection))
        self.assertFalse(api.call_args.kwargs['follow_redirects'])
        self.assertEqual(api.call_args.kwargs['extra_headers'], {'X-Netplay-Session': 'session'})

    @patch('launcher.NinjaOrigin')
    def test_no_prompt_for_guest_complete_or_stale_session(self, origin):
        app = Mock(_ninja=None, dialog=None, _options=None, play_view_open=False)
        app.backend.session = ''
        Launcher._load_ninja(app)
        app._window_task.assert_not_called()
        app.backend.session = 'first'
        Launcher._load_ninja(app)
        done = app._window_task.call_args.args[2]
        done({'complete': True, 'badges': ['test']}, None)
        self.assertEqual(app.ninja_badges, ['test'])
        app.backend.session = 'second'
        done({'complete': False}, None)
        self.assertEqual(app.ninja_badges, ['test'])
        origin.assert_not_called()

    @patch('launcher_account.api_call')
    def test_band_matches_village_and_keeps_country_flag(self, api):
        from launcher_account import village_symbols
        symbols = village_symbols()
        self.assertEqual(len(symbols), 20)
        for code, art in symbols.items():
            api.return_value = {'village': code, 'badges': [{'icon': 'old'}, {'icon': 'flag'}]}
            data = ninja_request('verified')
            self.assertEqual(data['badges'][0]['band'], art['band'])
            self.assertEqual(data['badges'][1]['icon'], 'flag')
            self.assertNotEqual(art['icon'], art['band'])

    @patch('launcher.NinjaOrigin')
    def test_failed_grab_releases_panel_and_retries(self, origin):
        import tkinter as tk
        app = Mock(_ninja=None, dialog=None, _options=None, play_view_open=False)
        app.backend.running = False
        app._other_grab.return_value = False
        first, second = Mock(), Mock()
        origin.side_effect = [first, second]
        first.present.side_effect = tk.TclError('grab failed')
        first.close.side_effect = lambda: setattr(app, '_ninja', None)
        Launcher._load_ninja(app)
        done = app._window_task.call_args.args[2]
        done(dict(villages={'a': 'A'}, countries={'EC': 'Ecuador'}, icons={'a': 'png'}), None)
        first.close.assert_called_once()
        self.assertIsNone(app._ninja)
        app.after.call_args.args[1]()
        self.assertIs(app._ninja, second)
        second.present.assert_called_once()
