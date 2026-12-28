import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from discord_auth import AccountError
from mobile import diagnostics as diag, host


class DiagnosticTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.device = Mock()
        self.server = self.enterContext(patch.object(diag, 'api_call', return_value={
            'state': '1'*16, 'symbols': '2'*16}))
        self.probe = self.enterContext(patch.object(diag.emulator, 'probe', return_value=host.GAMES['un5']))
        self.enterContext(patch('time.sleep'))

    def check_game(self, game='un5', repair=False):
        return diag.inspect_game(self.root, game, self.device, 'content://private', '28011', repair)

    def test_missing_then_verified(self):
        self.probe.side_effect = [None, host.GAMES['un5'], host.GAMES['un5']]
        message, damaged, missing = self.check_game()
        self.assertIn('PINE · OK', message)
        self.assertTrue(damaged)
        self.assertFalse(missing)
        self.assertFalse(list(self.root.iterdir()))
        with patch.object(host, 'file_tag', side_effect=['1'*16, '2'*16]):
            self.assertFalse(self.check_game()[1])

    def test_private_errors_offline(self):
        self.server.side_effect = TimeoutError('private')
        self.device.document.side_effect = ValueError('private')
        self.device.intent.side_effect = ValueError('private')
        (self.root/'host-status.json').write_text(json.dumps(dict(
            message='private', route='private', timeline=['playing', 'private', 'error'])))
        message, damaged, missing = self.check_game()
        self.assertFalse(damaged)
        self.assertTrue(missing)
        self.assertIn('En partida → Error', message)
        self.assertNotIn('private', message)
        with patch.object(host, 'prepare_files', side_effect=OSError('private')):
            message, damaged, _ = self.check_game('un6', True)
        self.assertTrue(damaged)
        self.assertIn('Falló la reparación', message)
        self.assertNotIn('private', message)
        self.assertIn(host.GAMES['un6'], message)

    def test_invalid_idle_unreachable(self):
        self.assertIn('inválido', diag.pine_status(65536, 'un6'))
        self.probe.assert_not_called()
        self.probe.side_effect = ['', None, None]
        self.assertIn('Abre', diag.pine_status(123, 'un6'))
        self.assertIn('Activa', diag.pine_status(123, 'un6'))
        self.assertEqual(self.probe.call_count, 3)

    def test_retry_only_transient_and_keep_tag(self):
        for error, count in [(TimeoutError(), 2), (AccountError('', 503), 2),
                             (AccountError('', 403), 1), (ValueError(), 1), (OSError(), 1)]:
            with patch.object(host, '_prepare_files', side_effect=error) as fetch:
                with self.assertRaises(type(error)):
                    host.prepare_files(self.root, 'un6', expected_state_tag='tag')
                self.assertEqual(fetch.call_count, count)
                fetch.assert_called_with(self.root, 'un6', expected_state_tag='tag')
