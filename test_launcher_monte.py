import unittest
from unittest.mock import Mock

from launcher_koth import KothMenu, KothPanel


class MonteMenuTests(unittest.TestCase):
    def test_create_only_casual(self):
        menu = KothMenu.__new__(KothMenu)
        menu.category = Mock()
        menu.step = "action"
        menu.category.get.return_value = "casual"
        self.assertIn("create", menu.options())
        menu.category.get.return_value = "official"
        self.assertEqual(menu.options(), ("search", "watch", "code"))

    def test_confirm_respects_watch_mode_and_back(self):
        menu = KothMenu.__new__(KothMenu)
        menu.app = Mock()
        menu.app.koth_panel._connected.return_value = False
        menu.category = Mock()
        menu.step, menu.intent, menu.game = "events", "watch", "un6"
        menu.change = Mock()
        menu.navigate("accept")
        menu.app.watch_hill.assert_called_once_with()
        menu.app.start.assert_not_called()
        menu.navigate("back")
        menu.change.assert_called_once_with("action", "watch")

    def test_events_filtered_by_category_and_game(self):
        panel = KothPanel.__new__(KothPanel)
        panel.app = Mock()
        panel.app.v = {"hill_event_id": Mock()}
        panel.app.koth_menu.game = "un5"
        panel.app.koth_category.get.return_value = "official"
        panel.tree, panel.title, panel.status, panel.list_background = Mock(), Mock(), Mock(), Mock()
        panel.tree.get_children.return_value = ()
        panel._select, panel._connected = Mock(), Mock(return_value=False)
        panel.watch_button = Mock()
        panel.events_error = ""
        panel.events = {str(i): dict(casual=casual, match_state=game, name=str(i), status="running",
                                     queue=[], max_participants=8, target_points=5)
                        for i, (casual, game) in enumerate([(True, "un5"), (False, "un6"), (False, "un5")])}
        panel.render_events()
        self.assertEqual([call.kwargs["iid"] for call in panel.tree.insert.call_args_list], ["2"])
