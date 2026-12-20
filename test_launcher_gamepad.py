import ctypes as c
import unittest
from unittest.mock import patch

from launcher_gamepad import MenuInput, XInput, direction


class GamepadTests(unittest.TestCase):
    def test_dead_zone_and_dominant_axis(self):
        self.assertIsNone(direction(13000, -16000))
        self.assertEqual(direction(-22000, 26000), "down")
        self.assertEqual(direction(32000, -18000), "right")

    def test_focus_and_repeat(self):
        keys = MenuInput()
        self.assertIsNone(keys.step("accept", 0))
        keys.step(None, .1)
        self.assertEqual(keys.step("accept", .2), "accept")
        self.assertIsNone(keys.step("accept", 2))
        self.assertEqual(keys.step("down", 3), "down")
        self.assertIsNone(keys.step("down", 3.3))
        self.assertEqual(keys.step("down", 3.5), "down")
        self.assertIsNone(keys.step("down", 3.6))
        keys.reset()
        self.assertIsNone(keys.step("down", 5))

    def test_windows_second_slot(self):
        state = XInput.State()
        self.assertEqual(c.sizeof(state), 16)

        def read(slot, dest):
            if slot != 1:
                return 1167
            c.memmove(dest, c.byref(state), c.sizeof(state))
            return 0

        with patch.object(c, "WinDLL", create=True) as load:
            load.return_value.XInputGetState = read
            pad = XInput()
            for state.buttons, key in [(32, "profile"), (16, "options"), (4096, "accept"), (8192, "back"), (2, "down")]:
                self.assertEqual(pad.poll(), key)
            state.buttons = 0
            state.axes[1] = 25000
            self.assertEqual(pad.poll(), "up")

    def test_control_hints(self):
        from launcher_gamepad import controller_layout
        from launcher_menu import ControlHints
        for kind, vendor, name, expected, labels in (
            (2, 0, "Xbox", "xbox", ("A", "B")),
            (7, 0, "Wireless Controller", "playstation", ("×", "○")),
            (0, 0x054c, "", "playstation", ("×", "○")),
            (5, 0, "Pro Controller", "switch", ("B", "A")),
            (0, 0, "Switch Pro", "switch", ("B", "A")),
            (0, 0, "", "generic", ("A", "B")),
        ):
            layout = controller_layout(kind, vendor, name)
            self.assertEqual(layout, expected)
            self.assertEqual(ControlHints.BUTTONS[layout], labels)
