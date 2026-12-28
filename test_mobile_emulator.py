"""Checks for the Android launch adapter without a device or JVM."""
import unittest
from unittest.mock import patch, call
from xml.etree import ElementTree
from pathlib import Path

from mobile.emulator import check_document, probe, PACKAGES
from pine import PineError


class EmulatorTests(unittest.TestCase):
    def test_stop_during_crc(self):
        import tempfile
        from mobile import host
        with tempfile.TemporaryDirectory() as directory, patch('pine.Pine') as pine, patch.object(host, 'ensure_controllers') as controls:
            stop = Path(directory) / 'host.stop'
            client = pine.return_value
            client.status.return_value = 1
            client.game_crc.side_effect = lambda: stop.touch() or host.GAMES['un5']
            with self.assertRaises(InterruptedError):
                host.wait_for_match(dict(directory=directory, stop_file=str(stop), game='un5', pine_slot=28011), self.fail)
            controls.assert_not_called()
            client.load_state.assert_not_called()
            client.close.assert_called_once()

    def test_read_only_probe(self):
        with patch('pine.Pine') as pine:
            client = pine.return_value
            client.status.return_value = 1
            client.game_crc.return_value = 'C071D4C1'
            self.assertEqual(probe(28011), 'C071D4C1')
            pine.assert_called_once_with(slot=28011, timeout=1.5, transport='tcp')
            self.assertEqual(client.method_calls, [call.connect(), call.status(), call.game_crc(), call.close()])

    def test_idle_and_unavailable(self):
        with patch('pine.Pine') as pine:
            client = pine.return_value
            client.status.return_value = 2
            self.assertEqual(probe(28011), '')
            client.connect.side_effect = PineError('offline')
            self.assertIsNone(probe(28011))
            self.assertEqual(client.close.call_count, 2)
            client.game_crc.assert_not_called()

    def test_documents(self):
        for name in ('disc.ISO', 'Disc.chd'):
            check_document('content://disk/doc', name)
        for uri, name in [('file:///disc.iso', 'disc.iso'), ('content://disk/1', 'game.zip'),
                          ('content://disk/2', None), ('http://host/disc.iso', 'disc.iso')]:
            with self.assertRaises(ValueError):
                check_document(uri, name)

    def test_package_queries_match_detection(self):
        xml = (Path(__file__).parent / 'mobile/android_queries.xml').read_text()
        root = ElementTree.fromstring(xml.replace('android:name', 'name'))
        self.assertEqual(set(PACKAGES), {n.attrib['name'] for n in root.findall('package')})
