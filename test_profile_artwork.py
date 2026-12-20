import unittest

from PIL import Image

from launcher_profile import DEFAULT, contain, fit_scene


class ProfileArtworkTests(unittest.TestCase):
    def test_background_can_anchor_to_either_edge(self):
        for size in ((200, 100), (100, 200)):
            with self.subTest(size=size):
                scene = Image.new("L", size, 0)
                scene.paste(255, (100 if size[0] == 200 else 0,
                                  100 if size[1] == 200 else 0, *size))
                for anchor, color in ((0, 0), (100, 255)):
                    layout = dict(DEFAULT, x=anchor, y=anchor, zoom=150)
                    result = fit_scene(scene, (80, 80), layout)
                    self.assertEqual(result.size, (80, 80))
                    self.assertEqual(result.getextrema(), (color, color))

    def test_character_fits_without_stretching(self):
        for size, expected in [((200, 100), (80, 40)), ((100, 200), (30, 60))]:
            self.assertEqual(contain(Image.new("RGBA", size), 80, 60).size, expected)
