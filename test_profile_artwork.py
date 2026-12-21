import io
from unittest.mock import patch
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

    @patch("launcher_account.build_opener")
    def test_large_portrait_and_limits(self, opener):
        from launcher_account import FightHistory

        fetch = FightHistory.fetch_portrait
        self.addCleanup(fetch.cache_clear)
        for size, expected in [((993, 1584), (160, 256)), ((2049, 10), None)]:
            fetch.cache_clear()
            data = io.BytesIO()
            Image.new("L", size).save(data, format="PNG", compress_level=0)
            data.seek(0)
            opener.return_value.open.return_value = data
            image = fetch("/static/characters/121.png", 256)
            self.assertEqual(image.size if image else None, expected)
