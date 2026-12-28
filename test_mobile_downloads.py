import unittest
from unittest.mock import patch
from mobile.downloads import download_state


class DownloadExportTests(unittest.TestCase):
    def test_explicit_export_uses_selected_game_and_reports_location(self):
        with patch('mobile.host.prepare_files', return_value=('/private/state', '/private/symbols')) as prepare, \
                patch('mobile.downloads.publish_state', return_value=('/storage/emulated/0/Download/NarutoNetplay', True)) as publish:
            message = download_state('/private', 'un6')
        prepare.assert_called_once_with('/private', 'un6')
        publish.assert_called_once_with('/private/state', 'UN6-Netplay-original.p2s')
        self.assertIn('/Download/NarutoNetplay/UN6-Netplay-original.p2s', message)
        self.assertIn('slot 1 de ARMSX2', message)
        self.assertIn('no modifica el emulador', message)

    def test_cached_export_is_reported_as_verified(self):
        with patch('mobile.host.prepare_files', return_value=('/state', '/symbols')), \
                patch('mobile.downloads.publish_state', return_value=('/Downloads', False)) as publish:
            message = download_state('/private', 'un5')
        self.assertIn('existente verificado', message)
        publish.assert_called_once_with('/state', 'UN5-Netplay.p2s')

    def test_download_failure_never_exports_unverified_state(self):
        with patch('mobile.host.prepare_files', side_effect=ValueError('hash incorrecto')), \
                patch('mobile.downloads.publish_state') as publish:
            with self.assertRaisesRegex(ValueError, 'hash incorrecto'):
                download_state('/private', 'un6')
        publish.assert_not_called()


class CatalogTests(unittest.TestCase):
    def test_public_catalog_uses_each_game_and_resolves_relative_links(self):
        from mobile.downloads import catalog_url
        from koth_client import DEFAULT_URL
        games = [dict(game='un5', rom_url='/five'), dict(game='un6', bios_url='/six.bin')]
        with patch('koth_client.api_call', return_value={'games': games}) as api:
            self.assertEqual(catalog_url('un5', 'rom_url'), DEFAULT_URL + '/five')
            self.assertEqual(catalog_url('un6', 'bios_url'), DEFAULT_URL + '/six.bin')
            api.assert_called_with(DEFAULT_URL, 'GET', '/api/netplay/games/', timeout=5)
            with self.assertRaises(ValueError):
                catalog_url('un6', 'rom_url')

    def test_bios_rejects_error_pages_and_oversized_files(self):
        from koth_client import fetch_bios, MAX_BIOS_SIZE
        with patch('discord_auth.ssl_context'), patch('urllib.request.urlopen') as open_url:
            response = open_url.return_value.__enter__.return_value
            response.headers.get_content_type.return_value = 'application/octet-stream'
            for payload in (b'', b'<html>error', b'x' * (MAX_BIOS_SIZE + 1)):
                response.read.return_value = payload
                with self.assertRaises(ValueError):
                    fetch_bios('https://example.org/test')
            response.read.return_value = b'binary'
            self.assertEqual(fetch_bios('https://example.org/test'), b'binary')
            response.headers.get_content_type.return_value = 'application/json'
            with self.assertRaises(ValueError):
                fetch_bios('https://example.org/test')

    def test_android_save_new_download_and_custom_document(self):
        import os
        import tempfile
        from unittest.mock import MagicMock
        from mobile.downloads import save_bios
        android = MagicMock()
        resolver = android.mActivity.getContentResolver.return_value
        android.SDK_INT = 35
        resolver.query.return_value.getString.return_value = 'UN5-BIOS.bin'
        descriptor = resolver.openFileDescriptor.return_value
        with patch.dict('sys.modules', jnius=MagicMock(autoclass=lambda name: android)):
            for destination in (None, 'content://docs/out'):
                with tempfile.TemporaryFile() as output:
                    descriptor.detachFd.return_value = os.dup(output.fileno())
                    self.assertIn('UN5-BIOS.bin', save_bios('un5', b'binary', destination))
                    output.seek(0)
                    self.assertEqual(output.read(), b'binary')
            resolver.insert.assert_called_once()
            resolver.update.assert_called_once()
            resolver.openFileDescriptor.return_value = None
            with self.assertRaises(OSError):
                save_bios('un6', b'binary')
            resolver.delete.assert_called_once()


if __name__ == '__main__':
    unittest.main()
