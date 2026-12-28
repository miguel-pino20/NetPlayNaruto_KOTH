"""Run from the project root with mobile/.venv/bin/python mobile/test_navigation.py."""
import os
import sys
import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('SDL_VIDEODRIVER', 'offscreen')
os.environ.setdefault('KIVY_NO_ARGS', '1')
from navigation import Navigation, Window, Button, TextInput, Switch, SDLController
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import ScreenManager, Screen, NoTransition
from kivy.uix.spinner import Spinner
from kivy.clock import Clock


class NavigationTest(unittest.TestCase):
    def setUp(self):
        self.tabs = ScreenManager(transition=NoTransition())
        Window.add_widget(self.tabs)
        self.hints = Label()
        self.row = BoxLayout()
        for name in ['play', 'settings']:
            self.tabs.add_widget(Screen(name=name))
        self.tabs.current_screen.add_widget(self.row)
        self.first, self.second, self.third = Button(), Switch(), TextInput(multiline=False)
        for w in (self.first, self.second, self.third):
            self.row.add_widget(w)
        self.profile = Button()
        self.tabs.get_screen('settings').add_widget(self.profile)
        pad = SDLController(embedded=True)
        self.s = pad.s
        self.index = self.s.SDL_JoystickAttachVirtual(1, 6, 15, 0)
        self.assertGreaterEqual(self.index, 0)
        import ctypes as c
        self.s.SDL_JoystickOpen.restype = c.c_void_p
        self.stick = c.c_void_p(self.s.SDL_JoystickOpen(self.index))
        self.nav = Navigation(self.tabs, self.tabs, self.hints, self.profile, pad)
        self.nav.tick(0)

    def tearDown(self):
        self.s.SDL_JoystickClose(self.stick)
        self.s.SDL_JoystickDetachVirtual(self.index)
        self.nav.close()
        Window.remove_widget(self.tabs)

    def press(self, button, held=False):
        self.s.SDL_JoystickSetVirtualButton(self.stick, button, 1)
        self.nav.tick(0)
        if not held:
            self.release(button)

    def release(self, button):
        self.s.SDL_JoystickSetVirtualButton(self.stick, button, 0)
        self.nav.tick(0)

    def test_automatic_update_waits_for_match_and_confirmation(self):
        from concurrent.futures import Future
        from types import SimpleNamespace
        from unittest.mock import Mock
        from main import MobileApp

        app = MobileApp()
        app.navigation, app.sections = self.nav, self.tabs
        app.update_check_button, app.update_download_button, app.update_install_button = Button(), Button(), Button()
        app.update_label = Label()
        app.localized_widgets = {}
        app.closed = app.busy = app.update_running = app.offer_update = False
        app.available_release = app.verified_release = None
        app.preflight = SimpleNamespace(pending=None)
        app.host_service_running = Mock(return_value=True)
        app.say, app.persist = Mock(), Mock()
        release = SimpleNamespace(version='v2.0')
        app.store_preview_worker = Mock()

        def submit(job):
            future = Future()
            try:
                future.set_result(job())
            except Exception as error:
                future.set_exception(error)
            return future

        app.store_preview_worker.submit.side_effect = submit
        with tempfile.TemporaryDirectory() as directory, patch('main.platform', 'android'), \
                patch('updater.find_update', return_value=release) as check, \
                patch('updates.download_update') as download, patch('updates.install_update') as install:
            app._user_data_dir = directory
            path = Path(directory) / 'host-status.json'
            path.write_text('{"phase":"playing"}')
            app.check_updates(automatic=True)
            app.check_updates(automatic=True)
            self.assertFalse(app.busy)
            Clock.tick()
            Clock.tick()
            check.assert_called_once_with('android')
            download.assert_called_once_with(directory, release)
            self.assertTrue(app.offer_update)
            app.offer_verified_update()
            self.assertIs(self.nav.scope(), self.tabs.current_screen)
            self.assertFalse((Path(directory) / 'host.stop').exists())
            self.nav.pause(True)
            path.write_text('{"phase":"stopped"}')
            app.offer_verified_update()
            self.assertTrue(app.offer_update)
            self.nav.pause(False)
            self.nav.tick(0)
            self.press(12)
            saved = self.nav.focus
            app.offer_verified_update()
            self.nav.tick(0)
            self.assertIsInstance(self.nav.scope(), Popup)
            self.press(12)
            self.assertEqual(self.nav.focus.text, 'Más tarde')
            self.press(0)
            app.offer_verified_update()
            self.assertIs(self.nav.focus, saved)
            install.assert_not_called()
            self.assertFalse(app.update_install_button.disabled)
            app.offer_update = True
            app.offer_verified_update()
            self.nav.tick(0)
            self.press(1)
            for _ in range(15):
                Clock.tick()
            self.assertIs(self.nav.focus, saved)
            install.assert_not_called()
            app.offer_update = True
            app.offer_verified_update()
            self.nav.tick(0)
            path.write_text('{"phase":"waiting"}')
            self.press(0)
            install.assert_not_called()
            self.assertTrue(app.offer_update)
            app.host_service_running.return_value = False
            path.write_text('{"phase":"stopped"}')
            app.offer_verified_update()
            self.nav.tick(0)
            self.press(0, held=True)
            self.nav.tick(0)
            self.release(0)
            install.assert_called_once_with(directory)
            self.assertIs(self.nav.focus, saved)
            download.side_effect = OSError('offline')
            app.check_updates(automatic=True)
            Clock.tick()
            Clock.tick()
            self.assertIn('offline', app.update_label.text)
            self.assertTrue(app.update_install_button.disabled)
            self.assertFalse(app.offer_update)
            check.return_value = None
            app.check_updates(automatic=True)
            Clock.tick()
            self.assertTrue(app.update_download_button.disabled)
            self.assertEqual(download.call_count, 2)

    def test_dialog(self):
        calls = []
        ok = Button()
        popup = Popup(content=ok)
        self.first.bind(on_release=lambda *_: popup.open(animation=False))
        ok.bind(on_release=lambda *_: calls.append(True))
        self.press(0, True)
        self.nav.tick(0)
        self.assertIs(self.nav.focus, ok)
        self.assertFalse(calls)
        self.release(0)
        self.press(0)
        self.assertEqual(calls, [True])
        self.press(6)
        self.assertEqual(self.tabs.current, 'play')
        popup.dismiss(animation=False)
        self.nav.tick(0)
        self.assertIs(self.nav.focus, self.first)

    def test_switch_field_pause(self):
        self.press(12)
        self.assertIs(self.nav.focus, self.second)
        self.press(0)
        self.assertTrue(self.second.active)
        self.press(12)
        self.press(0)
        self.assertTrue(self.third.focus)
        self.press(1)
        self.assertFalse(self.third.focus)
        self.nav.pause(True)
        self.press(6, True)
        self.nav.pause(False)
        self.nav.tick(0)
        self.assertEqual(self.tabs.current, 'play')
        self.release(6)
        self.press(6)
        self.assertEqual(self.tabs.current, 'settings')
        self.press(1)
        self.assertIs(self.nav.focus, self.third)
        self.press(4)
        self.assertIs(self.nav.focus, self.profile)

    def test_keyboard_and_layouts(self):
        self.nav.down(Window, 274)
        self.assertIs(self.nav.focus, self.second)
        for layout, hint in [('xbox', 'View'), ('switch', '+'), ('playstation', 'Share')]:
            self.nav.action('up', layout)
            self.assertIn(hint, self.hints.text)
        self.nav.touch()
        self.assertIsNone(self.nav.focus)

    def test_spinner(self):
        picker = Spinner(values=['a', 'b'], text='a')
        self.row.add_widget(picker)
        Clock.tick()
        self.press(11)
        self.assertIs(self.nav.focus, picker)
        self.press(0)
        Clock.tick()
        self.press(12)
        self.press(0)
        for _ in range(8):
            Clock.tick()
        self.assertEqual(picker.text, 'b')
        self.assertFalse(picker.is_open)


class UpdateStorageTests(unittest.TestCase):
    def test_cold_start_restores_account_and_zerotier_before_imports(self):
        # A fresh interpreter is essential: appdata caches paths on first import.
        import subprocess
        import json
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            files = base / 'files'
            settings = files / 'UN5 Netplay'
            settings.mkdir(parents=True)
            prefs = settings / 'mobile.json'
            prefs.write_text(json.dumps(dict(zt_address='10.42.1.2', guest_host='10.42.1.3')))
            (settings / 'session.json').write_text(json.dumps(dict(token='mock', account=dict(nick='sample', id=1))))
            env = dict(os.environ, ANDROID_PRIVATE=str(files), XDG_CONFIG_HOME=str(base / 'other'),
                       HOME=tmp, KIVY_HOME=str(base / 'kivy'), SDL_VIDEODRIVER='offscreen')
            check = """
import os
from unittest.mock import patch
from main import MobileApp
app = MobileApp()
app._user_data_dir = os.environ['ANDROID_PRIVATE']
with patch('discord_auth.DiscordMixin.acct_restore') as restore:
    app.build()
    restore.assert_called_once()
    assert app.account.session == 'mock'
    assert app.inputs['zt_address'].text == '10.42.1.2'
    assert app.host_ip.text == '10.42.1.3'
    app.inputs['zt_address'].text = '10.42.1.4'
    app.on_pause()
"""
            result = subprocess.run([sys.executable, '-c', check], cwd=Path(__file__).resolve().parent,
                                    env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr[-1200:])
            self.assertEqual(json.loads(prefs.read_text())['zt_address'], '10.42.1.4')


class PreparationTests(unittest.TestCase):
    def setUp(self):
        from main import MobileApp
        from unittest.mock import Mock
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        self.enterContext(patch('appdata.load_session', return_value=('', {})))
        self.enterContext(patch('appdata.DATA_DIR', Path(directory.name)))
        app = self.app = MobileApp()
        app._user_data_dir = directory.name
        app.watch_host = lambda: None
        app.poll_p2p_rooms = lambda *_: False
        self.root = app.build()
        Window.add_widget(self.root)
        app.hub.timer.cancel()
        app.prefs_path = Path(directory.name) / 'mobile.json'
        app.run_job = lambda job, done: done(job())
        app._start_service = Mock()
        app.active_mobile_session = Mock(return_value=False)
        self.flow = app.preflight
        self.device = self.flow.android = Mock()
        self.device.overlay_allowed.return_value = True
        self.device.document.return_value = 'Prueba.chd'
        self.device.intent.side_effect = lambda uri=None: uri or 'launcher'
        self.config = dict(game='un6', pine_slot=28011, role='host', overlay=False)
        self.nav = app.navigation
        import ctypes as c
        self.s = self.nav.pad.s
        self.index = self.s.SDL_JoystickAttachVirtual(1, 6, 15, 0)
        self.s.SDL_JoystickOpen.restype = c.c_void_p
        self.stick = c.c_void_p(self.s.SDL_JoystickOpen(self.index))
        self.nav.tick(0)

    def tearDown(self):
        self.app.closed = True
        self.flow.cancel()
        self.s.SDL_JoystickClose(self.stick)
        self.s.SDL_JoystickDetachVirtual(self.index)
        self.nav.close()
        Window.remove_widget(self.root)
        self.app.worker.shutdown()
        self.app.store_preview_worker.shutdown()

    def press(self, button):
        # Dispatch both SDL edges before advancing Kivy. A slow frame between
        # edges otherwise turns a single tap into a held directional input.
        self.nav.tick(0)
        for value in (1, 0):
            self.s.SDL_JoystickSetVirtualButton(self.stick, button, value)
            self.nav.tick(0)
        Clock.tick()

    def test_service_owns_only_automatic_game_launch(self):
        import json
        from unittest.mock import Mock
        from main import MobileApp
        activity, service, window = Mock(), Mock(), Mock()
        window.prepare.return_value = 'token'
        classes = {'org.kivy.android.PythonActivity': activity,
                   'org.un5.narutonetplay.ServiceHost': service,
                   'org.un5.narutonetplay.MatchWindow': window}
        config = dict(self.config, stop_file=str(Path(self.app.user_data_dir) / 'host.stop'))
        with patch.dict(sys.modules, {'android': Mock(), 'android.permissions': Mock(),
                                      'jnius': Mock(autoclass=classes.__getitem__)}):
            def start(intent):
                MobileApp._start_service(self.app, config, intent)
                return json.loads(service.start.call_args.args[-1])
            self.assertNotIn('match_window', start(None))
            intent = Mock()
            intent.getAction.return_value = 'android.intent.action.MAIN'
            self.assertNotIn('match_window', start(intent))
            self.device.open.assert_called_once_with(intent)
            window.prepare.assert_not_called()
            intent.getAction.return_value = 'android.intent.action.VIEW'
            self.assertEqual(start(intent)['match_window'], 'token')
            window.open.assert_called_once_with('token', intent)
            window.open.side_effect = RuntimeError('no activity')
            start(intent)
            window.cancel.assert_called_once_with('token')
            self.assertTrue(Path(config['stop_file']).exists())

    def test_pause_resume_discards_old_room_results(self):
        from concurrent.futures import Future
        app = self.app
        del app.watch_host, app.poll_p2p_rooms
        app.watch_host()
        old = Future()
        with patch.object(app.worker, 'submit', return_value=old), patch.object(app, 'refresh_host'), \
                patch.object(app, 'transport_mode', return_value='p2p') as mode:
            app.refresh_rooms(automatic=True)
            timer = app.host_timer
            rooms = app.room_timer
            self.assertTrue(app.on_pause())
            self.assertTrue(self.nav.paused)
            self.assertFalse(timer.is_triggered)
            self.assertFalse(rooms.is_triggered)
            app.on_resume()
            current = app.room_timer, app.host_timer
            app.on_resume()
            self.assertEqual(current, (app.room_timer, app.host_timer))
            self.assertFalse(self.nav.paused)
            mode.reset_mock()
            old.set_result([])
            Clock.tick()
            self.assertFalse(app._polling_p2p)
            mode.assert_not_called()
            app.suspend_polling()

    @patch('preflight.probe', return_value='C071D4C1')
    def test_confirm_game_switch(self, probe):
        self.flow.save('un6', dict(uri='content://new', name='new.iso'))
        self.flow.start(self.config)
        self.app._start_service.assert_not_called()
        self.press(0)
        self.app._start_service.assert_called_once_with(self.config, 'content://new')

    @patch('preflight.probe', return_value='688C83D6')
    def test_manual_and_auto_reuse_correct_game(self, probe):
        for auto in (False, True):
            self.app.hub.auto = auto
            self.flow.start(self.config)
            self.app._start_service.assert_called_with(self.config, 'launcher' if auto else None)
        self.device.intent.assert_called_once_with(None)
        self.device.pick.assert_not_called()

    @patch('preflight.probe', side_effect=[None, 'C071D4C1', '688C83D6'])
    def test_manual_retry_wrong_game(self, probe):
        self.app.hub.auto = False
        self.flow.start(self.config)
        for _ in range(2):
            self.app._start_service.assert_not_called()
            self.press(12)
            self.press(0)
        self.app._start_service.assert_called_once_with(self.config, None)

    @patch('preflight.probe', return_value=None)
    def test_choose_game_and_reuse(self, probe):
        from backend import load_preferences
        self.flow.start(self.config)
        self.press(0)
        result = self.device.pick.call_args.args[0]
        result('content://games/6')
        self.assertEqual(load_preferences(self.app.prefs_path)['game_documents']['un6']['name'], 'Prueba.chd')
        self.app._start_service.assert_called_once_with(self.config, 'content://games/6')
        self.flow.start(self.config)
        self.assertEqual(self.app._start_service.call_count, 2)
        self.device.pick.assert_called_once()

    @patch('preflight.probe', return_value=None)
    def test_picker_cancel_restore_focus(self, probe):
        self.press(6)
        self.nav.sync()
        previous = self.nav.focus
        self.flow.start(self.config)
        self.press(0)
        self.device.pick.call_args.args[0](None)
        self.nav.sync()
        self.assertIs(self.nav.focus, previous)
        self.assertIsNone(self.flow.pending)
        self.app._start_service.assert_not_called()

    @patch('preflight.probe', return_value='688C83D6')
    def test_overlay_permission_resume_or_skip(self, probe):
        config = dict(self.config, overlay=True)
        self.device.overlay_allowed.return_value = False
        self.flow.start(config)
        self.press(0)
        self.device.overlay_settings.assert_called_once()
        self.device.overlay_allowed.return_value = True
        self.flow.resume()
        Clock.tick()
        self.app._start_service.assert_called_once_with(config, 'launcher')
        self.device.overlay_allowed.return_value = False
        self.flow.start(config)
        self.press(12)
        self.press(0)
        self.app._start_service.assert_called_with(self.config, 'launcher')
        self.assertTrue(config['overlay'])

    @patch('preflight.probe', return_value=None)
    def test_revoked_grant_back_and_changed_session(self, probe):
        self.flow.save('un6', dict(uri='content://old', name='old.iso'))
        self.device.document.side_effect = OSError('gone')
        self.flow.start(self.config)
        self.press(1)
        self.assertIsNone(self.flow.pending)
        for _ in range(8):
            Clock.tick()
        self.flow.start(self.config)
        self.press(0)
        self.device.document.side_effect = None
        self.app.account.session = 'other'
        self.device.pick.call_args.args[0]('content://new')
        self.assertEqual(self.flow.documents['un6']['uri'], 'content://old')
        self.device.document.assert_called_with('content://old')
        self.assertIsNone(self.flow.pending)
        self.app._start_service.assert_not_called()

    @patch('preflight.probe', return_value='688C83D6')
    def test_cancel_during_probe_and_missing_emulator(self, probe):
        callbacks = []
        self.app.run_job = lambda job, done: callbacks.append(done)
        self.flow.start(self.config)
        self.press(0)
        callbacks.pop()(('688C83D6', None))
        self.app._start_service.assert_not_called()
        self.device.intent.side_effect = ValueError('missing')
        self.flow.start(self.config)
        callbacks.pop()(('688C83D6', None))
        self.assertIsNotNone(self.flow.popup)
        self.press(1)
        self.app._start_service.assert_not_called()


