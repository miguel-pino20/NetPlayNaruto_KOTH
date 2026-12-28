"""Android PvP lifecycle without a running emulator or a public room."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mobile import host


class MobileMatchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = dict(directory=directory.name, game='un5', pine_slot=28011,
                           stop_file=str(Path(directory.name) / 'host.stop'), address='',
                           host_ip='192.168.1.2', room_id='room1')
        state, symbols = host.paths(directory.name, 'un5')
        state.parent.mkdir(parents=True)
        state.touch()
        symbols.touch()
        self.symbols = symbols
        self.enterContext(patch.dict(os.environ))
        self.enterContext(patch('appdata.load_session', return_value=('', {})))

    def test_spectator_consent_by_transport(self):
        for transport in ('direct', 'server', 'p2p'):
            for role in ('host', 'guest'):
                for allowed in (False, True):
                    with self.subTest(transport=transport, role=role, allowed=allowed):
                        args = host.session_arguments(dict(self.config, role=role, transport=transport,
                                                           spectators=allowed))
                        self.assertEqual('--pvp-spectators' in args,
                                         allowed and (role == 'host' or transport != 'direct'))

    def test_cancel_after_loading_releases_both_player_roles(self):
        for role in ('host', 'guest'):
            with self.subTest(role=role), patch('pine.Pine') as pine, patch('netplay.main') as play, \
                    patch('mobile.host.time.sleep'), patch('mobile.host.release_controls') as release:
                stop = Path(self.config['stop_file'])
                stop.unlink(missing_ok=True)
                client = pine.return_value
                client.game_crc.return_value = host.GAMES['un5']
                client.armsx2_get_setting.return_value = 'DualShock2'
                client.load_state.side_effect = lambda _: stop.touch()
                with patch('core_link.resolve_base', return_value=(0, 0, {})), patch('core_link.PineCore'):
                    with self.assertRaises(InterruptedError):
                        host.run_host(dict(self.config, role=role), lambda *_: None)
                client.load_state.assert_called_once_with(0)
                play.assert_not_called()
                release.assert_called_once()

    def test_cancel_before_loading_does_not_write_to_emulator(self):
        Path(self.config['stop_file']).touch()
        with patch('pine.Pine') as pine, self.assertRaises(InterruptedError):
            host.run_host(self.config, lambda *_: None)
        pine.assert_not_called()

    def test_observer_disconnect_clears_key_and_releases_only_after_load(self):
        config = dict(self.config, role='watch', endpoint='192.168.1.2:47401', spectator_key='private')
        for started in (False, True):
            def watch(args, prepare_watch):
                self.assertNotIn('private', args)
                self.assertIn('--follow-pvp', args)
                self.assertEqual(os.environ['UN5_SPECTATOR_KEY'], 'private')
                if started:
                    prepare_watch()
                return 0

            with patch('netplay.main', side_effect=watch), patch('mobile.host.release_controls') as release, \
                    patch('mobile.host.wait_for_match', side_effect=lambda *a, on_loaded: on_loaded()):
                self.assertEqual(host.run_host(config, lambda *_: None), 0)
                self.assertNotIn('UN5_SPECTATOR_KEY', os.environ)
                self.assertEqual(release.call_count, int(started))

    def test_release_requires_matching_crc_and_netpad_signature(self):
        from core_link import NP_MAGIC

        for crc, magic in [('other', NP_MAGIC), (host.GAMES['un5'], 0), (host.GAMES['un5'], NP_MAGIC)]:
            with self.subTest(crc=crc, magic=magic), patch('pine.Pine') as pine, \
                    patch('core_link.resolve_base', return_value=(0, 0, {})), patch('core_link.PineCore') as core:
                pine.return_value.game_crc.return_value = crc
                core.return_value.get.return_value = magic
                if crc == host.GAMES['un5'] and magic == NP_MAGIC:
                    host.release_controls(self.config, self.symbols, lambda *_: None)
                    core.return_value.put.assert_called_once_with('hold', 0)
                    core.return_value.stop.assert_called_once()
                else:
                    with self.assertRaises(RuntimeError):
                        host.release_controls(self.config, self.symbols, lambda *_: None)
                    core.return_value.put.assert_not_called()
                    core.return_value.stop.assert_not_called()
                pine.return_value.close.assert_called_once()
