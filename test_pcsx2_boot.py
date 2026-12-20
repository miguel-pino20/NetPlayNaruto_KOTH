from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch

import launcher_core as core
from pine import PineError


class EmulatorBootTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cfg = {}
        for key, name in (("pcsx2_exe", "PCSX2 Qt.exe"), ("disc_un5", "UN5 Europe.chd"),
                          ("disc_un6", "UN6 A35.iso")):
            path = self.root / name
            path.touch()
            self.cfg[key] = str(path)
        self.cancel = threading.Event()

    def test_launch_each_disc_once_and_wait_for_pine(self):
        for game, crc in (("un5", core.UN5_CRC), ("un6", core.UN6_CRC)):
            with self.subTest(game=game), patch.object(core, "_pine_game", side_effect=[
                    None, None, PineError("booting"), (2, ""), (0, "00000000"), (0, crc)]), \
                    patch.object(core.subprocess, "Popen") as launch, patch.object(self.cancel, "wait", return_value=False):
                launch.return_value.poll.return_value = None
                self.assertEqual(core.ensure_pcsx2(self.cfg, game, self.cancel), game)
                launch.assert_called_once()
                self.assertEqual(launch.call_args.args[0],
                                 [self.cfg["pcsx2_exe"], "-batch", "-fastboot", "--", self.cfg["disc_"+game]])

    def test_reuse_existing_instance_or_reject_wrong_game(self):
        with patch.object(core, "_pine_game", return_value=(0, core.UN6_CRC)), \
                patch.object(core.subprocess, "Popen") as launch:
            self.assertEqual(core.ensure_pcsx2({}, "un6", self.cancel), "un6")
            with self.assertRaisesRegex(RuntimeError, core.UN6_CRC):
                core.ensure_pcsx2({}, "un5", self.cancel)
            launch.assert_not_called()

    def test_idle_busy_missing_and_cancelled(self):
        with patch.object(core.subprocess, "Popen") as launch, patch.object(core, "_pine_game") as read:
            read.return_value = (2, "")
            with self.assertRaises(RuntimeError):
                core.ensure_pcsx2(self.cfg, "un5", self.cancel)
            read.side_effect = PineError("busy")
            with self.assertRaises(PineError):
                core.ensure_pcsx2(self.cfg, "un5", self.cancel)
            read.side_effect = None
            read.return_value = None
            with self.assertRaises(ValueError):
                core.ensure_pcsx2({}, "un5", self.cancel)
            self.cancel.set()
            self.assertIsNone(core.ensure_pcsx2(self.cfg, "un5", self.cancel))
            launch.assert_not_called()

    def test_flatpak_uses_shared_pine_wrapper(self):
        self.cfg["pcsx2_exe"] = ""
        with patch.object(core.sys, "platform", "linux"), patch.object(core.shutil, "which", return_value="flatpak"), \
                patch.object(core.subprocess, "run", return_value=Mock(returncode=0)):
            cmd = core.pcsx2_command(self.cfg, "un6")
            self.assertEqual(cmd, ["bash", str(core.HERE / "2 - PCSX2 Flatpak.sh"),
                                   "--netplay-disc", self.cfg["disc_un6"]])

    def test_no_pine_timeout_does_not_retry_launch(self):
        with patch.object(core, "_pine_game", return_value=None), patch.object(core.subprocess, "Popen") as launch:
            launch.return_value.poll.return_value = None
            with self.assertRaises(RuntimeError):
                core.ensure_pcsx2(self.cfg, "un5", self.cancel, timeout=0)
            launch.assert_called_once()

    def test_boot_preferences_round_trip(self):
        with patch.object(core, "CONFIG_FILE", self.root / "launcher.json"):
            core.save_config(dict(self.cfg, auto_pcsx2=True))
            core.CONFIG_FILE.write_text('{"pvp_game":"UN5"}')
            loaded = core.load_config()
            self.assertTrue(loaded["auto_pcsx2"])
            for key, value in self.cfg.items():
                self.assertEqual(loaded[key], value)