class MobileLayoutTest(unittest.TestCase):
    def setUp(self):
        self.portraits = self.enterContext(patch('lineup.character_portrait', return_value=None))
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, XDG_CONFIG_HOME=directory))
        self.enterContext(patch('appdata.DATA_DIR', Path(directory)))
        self.enterContext(patch('appdata.load_session', return_value=('', {})))

    def test_home_account_and_challenge(self):
        from main import MobileApp
        from navigation import controls
        from hub import summary
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            app = MobileApp()
            app._user_data_dir = directory
            app.watch_host = lambda: None
            app.poll_p2p_rooms = lambda *_: False
            root = app.build()
            app.prefs_path = Path(directory) / "mobile.json"
            Window.add_widget(root)
            nav = app.navigation
            hub = app.hub
            def press(action):
                nav.action(action, 'xbox')
                Clock.tick()
            try:
                Clock.tick()
                self.assertEqual(app.sections.current, 'home')
                press('accept')
                self.assertEqual(hub.home.battle.step, 'connection')
                press('back')
                press('down')
                press('down')
                press('accept')
                self.assertEqual(app.sections.current, 'koth')
                press('back')
                press('profile')
                self.assertEqual(app.sections.current, 'profile')
                press('social')
                self.assertEqual(app.sections.current, 'home')
                hub.toggles[0].active = False
                self.assertFalse(hub.toggles[1].active)
                hub.style.text = 'Storm'
                hub.go('home')
                press('down')
                self.assertIn('competitivo', app.menu_art.source)
                self.assertEqual(app.prefs['menu_style'], 'storm')
                self.assertFalse(app.prefs['auto_armsx2'])
                app.discord_verified = True
                app.account.session = 'dummy'
                app.run_job = lambda job, done: done(job())
                stats = dict(total=7, wins=5, losses=2, rate=71,
                             favorites=[dict(name='P1', uses=6, wins=5, rate=83)])
                self.assertEqual(list(summary(stats, True)), ['P1'])
                replies = {'history/?summary=1': {'stats': stats},
                           'ranked/un6/characters/': dict(lineup=[36]*5,
                                characters=[dict(id=36, code='tyy', name='Tayuya')]),
                           'ranked/un6/me/': dict(game='UN6', placed=False, season=1, placement_count=1, placement_total=5,
                                                  wins=1, losses=0, streak=1, best_streak=1),
                           'ranked/un6/board/?kind=world&page=1&code=': dict(kind='world', codes=[], code='', rows=[], page=1, pages=1),
                           'social/': dict(players=[dict(name='Rival', id=2, status='active')],
                                           private=True, stats=stats, layout={}),
                           'ninja/?lang=es&edit=0': {},
                           'ninja/?lang=es&edit=1': dict(villages={'a': 'A'}, countries={'b': 'B'})}
                def fake(session, endpoint, body=None):
                    self.assertEqual(session, 'dummy')
                    return replies[endpoint]
                with patch('hub.request', side_effect=fake):
                    for page in ('missions', 'profile', 'ranked', 'lineup', 'board', 'origin', 'editor',
                                 'collection', 'games'):
                        hub.go(page)
                        Clock.tick()
                        self.assertTrue(list(controls(hub.pages[page])))
                        press('down')
                        self.assertIsNotNone(nav.focus)
                    hub.go('lineup')
                    Clock.tick()
                    nav.sync()
                    for _ in range(6):
                        press('down')
                    self.assertEqual(nav.focus.text, 'Guardar')
                    press('accept')
                    self.assertEqual(app.status.text, 'Alineación guardada.')
                    hub.go('social')
                    hub.visitor(dict(name='Rival', id=2, status='active'), replies['social/'])
                    self.assertEqual(app.sections.current, 'visitor')
                    self.assertEqual(len(list(controls(hub.pages['visitor']))), 5)
                    hub.go('social')
                    with patch.object(app, 'start_session') as launch:
                        hub.pending = 42
                        reply = dict(state='accepted', game='UN6', code='0123456789ab')
                        hub.roster(dict(outgoing=reply))
                        launch.assert_called_once_with('host', challenge=reply)
                captured = []
                app.run_job = lambda job, done: captured.append(done)
                hub.job(lambda _: {}, lambda _: self.fail('stale response'))
                app.account.session = None
                captured[0]({})
            finally:
                hub.timer.cancel()
                nav.close()
                Window.remove_widget(root)
                app.worker.shutdown()
                app.store_preview_worker.shutdown()

    def test_home_header_touch(self):
        from i18n import tr
        from kivy.graphics import RoundedRectangle
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(True)
        home = hub.home
        app.account.account = dict(nick='Shinobi')
        app.banner_art.source = str(hub.assets / 'menu1.png')
        with patch('hub.request', return_value={}):
            for style in ('Acordeón', 'Storm'):
                hub.style.text = style
                home.show()
                settle()
                self.assertTrue(any(isinstance(shape, RoundedRectangle)
                                    and shape.texture is app.banner_art.texture
                                    for shape in home.canvas.before.children))
                tap(next(w for w in home.children if getattr(w, 'text', '') == 'Shinobi'))
                self.assertEqual(app.sections.current, 'profile')
                from navigation import controls
                tap(next(w for w in controls(nav.root) if getattr(w, 'text', '') == 'Atrás'))
                self.assertEqual(app.sections.current, 'home')
                tap(next(w for w in home.children if getattr(w, 'text', '') == tr('controls.options')))
                self.assertEqual(app.sections.current, 'settings')
                tap(next(w for w in controls(nav.root) if getattr(w, 'text', '') == 'Atrás'))
                self.assertEqual(app.sections.current, 'home')
        launch.assert_not_called()

    def test_header_return(self):
        for touch in (True, False):
            with self.subTest(touch=touch):
                app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
                hub.go('settings')
                settle()
                hub.go('help')
                settle()
                for button in (app.back_button, app.home_button):
                    self.assertGreaterEqual(button.y, app.sections.top)
                for part in nav.root.children:
                    if part.top <= app.sections.y:
                        self.assertFalse(any(isinstance(w, Button) for w in part.walk(restrict=True)))
                if touch:
                    tap(app.back_button)
                else:
                    press(1)
                settle()
                self.assertEqual(app.sections.current, 'settings')
                hub.go('help')
                settle()
                if touch:
                    tap(app.home_button)
                else:
                    nav.sync()
                    for _ in range(len(nav.sync())):
                        if nav.focus is app.home_button:
                            break
                        press(11)
                    self.assertIs(nav.focus, app.home_button)
                    press(0)
                settle()
                self.assertEqual(app.sections.current, 'home')
                self.assertEqual(nav.history, [])
                self.assertEqual(app.home_button.height, 0)
                launch.assert_not_called()
                self.doCleanups()

    def test_home_device_hints(self):
        from i18n import tr
        from home import PAD
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(False)
        home = hub.home
        app.account.account = dict(nick='Shinobi')
        for style in ('Acordeón', 'Storm'):
            hub.style.text = style
            for device in ('xbox', 'playstation', 'switch', 'keyboard'):
                app.language = {'xbox':'en', 'switch':'pt'}.get(device, 'es')
                nav.action('down', device)
                settle()
                labels = [w.text for w in home.children if isinstance(w, Label)]
                self.assertIn(tr('controls.social'), labels)
                for key in PAD[device]:
                    if key not in ('×', '○', '△'):
                        self.assertIn(key, labels)
            press(12)
            settle()
            self.assertEqual(home.device, nav.pad.layout)
            selected = home.index
            press(6)
            settle()
            self.assertEqual(app.sections.current, 'settings')
            press(1)
            settle()
            self.assertEqual((app.sections.current, home.index), ('home', selected))
            self.assertEqual(home.device, nav.pad.layout)
        launch.assert_not_called()

    def test_home_touch_styles(self):
        from kivy.uix.button import Button
        from i18n import tr
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(True)
        app.discord_verified = False
        app.account.session = ''
        home = hub.home

        def label(key):
            return next(w for w in home.children if getattr(w, 'text', '') == tr(key))

        hub.style.text = 'Acordeón'
        settle()
        home.set_count(3)
        settle()
        self.assertTrue(any(tr('queue.count', n=3) in getattr(w, 'text', '') for w in home.children))
        home.set_count(None)
        settle()
        self.assertTrue(any(tr('queue.count', n='—') in getattr(w, 'text', '') for w in home.children))
        tap(label('menu.collection'))
        self.assertTrue(home.expanded)
        for key in ('store.nav', 'menu.inventory', 'menu.games'):
            self.assertGreater(label(key).y, home.y)
        tap(label('menu.collection'))
        self.assertFalse(home.expanded)
        hub.style.text = 'Storm'
        settle()

        def arrows():
            return sorted((w for w in home.children if isinstance(w, Button)
                           and abs(w.width - home.width*.26) < 1), key=lambda w: w.y)

        down, up = arrows()
        tap(up)
        self.assertEqual(home.index, 5)
        tap(next(w for w in home.children if isinstance(w, Button)
                 and abs(w.width - home.width*.56) < 1 and w.height > home.height*.12))
        self.assertEqual(home.index, 6)
        for index in (7, 8, 6):
            tap(arrows()[0])
            self.assertEqual(home.index, index)
        tap(next(w for w in home.children if isinstance(w, Button) and w.text == tr('controls.back')))
        self.assertEqual((home.index, home.expanded), (5, False))
        tap(arrows()[0])
        self.assertEqual(home.index, 0)

    def test_storm_stick(self):
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(False)
        hub.style.text = 'Storm'
        settle()
        press.vertical(-30000)
        self.assertEqual(hub.home.index, 5)
        press(0)
        self.assertEqual(hub.home.index, 6)
        press.vertical(30000)
        self.assertEqual(hub.home.index, 7)
        press(1)
        self.assertEqual(hub.home.index, 5)
        launch.assert_not_called()

    def test_storm_swipe_and_pad(self):
        from kivy.base import EventLoop
        from kivy.metrics import dp
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(False)
        home = hub.home
        hub.style.text = 'Storm'
        settle()

        def swipe(*offsets):
            x, top, width, area = home.storm_bounds
            def point(n):
                return ((x+width/2)/(Window.width-1),
                        (top-area*.42+n*max(dp(56), area*.30))/(Window.height-1))
            event = tap.event_type('test', 1, point(0), is_touch=True, type_id='touch')
            EventLoop.post_dispatch_input('begin', event)
            for offset in offsets:
                event.move(point(offset))
                EventLoop.post_dispatch_input('update', event)
                settle()
            EventLoop.post_dispatch_input('end', event)
            settle()
            self.assertEqual(app.sections.current, 'home')
            self.assertIsNone(home.battle.step)

        def confirm():
            tap(next(w for w in home.children if getattr(w, 'storm_action', '') == 'accept'))

        swipe(1, 0)
        self.assertEqual(home.index, 0)
        swipe(-1)
        self.assertEqual(home.index, 5)
        confirm()
        self.assertEqual(home.index, 6)
        swipe(1)
        self.assertEqual(home.index, 7)
        press(12)
        self.assertEqual(home.index, 8)
        swipe(1)
        self.assertEqual(home.index, 6)
        press(1)
        self.assertEqual(home.index, 5)
        home.battle.focused = True
        swipe(1)
        self.assertFalse(home.battle.focused)
        self.assertEqual(home.index, 0)
        press(0)
        self.assertEqual(home.battle.step, 'connection')
        launch.assert_not_called()

    def test_battle_card_touch(self):
        from i18n import tr
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(True)
        app.discord_verified = False
        app.account.session = ''
        home = hub.home
        hub.style.text = 'Acordeón'
        settle()

        def find(text):
            return next(w for w in home.children if getattr(w, 'text', '') == text)

        tap(find(tr('menu.pvp')))
        self.assertFalse(find(tr('nick.none_sub')).shorten)
        tap(find('+   P2P'))
        self.assertEqual(home.battle.step, 'game')
        tap(find('UN6'))
        self.assertEqual(home.battle.step, 'action')
        self.assertGreater(find(tr('battle.search')).y, home.y)
        tap(find('× '+tr('nav.close_view')))
        self.assertFalse(home.battle.step)
        self.assertEqual(home.index, 0)

    def test_home_with_virtual_controller(self):
        from main import MobileApp
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            app = MobileApp()
            app._user_data_dir = directory
            app.watch_host = lambda: None
            app.poll_p2p_rooms = lambda *_: False
            root = app.build()
            app.prefs_path = Path(directory) / "mobile.json"
            Window.add_widget(root)
            nav, home = app.navigation, app.hub.home
            import ctypes as c
            s = nav.pad.s
            index = s.SDL_JoystickAttachVirtual(1, 6, 15, 0)
            s.SDL_JoystickOpen.restype = c.c_void_p
            stick = c.c_void_p(s.SDL_JoystickOpen(index))
            nav.tick(0)

            def press(button):
                for value in (1, 0):
                    s.SDL_JoystickSetVirtualButton(stick, button, value)
                    nav.tick(0)
                    Clock.tick()

            try:
                for style in ('Acordeón', 'Storm'):
                    app.hub.style.text = style
                    self.assertEqual(home.index, 0)
                    press(11)
                    self.assertEqual(home.index, 5)
                    press(14)
                    self.assertTrue(home.expanded)
                    self.assertEqual(home.index, 6)
                    press(12)
                    self.assertIn('inventario.png', app.menu_art.source)
                    press(12)
                    press(0)
                    self.assertEqual(app.sections.current, 'games')
                    with patch.object(app, 'export_match_state', wraps=app.export_match_state) as export:
                        if style == "Storm":
                            self.assertIn("UN6", nav.focus.text)
                            for _ in range(3):
                                press(11)
                        press(0)
                        export.assert_called_once_with('un5')
                        self.assertIn('Android 10', app.status.text)
                        for label in ('Descargar juego UN5', 'Descargar BIOS UN5', 'Descargar estado UN6'):
                            press(12)
                            self.assertEqual(nav.focus.text, label)
                        press(0)
                        self.assertEqual(export.call_count, 2)
                        export.assert_called_with('un6')
                    press(1)
                    self.assertEqual((app.sections.current, home.index), ('home', 8))
                    press(1)
                    self.assertEqual((home.expanded, home.index), (False, 5))
                    press(6)
                    self.assertEqual(app.sections.current, 'settings')
                    press(1)
                    press(4)
                    self.assertEqual(app.sections.current, 'profile')
                    press(1)
                    self.assertEqual(app.sections.current, 'home')
                from concurrent.futures import Future
                app.account.session = 'test-only'
                app.discord_verified = True
                app.hub.timer.cancel()
                battle = home.battle
                battle.update_players(dict(players=[
                    dict(id=n, status='offline' if n else 'active', name=f'Jugador {n}')
                    for n in range(45)]))
                for style in ('Acordeón', 'Storm'):
                    app.hub.style.text = style
                    press(3)
                    self.assertTrue(battle.focused)
                    press(11)
                    self.assertEqual(battle.player, 44)
                    press(0)
                    self.assertIsInstance(nav.scope(), Popup)
                    self.assertEqual(len(nav.sync()), 2)
                    press(1)
                    for _ in range(10):
                        Clock.tick()
                    press(12)
                    self.assertIs(nav.scope(), app.sections.current_screen)
                    self.assertEqual(battle.player, 0)
                    press(0)
                    self.assertEqual(len(nav.sync()), 3)
                    press(12)
                    press(0)
                    self.assertEqual(nav.scope().title, 'Combate libre · Elige el juego')
                    with patch.object(app.hub, 'social') as send:
                        press(0)
                        send.assert_called_once_with('send', app.hub.sent, target=0, game='UN5')
                    press(13)
                    self.assertFalse(battle.focused)
                    press(0)
                    self.assertEqual(battle.step, 'connection')
                    press(3)
                    press(1)
                    self.assertEqual(battle.step, 'connection')
                    for transport in range(3):
                        battle.connection = transport
                        press(0)
                        press(0)
                        self.assertEqual(battle.step, 'action')
                        with patch.object(app, 'start_host') as create:
                            press(0)
                            create.assert_called_once()
                        press(12)
                        waiting = dict(id='1', ip='10.1.2.3', game='un6', status='waiting')
                        running = dict(waiting, id='2', status='playing')
                        rooms, late = Future(), Future()
                        with patch.object(app.worker, 'submit', side_effect=[rooms, late]):
                            press(0)
                            self.assertEqual(battle.step, 'rooms')
                            rooms.set_result([waiting, running])
                            Clock.tick()
                            with patch.object(app, 'start_session') as join:
                                press(0)
                                self.assertEqual(join.call_args.kwargs['battle'][2], '1')
                            stream = Future()
                            with patch.object(app.store_preview_worker, 'submit', return_value=stream) as submit:
                                press(12)
                                self.assertEqual(submit.call_args.args[2], transport == 2)
                                self.assertEqual(battle.table.action(), ('battle.checking', False))
                                with patch.object(app, 'begin_pvp_watch') as watch, patch('room_table.platform', 'android'):
                                    press(0)
                                    watch.assert_not_called()
                                    details = ('host:47401', 'un6', 'tag', 'key')
                                    stream.set_result(details)
                                    Clock.tick()
                                    press(0)
                                    watch.assert_called_once_with(details)
                            press(10)
                            self.assertEqual(battle.table.toolbar, 0)
                            press(0)
                            self.assertEqual(app.sections.current, 'settings')
                            self.assertIs(nav.focus, app.nat_button)
                            press(1)
                            self.assertEqual(app.sections.current, 'home')
                            press(1)
                            self.assertIsNone(battle.table.toolbar)
                            press(9)
                            with patch.object(app, 'refresh_rooms'):
                                press(0)
                            self.assertEqual(app.sections.current, 'play')
                            self.assertIs(nav.focus, app.host_ip if transport == 2 else app.ipv6_invite)
                            press(1)
                            press(1)
                            press(2)
                            press(1)
                            late.set_result([running])
                            Clock.tick()
                            self.assertEqual(battle.rooms, [])
                            self.assertEqual(battle.step, 'action')
                        press(1)
                        press(1)
                    press(1)
                    self.assertIsNone(battle.step)
            finally:
                s.SDL_JoystickClose(stick)
                s.SDL_JoystickDetachVirtual(index)
                app.hub.timer.cancel()
                nav.close()
                Window.remove_widget(root)
                app.worker.shutdown()
                app.store_preview_worker.shutdown()

    def test_virtual_match_controls(self):
        import ctypes as c
        import json
        import pvp_restart
        from main import MobileApp

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            app = MobileApp()
            app._user_data_dir = directory
            app.watch_host = lambda: None
            app.poll_p2p_rooms = lambda *_: False
            root = app.build()
            app.prefs_path = Path(directory) / 'mobile.json'
            Window.add_widget(root)
            nav = app.navigation
            s = nav.pad.s
            index = s.SDL_JoystickAttachVirtual(1, 6, 15, 0)
            s.SDL_JoystickOpen.restype = c.c_void_p
            stick = c.c_void_p(s.SDL_JoystickOpen(index))
            stop = Path(directory) / 'host.stop'
            status, command = pvp_restart.paths(stop)

            def press(button):
                for value in (1, 0):
                    s.SDL_JoystickSetVirtualButton(stick, button, value)
                    nav.tick(0)
                    Clock.tick()

            def select(widget):
                for _ in range(len(nav.sync())):
                    if nav.focus is widget:
                        return
                    press(12)
                self.fail('Control inaccessible')

            try:
                app.hub.timer.cancel()
                app.sections.current = 'play'
                app.match_roles.current = 'host'
                nav.tick(0)
                select(app.pvp_spectator_switch)
                press(0)
                self.assertFalse(app.guest_spectators.active)
                self.assertFalse(json.loads(app.prefs_path.read_text())['spectators'])
                press(0)
                self.assertTrue(app.guest_spectators.active)
                state = dict(phase='playing', role='host')
                with patch.object(app, 'open_emulator') as resume:
                    for action, button in [('request', 0), ('reject', 1), ('accept', 0)]:
                        phase = 'ready' if action == 'request' else 'incoming'
                        status.write_text(json.dumps(dict(phase=phase, id=action)))
                        app.refresh_pvp_restart(state)
                        if action == 'request':
                            select(app.restart_buttons['host'])
                        else:
                            nav.tick(0)
                            Clock.tick()
                            nav.tick(0)
                            self.assertIs(nav.scope(), app.restart_popup)
                            press(6)
                            self.assertEqual(app.sections.current, 'play')
                        press(button)
                        self.assertEqual(pvp_restart.read(command), dict(action=action, id=action))
                        self.assertIsNone(app.restart_popup)
                        self.assertIs(nav.scope(), app.sections.current_screen)
                    self.assertEqual(resume.call_count, 2)
                app.refresh_pvp_restart(dict(phase='stopped'))
                with patch.object(app, 'refresh_rooms'):
                    app.match_roles.current = 'guest'
                    app.client_transport.text = 'Netplay'
                    for _ in range(18):
                        Clock.tick()
                    select(app.guest_spectators)
                    press(0)
                    self.assertFalse(app.pvp_spectator_switch.active)
                    self.assertTrue(app.on_pause())
                    s.SDL_JoystickSetVirtualButton(stick, 0, 1)
                    nav.tick(0)
                    app.on_resume()
                    nav.tick(0)
                    self.assertIs(nav.focus, app.guest_spectators)
                    self.assertFalse(app.guest_spectators.active)
                    s.SDL_JoystickSetVirtualButton(stick, 0, 0)
                    nav.tick(0)
                    status.write_text(json.dumps(dict(phase='incoming', id='old')))
                    app.refresh_pvp_restart(dict(phase='playing', role='guest'))
                    nav.tick(0)
                    Clock.tick()
                    nav.tick(0)
                    status.unlink()
                    command.unlink()
                    press(0)
                    self.assertFalse(command.exists())
                    self.assertIsNone(app.restart_popup)
                    self.assertIs(nav.focus, app.guest_spectators)
                app.match_roles.current = 'watch'
                for _ in range(18):
                    Clock.tick()
                select(app.pvp_watch_code)
                press(12)
                self.assertEqual(nav.focus.text, 'Observar partida')
                app.pvp_watch_address.text = '192.168.1.5'
                with patch('main.platform', 'android'), patch.object(app, 'active_mobile_session', return_value=False), \
                        patch.object(app, 'begin_pvp_watch') as watch:
                    app.pvp_watch_code.text = 'mal'
                    press(0)
                    watch.assert_not_called()
                    self.assertIn('no es válido', app.status.text)
                    app.pvp_watch_code.text = 'un5-' + 'a'*16 + '-' + 'b'*32
                    press(0)
                    watch.assert_called_once()
                press(12)
                self.assertEqual(nav.focus.text, 'Desconectar')
                press(0)
                self.assertTrue(stop.is_file())
            finally:
                s.SDL_JoystickClose(stick)
                s.SDL_JoystickDetachVirtual(index)
                nav.close()
                Window.remove_widget(root)
                app.worker.shutdown()
                app.store_preview_worker.shutdown()

    def test_player_drag_touch(self):
        from kivy.base import EventLoop
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(True)
        battle = hub.home.battle
        battle.update_players(dict(players=[dict(id=i, name=f'Rival {i}', status='active')
                                           for i in range(36)]))
        for style in ('Acordeón', 'Storm'):
            hub.style.text = style
            battle.player = 0
            hub.home.refresh()
            settle()
            left, top, width, step, count, start = battle.player_bounds
            def swipe(*offsets):
                def point(n):
                    return ((left+width/2)/(Window.width-1), (top+(n-1.5)*step)/(Window.height-1))
                event = tap.event_type('test', 1, point(0), is_touch=True, type_id='touch')
                EventLoop.post_dispatch_input('begin', event)
                for offset in offsets:
                    event.move(point(offset))
                    EventLoop.post_dispatch_input('update', event)
                    settle()
                EventLoop.post_dispatch_input('end', event)
                settle()
                self.assertIs(nav.scope(), app.sections.current_screen)
            swipe(1, 2)
            self.assertEqual(battle.player_bounds[-1], 2)
            swipe(1, 0)
            self.assertEqual(battle.player_bounds[-1], 2)
            swipe(-3)
            self.assertEqual(battle.player_bounds[-1], 0)
            swipe(-1)
            self.assertEqual(battle.player_bounds[-1], 0)
        launch.assert_not_called()

    def test_player_menu_touch(self):
        from navigation import controls
        from i18n import tr
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(True)
        player = dict(name='Rival', status='active', id=19)
        battle = hub.home.battle
        battle.update_players(dict(players=[player]))
        settle()
        tap(next(w for w in hub.home.children if getattr(w, 'text', '') == 'Rival'))
        settle()
        popup = nav.scope()
        self.assertIsInstance(popup, Popup)
        self.assertLessEqual(popup.width, popup.size_hint_max_x)
        def hit(title):
            tap(next(w for w in controls(popup) if w.text == title))
            settle()
        hit(tr('social.challenge'))
        self.assertEqual(popup.title, tr('social.game'))
        hit(tr('controls.back'))
        self.assertEqual(popup.title, 'Rival')
        hit(tr('social.challenge'))
        with patch.object(hub, 'send_challenge') as send:
            hit('UN6')
            send.assert_called_once_with(19, 'UN6')
        self.assertEqual(app.sections.current, 'home')
        launch.assert_not_called()

    def test_profile_history_touch(self):
        from navigation import controls
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(True)
        app.account.account = dict(nick='Shinobi')
        stats = dict(total=3, wins=2, losses=1, rate=66.7, favorites=[])
        def response(session, endpoint, body=None):
            return dict(stats=stats) if endpoint.startswith('history') else {}
        self.enterContext(patch('hub.request', side_effect=response))
        self.enterContext(patch('backend.history_portraits', return_value={}))
        fights = [dict(date='2026-12-22T16:30:00+00:00', outcome='Victoria', rival=f'Rival {i}',
                       event='UN6', players=[dict(name='Shinobi', character='Gaara'),
                                             dict(name=f'Rival {i}', character='Haku')],
                       score=dict(p1=2, p2=1, draws=0)) for i in range(3)]
        self.enterContext(patch('discord_auth.api_call', return_value=dict(page=1, pages=1, fights=fights)))
        hub.go('profile')
        settle()
        history = next(w for w in controls(hub.pages['profile']) if w.text == 'Historial de peleas')
        hub.pages['profile'].parent.scroll_to(history, animate=False)
        settle()
        tap(history)
        settle()
        self.assertEqual(app.sections.current, 'history')
        cards = list(controls(app.history_rows))
        self.assertEqual(len(cards), 3)
        for button in cards:
            tile = button.parent
            panel = tile.children[-1]
            self.assertEqual(panel.pos, button.pos)
            self.assertEqual(panel.size, button.size)
        self.assertLess(cards[2].top, cards[0].y)
        tap(cards[0])
        settle()
        self.assertIsInstance(nav.scope(), Popup)
        self.assertIn('Victoria', nav.scope().title)
        tap(next(controls(nav.scope())))
        settle()
        self.assertEqual(app.sections.current, 'history')

    def test_virtual_profile_history(self):
        import ctypes as c
        from main import MobileApp
        from navigation import controls
        from discord_auth import AccountError
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            app = MobileApp()
            app._user_data_dir = directory
            app.watch_host = lambda: None
            app.poll_p2p_rooms = lambda *_: False
            root = app.build()
            Window.add_widget(root)
            app.hub.timer.cancel()
            app.account.account = dict(nick='Shinobi', username='shinobi_demo')
            app.account.session = 'demo'
            app.discord_verified = True
            app.run_job = lambda job, done: done(job())
            nav = app.navigation
            s = nav.pad.s
            index = s.SDL_JoystickAttachVirtual(1, 6, 15, 0)
            s.SDL_JoystickOpen.restype = c.c_void_p
            stick = c.c_void_p(s.SDL_JoystickOpen(index))
            nav.tick(0)

            def press(button):
                for value in (1, 0):
                    s.SDL_JoystickSetVirtualButton(stick, button, value)
                    nav.tick(0)
                    Clock.tick()

            def settle():
                for _ in range(8):
                    Clock.tick()

            names = ['Kakashi', 'Sasuke', 'Gaara', 'Haku', 'Hinata']
            favorites = [dict(name=name, uses=10-i, wins=6-i, rate=(6-i)*100/(10-i),
                              portrait=name) for i, name in enumerate(names)]
            stats = dict(total=40, wins=20, losses=16, rate=50, favorites=favorites)
            origin = dict(village='konohagakure', country='EC', badges=[
                dict(labels=['Hoja', 'Leaf', 'Folha']), dict(labels=['Ecuador']*3, icon='invalid')])
            replies = {'history/?summary=1': dict(stats=stats), 'ninja/?lang=es&edit=0': origin,
                       'social/': dict(layout={}, un6_badge=dict(name='Genin', division='II'),
                                       un6_card=dict(pc=405))}
            fights = [dict(date='2026-12-22T16:30:00+00:00', outcome='Victoria', rival=f'Rival {i}',
                           event='UN6', players=[dict(name='Shinobi', character=names[i]),
                                                 dict(name=f'Rival {i}', character='Gaara')],
                           score=dict(p1=2, p2=1, draws=0)) for i in range(5)]
            pages = [dict(page=1, pages=2, fights=fights), dict(page=2, pages=2, fights=fights[:1]),
                     dict(page=1, pages=1, fights=[])]
            def response(session, endpoint, body=None):
                if not origin and endpoint.startswith('ninja/'):
                    raise AccountError('offline')
                return replies[endpoint]

            try:
                with patch('hub.request', side_effect=response), patch('discord_auth.api_call', side_effect=pages), \
                        patch('backend.history_portraits', return_value={}):
                    press(4)
                    settle()
                    page = app.hub.pages['profile']
                    labels = [w.text for w in page.walk() if isinstance(w, Label)]
                    self.assertIn('Hoja', labels)
                    self.assertIn('Ecuador', labels)
                    self.assertIn('50.0%', labels)
                    history = next(controls(page))
                    self.assertIs(nav.focus, history)
                    for _ in range(5):
                        press(14)
                    favorite = nav.focus
                    press(0)
                    settle()
                    self.assertEqual(nav.scope().title, names[0])
                    press(0)
                    self.assertIs(nav.focus, favorite)
                    for _ in range(5):
                        press(13)
                    press(0)
                    settle()
                    self.assertEqual(app.sections.current, 'history')
                    cards = list(controls(app.history_rows))
                    self.assertEqual(len(cards), 5)
                    self.assertIs(nav.focus, cards[0])
                    self.assertEqual(app.history_rows.parent.parent.scroll_y, 1)
                    if app.history_rows.cols == 2:
                        press(14)
                        self.assertIs(nav.focus, cards[1])
                        press(13)
                        self.assertIs(nav.focus, cards[0])
                    for _ in range(4 // app.history_rows.cols):
                        press(12)
                    settle()
                    self.assertIs(nav.focus, cards[4])
                    self.assertLess(app.history_rows.parent.parent.scroll_y, 1)
                    press(0)
                    settle()
                    self.assertIsInstance(nav.scope(), Popup)
                    press(12)
                    press(1)
                    for _ in range(15):
                        Clock.tick()
                    self.assertIs(nav.focus, cards[4])
                    press(12)
                    self.assertIs(nav.focus, app.history_next)
                    press(0)
                    settle()
                    self.assertEqual(app.history_page, 2)
                    self.assertTrue(app.history_next.disabled)
                    press(12)
                    self.assertIs(nav.focus, app.history_previous)
                    press(0)
                    settle()
                    self.assertFalse(list(controls(app.history_rows)))
                    press(1)
                    self.assertIs(nav.focus, history)
                    replies['history/?summary=1'] = {}
                    app.hub.refresh('profile')
                    self.assertIn('Pulsa Actualizar para cargar tu perfil.', [w.text for w in page.walk()
                                                                            if isinstance(w, Label)])
                    replies['history/?summary=1'] = dict(stats=stats)
                    origin.clear()
                    app.hub.refresh('profile')
                    self.assertIn('Actualizar', app.status.text)
            finally:
                s.SDL_JoystickClose(stick)
                s.SDL_JoystickDetachVirtual(index)
                nav.close()
                Window.remove_widget(root)
                app.worker.shutdown()
                app.store_preview_worker.shutdown()

    def test_profile_editor_and_visitor(self):
        import ctypes as c
        from kivy.base import EventLoop
        from kivy.input.motionevent import MotionEvent
        from main import MobileApp
        from navigation import controls
        from profile_editor import DEFAULT_LAYOUT, ProfilePreview

        class Touch(MotionEvent):
            def depack(self, args):
                self.sx, self.sy = args
                self.profile = ['pos']
                super().depack(args)

        def gesture(widget, dx=0, dy=0, fraction=.5):
            x, y = widget.to_window(widget.x + widget.width*fraction, widget.center_y)
            scale = lambda a, b: (a/(Window.width-1), b/(Window.height-1))
            touch = Touch('test', 1, scale(x, y), is_touch=True, type_id='touch')
            EventLoop.post_dispatch_input('begin', touch)
            if dx or dy:
                touch.move(scale(x+dx, y+dy))
                EventLoop.post_dispatch_input('update', touch)
            EventLoop.post_dispatch_input('end', touch)
            Clock.tick()

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            app = MobileApp()
            app._user_data_dir = directory
            app.watch_host = lambda: None
            app.poll_p2p_rooms = lambda *_: False
            root = app.build()
            Window.add_widget(root)
            hub, nav = app.hub, app.navigation
            hub.timer.cancel()
            app.account.session = 'test'
            app.account.account = dict(nick='Owner')
            app.discord_verified = True
            app.run_job = lambda job, done: done(job())
            app.backdrop.source = str(hub.assets / 'menu1.png')
            app.character_art.source = str(hub.assets.parent / 'characters/kakashi.png')
            s = nav.pad.s
            index = s.SDL_JoystickAttachVirtual(1, 6, 15, 0)
            s.SDL_JoystickOpen.restype = c.c_void_p
            stick = c.c_void_p(s.SDL_JoystickOpen(index))
            nav.tick(0)

            def press(button):
                for value in (1, 0):
                    s.SDL_JoystickSetVirtualButton(stick, button, value)
                    nav.tick(0)
                    Clock.tick()

            def settle():
                for _ in range(5):
                    EventLoop.idle()

            def preview(name):
                return next(w for w in hub.pages[name].walk() if isinstance(w, ProfilePreview))

            saves = []
            original = dict(private=False, layout=dict(DEFAULT_LAYOUT, zoom=125))
            player = dict(name='Rival', status='active', id=19)
            stats = dict(total=938, wins=700, losses=238, rate=74.6,
                         favorites=[dict(name='Haku', uses=501, wins=350, rate=69.9)])
            remote = dict(private=True, layout=dict(DEFAULT_LAYOUT, left=77), stats=stats)
            def fake(session, endpoint, body=None):
                if endpoint.startswith('history'):
                    return dict(stats=stats)
                if endpoint.startswith('ninja'):
                    return {}
                if body['action'] == 'poll':
                    return dict(players=[player])
                if body['action'] == 'profile':
                    return remote
                if 'layout' in body:
                    saves.append(body)
                    return body
                return original

            try:
                with patch('hub.request', side_effect=fake):
                    press(4)
                    for _ in range(3):
                        press(12)
                    edit = nav.focus
                    self.assertEqual(edit.text, 'Privacidad y encuadre')
                    press(0)
                    settle()
                    scene = preview('editor')
                    buttons = list(controls(hub.pages['editor']))
                    self.assertIs(nav.focus, buttons[0])
                    press(0)
                    for _ in range(6):
                        press(12)
                    press(14)
                    self.assertEqual(scene.layout['zoom'], 130)
                    press(12)
                    press(13)
                    self.assertEqual(scene.layout['x'], 45)
                    press(1)
                    self.assertIs(nav.focus, edit)
                    self.assertFalse(saves)
                    self.assertEqual(preview('profile').layout['zoom'], 125)
                    press(0)
                    settle()
                    scene = preview('editor')
                    buttons = list(controls(hub.pages['editor']))
                    gesture(buttons[6], fraction=.8)
                    self.assertGreater(scene.layout['zoom'], 150)
                    gesture(scene.frame, 12, 12)
                    self.assertLess(scene.layout['x'], 50)
                    self.assertGreater(scene.layout['y'], 50)
                    gesture(buttons[5])
                    gesture(buttons[6], fraction=.3)
                    gesture(scene.frame, 20, 12)
                    self.assertGreater(scene.layout['left'], 50)
                    self.assertGreater(scene.layout['bottom'], 5)
                    gesture(buttons[1])
                    self.assertEqual(scene.layout, DEFAULT_LAYOUT)
                    gesture(buttons[2])
                    self.assertFalse(saves)
                    self.assertEqual(app.sections.current, 'profile')
                    nav.sync()
                    nav.tick(0)
                    press(0)
                    settle()
                    press(0)
                    press(12)
                    press(0)
                    self.assertEqual(preview('editor').layout, DEFAULT_LAYOUT)
                    press(12)
                    press(12)
                    press(0)
                    self.assertEqual(len(saves), 1)
                    self.assertTrue(saves[0]['private'])
                    self.assertEqual(saves[0]['layout'], DEFAULT_LAYOUT)
                    self.assertIs(nav.focus, edit)
                    self.assertEqual(preview('profile').layout, DEFAULT_LAYOUT)
                    press(0)
                    settle()
                    scene = preview('editor')
                    buttons = list(controls(hub.pages['editor']))
                    gesture(buttons[5])
                    gesture(buttons[6], fraction=.4)
                    gesture(scene.frame, 14, 6)
                    changed = scene.layout.copy()
                    with patch('hub.request', return_value={'private': False}):
                        gesture(buttons[3])
                    self.assertEqual(app.sections.current, 'editor')
                    self.assertIn('No se confirmó', app.status.text)
                    gesture(buttons[3])
                    self.assertEqual(saves[-1]['layout'], changed)
                    self.assertEqual(preview('profile').layout, changed)
                    nav.tick(0)
                    press(3)
                    press(12)
                    selected = nav.focus
                    press(0)
                    settle()
                    self.assertEqual(app.sections.current, 'visitor')
                    labels = [w.text for w in hub.pages['visitor'].walk() if isinstance(w, Label)]
                    self.assertIn('Haku', labels)
                    self.assertIn('Rival', labels)
                    self.assertNotIn('Owner', labels)
                    self.assertFalse(any('938' in v or '501' in v or '%' in v for v in labels))
                    self.assertEqual(preview('visitor').layout['left'], 77)
                    self.assertNotEqual(preview('visitor').character.source, app.character_art.source)
                    for _ in range(3):
                        press(12)
                    self.assertEqual(nav.focus.text, 'Haku')
                    press(0)
                    settle()
                    self.assertIsInstance(nav.scope(), Popup)
                    self.assertFalse(any('%' in w.text for w in nav.scope().walk() if isinstance(w, Label)))
                    press(0)
                    press(12)
                    self.assertEqual(nav.focus.text, 'Ver encuadre')
                    press(0)
                    settle()
                    self.assertEqual(nav.scope().title, 'Rival')
                    press(0)
                    press(1)
                    self.assertIs(nav.focus, selected)
                    remote['private'] = False
                    press(0)
                    settle()
                    self.assertIn('938', [w.text for w in hub.pages['visitor'].walk() if isinstance(w, Label)])
                    press(1)
                    self.assertIs(nav.focus, selected)
            finally:
                app.closed = True
                s.SDL_JoystickClose(stick)
                s.SDL_JoystickDetachVirtual(index)
                nav.close()
                Window.remove_widget(root)
                app.worker.shutdown()
                app.store_preview_worker.shutdown()

    def test_framing_touch(self):
        self.framing_flow(True)

    def test_framing_virtual_pad(self):
        self.framing_flow(False)

    def framing_flow(self, touch):
        from kivy.base import EventLoop
        from kivy.input.motionevent import MotionEvent
        from navigation import controls
        from profile_editor import DEFAULT_LAYOUT, ProfilePreview

        class Finger(MotionEvent):
            def depack(self, args):
                self.sx, self.sy = args
                self.profile = ['pos']
                super().depack(args)

        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        app.backdrop.source = str(hub.assets / 'menu1.png')
        app.character_art.source = str(hub.assets.parent / 'characters/kakashi.png')
        saved = []
        def request(session, endpoint, body=None):
            if endpoint != 'social/':
                return {}
            if body.get('layout'):
                saved.append(body['layout'])
                return body
            return dict(private=False, layout=DEFAULT_LAYOUT)
        self.enterContext(patch('hub.request', side_effect=request))
        hub.go('profile')
        settle()
        choose('Privacidad y encuadre')
        settle()
        page = hub.pages['editor']
        preview = next(w for w in page.walk() if isinstance(w, ProfilePreview))
        hub.roster(dict(players=[], incoming=dict(name='Rival', game='UN6', id=92)))
        self.assertIsNone(hub.invite_popup)

        def pinch(start, end):
            frame = preview.frame
            def point(fraction):
                x, y = frame.to_window(frame.x+frame.width*fraction, frame.center_y)
                return x/(Window.width-1), y/(Window.height-1)
            a = Finger('test', 11, point(.2), is_touch=True, type_id='touch')
            b = Finger('test', 12, point(start), is_touch=True, type_id='touch')
            for finger in (a, b):
                EventLoop.post_dispatch_input('begin', finger)
            b.move(point(end))
            EventLoop.post_dispatch_input('update', b)
            for finger in (a, b):
                EventLoop.post_dispatch_input('end', finger)
            settle()
            self.assertIsNone(preview.drag)
            self.assertIsNone(preview.pinch)

        if touch:
            pinch(.5, .65)
        else:
            for _ in range(6):
                press(12)
            press(14)
        self.assertEqual(preview.layout['zoom'], 150 if touch else 105)
        choose('Personaje')
        if touch:
            pinch(.8, .5)
        else:
            press(12)
            press(13)
        self.assertEqual(preview.layout['size'], 46 if touch else 87)
        choose('Guardar')
        settle()
        self.assertEqual(saved, [preview.layout])
        self.assertEqual(app.sections.current, 'profile')
        launch.assert_not_called()

    def test_origin_touch(self):
        self.origin_flow(True)

    def test_origin_virtual_pad(self):
        self.origin_flow(False)

    def origin_flow(self, touch):
        from navigation import controls
        from kivy.uix.image import Image
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        app.sections.current = 'home'
        data = dict(complete=False, villages={'konohagakure': 'Hoja'}, countries={'EC': 'Ecuador'})
        hub.home.battle.art.origin = data.copy()
        saved = []
        def fetch(session, endpoint, body=None):
            if endpoint.startswith('ninja/?'):
                return data
            if endpoint == 'ninja/':
                saved.append(body)
                return dict(body, complete=len(saved) > 1)
            if endpoint.startswith('history/'):
                return {}
            if endpoint == 'social/' and body['action'] == 'settings':
                return dict(un6_badge=dict(tier=1, division='II'), un6_card=dict(pc=425))
            if endpoint == 'social/':
                return {}
            self.fail(endpoint)
        self.enterContext(patch('hub.request', side_effect=fetch))
        hub.roster({'players': []})
        settle()
        self.assertIsNotNone(hub.origin_popup)
        choose('Aldea y país')
        settle()
        self.assertEqual(app.sections.current, 'origin')
        page = hub.pages['origin']
        pickers = [w for w in controls(page) if isinstance(w, Spinner)]
        for picker, label in zip(pickers, ('Hoja', 'Ecuador')):
            if touch:
                tap(picker)
            else:
                press(12)
                self.assertIs(nav.focus, picker)
                press(0)
            choose(label)
            settle()
            self.assertEqual(picker.text, label)
        choose('Guardar')
        choose('Cancelar')
        self.assertFalse(saved)
        for _ in range(2):
            choose('Guardar')
            choose('Guardar')
            settle()
            if len(saved) == 1:
                self.assertEqual(app.sections.current, 'origin')
        self.assertEqual(saved, [dict(village='konohagakure', country='EC')]*2)
        self.assertEqual(app.sections.current, 'home')
        hub.roster({'players': []})
        self.assertIsNone(hub.origin_popup)
        hub.go('profile')
        settle()
        self.assertTrue(any(isinstance(w, Image) and w.source.endswith('genin.png')
                            for w in hub.pages['profile'].walk()))
        self.assertTrue(any('Genin II' in w.text for w in hub.pages['profile'].walk()
                            if isinstance(w, Label)))
        incoming = dict(name='Rival', game='UN6', id=81)
        hub.roster(dict(players=[], incoming=incoming))
        choose('Rechazar')
        settle()
        self.assertIsNone(hub.home.battle.invite)
        self.assertEqual(app.sections.current, 'profile')
        with patch.object(app, 'load_history'):
            hub.go('history')
            settle()
            hub.roster(dict(players=[], incoming=dict(incoming, id=82)))
            choose('Más tarde')
            settle()
            self.assertEqual(app.sections.current, 'history')
            self.assertIsNone(hub.invite_popup)
        player = dict(id=7, name='Rival', status='active')
        from concurrent.futures import Future
        from profile_editor import ProfilePreview
        media = Future()
        with patch.object(app.store_preview_worker, 'submit', return_value=media):
            hub.visitor(player, dict(private=True, layout={'left': 69}))
        settle()
        choose('Ver encuadre')
        settle()
        expanded = next(w for w in nav.scope().walk() if isinstance(w, ProfilePreview))
        image = str(hub.assets.parent / 'characters/kakashi.png')
        media.set_result({'character': image})
        settle()
        self.assertEqual(expanded.character.source, image)
        self.assertEqual(expanded.layout['left'], 69)
        hub.roster(dict(players=[player], incoming=dict(incoming, id=83)))
        self.assertIsNone(hub.invite_popup)
        choose('Atrás')
        settle()
        hub.roster(dict(players=[player], incoming=dict(incoming, id=83)))
        with patch.object(hub, 'challenge') as accepted:
            choose('Aceptar')
            accepted.assert_called_once_with({}, 'guest')
        launch.assert_not_called()

    def test_community_touch(self):
        self.community_flow(touch=True)

    def test_community_virtual_pad(self):
        self.community_flow(touch=False)

    def input_fixture(self, touch):
        import ctypes as c
        from kivy.base import EventLoop
        from kivy.input.motionevent import MotionEvent
        from main import MobileApp
        from navigation import controls

        class Tap(MotionEvent):
            def depack(self, args):
                self.sx, self.sy = args
                self.profile = ['pos']
                super().depack(args)

        app = MobileApp()
        app._user_data_dir = self.enterContext(tempfile.TemporaryDirectory())
        app.watch_host = lambda: None
        app.poll_p2p_rooms = lambda *_: False
        root = app.build()
        Window.add_widget(root)
        self.addCleanup(app.worker.shutdown)
        self.addCleanup(app.store_preview_worker.shutdown)
        self.addCleanup(Window.remove_widget, root)
        self.addCleanup(app.navigation.close)
        self.addCleanup(setattr, app, 'closed', True)
        hub, nav = app.hub, app.navigation
        hub.timer.cancel()
        self.addCleanup(hub.dismiss_invite)
        app.account.session = 'demo'
        app.discord_verified = True
        app.run_job = lambda job, done: done(job())
        app.host_service_running = lambda: False
        app.refresh_rooms = self.enterContext(patch.object(app, 'refresh_rooms'))
        launch = self.enterContext(patch.object(app, 'launch_mobile_service'))
        self.enterContext(patch('host.prepare_files', return_value=()))
        self.enterContext(patch('main.platform', 'android'))
        self.enterContext(patch.object(hub.home.battle.art, 'load'))
        if not touch:
            s = nav.pad.s
            index = s.SDL_JoystickAttachVirtual(1, 6, 15, 0)
            s.SDL_JoystickOpen.restype = c.c_void_p
            stick = c.c_void_p(s.SDL_JoystickOpen(index))
            self.addCleanup(s.SDL_JoystickDetachVirtual, index)
            self.addCleanup(s.SDL_JoystickClose, stick)
            nav.tick(0)

        def settle():
            for _ in range(6):
                EventLoop.idle()

        def press(button):
            for value in (1, 0):
                s.SDL_JoystickSetVirtualButton(stick, button, value)
                nav.tick(0)
                Clock.tick()

        def vertical(value):
            for axis in (value, 0):
                s.SDL_JoystickSetVirtualAxis(stick, 1, axis)
                nav.tick(0)
                Clock.tick()

        press.vertical = vertical

        def tap(widget):
            if app.sections.current in ('board', 'lineup', 'origin', 'profile', 'visitor') and nav.scope() is app.sections.current_screen:
                page = hub.pages[app.sections.current]
                if widget in controls(page):
                    page.parent.scroll_to(widget, padding=4, animate=False)
                    settle()
            x, y = widget.to_window(*widget.center)
            event = Tap('test', 1, (x/(Window.width-1), y/(Window.height-1)), is_touch=True, type_id='touch')
            EventLoop.post_dispatch_input('begin', event)
            EventLoop.post_dispatch_input('end', event)
            settle()

        tap.event_type = Tap

        def choose(text):
            settle()
            items = list(controls(nav.scope()))
            target = next(w for w in items if getattr(w, 'text', None) == text)
            if touch:
                tap(target)
            else:
                for _ in range(len(nav.sync())):
                    if nav.focus is target:
                        break
                    press(12)
                self.assertIs(nav.focus, target)
                press(0)

        return app, hub, nav, launch, settle, press, tap, choose

    def test_diagnostic_touch(self):
        self.diagnostic_flow(True)

    def test_diagnostic_virtual_pad(self):
        self.diagnostic_flow(False)

    def diagnostic_flow(self, touch):
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        self.addCleanup(app.preflight.cancel)
        active = self.enterContext(patch.object(app, 'active_mobile_session', return_value=False))
        check = self.enterContext(patch('diagnostics.inspect_game', return_value=('Falló', True, True)))
        hub.go('settings')
        app.export_game.text = 'un6'
        settle()

        def begin():
            if touch:
                app.connection.parent.scroll_to(app.diagnostic_button, animate=False)
                settle()
            choose('Diagnóstico y reparación')
            settle()

        app.preflight.documents['un6'] = dict(uri='content://demo', name='demo.chd')
        begin()
        self.assertEqual(check.call_args.args[3], 'content://demo')
        choose('Reintentar')
        self.assertFalse(check.call_args.args[-1])
        check.return_value = ('OK', False, False)
        choose('Reparar archivos')
        settle()
        self.assertTrue(check.call_args.args[-1])
        self.assertEqual(nav.scope().message_label.text, 'OK')
        choose('Cerrar') if touch else press(1)
        settle()
        self.assertIsNone(app.preflight.popup)
        active.return_value = True
        begin()
        self.assertIn('Solo lectura', nav.scope().message_label.text)
        choose('Cerrar')
        self.assertEqual(check.call_count, 3)
        active.return_value = False
        callbacks = []
        app.run_job = lambda job, done: callbacks.append(done)
        begin()
        choose('Cerrar')
        callbacks[0](('Late', True, True))
        self.assertIsNone(app.preflight.popup)
        launch.assert_not_called()

    def test_arms_setup_touch(self):
        self.arms_setup_flow(True)

    def test_arms_setup_virtual_pad(self):
        self.arms_setup_flow(False)

    def arms_setup_flow(self, touch):
        from unittest.mock import Mock
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        app.prefs_path = Path(app.user_data_dir) / 'prefs.json'
        flow = app.preflight
        device = flow.android = Mock()
        self.addCleanup(flow.cancel)
        self.enterContext(patch('preflight.platform', 'android'))
        self.enterContext(patch.object(app, 'active_mobile_session', return_value=False))
        prepare = self.enterContext(patch('arms_setup.prepare_slot'))
        probe = self.enterContext(patch('preflight.probe', return_value=None))
        hub.go('settings')
        app.export_game.text = 'un6'
        settle()

        def begin():
            if touch:
                app.connection.parent.scroll_to(app.setup_button, animate=False)
                settle()
            choose('Preparar ARMSX2')
            settle()

        def folder(uri):
            choose('Elegir sstates')
            device.pick_states.call_args.args[0](uri)
            settle()

        begin()
        folder(None)
        prepare.assert_not_called()
        prepare.side_effect = PermissionError()
        folder('content://denied')
        self.assertIn('permisos', nav.scope().message_label.text)
        prepare.side_effect = None
        prepare.return_value = 'occupied'
        folder('content://occupied')
        self.assertIn('intacto', nav.scope().message_label.text)
        choose('Reintentar')
        prepare.return_value = 'installed'
        folder('content://states')
        choose('Elegir ISO o CHD')
        device.document.return_value = 'Naruto.chd'
        device.pick.call_args.args[0]('content://games/six')
        settle()
        choose('Probar juego')
        choose('Abrir UN6')
        device.intent.assert_called_once_with('content://games/six')
        device.open.assert_called_once()
        probe.return_value = 'C071D4C1'
        flow.resume()
        settle()
        self.assertIn('no coincide', nav.scope().message_label.text)
        probe.return_value = '688C83D6'
        choose('Reintentar')
        settle()
        self.assertIn('688C83D6', nav.scope().message_label.text)
        choose('Cerrar')
        self.assertIsNone(flow.pending)
        prepare.return_value = 'ARMSX2-UN6-test.zip'
        begin()
        choose('Crear ZIP')
        self.assertIn('ARMSX2-UN6-test.zip', nav.scope().message_label.text)
        choose('Cancelar')
        begin()
        choose('Elegir sstates')
        prepare.reset_mock()
        hub.go('help')
        device.pick_states.call_args.args[0]('content://late')
        prepare.assert_not_called()
        self.assertIsNone(flow.pending)
        launch.assert_not_called()

    def test_document_touch(self):
        self.document_flow(True)

    def test_document_virtual_pad(self):
        self.document_flow(False)

    def document_flow(self, touch):
        from mobile_locale import LANGUAGES, set_language, tr
        from unittest.mock import Mock
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        self.addCleanup(set_language, 'es')
        app.prefs_path = Path(app.user_data_dir) / 'prefs.json'
        flow = app.preflight
        self.addCleanup(flow.cancel)
        device = flow.android = Mock()
        self.enterContext(patch('preflight.platform', 'android'))
        self.enterContext(patch.object(app, 'active_mobile_session', return_value=False))
        hub.go('settings')
        settle()
        app.change_language(None, LANGUAGES['en'])
        self.assertIn('Choose ISO or CHD', flow.buttons['un6'].text)

        def select_game():
            if touch:
                app.connection.parent.scroll_to(flow.buttons['un6'], animate=False)
            choose(flow.buttons['un6'].text)

        select_game()
        device.document.side_effect = PermissionError()
        device.pick.call_args.args[0]('content://games/denied')
        settle()
        self.assertIn('persistent read access', nav.scope().message_label.text)
        choose('Choose another file')
        device.document.side_effect = None
        device.document.return_value = 'UN6-' + 'W' * 220 + '.chd'
        device.pick.call_args.args[0]('content://games/original')
        settle()
        self.assertEqual(flow.documents['un6']['uri'], 'content://games/original')
        self.assertIn('automatic launch', app.status.text)
        if not touch:
            self.assertIs(nav.focus, flow.buttons['un6'])
        app.change_language(None, LANGUAGES['pt'])
        select_game()
        settle()
        popup = nav.scope()
        popup.size_hint_max_x = 340
        settle()
        self.assertGreater(popup.message_label.height, popup.message_label.parent.height)
        if not touch:
            press(14)
            self.assertLess(popup.message_label.parent.scroll_y, 1)
        choose('Trocar arquivo')
        settle()
        device.pick.call_args.args[0](None)
        self.assertEqual(app.status.text, 'Seleção cancelada.')
        self.assertEqual(flow.documents['un6']['uri'], 'content://games/original')
        self.assertNotIn('un5', flow.documents)
        if not touch:
            self.assertIs(nav.focus, flow.buttons['un6'])
        select_game()
        choose(tr('Cambiar archivo'))
        deferred = []
        app.run_job = lambda job, done: deferred.append((job(), done))
        device.pick.call_args.args[0]('content://games/late')
        hub.go('help')
        name, done = deferred.pop()
        done(name)
        device.release.assert_called_once_with('content://games/late')
        self.assertEqual(flow.documents['un6']['uri'], 'content://games/original')
        launch.assert_not_called()

    def test_options_touch(self):
        self.options_flow(True)

    def test_options_virtual_pad(self):
        self.options_flow(False)

    def options_flow(self, touch):
        from mobile_locale import HELP_GUIDES
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        hub.go('settings')
        settle()
        if touch:
            app.connection.parent.scroll_to(app.login_button, animate=False)
            settle()
        with patch.object(app.account, 'acct_login_discord') as login, patch.object(app, 'watch_account'):
            choose('Iniciar sesión con Discord')
            login.assert_called_once_with()
        if touch:
            app.connection.parent.scroll_y = 1
        else:
            press(6)
        settle()
        choose('Gestión de NAT')
        settle()
        self.assertIs(nav.focus, app.nat_button)
        self.assertTrue(0 < app.nat_button.to_window(*app.nat_button.center)[1] < Window.height)
        if touch:
            app.connection.parent.scroll_y = 1
        else:
            press(6)
        settle()
        choose('Ayuda')
        for title, _ in HELP_GUIDES:
            settle()
            if touch:
                from navigation import controls
                page = app.sections.current_screen.children[0]
                target = next(w for w in controls(page) if w.text == title)
                page.scroll_to(target, animate=False)
                settle()
            choose(title)
            settle()
            self.assertIsInstance(nav.scope(), Popup)
            self.assertEqual(nav.scope().title, title)
            if not touch:
                press(12)
            choose('Atrás')
            settle()
            self.assertEqual(app.sections.current, 'help')
            if not touch:
                self.assertEqual(nav.focus.text, title)
        if touch:
            hub.go('settings')
            app.connection.parent.scroll_y = 1
        else:
            press(6)
        settle()
        choose('ARMSX2')
        settle()
        self.assertIs(nav.focus, app.inputs['pine_slot'])
        app.preflight.documents['un6'] = dict(name='UN6.chd', uri='content://demo/un6')
        app.preflight.labels()
        if touch:
            app.connection.parent.scroll_to(app.preflight.buttons['un6'], animate=False)
        with patch('preflight.platform', 'android'), patch.object(app, 'active_mobile_session', return_value=False):
            choose(app.preflight.buttons['un6'].text)
            settle()
            self.assertEqual(nav.scope().title, 'ARMSX2 · UN6')
            choose('Cancelar')
            self.assertEqual(app.preflight.documents['un6']['name'], 'UN6.chd')
        hub.go('play')
        choose('Espectador')
        settle()
        self.assertEqual(app.match_roles.current, 'watch')
        if touch:
            tap(app.pvp_watch_code)
            self.assertTrue(app.pvp_watch_code.focus)
            app.pvp_watch_code.focus = False
        else:
            for _ in range(len(nav.sync())):
                if nav.focus is app.pvp_watch_code:
                    break
                press(12)
            self.assertIs(nav.focus, app.pvp_watch_code)
            press(0)
            choose('1')
            choose('Listo')
            settle()
            self.assertEqual(app.pvp_watch_code.text, '1')
            self.assertIs(nav.focus, app.pvp_watch_code)
        launch.assert_not_called()

    def test_collection_touch(self):
        self.collection_flow(True)

    def test_collection_virtual_pad(self):
        self.collection_flow(False)

    def collection_flow(self, touch):
        from navigation import controls
        from downloads import STATE_NAMES
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)

        def activate(widget):
            settle()
            if touch:
                if nav.scope() is app.sections.current_screen:
                    scroll = app.sections.current_screen.children[0]
                    scroll.scroll_to(widget, animate=False)
                    settle()
                tap(widget)
            else:
                for _ in range(len(nav.sync())):
                    if nav.focus is widget:
                        break
                    grid = getattr(widget, 'store_grid', ())
                    if nav.focus in grid and grid.index(nav.focus) // 2 == grid.index(widget) // 2:
                        press(14 if grid.index(nav.focus) < grid.index(widget) else 13)
                    else:
                        press(12)
                self.assertIs(nav.focus, widget)
                press(0)
            settle()

        def select(text):
            settle()
            activate(next(w for w in controls(nav.scope()) if getattr(w, 'text', None) == text))

        def back():
            if touch:
                tap(next(w for w in controls(nav.root) if getattr(w, 'text', None) == 'Atrás'))
            else:
                press(1)
            settle()

        app.discord_verified = False
        hub.go('collection')
        select('Juegos')
        prepare = self.enterContext(patch('host.prepare_files', return_value=('/state', '/symbols')))
        publish = self.enterContext(patch('downloads.publish_state', return_value=('/Download/NarutoNetplay', True)))
        for game, filename in STATE_NAMES.items():
            select('Descargar estado ' + game.upper())
            prepare.assert_called_with(app.user_data_dir, game)
            publish.assert_called_with('/state', filename)
            self.assertIsInstance(nav.scope(), Popup)
            self.assertIn(filename, app.status.text)
            from host import GAMES
            self.assertTrue(any(f'{game.upper()} · CRC {GAMES[game]} · {filename} · Slot 1'
                                in getattr(w, 'text', '') for w in nav.scope().walk()))
            self.assertIn('slot 1', app.status.text)
            select('Atrás')
            self.assertEqual(app.sections.current, 'games')
        from i18n import tr
        from discord_auth import AccountError
        catalog = self.enterContext(patch('koth_client.game_downloads'))
        browser = self.enterContext(patch('webbrowser.open', return_value=True))
        bios = self.enterContext(patch('koth_client.fetch_bios', return_value=b'test'))
        save = self.enterContext(patch('downloads.save_bios', return_value='Guardado'))
        picker = self.enterContext(patch.object(app.preflight.android, 'save_bios'))
        catalog.side_effect = AccountError('offline')
        select(tr('games.download') + ' UN5')
        self.assertEqual(hub.catalog_status.text, tr('games.links_failed'))
        catalog.side_effect = None
        catalog.return_value = {}
        select(tr('games.bios_link') + ' UN6')
        self.assertEqual(hub.catalog_status.text, tr('games.pending_links'))
        browser.assert_not_called()
        bios.assert_not_called()
        catalog.return_value = {g: dict(rom_url='https://example.org/' + g, bios_url='https://example.org/' + g + '.bin')
                                for g in STATE_NAMES}
        for game in STATE_NAMES:
            select(tr('games.download') + ' ' + game.upper())
            browser.assert_called_with('https://example.org/' + game)
            select(tr('games.bios_link') + ' ' + game.upper())
            bios.assert_called_with('https://example.org/' + game + '.bin')
            select('Cancelar')
            previous = save.call_count
            select(tr('games.bios_link') + ' ' + game.upper())
            select(tr('games.save_default'))
            save.assert_called_with(game, b'test', None)
            self.assertEqual(save.call_count, previous + 1)
            select(tr('games.bios_link') + ' ' + game.upper())
            select(tr('games.save_as'))
            name, callback = picker.call_args.args
            self.assertEqual(name, game.upper() + '-BIOS.bin')
            callback('content://downloads/42')
            save.assert_called_with(game, b'test', 'content://downloads/42')
            self.assertEqual(app.sections.current, 'games')
        self.assertEqual(save.call_count, 4)
        select('Cómo instalar los estados')
        select('Atrás')
        with patch.object(app.preflight.android, 'intent', return_value='open'), patch.object(app.preflight.android, 'open') as opened:
            select('Abrir ARMSX2')
            opened.assert_called_once_with('open')
        back()
        app.discord_verified = True
        app.account.account = {'id': 7}
        purchases = []
        def catalog(session, preference, item=None):
            if item:
                purchases.append((session, preference, item['id'], item['price']))
                return dict(balance=6)
            return dict(balance=10, items=[
                dict(id=i, name=name, price=4, owned=i==1 or any(p[1:3] == (preference, i) for p in purchases), image_version='a'*64)
                for i, name in enumerate(('Árbol', 'Luna', 'Sol', 'Mar', 'Nube'), 1)])
        self.enterContext(patch('main.appearance_store', side_effect=catalog))
        self.enterContext(patch('main.cache_appearance', return_value=hub.assets.parent/'naruto_mascot.png'))
        select('Tienda')
        self.assertIn('10', app.store_balance.text)
        select('Escribir')
        choose('a')
        choose('Listo')
        settle()
        self.assertEqual(app.store_search.text, 'a')
        settle()
        self.assertEqual([b.store_id for b in app.store_buttons], [2, 4])
        select('Limpiar')
        settle()
        settle()
        self.assertEqual(len(app.store_buttons), 4)
        if touch:
            select('Personajes')
        else:
            press(9)
            self.assertEqual(app.store_category, 'banner')
            press(10)
            press(10)
            self.assertEqual(app.store_category, 'character')
            select('Ver artículo')
            select('Cerrar')
            press(14)
            press(12)
            self.assertIs(nav.focus, app.store_buttons[3])
            press(11)
            self.assertIs(nav.focus, app.store_buttons[1])
        activate(app.store_buttons[0])
        select('Cerrar')
        self.assertFalse(purchases)
        activate(app.store_buttons[0])
        if not touch:
            self.assertEqual(nav.focus.text, 'Cerrar')
        duplicate = next(w for w in controls(nav.scope()) if w.text == 'Confirmar compra')
        activate(duplicate)
        duplicate.trigger_action(duration=0)
        self.assertEqual(purchases, [('demo', 'character', 2, 4)])
        self.assertIn('6', app.store_balance.text)
        self.assertNotIn(2, [b.store_id for b in app.store_buttons])
        back()
        select('Inventario')
        select('Personajes')
        self.assertEqual([b.store_id for b in app.store_buttons], [1, 2])
        activate(app.store_buttons[1])
        select('Usar')
        self.assertEqual(app.prefs['store_appearance']['7']['character'], '2')
        select('Banners')
        select('Ver artículo')
        select('Usar')
        self.assertEqual(app.prefs['store_appearance']['7']['banner'], '1')
        self.assertTrue(app.banner_art.source)
        select('Fondos')
        select('Ver artículo')
        select('Usar')
        saved = dict(app.prefs['store_appearance']['7'])
        self.assertEqual(saved, {'background': '1', 'character': '2', 'banner': '1'})
        back()
        self.assertEqual(app.sections.current, 'collection')
        app.reset_collection()
        self.assertFalse(app.banner_art.source)
        owned = {key: {value: {'id': int(value), 'name': 'Luna', 'owned': True}}
                 for key, value in saved.items()}
        with patch('main.owned_appearance', return_value=owned):
            app.refresh_collection()
        for key, picker in app.appearance_pickers.items():
            self.assertEqual(str(picker.items[picker.applied]['id']), saved[key])
        launch.assert_not_called()

    def test_queue_android_adapter(self):
        from ranked_protocol import PATH, RULES
        from time import monotonic
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(True)
        self.addCleanup(app.queue_worker.shutdown)
        self.enterContext(patch('hub.request', return_value=dict(
            game='UN6', placed=False, season=2, placement_count=1, placement_total=5,
            wins=1, losses=0, streak=1, best_streak=1)))
        self.enterContext(patch('queue_dialog.OfferAlert.prepare'))
        from threading import Event
        from unittest.mock import Mock
        posted = Event()
        service = Mock()
        self.enterContext(patch('queue_dialog.platform', 'android'))
        self.enterContext(patch.dict(sys.modules, {'jnius': Mock(autoclass=Mock(return_value=service))}))
        post = self.enterContext(patch('queue_dialog.OfferAlert.post', side_effect=lambda _: posted.set()))
        season = dict(id=2, number=2, official=True, name='Local', state='active', winner=10, participant=2)
        samples = dict(p2p={}, netplay=dict(rtt=20, jitter=2, lost=0, spread=2))
        measure = self.enterContext(patch('launcher_probe.measure', return_value=samples))
        def answer(url, method, path, body, **kwargs):
            state = dict(status='idle', join='searching', poll='measuring', report='reserved', cancel='idle')[body['action']]
            return dict(game='UN6', rules=RULES, protocol=8, season=season, simulation=False,
                        server_time='2026-12-22T00:00:00Z', counts=dict(searching=1), state=state,
                        joined='2026-12-22T00:00:00Z', deadline='2026-12-22T00:00:20Z',
                        methods=['netplay','p2p'], nonce='probe', reported=False, offer='offer')
        api = self.enterContext(patch('discord_auth.api_call', side_effect=answer))
        hub.go('ranked')
        choose('Buscar rival UN6')
        dialog = hub.queue_dialog
        self.addCleanup(dialog.close)

        def until(predicate):
            deadline = monotonic() + 4
            while not predicate() and monotonic() < deadline:
                settle()
            self.assertTrue(predicate())
            dialog.update()

        until(lambda: dialog.q.season == season)
        self.assertEqual(api.call_count, 1)
        choose('Auto')
        choose('Buscar')
        service.begin.assert_called_once()
        nav.pause(True)
        dialog.pause_search()
        self.assertTrue(posted.wait(5))
        dialog.resume_search()
        nav.pause(False)
        dialog.update()
        post.assert_called_once()
        self.assertEqual(dialog.q.state, 'reserved')
        measure.assert_called_once()
        self.assertEqual(measure.call_args.args[0]['methods'], ['netplay'])
        dialog.cancel()
        until(lambda: dialog.q.state == 'idle')
        self.assertEqual([c.args[3]['action'] for c in api.call_args_list], ['status', 'join', 'poll', 'report', 'cancel'])
        for call in api.call_args_list:
            self.assertEqual(call.args[1:3], ('POST', PATH))
            self.assertEqual(call.kwargs['extra_headers']['X-Netplay-Session'], 'demo')
        self.assertEqual(api.call_args_list[1].args[3]['season_id'], 2)
        self.assertEqual(api.call_args_list[1].args[3]['methods'], ['netplay'])
        self.assertEqual(api.call_args_list[3].args[3]['samples'], dict(netplay=samples['netplay']))
        service.end.assert_called_once()
        launch.assert_not_called()

    def test_queue_touch(self):
        self.queue_flow(True)

    def test_queue_virtual_pad(self):
        self.queue_flow(False)

    def queue_flow(self, touch):
        from ranked_queue import Search
        from ranked_protocol import RULES
        from i18n import tr
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        self.enterContext(patch('hub.request', return_value=dict(
            game='UN6', placed=False, season=1, placement_count=1, placement_total=5,
            wins=1, losses=0, streak=1, best_streak=1)))
        self.enterContext(patch('queue_dialog.platform', 'android'))
        self.enterContext(patch('queue_dialog.OfferAlert.prepare'))
        from unittest.mock import Mock
        manager = Mock()
        def post(alert, timeout):
            alert.manager = manager
            manager.notify(alert.notification_id, timeout)
        self.enterContext(patch('queue_dialog.OfferAlert.post', post))
        now, calls = [0], []
        simulate = [False]
        plan = [[n, 16, 41, stage] for n, stage in enumerate((10, 11, 19, 21, 24), 1)]
        offer = '7d2db339-6554-4566-99d9-3be40175c041'
        score = [0]
        state = ['idle']
        def api(url, method, path, body, **kwargs):
            action = body['action']
            calls.append(action)
            state[0] = dict(status='idle', join='searching', expand='searching',
                            accept='reserved', reject='idle', cancel='idle').get(action, state[0])
            if action == 'join':
                score[0] = 0
            if action == 'play':
                score[0] += 1
            n = score[0]
            series = None
            if simulate[0] and state[0] == 'ready':
                series = (dict(status='playing', role='p1', method='p2p', plan=plan, epoch=n+1,
                               fight=plan[n], confirmed=True, score=[n, 0]) if n < 3 else
                          dict(status='finished', role='p1', score=[3, 0], receipt=dict(pc=12, coins=6)))
            return dict(series=series, game='UN6', rules=RULES, protocol=8, simulation=True,
                        season=dict(id=2, name='Prueba', number=1, winner=0, participant=0,
                                    state='active', official=False), state=state[0],
                        counts=dict(searching=2), server_time='2026-12-21T00:01:00Z',
                        joined='2026-12-21T00:00:00Z', expand_after=60, limit=250, mmr_window=400,
                        offer=offer if state[0] in ('reserved', 'ready') else None,
                        methods=['p2p'], accepted=action == 'accept', opponent_tier=1,
                        deadline='2026-12-21T00:01:10Z',
                        quality=dict(method='p2p', rtt=30, jitter=2, lost=1, delay=3))
        def submit(job, done):
            if not calls:
                calls.append('offline')
                done(None, OSError())
            else:
                done(job(), None)

        app.inputs['zt_address'].text = '10.1.2.3'
        hub.queue_factory = lambda: Search(lambda: app.account.session,
            submit, api, None, lambda: now[0])
        self.addCleanup(lambda: hub.queue_dialog and hub.queue_dialog.close())
        hub.go('ranked')

        def begin():
            choose('Buscar rival UN6')
            if calls == ['offline']:
                choose('Reintentar')
            self.assertIn('ZeroTier → Netplay → P2P', hub.queue_dialog.message.text)
            choose('Auto')
            choose('Solo Netplay')
            choose('Buscar')
            self.assertIn('400 MMR', hub.queue_dialog.message.text)
            return hub.queue_dialog

        def advance(dialog, phase, seconds=1):
            now[0] += seconds
            state[0] = phase
            dialog.update()
            settle()

        dialog = begin()
        choose(tr('queue.keep'))
        choose('Cancelar búsqueda')
        self.assertEqual(calls[-1], 'cancel')
        choose('Atrás')
        settle()
        if not touch:
            self.assertEqual(nav.focus.text, 'Buscar rival UN6')
        dialog = begin()
        choose(tr('queue.expand'))
        self.assertEqual(calls[-1], 'expand')
        advance(dialog, 'reserved')
        dialog.update()
        manager.notify.assert_called_once_with(6142, 10000)
        self.assertIn('Genin', dialog.message.text)
        self.assertIn('30 ms', dialog.message.text)
        if touch:
            choose(tr('social.reject'))
        else:
            press(1)
        self.assertEqual(calls[-1], 'reject')
        manager.cancel.assert_called_once_with(6142)
        choose('Atrás')
        dialog = begin()
        advance(dialog, 'reserved')
        choose(tr('controls.accept'))
        self.assertEqual(dialog.q.state, 'waiting')
        self.assertEqual(manager.cancel.call_count, 2)
        advance(dialog, 'ready')
        choose('Atrás')
        dialog = begin()
        advance(dialog, 'reserved')
        nav.pause(True)
        advance(dialog, 'reserved', 12)
        nav.pause(False)
        dialog.update()
        self.assertEqual(dialog.q.state, 'expired')
        self.assertEqual(manager.cancel.call_count, 3)
        self.assertEqual(manager.notify.call_count, 3)
        app.account.session = 'other'
        dialog.update()
        self.assertIsNone(hub.queue_dialog)
        self.assertEqual(calls.count('accept'), 1)
        launch.assert_not_called()

        from functools import partial
        from threading import Event
        from ranked_series import run_series
        from time import monotonic, sleep
        app.account.session = 'demo'
        app.overlay.active = False
        app.preflight.android = Mock()
        app.preflight.android.intent.return_value = 'simulated'
        probe = self.enterContext(patch('preflight.probe', return_value='688C83D6'))
        games = []
        release = Event()
        self.addCleanup(release.set)

        def game(config, report):
            games.append(config)
            until = monotonic() + 8
            while not Path(config['stop_file']).exists() and monotonic() < until:
                sleep(.005)

        def wait(_):
            release.wait(5)

        def until(condition):
            deadline = monotonic() + 5
            while not condition() and monotonic() < deadline:
                settle()
            self.assertTrue(condition())

        import host_service
        import json
        self.enterContext(patch('ranked_series.run_series', partial(run_series, play=game, sleep=wait)))
        self.enterContext(patch('host_service.configure_storage'))
        notices = self.enterContext(patch('host_service.show_notification'))
        self.enterContext(patch('appdata.load_session', side_effect=lambda: (app.account.session, {})))
        self.enterContext(patch('discord_auth.api_call', api))
        self.enterContext(patch.dict(os.environ))
        services = []

        def start(config, intent):
            self.assertNotIn('demo', json.dumps(config))
            os.environ['PYTHON_SERVICE_ARGUMENT'] = json.dumps(config)
            services.append(app.worker.submit(host_service.main))
            if intent:
                app.preflight.android.open(intent)
        self.enterContext(patch.object(app, '_start_service', side_effect=start))
        simulate[0] = True
        self.enterContext(patch('host.prepare_files', side_effect=[OSError(), (), (), ()]))
        dialog = begin()
        nav.pause(True)
        advance(dialog, 'reserved')
        self.assertEqual(manager.notify.call_count, 4)
        nav.pause(False)
        dialog.update()
        self.assertEqual(manager.notify.call_count, 4)
        choose(tr('controls.accept'))
        advance(dialog, 'ready')
        self.assertEqual(dialog.phase, 'retry_files')
        choose('Reintentar')
        until(lambda: len(games) == 1)
        self.assertEqual(dialog.q.state, 'transferred')
        self.assertEqual(games[0]['game'], 'un6')
        app.preflight.android.open.assert_called_once_with('simulated')
        choose('Abandonar serie')
        choose('Continuar')
        nav.pause(True)
        release.set()
        until(lambda: services[0].done())
        services[0].result()
        nav.pause(False)
        dialog.update()
        self.assertIn('3–0', dialog.message.text)
        self.assertIn('12 PC', dialog.message.text)
        self.assertIn('6 monedas', dialog.message.text)
        self.assertEqual(calls.count('play'), 3)
        self.assertTrue(any('UN6 FT3 · 2–0' in str(c) for c in notices.call_args_list))
        choose('Atrás')
        settle()
        if not touch:
            self.assertEqual(nav.focus.text, 'Buscar rival UN6')

        release.clear()
        dialog = begin()
        advance(dialog, 'reserved')
        choose(tr('controls.accept'))
        advance(dialog, 'ready')
        until(lambda: len(games) == 2)
        choose('Abandonar serie')
        choose('Abandonar')
        release.set()
        until(lambda: services[1].done())
        services[1].result()
        dialog.update()
        self.assertEqual(dialog.phase, 'error')
        self.assertEqual(calls[-1], 'cancel')
        self.assertNotIn('monedas', dialog.message.text)
        choose('Atrás')

        probe.return_value = None
        hub.auto = False
        dialog = begin()
        advance(dialog, 'reserved')
        choose(tr('controls.accept'))
        advance(dialog, 'ready')
        self.assertEqual(dialog.phase, 'preflight')
        choose('Cancelar')
        self.assertEqual(calls[-1], 'cancel')
        self.assertEqual(len(games), 2)
        choose('Atrás')
        launch.assert_not_called()

    def test_hill_touch(self):
        self.hill_flow(True)

    def test_hill_virtual_pad(self):
        self.hill_flow(False)

    def hill_flow(self, touch):
        from navigation import controls
        from kivy.uix.scrollview import ScrollView
        from unittest.mock import Mock
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        launch = self.enterContext(patch.object(app, '_start_service'))
        probe = self.enterContext(patch('preflight.probe', return_value='688C83D6'))
        app.preflight.android = Mock()
        app.account.account = dict(id=7, nick='Ana')
        app.prefs_path = Path(app.user_data_dir) / 'prefs.json'
        app.active_mobile_session = Mock(return_value=False)
        players = [dict(name='Jugador ' + str(i), points=i) for i in range(7)]
        casual = dict(id=1, name='Prueba', match_state='un6', casual=True, status='draft',
                      queue=players, target_points=5, max_participants=8, version=1)
        official = dict(casual, id=2, name='Copa', casual=False, status='running',
                        current_match=dict(id=5, player1=players[0], player2=players[1]),
                        next_player=players[2], prize_points=20)
        def mock(name, value):
            return self.enterContext(patch('koth_client.' + name, return_value=value))
        mock('list_events', [casual, official, dict(casual, id=3, match_state='un5', name='Otro')])
        mock('management_access', dict(casual_ids=[1]))
        mock('get_event', casual)
        manage = mock('management_command', casual)
        enroll = mock('enroll', dict(event=casual, ticket='player', points=2))
        watch = mock('watch_ticket', dict(event=official, ticket='watch'))
        leave = mock('leave_casual', dict(casual, queue=[]))
        code = mock('event_for_ticket', official)
        hub.go('koth')

        def click(text):
            settle()
            widget = next((w for w in controls(nav.scope()) if getattr(w, 'text', '').startswith(text)), None)
            self.assertIsNotNone(widget, text)
            if touch:
                parent = widget.parent
                while parent and parent is not Window and not isinstance(parent, ScrollView):
                    parent = parent.parent
                if isinstance(parent, ScrollView):
                    parent.scroll_to(widget, padding=6, animate=False)
                    settle()
                tap(widget)
            else:
                choose(widget.text)
            settle()

        click('UN6')
        click('Buscar eventos')
        self.assertEqual(list(app.koth_choices), [1])
        click('Crear evento casual')
        click('Escribir')
        click('a')
        click('Listo')
        click('Crear evento casual')
        self.assertEqual(manage.call_args.args[2]['name'], 'a')
        self.assertEqual(manage.call_args.args[2]['match_state'], 'un6')
        click('Prueba')
        click('Iniciar evento')
        manage.return_value = dict(casual, status='running')
        click('Confirmar')
        self.assertEqual(manage.call_args.args[2]['action'], 'start')
        probe.return_value = None
        hub.auto = False
        click('Inscribirme')
        click('Entrar')
        click('Cancelar')
        enroll.assert_not_called()
        probe.return_value = '688C83D6'
        hub.auto = True
        click('Inscribirme')
        click('Entrar')
        enroll.assert_called_once()
        self.assertEqual(launch.call_args.args[0]['koth_ticket'], 'player')
        click('Salir del evento')
        click('Cancelar')
        leave.assert_not_called()
        click('Salir del evento')
        click('Confirmar')
        leave.assert_called_once()
        click('Finalizar evento')
        manage.return_value = dict(casual, status='finished')
        click('Confirmar')
        self.assertNotIn(1, app.koth_choices)
        click('Oficial')
        self.assertEqual(list(app.koth_choices), [2])
        click('Copa')
        click('Turnos y puntos')
        self.assertIn('Jugador 2', app.koth_table.text)
        for i, card in enumerate(app.hill_cards):
            self.assertIn(f'Jugador {i}', card.text)
        self.assertIn('20', app.koth_table.text)
        click('Siguiente')
        self.assertIn('Jugador 6', app.koth_table.text)
        click('Anterior')
        click('Atrás')
        click('Observar evento')
        watch.assert_called_once()
        self.assertTrue(launch.call_args.args[0]['observing'])
        self.assertEqual(enroll.call_count, 1)
        click('Código personal')
        click('Escribir')
        click('1')
        click('Listo')
        click('Conectar')
        code.assert_called_once_with(app.koth_url, '1')
        self.assertEqual(launch.call_args.args[0]['koth_ticket'], '1')
        self.assertEqual(launch.call_count, 3)
        app.account.session = ''
        app.discord_verified = False
        app.refresh_koth_entry()
        self.assertTrue(app.koth_watch.disabled)
        enroll.return_value = dict(event=official, ticket='guest', points=0)
        click('Inscribirme')
        click('Escribir')
        click('a')
        click('Listo')
        click('Entrar')
        self.assertEqual(enroll.call_args.kwargs['netplay_session'], '')
        self.assertEqual(launch.call_args.args[0]['koth_ticket'], 'guest')
        import json
        status = Path(app.user_data_dir) / 'host-status.json'
        status.write_text(json.dumps(dict(role='koth', phase='playing', koth_event_id=2,
                              koth_board=dict(official, queue=[dict(name='Rival', points=4)]))))
        app.refresh_host()
        click('Turnos y puntos')
        self.assertIn('Rival · 4 pts', app.koth_table.text)
        click('Atrás')
        click('Desconectar de KOTH')
        self.assertTrue((Path(app.user_data_dir) / 'host.stop').exists())
        leave.assert_called_once()

    def test_missions_touch(self):
        self.mission_flow(True)

    def test_missions_virtual_pad(self):
        self.mission_flow(False)

    def mission_flow(self, touch):
        from navigation import controls
        from i18n import tr
        from discord_auth import AccountError
        from missions import GREEN
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        view = hub.missions
        fetch = self.enterContext(patch('hub.request'))
        fetch.return_value = dict(stats=dict(total=2, wins=1))
        hub.style.text = 'Acordeón'
        settle()
        if touch:
            title = next(w for w in hub.home.children if getattr(w, 'text', '') == tr('menu.missions'))
            tap(title)
        else:
            press(11)
            press(11)
            press(0)
        settle()
        self.assertEqual(app.sections.current, 'missions')
        self.assertEqual(view.status.text, tr('missions.progress'))
        self.assertEqual(view.bars['total'][1].value, 2)
        self.assertEqual(view.bars['wins'][1].value, 1)
        for _, meter in view.bars.values():
            self.assertGreater(meter.width, 0)
            self.assertGreaterEqual(meter.to_window(*meter.pos)[1], view.page.parent.y - 1)
        fetch.assert_called_once_with('demo', 'history/?summary=1')

        def back():
            if touch:
                tap(next(w for w in controls(nav.root) if getattr(w, 'text', '') == 'Atrás'))
            else:
                press(1)
            settle()

        def refresh():
            if touch:
                choose(tr('store.refresh'))
            else:
                press(2)
            settle()

        back()
        self.assertEqual((app.sections.current, hub.home.index), ('home', 4))
        self.assertNotIn(tr('store.refresh'), nav.hints.text)
        if touch:
            tap(next(w for w in hub.home.children if getattr(w, 'text', '') == tr('menu.missions')))
        else:
            press(0)
        settle()
        self.assertEqual(fetch.call_count, 1)
        fetch.side_effect = AccountError('offline')
        refresh()
        self.assertEqual(view.status.text, tr('history.error'))
        self.assertEqual(view.bars['total'][1].value, 2)
        fetch.side_effect = [
            dict(page=1, pages=2, fights=[dict(outcome='Victoria'), dict(outcome='Empate')]),
            dict(page=2, pages=2, fights=[dict(outcome='Victoria'), dict(outcome='Derrota')]),
        ]
        refresh()
        self.assertEqual(fetch.call_args.args, ('demo', 'history/?page=2'))
        self.assertEqual(view.bars['total'][1].value, 3)
        self.assertEqual(view.bars['wins'][1].value, 2)
        fetch.side_effect = None
        fetch.return_value = dict(page=1, pages=2, fights=None)
        refresh()
        self.assertEqual(view.status.text, tr('history.error'))
        self.assertFalse(view.refresh.disabled)
        self.assertEqual(view.bars['wins'][1].value, 2)
        fetch.return_value = dict(stats=dict(total=24, wins=9))
        choose(tr('store.refresh'))
        settle()
        for key, target in [('total', 3), ('wins', 5)]:
            label, meter = view.bars[key]
            self.assertEqual(meter.value, target)
            self.assertEqual(tuple(label.color), GREEN)
        if not touch:
            self.assertIs(nav.focus, view.refresh)
            self.assertIn(tr('store.refresh'), nav.hints.text)
        fetch.return_value = dict(stats=dict(total=1, wins=2))
        refresh()
        self.assertEqual(view.status.text, tr('history.error'))
        self.assertEqual(view.bars['wins'][1].value, 5)
        pending = []
        app.run_job = lambda job, done: pending.append(done)
        refresh()
        self.assertTrue(view.refresh.disabled)
        self.assertEqual(view.status.text, tr('history.loading'))
        app.account.session = ''
        app.discord_verified = False
        hub.reset()
        hub.refresh('missions')
        pending.pop()(dict(total=9, wins=8))
        self.assertFalse(view.bars)
        choose(tr('acct.login'))
        settle()
        self.assertEqual(app.sections.current, 'settings')
        back()
        self.assertEqual(app.sections.current, 'missions')
        self.assertFalse(view.bars)
        launch.assert_not_called()

    def test_missions_shortcuts_and_cache_expiry(self):
        from i18n import tr
        app, hub, nav, *_ = self.input_fixture(True)
        fetch = self.enterContext(patch('hub.request', return_value=dict(stats=dict(total=0, wins=0, losses=0))))
        hub.go('missions')
        for device, symbol in [('xbox', 'X'), ('playstation', '□'), ('switch', 'Y')]:
            nav.action('refresh', device)
            self.assertIn(symbol + ' ' + tr('store.refresh'), nav.hints.text)
        nav.down(None, 286)
        nav.up(None, 286)
        self.assertIn('F5', nav.hints.text)
        self.assertEqual(fetch.call_count, 5)
        hub.go('home')
        hub.missions.updated -= 61
        hub.go('missions')
        self.assertEqual(fetch.call_count, 6)
        self.assertIn('F5', nav.hints.text)
        nav.action('options', 'xbox')
        self.assertEqual(app.sections.current, 'settings')
        nav.action('back', 'xbox')
        nav.action('profile', 'xbox')
        self.assertEqual(app.sections.current, 'profile')

    def test_tournaments_touch(self):
        self.tournament_flow(True)

    def test_tournaments_virtual_pad(self):
        self.tournament_flow(False)

    def tournament_flow(self, touch):
        from navigation import controls
        from kivy.uix.scrollview import ScrollView
        from unittest.mock import Mock
        from i18n import tr
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        self.addCleanup(app.invalidate_tournament)
        app.account.account = dict(id=9, nick='Rin')
        app.inputs['zt_address'].text = '10.1.1.2'
        app.prefs_path = Path(app.user_data_dir) / 'prefs.json'
        app.active_mobile_session = Mock(return_value=False)
        app.preflight.android = Mock()
        self.enterContext(patch('preflight.probe', return_value='688C83D6'))
        service = self.enterContext(patch.object(app, '_start_service'))
        self.enterContext(patch.object(app, 'launch_mobile_service', type(app).launch_mobile_service.__get__(app)))
        official = dict(id=7, name='Copa', format='single_elimination', match_state='un6',
                        status='draft', casual=False, enrolled=1, max_participants=8)
        casual = dict(official, id=8, name='Amistoso', format='round_robin', casual=True,
                      enrolled=2, can_start=True)
        events = [official]
        def mock(key, **kwargs):
            return self.enterContext(patch('koth_client.' + key, **kwargs))
        mock('scheduled_tournaments', side_effect=lambda *a, **kw: [dict(e) for e in events])
        rows = [dict(stage='winners', round_number=1, number=i, player1__name='Rin',
                     player2__name='Ana', p1_wins=2, p2_wins=1, status='finished') for i in range(1, 5)]
        rows[0].update(stage='round_robin', player1__name='Ana', player2__name='Rin', p1_wins=1, status='ready')
        rows[1].update(stage='round_robin', player1__name='Leo', player2__name='Mika', p2_wins=0)
        rows[2].update(stage='round_robin', player1__name='Rin', player2__name='Mika', p1_wins=1, p2_wins=2)
        rows[-1].update(stage='tiebreak', player2__name=None, source2__number=2, source2_loser=True)
        def bracket(url, key):
            event = next(e for e in events if e['id'] == key)
            return dict(status=event['status'], fixtures=[] if event['status']=='draft' else rows,
                        team_scores={'Rojo': 3, 'Azul': 2})
        fetch = mock('tournament_bracket', side_effect=bracket)
        def join(*args):
            official.update(enrolled=2)
            return 19
        enroll = mock('join_tournament', side_effect=join)
        def manage(url, session, body, event_id):
            if event_id is None:
                events.append(casual)
            else:
                casual.update(status='running', can_start=False)
            return dict(id=8)
        create = mock('manage_casual_tournament', side_effect=manage)
        fixture = dict(event_id=8, fixture_id=42, role='p2', p1=dict(name='Ana'),
                       p2=dict(name='Rin'), match_state='un6')
        assignment = mock('assigned_fixture', return_value=fixture)
        hub.go('tournaments')

        def click(prefix):
            settle()
            target = next((w for w in controls(nav.scope()) if getattr(w, 'text', '').startswith(prefix)), None)
            self.assertIsNotNone(target, prefix)
            if touch:
                parent = target.parent
                while parent and parent is not Window and not isinstance(parent, ScrollView):
                    parent = parent.parent
                if isinstance(parent, ScrollView):
                    parent.scroll_to(target, padding=6, animate=False)
                    settle()
                tap(target)
            else:
                choose(target.text)
            settle()

        fetch.side_effect = OSError()
        click('Actualizar torneos')
        fetch.side_effect = bracket
        click('Reintentar')
        click('Inscribirme')
        enroll.assert_called_once()
        self.assertTrue(any('#19' in getattr(w, 'text', '') for w in app.tournament_details.children))
        click('Ver cuadro')
        self.assertIn('todavía', app.fixture_text.text)
        click('Atrás')
        click('Casual')
        click('Crear torneo casual')
        click('Escribir')
        click('a')
        click('Listo')
        click('Crear')
        self.assertEqual(create.call_args.args[2], dict(name='Torneo · Rina', format='round_robin',
                                                       max_participants=8, match_state='un6'))
        self.assertTrue(any(tr('tourney.casual_prizes') == getattr(w, 'text', '') for w in app.tournament_details.children))
        click('Iniciar torneo')
        self.assertIn('1 – 1', app.bracket_preview.text)
        self.assertIn('Mika', app.bracket_preview.text)
        click('ZeroTier')
        click('Netplay')
        self.assertEqual(create.call_args.kwargs['event_id'], 8)
        click('Conectar a mi cruce')
        config = service.call_args.args[0]
        self.assertEqual(config['fixture'], dict(event_id=8, fixture_id=42))
        self.assertTrue(config['round_robin'])
        self.assertEqual(config['fixture_transport'], 'relay')
        self.assertEqual(config['role'], 'guest')
        click('Ver cuadro')
        self.assertIn('Rojo 3', app.fixture_text.text)
        self.assertEqual('1 – 1', app.fixture_rows[0][1][2].text)
        # Exercise the same host/fixture loop as Android without PINE or a network.
        import host
        state, symbols = host.paths(app.user_data_dir, 'un6')
        state.parent.mkdir(parents=True, exist_ok=True)
        state.touch()
        symbols.touch()
        def simulate_point(match, is_host):
            self.assertFalse(is_host)
            self.assertEqual(match.fixture_transport, 'relay')
            match.fixture_point = ((1, 2), True)
            rows[0].update(player1__name='Ana', player2__name='Rin', stage='round_robin',
                           p1_wins=1, p2_wins=2, status='finished')
            return 0
        def prepare(config, report, on_loaded):
            on_loaded()
        import json
        import host_service
        with (patch('appdata.load_session', return_value=('demo', {})),
              patch.dict(os.environ, PYTHON_SERVICE_ARGUMENT=json.dumps(config)),
              patch('host_service.configure_storage'),
              patch('host_service.show_notification') as notice,
              patch('host.wait_for_match', side_effect=prepare),
              patch('host.release_controls') as release,
              patch('netplay.cmd_play', side_effect=simulate_point) as play):
            host_service.main()
            status = json.loads((Path(app.user_data_dir) / 'host-status.json').read_text())
            self.assertEqual(status['phase'], 'stopped', status)
            self.assertIn('completaste', status['message'])
            self.assertTrue(any(c.kwargs.get('incoming') and 'Ana' in c.kwargs['message']
                                for c in notice.call_args_list))
            self.assertTrue(any('1–2' in c.kwargs.get('message', '') for c in notice.call_args_list))
            release.assert_called_once()
            play.assert_called_once()
        app.tournament_poll.cancel()
        app.load_bracket(app.tournament_catalog[-1], app.tournament_generation, True)
        for _ in range(10):
            settle()
            if app.fixture_rows[0][1][2].text == '1 – 2':
                break
        self.assertEqual(app.fixture_rows[0][1][2].text, '1 – 2')
        click('Siguiente')
        self.assertIn('Perdedor #2', app.fixture_rows[0][1][3].text)
        click('Anterior')
        if touch:
            click('Atrás')
        else:
            press(1)
            settle()
            self.assertEqual(nav.focus.text, 'Ver cuadro y resultados')
        official['status'] = 'finished'
        click('Oficial')
        click('Ver cuadro')
        self.assertIn('Finalizado', app.fixture_text.text)
        click('Atrás')
        self.assertFalse(any(w.text.startswith('Conectar') for w in controls(app.tournament_details)))
        click('Casual')
        # A stop request must never affect another mode.
        status_file = Path(app.user_data_dir) / 'host-status.json'
        stop_file = Path(app.user_data_dir) / 'host.stop'
        app.active_mobile_session.return_value = True
        status_file.write_text(json.dumps(dict(tournament=False, role='koth')))
        click('Detener partida')
        self.assertFalse(stop_file.exists())
        status_file.write_text(json.dumps(dict(tournament=True, role='guest')))
        click('Detener partida')
        self.assertTrue(stop_file.exists())
        app.active_mobile_session.return_value = False
        jobs = []
        app.run_job = lambda job, done: jobs.append((job, done))
        click('Conectar a mi cruce')
        job, done = jobs.pop()
        app.account.session = 'other'
        done(job())
        service.assert_called_once()
        self.assertEqual(assignment.call_count, 3)

    def test_nat_reservation_touch(self):
        self.nat_reservation_flow(True)

    def test_nat_reservation_pad(self):
        self.nat_reservation_flow(False)

    def nat_reservation_flow(self, touch):
        import json
        from unittest.mock import Mock
        from navigation import controls
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        hub.go('settings')
        settle()
        switch = app.reserve_port
        self.assertFalse(switch.active)
        if touch:
            app.connection.parent.scroll_to(switch, animate=False)
            settle()
            tap(switch)
        else:
            for _ in range(len(nav.sync())):
                if nav.focus is switch:
                    break
                press(12)
            self.assertIs(nav.focus, switch)
            press(0)
        settle()
        self.assertTrue(switch.active)
        self.assertIn('47400', app.reserve_hint.text)
        if touch:
            tap(next(w for w in controls(nav.root) if getattr(w, 'text', '') == 'Atrás'))
        else:
            press(1)
        settle()
        self.assertEqual(app.sections.current, 'home')
        service = Mock()
        bridge = Mock()
        bridge.autoclass.return_value = service
        self.enterContext(patch.dict(sys.modules, {'jnius': bridge, 'android.permissions': Mock()}))
        config = dict(role='guest', pine_slot=28011, stop_file=str(Path(app.user_data_dir)/'test.stop'))
        def start(mode):
            app._start_service(dict(config, transport=mode))
            return json.loads(service.start.call_args.args[-1])['nat_pmp']
        self.assertFalse(start('server'))
        self.assertTrue(switch.active)
        service.start.side_effect = OSError('unavailable')
        with self.assertRaises(OSError):
            start('p2p')
        self.assertTrue(switch.active)
        service.start.side_effect = None
        self.assertTrue(start('p2p'))
        self.assertFalse(switch.active)
        self.assertFalse(start('p2p'))

    def test_ranked_lineup_touch(self):
        self.ranked_lineup_flow(True)

    def test_ranked_lineup_virtual_pad(self):
        self.ranked_lineup_flow(False)

    def ranked_lineup_flow(self, touch):
        from navigation import controls
        from i18n import tr
        from kivy.uix.progressbar import ProgressBar
        from ranked_roster import DIVISION_STARS
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        rating = dict(game='UN6', season=1, placed=True, placement_count=5, placement_total=5,
                      rank=dict(name='Genin', division='II', tier=1, progress=25, remaining=75),
                      wins=8, losses=2, streak=3, best_streak=5, win_rate=80, pc=425, peak_pc=458)
        roster = dict(shuffle=False, lineup=[1]*5, characters=[dict(id=1, code='nrt', name='Naruto'),
                                                dict(id=2, code='ssk', name='Sasuke')])
        import json
        catalog = json.loads((Path(__file__).resolve().parents[1] / 'chars_un6.json').read_text())
        roster['characters'].extend(dict(id=int(k), **v) for k, v in catalog['characters'].items()
                                    if int(k) > 2)
        portrait = Path(__file__).resolve().parents[1] / 'appimage/un5-netplay.png'
        self.portraits.side_effect = lambda _, cid: portrait if cid == 2 else None
        sent = []
        def fetch(session, endpoint, body=None):
            if endpoint == 'ranked/un6/me/':
                return rating
            self.assertEqual(endpoint, 'ranked/un6/characters/')
            if body is not None:
                sent.append(body.copy())
                return body
            return roster

        self.enterContext(patch('hub.request', side_effect=fetch))
        hub.go('ranked')
        settle()
        page = hub.pages['ranked']
        self.assertEqual(next(w.value for w in page.walk() if isinstance(w, ProgressBar)), 25)
        labels = {w.text for w in page.walk() if isinstance(w, Label)}
        self.assertTrue(set(DIVISION_STARS).issubset(labels))
        self.assertTrue({'Genin II', '458', '2900', '80%'}.issubset(labels))
        self.assertIn('Buscar rival UN6', labels)
        choose(tr('lineup.title')+' · UN6')
        settle()
        self.assertEqual(app.sections.current, 'lineup')
        slots = [w for w in controls(hub.pages['lineup']) if hasattr(w, 'lineup_slot')]
        self.assertEqual(len(slots), 5)
        self.assertEqual(slots[0].code.text, 'NRT')
        self.assertEqual(slots[0].photo.opacity, 0)
        for picker in slots:
            if touch:
                tap(picker)
            else:
                press(12)
                self.assertIs(nav.focus, picker)
                press(0)
            settle()
            if picker is slots[0]:
                if touch:
                    choose('Siguiente')
                else:
                    press(10)
                settle()
                self.assertNotIn('1 · Naruto', [w.text for w in controls(nav.scope())])
                if touch:
                    choose('Cancelar')
                else:
                    press(1)
                settle()
                self.assertEqual(picker.text, '1 · Naruto')
                self.assertIs(nav.focus, picker)
                tap(picker) if touch else press(0)
                settle()
            number = slots.index(picker)
            if number >= 3:
                if touch:
                    choose(tr('lineup.random'))
                else:
                    self.assertEqual(nav.focus.text, tr('lineup.random'))
                    press(0)
                settle()
                self.assertEqual(picker.cid, 0)
                self.assertIs(nav.focus, picker)
                continue
            if number == 1:
                if touch:
                    choose(tr('lineup.used', number=1))
                else:
                    press(14)
                    press(14)
                    press(0)
                settle()
                self.assertEqual(picker.text, '+')
                self.assertEqual(nav.scope().title, tr('lineup.used', number=1))
            row = roster['characters'][number+1]
            label = f"{row['id']} · {row['name']}"
            if touch:
                choose(label)
            else:
                for _ in range((1, 1, 4)[number]):
                    press(14)
                self.assertEqual(nav.focus.text, label)
                press(0)
            settle()
            self.assertEqual(picker.text, label)
            if number == 0:
                self.assertEqual(picker.photo.source, str(portrait))
                self.assertEqual(picker.photo.opacity, 1)
                self.assertEqual(picker.code.opacity, 0)
            self.assertIs(nav.focus, picker)
        choose('[ ] ' + tr('lineup.shuffle'))
        choose('Guardar')
        self.assertEqual(sent, [dict(lineup=[row['id'] for row in roster['characters'][1:4]] + [0, 0], shuffle=True)])
        if touch:
            tap(next(w for w in controls(nav.root) if w.text == 'Atrás'))
        else:
            press(1)
        settle()
        self.assertEqual(app.sections.current, 'ranked')
        if not touch:
            self.assertEqual(nav.focus.text, tr('lineup.title')+' · UN6')
        launch.assert_not_called()

    def test_board_touch(self):
        self.board_flow(True)

    def test_board_virtual_pad(self):
        self.board_flow(False)

    def board_flow(self, touch):
        from urllib.parse import parse_qs
        from navigation import controls
        from i18n import tr
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        page = hub.pages['board']
        queries = []

        def fetch(session, endpoint, body=None):
            self.assertIsNone(body)
            if endpoint == 'ranked/un6/me/':
                return dict(game='UN6', placed=False, season=1, placement_count=1, placement_total=5,
                            wins=1, losses=0, streak=1, best_streak=1)
            path, params = endpoint.split('?')
            self.assertEqual(path, 'ranked/un6/board/')
            query = parse_qs(params)
            kind = query['kind'][0]
            number = int(query['page'][0])
            codes = {'country': ['EC', 'PE'], 'village': ['K', 'S']}.get(kind, [])
            code = query.get('code', codes or [''])[0]
            queries.append((kind, number, code))
            if kind == 'history' and queries.count(queries[-1]) == 1:
                return {'kind': 'world'}
            row = dict(position=1, name='Rin', country='EC', village='K', pc=20, mine=True,
                       badge=dict(tier=1, division='II'), count=4, date='2026-01-01T12:30:00+00:00',
                       score=[2, 1], delta=8)
            return dict(kind=kind, page=number, pages=2, codes=codes, code=code,
                        labels={'K': ['Hoja', 'Leaf', 'Folha']}, rows=[row])

        self.enterContext(patch('hub.request', side_effect=fetch))
        hub.go('ranked')
        choose(tr('board.title'))
        settle()
        self.assertEqual(queries[-1], ('world', 1, ''))
        self.assertTrue(any('Genin II' in w.text for w in controls(page)))
        for kind, code in [('country', 'PE'), ('village', 'S')]:
            choose(tr('board.' + kind))
            choose('› ' + code)
            choose('Siguiente')
            self.assertEqual(queries[-1], (kind, 2, code))
            choose('Anterior')
            self.assertEqual(queries[-1], (kind, 1, code))
        choose(tr('board.teams'))
        self.assertTrue(any('4 / 5' in w.text for w in controls(page)))
        choose(tr('board.history'))
        self.assertTrue(any(getattr(w, 'text', '') == tr('rank.error') for w in page.children))
        choose('Actualizar')
        result = next(w for w in controls(page) if '+8' in w.text)
        self.assertIn('2 – 1', result.text)
        choose(result.text)
        settle()
        self.assertIsInstance(nav.scope(), Popup)
        choose('Atrás')
        settle()
        self.assertIs(nav.scope(), app.sections.current_screen)
        if touch:
            tap(next(w for w in controls(nav.root) if w.text == 'Atrás'))
        else:
            self.assertIs(nav.focus, result)
            press(1)
        settle()
        self.assertEqual(app.sections.current, 'ranked')
        if not touch:
            self.assertEqual(nav.focus.text, tr('board.title'))
        launch.assert_not_called()

    def community_flow(self, touch):
        from kivy.uix.button import Button
        from concurrent.futures import Future
        from navigation import controls
        from discord_auth import AccountError
        app, hub, nav, launch, settle, press, tap, choose = self.input_fixture(touch)
        users = [dict(id=i, name=name, status=status, un6_badge=dict(tier=1, division='II')) for i, (name, status) in enumerate(
                 [('Mei', 'active'), ('Ken', 'playing'), ('Rin', 'offline')], 1)]
        incoming = dict(name='Mei', game='UN5', id=75)
        accepted = dict(game='UN5', code='abc123def456', state='accepted')
        response = dict(players=users)
        calls = []

        def request(session, endpoint, body):
            self.assertEqual((session, endpoint), ('demo', 'social/'))
            calls.append(body)
            if body['action'] == 'send':
                return {'id': 52}
            if body['action'] == 'accept':
                return accepted
            if body['action'] == 'poll':
                return response
            return {}

        self.enterContext(patch('hub.request', side_effect=request))
        hub.home.show()
        settle()
        if touch:
            tap(next(w for w in hub.home.children if isinstance(w, Label) and w.text == 'Comunidad'))
        else:
            press(3)
        self.assertEqual(app.sections.current, 'home')
        from i18n import tr
        self.assertFalse(app.sections.has_screen('social'))
        settle()
        battle = hub.home.battle
        self.assertTrue(battle.focused)
        self.assertEqual(battle.player, 1)

        def open_challenge():
            settle()
            if touch:
                tap(next(w for w in hub.home.children if getattr(w, 'text', '') == 'Mei'))
            else:
                press(0)
            choose(tr('social.challenge'))

        open_challenge()
        hub.roster(dict(players=[dict(users[0], status='playing'), *users[1:]]))
        choose('UN5')
        self.assertFalse(any(c['action'] == 'send' for c in calls))
        hub.roster(response)
        open_challenge()
        choose('UN6')
        self.assertEqual(app.sections.current, 'home')
        self.assertEqual(calls[-1], dict(action='send', target=1, game='UN6'))
        self.assertEqual(hub.pending, 52)
        choose('Atrás')
        settle()
        self.assertIsNone(hub.pending_popup)
        hub.go('settings')
        settle()
        if touch:
            tap(app.home_button)
            settle()
            tap(next(w for w in hub.home.children if getattr(w, 'text', '') == 'Comunidad'))
        else:
            press(3)
        settle()
        self.assertEqual(app.sections.current, 'home')
        self.assertIsNotNone(hub.pending_popup)
        late = Future()
        with patch.object(app.worker, 'submit', return_value=late):
            hub.poll(0)
        choose('Cancelar reto')
        self.assertEqual(calls[-1], dict(action='cancel', challenge=52))
        late.set_result(dict(response, outgoing=accepted))
        settle()
        launch.assert_not_called()
        self.assertIsNone(hub.pending)
        open_challenge()
        choose('UN5')
        hub.roster(dict(response, outgoing=dict(state='rejected')))
        self.assertIsNone(hub.pending)
        open_challenge()
        choose('UN6')
        with patch('hub.request', side_effect=AccountError('offline')):
            choose('Actualizar')
        self.assertTrue(hub.disconnected)
        self.assertEqual(hub.pending, 52)
        self.assertFalse(hub.home.battle.players)
        response['outgoing'] = dict(state='pending')
        choose('Actualizar')
        self.assertFalse(hub.disconnected)
        response['outgoing'] = dict(accepted, game='UN6')
        choose('Actualizar')
        launch.assert_called_once()
        config = launch.call_args.args[0]
        self.assertEqual((config['role'], config['game'], config['transport']), ('host', 'un6', 'challenge'))
        self.assertEqual(config['test_code'], accepted['code'])
        launch.reset_mock()
        hub.roster(dict(players=users, incoming=incoming))
        choose('Rechazar')
        self.assertEqual(calls[-1], dict(action='reject', challenge=75))
        hub.roster(dict(players=users, incoming=dict(incoming, id=76)))
        hub.roster(dict(players=users))
        self.assertIsNone(hub.invite_popup)
        hub.answer('accept', 76)
        launch.assert_not_called()
        hub.roster(dict(players=users, incoming=dict(incoming, id=77)))
        choose('Más tarde')
        hub.roster(dict(players=users, incoming=dict(incoming, id=77)))
        self.assertIsNone(hub.invite_popup)
        self.assertEqual(hub.home.battle.invite['id'], 77)
        hub.roster(dict(players=users, incoming=dict(incoming, id=78)))
        choose('Aceptar')
        self.assertEqual(calls[-1], dict(action='accept', challenge=78))
        launch.assert_called_once()
        config = launch.call_args.args[0]
        self.assertEqual((config['role'], config['game'], config['transport']), ('guest', 'un5', 'challenge'))
        self.assertEqual(config['test_code'], accepted['code'])
        app.refresh_rooms.assert_not_called()

    def test_room_values(self):
        from room_table import cells, seconds_text
        import i18n
        i18n.set_lang('es')
        room = dict(status='full', phase='fight', game='un6', elapsed=59, fetched=100, ping=0,
                    players={'host': {'nick':'Ninja'}, 'guest': {'nick':'Rival'}})
        self.assertEqual(cells(room, 102), ('Ninja', 'Rival', '0 ms', 'EN COMBATE', '01:01', 'UN6'))
        self.assertEqual(seconds_text(dict(room, elapsed=None), 102), '—')
        self.assertEqual(cells(dict(room, status='waiting'), 102)[2:5], ('—', 'ABIERTA', '—'))
        self.assertEqual(cells(dict(room, nick='P2P-S-Ninja'), 102)[0], 'Ninja · NAT estable')

    def test_room_touch_and_stale_stream(self):
        from concurrent.futures import Future
        from types import SimpleNamespace
        from main import MobileApp
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            app = MobileApp()
            app._user_data_dir = directory
            app.watch_host = lambda: None
            app.poll_p2p_rooms = lambda *_: False
            root = app.build()
            app.prefs_path = Path(directory) / 'mobile.json'
            Window.add_widget(root)
            app.hub.timer.cancel()
            home = app.hub.home
            battle = home.battle
            table = battle.table
            try:
                battle.step = 'rooms'
                battle.rooms = [dict(id=str(n), game='un6', status='waiting', tag='tag')
                                for n in range(45)]
                for _ in range(5):
                    Clock.tick()
                home.draw()
                x, y, width, step, count, start = table.bounds
                self.assertGreater(count, 1)
                touch = SimpleNamespace(x=x+width/2, y=y-step*1.5, ud={}, grab_current=None,
                                        grab=lambda w: setattr(touch, 'grab_current', w),
                                        ungrab=lambda w: setattr(touch, 'grab_current', None))
                with patch.object(app, 'start_session') as join:
                    self.assertTrue(home.on_touch_down(touch))
                    home.on_touch_up(touch)
                    self.assertEqual(battle.room_index, 1)
                    home.on_touch_down(touch)
                    touch.y += 5*step
                    home.on_touch_move(touch)
                    home.on_touch_up(touch)
                    self.assertEqual(battle.room_index, 6)
                    join.assert_not_called()
                    table.enter()
                    self.assertEqual(join.call_args.kwargs['battle'][2], '6')
                battle.rooms[1]['status'] = 'full'
                battle.rooms[2]['status'] = 'playing'
                first, second = Future(), Future()
                with patch.object(app.store_preview_worker, 'submit', side_effect=[first,second]):
                    table.select(1)
                    table.select(2)
                    first.set_result(('old', 'un6', 'tag', 'key'))
                    Clock.tick()
                    self.assertIsNone(table.details)
                    second.set_exception(ValueError('stream offline'))
                    Clock.tick()
                    self.assertEqual(table.action(), ('battle.unavailable', False))
                table.select(44)
                home.draw()
                self.assertEqual(table.bounds[-1]+table.bounds[-2], 45)
                table.select(0)
                self.assertEqual(table.action(), ('rooms.join', True))
                app.overlay.active = False
                app.account.session = 'test-only'
                callbacks = []
                app.run_job = lambda fn, done: callbacks.append(done)
                with patch('main.platform', 'android'), patch.object(app, 'active_mobile_session', return_value=False), \
                        patch.object(app, 'launch_mobile_service') as launch:
                    table.enter()
                    table.select(3)
                    self.assertTrue(callbacks, app.status.text)
                    callbacks.pop()(None)
                    launch.assert_not_called()
                    table.enter()
                    self.assertTrue(callbacks, app.status.text)
                    callbacks.pop()(None)
                    self.assertEqual(launch.call_args.args[0]['room_id'], '3')
            finally:
                table.reset()
                app.navigation.close()
                Window.remove_widget(root)
                app.worker.shutdown()
                app.store_preview_worker.shutdown()

    def test_battle_room_filters(self):
        from battle import list_rooms
        with patch('netlink.Api.list_rooms', return_value=[
                dict(id='a', game='un5', status='waiting', nick='P2P-S-1'),
                dict(id='b', game='un6', status='waiting', nick='P2P-S-2'),
                dict(id='c', game='un6', status='playing', nick='P1'),
                dict(id='d', game='un6', status='closed', nick='P1')]):
            self.assertEqual([r['id'] for r in list_rooms('P2P', 'un6', '', None)], ['b'])
            self.assertEqual([r['id'] for r in list_rooms('Netplay', 'un6', '', None)], ['c'])
        with patch('backend.discover_zerotier_rooms', return_value=[
                dict(game='un6', status='waiting'), dict(game='un5', status='playing')]):
            self.assertEqual(list_rooms('ZeroTier', 'un5', '10.0.0.1', None),
                             [dict(game='un5', status='playing')])

    def test_landscape_and_scroll(self):
        from main import MobileApp
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            app = MobileApp()
            app._user_data_dir = directory
            app.watch_host = lambda: None
            app.poll_p2p_rooms = lambda *_: False
            root = app.build()
            app.prefs_path = Path(directory) / "mobile.json"
            Window.add_widget(root)
            app.sections.current = "play"
            nav = app.navigation
            try:
                for size in [(568, 280), (640, 360), (720, 360), (780, 360), (800, 360),
                             (1024, 768), (640, 320)]:
                    Window.size = size
                    for _ in range(6):
                        Clock.tick()
                    nav.action('options', 'xbox')
                    Clock.tick()
                    nav.action('back', 'xbox')
                    for _ in range(4):
                        Clock.tick()
                    self.assertGreaterEqual(app.match_roles.height, 60)
                    self.assertEqual(app.sections.current, 'play')
                for _ in range(7):
                    nav.action('down', 'switch')
                    Clock.tick()
                self.assertLess(app.game.parent.parent.scroll_y, 1)
            finally:
                app.hub.timer.cancel()
                nav.close()
                Window.remove_widget(root)
                app.worker.shutdown()
                app.store_preview_worker.shutdown()


if __name__ == '__main__':
    unittest.main()
