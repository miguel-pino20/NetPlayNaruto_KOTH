import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import launcher_core as core


class BattleRoomTests(unittest.TestCase):
    def test_game_query_and_local_filter_on_immediate_switch(self):
        backend = core.Backend.__new__(core.Backend)
        backend._online_busy = False
        backend._online_at = 0
        rooms = [{"id": g, "game": g} for g in ("un5", "un6", "unknown")]
        rooms.append({"id": "untagged"})
        with patch("launcher_core.api_call", return_value={"rooms": rooms}) as request, \
                patch("launcher_core.threading.Thread", side_effect=lambda target, daemon: SimpleNamespace(start=target)):
            for game in ("un6", "un5"):
                backend.poll_rooms(game)
                request.assert_called_with(core.SERVER_URL, "GET", "/rooms?game=" + game, timeout=4.0)
                self.assertEqual([room["id"] for room in backend.online_rooms], [game])

    def setUp(self):
        from launcher import Launcher
        self.app = a = Launcher.__new__(Launcher)
        a.backend = SimpleNamespace(running=False, online_error="", poll_rooms=Mock(), online_rooms=[])
        a._after_allow = a._after_sync = a._koth_pending = a.pvp_watch_pending = False
        a._watch_target = a._watch_details = None
        a._watch_retry = 0
        a.play_view_open = True
        a.battle_step = "rooms"
        a.section = Mock(get=lambda: "casual")
        a.v = {k: Mock(get=Mock(return_value=v)) for k, v in dict(
            pvp_game="UN6", zerotier_address="10.1.2.3", mode="host").items()}
        a.casual_transport = Mock(get=Mock(return_value="netplay"))
        a.rooms_tree = Mock()
        a.rooms_tree.selection.return_value = ()
        a.rooms_tree.get_children.return_value = ()
        a.rooms_hint, a.rooms_status, a.join_btn, a.zt_ip_button = Mock(), Mock(), Mock(), Mock()
        a._room_hint = ""
        a._sync_rooms_preview, a._place_guest_avs = Mock(), Mock()
        a._room_row = Mock(return_value=("Player", "", (), ()))
        a._window_task = Mock()
        a.start, a._begin_pvp_watch = Mock(), Mock()

    def test_controller_enters_search_and_selects_late_zerotier_room(self):
        a = self.app
        a.battle_step = "action"
        a.action_cursor = "search"
        a.battle_buttons = {"search": Mock()}
        a._navigate_battle("right")
        a.battle_buttons["search"].invoke.assert_called_once_with()
        a.battle_step = "rooms"
        a.casual_transport.get.return_value = "zerotier"
        rows = []
        a._local_rooms = Mock(return_value=(rows, None))
        tree = a.rooms_tree
        displayed = []
        tree.get_children.side_effect = lambda: tuple(displayed)
        tree.delete.side_effect = lambda *ids: displayed.clear()
        tree.insert.side_effect = lambda *args, iid, **kw: displayed.append(iid)
        a._rooms_refresh()
        tree.selection_set.assert_not_called()
        rows.extend([dict(id="busy", game="un6", status="playing"),
                     dict(id="free", game="un6", status="waiting")])
        a._rooms_refresh()
        tree.selection_set.assert_called_with("free")
        tree.focus.assert_called_with("free")
        tree.selection.return_value = ("free",)
        a._navigate_battle("accept")
        a.start.assert_called_once_with("guest")
        a._navigate_battle("up")
        tree.selection_set.assert_called_with("busy")
        tree.see.assert_called_with("busy")
        tree.selection.return_value = ("busy",)
        rows.reverse()
        a._rooms_refresh()
        tree.selection_set.assert_called_with("busy")

    def test_transport_filter_only_when_searching(self):
        a = self.app
        a.battle_step = "action"
        a._rooms_refresh()
        a.backend.poll_rooms.assert_not_called()
        a.battle_step = "rooms"
        rooms = [dict(id=g, game=g, nick="A", status="waiting") for g in ("un5", "un6")]
        a.backend.online_rooms = rooms + [dict(rooms[1], id="p", nick="P2P-S-Ninja")]
        a._rooms_refresh()
        self.assertEqual(list(a.rooms_data), ["un6"])
        a.casual_transport.get.return_value = "p2p"
        a._rooms_refresh()
        self.assertEqual(list(a.rooms_data), ["p"])
        a.casual_transport.get.return_value = "zerotier"
        a._local_rooms = Mock(return_value=(rooms, None))
        a.v["pvp_game"].get.return_value = "UN5"
        a._rooms_refresh()
        self.assertEqual(list(a.rooms_data), ["un5"])

    def test_stream_response_cannot_follow_selection_to_another_room(self):
        a = self.app
        a.rooms_data = {k: dict(id=k, game="un6", status="playing") for k in ("a", "b")}
        a.rooms_tree.selection.return_value = ("a",)
        a.pick_room()
        done = a._window_task.call_args.args[2]
        a.rooms_tree.selection.return_value = ("b",)
        a.pick_room()
        done(("endpoint", "un6", "tag", "old"), None)
        a._enter_room()
        a._begin_pvp_watch.assert_not_called()
        details = ("endpoint", "un6", "tag", "new")
        a._window_task.call_args.args[2](details, None)
        a._enter_room()
        a._begin_pvp_watch.assert_called_once_with(details)
        a.start.assert_not_called()

    def test_unavailable_stream_and_waiting_room(self):
        a = self.app
        room = dict(id="a", game="un6", status="playing")
        a.rooms_data = {"a": room}
        a.rooms_tree.selection.return_value = ("a",)
        a.pick_room()
        a._window_task.call_args.args[2](None, "unavailable")
        a._enter_room()
        a._begin_pvp_watch.assert_not_called()
        a.start.assert_not_called()
        room["status"] = "waiting"
        a.pick_room()
        a._enter_room()
        a.start.assert_called_once_with("guest")
