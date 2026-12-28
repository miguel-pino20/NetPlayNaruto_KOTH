import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from zipfile import ZipFile

from mobile import arms_setup as setup


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.root / 'match.p2s'
        self.state.write_bytes(b'test state')
        self.tree = MagicMock()
        self.destination = self.root / setup.state_name('un6')
        self.tree.find.side_effect = lambda name: self.destination if self.destination.exists() else None
        self.tree.create.return_value = self.destination
        self.tree.name.side_effect = lambda path: path.name
        self.tree.open.side_effect = lambda path, mode: path.open(mode+'b')
        self.tree.delete.side_effect = lambda path: path.unlink()

    def test_new_repeat_conflict(self):
        self.assertEqual(setup.install(self.tree, self.state, 'un6'), 'installed')
        self.assertEqual(self.destination.read_bytes(), b'test state')
        self.assertEqual(setup.install(self.tree, self.state, 'un6'), 'verified')
        self.destination.write_bytes(b'personal')
        self.assertEqual(setup.install(self.tree, self.state, 'un6'), 'occupied')
        self.assertEqual(self.destination.read_bytes(), b'personal')
        self.tree.create.assert_called_once()
        self.tree.delete.assert_not_called()

    def test_provider_rename_or_short_write(self):
        self.tree.name.side_effect = lambda path: 'other.p2s'
        self.destination.touch()
        self.tree.find.side_effect = None
        self.tree.find.return_value = None
        with self.assertRaises(OSError):
            setup.install(self.tree, self.state, 'un6')
        self.tree.open.assert_not_called()
        self.tree.name.side_effect = lambda path: path.name
        with patch('shutil.copyfileobj'), self.assertRaises(OSError):
            setup.install(self.tree, self.state, 'un6')
        self.assertFalse(self.destination.exists())

    def test_archives_only_include_the_original_slot(self):
        for game, name in [('un5', 'SLES-55605 (C071D4C1).00.p2s'),
                           ('un6', 'SLUS-55606 (688C83D6).00.p2s')]:
            def check(path, filename, *, create_only):
                self.assertTrue(create_only)
                self.assertTrue(filename.startswith('ARMSX2-'+game.upper()))
                with ZipFile(path) as archive:
                    entry = 'files/sstates/'+name
                    self.assertEqual(archive.namelist(), ['armsx2-backup.json', entry])
                    self.assertEqual(json.loads(archive.read('armsx2-backup.json')), {'schemaVersion': 1})
                    self.assertEqual(archive.read(entry), self.state.read_bytes())
            with patch.object(setup, 'publish_state', side_effect=check) as publish:
                setup.restore_archive(self.state, game)
                publish.assert_called_once()
            self.assertEqual(list(self.root.iterdir()), [self.state])

    def test_bad_download_never_writes(self):
        with patch.object(setup, 'StateTree', return_value=self.tree), \
                patch.object(setup, 'prepare_files', side_effect=ValueError), \
                patch.object(setup, 'publish_state') as publish:
            for uri in [None, 'content://provider/tree/1']:
                with self.assertRaises(ValueError):
                    setup.prepare_slot(self.root, 'un5', uri)
            publish.assert_not_called()
            self.tree.create.assert_not_called()

    def test_cancel_during_download_skips_export(self):
        with patch.object(setup, 'prepare_files', return_value=(self.state, None)), \
                patch.object(setup, 'publish_state') as publish:
            self.assertIsNone(setup.prepare_slot(self.root, 'un6', None, cancelled=lambda: True))
            publish.assert_not_called()

    def test_zip_export_does_not_replace_a_different_download(self):
        android = MagicMock()
        android.SDK_INT = 35
        resolver = android.mService.getContentResolver.return_value
        existing = self.root / 'personal.zip'
        existing.write_bytes(b'other data')
        with patch.dict('sys.modules', jnius=MagicMock(autoclass=lambda name: android)), existing.open('rb') as f:
            resolver.openFileDescriptor.return_value.detachFd.return_value = os.dup(f.fileno())
            with self.assertRaises(FileExistsError):
                setup.publish_state(self.state, 'personal.zip', create_only=True)
        resolver.insert.assert_not_called()
        resolver.delete.assert_not_called()
        self.assertEqual(existing.read_bytes(), b'other data')

    def test_android_folder_and_descriptor(self):
        android = MagicMock()
        resolver = android.mActivity.getContentResolver.return_value
        cursor = resolver.query.return_value
        cursor.getString.return_value = 'Download'
        with patch.dict('sys.modules', jnius=MagicMock(autoclass=lambda name: android)):
            with self.assertRaises(ValueError):
                setup.StateTree('content://provider/tree/1')
            cursor.getString.return_value = 'sstates'
            tree = setup.StateTree('content://provider/tree/2')
            cursor.moveToNext.return_value = False
            self.assertIsNone(tree.find('test.p2s'))
            descriptor = resolver.openFileDescriptor.return_value
            with self.state.open('rb') as stream:
                descriptor.detachFd.return_value = os.dup(stream.fileno())
                with tree.open('content://test', 'r') as test:
                    self.assertEqual(test.read(), self.state.read_bytes())
            descriptor.close.assert_called_once()
