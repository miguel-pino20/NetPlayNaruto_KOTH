"""Menu regression checks without a display, credentials or network access."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from launcher import Launcher
from launcher_gamepad import SDLController
from launcher_menu import ModeMenu
from i18n import STRINGS, SPANISH


class MenuStructureTests(unittest.TestCase):
    def setUp(self):
        self.app = app = Mock()
        app.profile_view = app.store_view = app.extra_view = None
        app.play_view_open = False
        app.v = {"menu_style": Mock()}
        app.v["menu_style"].get.return_value = "accordion"
        app.menu_selection = {}
        app.profile_inventory = None

    def test_navigation_shared_by_both_styles(self):
        with patch("launcher.ModeMenu") as storm, patch("launcher.tk.PhotoImage"), patch("launcher.PillButton"):
            Launcher._navigation(self.app, Mock())
        entries = storm.call_args.args[1]()
        self.assertIs(entries, self.app._accordion.call_args.args[1])
        self.assertEqual([key for key, _ in entries],
                         ["menu.pvp", "menu.ranked", "nav.koth", "nav.tournaments", "menu.missions", "menu.collection"])
        group = entries[-1][1]
        self.assertEqual([key for key, _ in group], ["store.nav", "menu.inventory", "menu.games"])
        for key, _ in entries + group:
            for label in (key, "mode." + key):
                self.assertIn(label, STRINGS)
                self.assertIn(label, SPANISH)
        group[1][1]()
        self.app._open_store.assert_called_once_with(owned=True)

    def test_equipped_background_never_overrides_fixed_scenes(self):
        app = self.app
        app.v["background_id"] = Mock()
        scenes = {"menu.ranked": "competitivo_5_aldeas", "menu.pvp": "menu1", "nav.koth": "monte_myoboku", "nav.tournaments": "torneo_1",
                  "menu.missions": "misiones", "menu.collection": "coleccion", "store.nav": "tienda",
                  "menu.inventory": "inventario", "menu.games": "juegos"}
        for key, name in scenes.items():
            app.menu_selection["accordion"] = key
            self.assertEqual(Launcher._menu_background(app), name + ".png")
        app.play_view_open = True
        app.section.get.return_value = "tournaments"
        for category, name in (("official", "torneo_1.png"), ("casual", "Torneo_2.png")):
            app.tournaments.category.get.return_value = category
            self.assertEqual(Launcher._menu_background(app), name)
        for asset in [*scenes.values(), "Torneo_2"]:
            self.assertTrue((Path(__file__).parent / "assets" / "Banner_Menu" / (asset + ".png")).is_file())
        app.v["background_id"].get.assert_not_called()

    def test_storm_restores_collection_on_back(self):
        menu = ModeMenu.__new__(ModeMenu)
        menu.group = None
        menu.index = 1
        menu.entries = lambda: [("menu.pvp", Mock()), ("menu.collection", [("store.nav", Mock())])]
        menu.draw = Mock()
        menu.navigate("accept")
        self.assertEqual(menu.options()[0][0], "store.nav")
        menu.navigate("back")
        self.assertEqual(menu.options()[menu.index][0], "menu.collection")

    def test_shortcuts(self):
        for button, action in [(3, "social"), (2, "refresh"), (9, "previous"), (10, "next")]:
            pad = SimpleNamespace(s=SimpleNamespace(SDL_GameControllerGetButton=lambda _, b: b == button))
            self.assertEqual(SDLController._read(pad, None), action)


class StoreGridTests(unittest.TestCase):
    def test_two_columns_and_incomplete_last_row(self):
        from launcher_account import ProfileStore
        for index, key, expected in [(0, "down", 2), (1, "down", 3), (3, "up", 1),
                                     (2, "right", 3), (3, "left", 2), (3, "right", 3),
                                     (2, "left", 2), (4, "right", 4), (3, "down", 5),
                                     (5, "up", 3)]:
            grid = SimpleNamespace(article_count=5, cursor=index, column=index % 2, owned=False)
            self.assertEqual(ProfileStore.neighbor(grid, key), expected, (index, key))

    def test_empty_inventory_controls(self):
        from launcher_account import ProfileStore
        grid = SimpleNamespace(article_count=0, cursor=0, column=0, owned=True)
        self.assertEqual(ProfileStore.neighbor(grid, "right"), 2)
        self.assertEqual(ProfileStore.neighbor(grid, "up"), 1)
        self.assertEqual(ProfileStore.neighbor(grid, "down"), 1)
