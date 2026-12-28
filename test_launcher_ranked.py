import unittest
from unittest.mock import ANY, Mock, patch

from discord_auth import AccountError
from launcher_ranked import RankedPanel, read_rating


def new_record():
    return dict(game="UN6", season=0, placed=False, placement_total=10, placement_count=0,
                wins=0, losses=0, streak=0, best_streak=0, rank=None, pc=None)


class RankedTests(unittest.TestCase):
    @patch("launcher_ranked.api_call")
    def test_authenticated_read_only(self, request):
        data = request.return_value = new_record()
        self.assertEqual(read_rating("test"), (data, None))
        self.assertEqual(request.call_args.args[1:], ("GET", "/api/netplay/ranked/un6/me/"))
        self.assertFalse(request.call_args.kwargs["follow_redirects"])
        self.assertEqual(request.call_args.kwargs["extra_headers"], {"X-Netplay-Session": "test"})
        data.update(placement_count=10, placed=True, pc=3000,
                    rank=dict(tier=9, name="Dios Shinobi", division="I", progress=None, remaining=None))
        self.assertEqual(read_rating("test"), (data, None))

    @patch("launcher_ranked.api_call")
    def test_errors_do_not_imply_unranked(self, request):
        for data in (None, {}, dict(new_record(), game="UN5"), dict(new_record(), placed=True)):
            request.return_value = data
            self.assertEqual(read_rating("test"), (None, "rank.update"))
        for status, message in ((404, "rank.update"), (403, "rank.expired"), (0, "rank.error")):
            request.side_effect = AccountError("test", status)
            self.assertEqual(read_rating("test"), (None, message))

    def test_ignore_stale_session_and_block_repeated_loads(self):
        panel = Mock(busy=False)
        panel.app.backend.session = "first"
        RankedPanel.reload(panel)
        RankedPanel.reload(panel)
        panel.app._window_task.assert_called_once()
        done = panel.app._window_task.call_args.args[2]
        panel.app.backend.session = ""
        RankedPanel.reload(panel)
        done((new_record(), None), None)
        self.assertIsNone(panel.data)
        self.assertEqual(panel.message, "rank.login")

    def test_badge_assets(self):
        from launcher_ranked import BADGES, COLORS, TITLES, badge_image
        self.assertEqual(len(set(BADGES)), 10)
        self.assertEqual(len(BADGES), len(COLORS))
        self.assertEqual(len(BADGES), len(TITLES))
        for name in (*BADGES, "unranked", "star"):
            with self.subTest(name=name):
                icon = badge_image(name, 64)
                self.assertEqual(max(icon.size), 64)
                self.assertEqual(icon.getchannel("A").getextrema(), (0, 255))

    @patch("launcher_ranked.ImageTk.PhotoImage")
    def test_badge_divisions(self, photo):
        from launcher_ranked import draw_badge
        for division, count in ((None, 0), ("III", 1), ("II", 2), ("I", 3)):
            canvas = Mock()
            rank = dict(tier=0, division=division) if division else None
            draw_badge(canvas, 50, 50, 80, rank)
            tags = [call.kwargs["tags"] for call in canvas.create_image.call_args_list]
            self.assertEqual(tags, ["rank-badge"] + ["rank-star"] * count)

class StandingsTests(unittest.TestCase):
    def test_filters_and_pages_keep_context(self):
        from launcher_ranked import Standings
        board = Mock(busy=False, tab=1, data=dict(codes=["EC", "PE"], code="EC", page=1, pages=3))
        Standings.navigate(board, "left")
        board.load.assert_called_with(code="PE")
        Standings.navigate(board, "up")
        board.load.assert_called_with(3, "EC")
        Standings.navigate(board, "next")
        board.switch.assert_called_with(2)
        board.busy = True
        Standings.navigate(board, "previous")
        board.switch.assert_called_once()

    @patch("launcher_ranked.api_call")
    def test_missing_service_and_stale_session(self, api):
        from launcher_ranked import Standings
        board = Mock(tab=0, tabs=Standings.tabs, data=None)
        board.panel.session = "test"
        Standings.load(board)
        _, fetch, done = board.panel.app._window_task.call_args.args
        api.side_effect = AccountError("missing", 404)
        done(fetch(), None)
        self.assertEqual(board.error, "rank.update")
        self.assertEqual(api.call_args.kwargs["extra_headers"], {"X-Netplay-Session": "test"})
        board.panel.session = "changed"
        done("rank.expired", None)
        self.assertEqual(board.error, "rank.update")


class RosterTests(unittest.TestCase):
    @patch("launcher_ranked.api_call")
    def test_only_authorized_base_characters(self, api):
        from launcher_ranked import read_roster
        normal = dict(id=36, code="tyy", name="Tayuya")
        api.return_value = dict(lineup=[], characters=[normal, dict(id=54, code="tyv", name="Tayuya")])
        self.assertEqual(read_roster("demo"), ([normal], None, [], None))
        api.assert_called_once_with(
            ANY, "GET", "/api/netplay/ranked/un6/characters/",
            extra_headers={"X-Netplay-Session": "demo"}, follow_redirects=False)

    @patch("launcher_ranked.api_call")
    def test_no_offline_fallback(self, api):
        from launcher_ranked import read_roster
        api.return_value = dict(characters=[], lineup=[])
        self.assertEqual(read_roster("demo"), ([], "roster.empty", [], None))
        api.return_value = dict(characters=[dict(id=36, code="tyv", name="Tayuya")])
        self.assertEqual(read_roster("demo"), ([], "roster.error", [], None))

    def test_grid_boundaries_and_last_page(self):
        from launcher_ranked import roster_move
        self.assertEqual(roster_move(2, 28, 6, 18, "down"), 8)
        self.assertEqual(roster_move(20, 28, 6, 18, "up"), 14)
        self.assertEqual(roster_move(5, 28, 6, 18, "right"), 5)
        self.assertEqual(roster_move(6, 28, 6, 18, "left"), 6)
        self.assertEqual(roster_move(17, 28, 6, 18, "next"), 27)
        self.assertEqual(roster_move(0, 28, 6, 18, "previous"), 18)

    def test_refresh_drops_banned_choice_and_ignores_old_session(self):
        from launcher_ranked import CharacterPicker
        picker = Mock(busy=False, rows=[], index=0, saved=[None]*5, picks=[16, 41, 16, 41, 41])
        panel = picker.panel
        panel.board = picker
        panel.session = panel.app.backend.session = "demo"
        CharacterPicker.load(picker)
        done = panel.app._window_task.call_args.args[2]
        panel.app.backend.session = "other"
        done(([], "roster.empty", [], None), None)
        self.assertTrue(picker.busy)
        panel.app.backend.session = "demo"
        done(([dict(id=41)], None, [], None), None)
        self.assertEqual(picker.picks, [None, 41, None, 41, 41])
        self.assertEqual(picker.slot, 0)

    @patch("launcher_ranked.api_call")
    def test_save_order_and_conflict(self, api):
        from launcher_ranked import save_lineup
        self.assertEqual(save_lineup("token", [36, 6, 36, 18, 1]), "lineup.hint")
        api.assert_not_called()
        picks = [16, 6, 36, 18, 1]
        api.return_value = {"lineup": picks}
        self.assertEqual(save_lineup("token", picks), "lineup.saved")
        api.assert_called_once_with(ANY, "POST", "/api/netplay/ranked/un6/characters/",
                                    body={"lineup": picks}, extra_headers={"X-Netplay-Session": "token"},
                                    follow_redirects=False)
        api.side_effect = AccountError("changed", 409)
        self.assertEqual(save_lineup("token", picks), "lineup.changed")

    def test_no_partial_save(self):
        from launcher_ranked import CharacterPicker
        picker = Mock(picks=[16, 16, 16, None, 41])
        CharacterPicker.save(picker)
        self.assertEqual(picker.slot, 3)
        picker.panel.app._window_task.assert_not_called()

    def test_virtual_pad_blocks_reuse(self):
        from launcher_gamepad import SDLController
        from launcher_ranked import CharacterPicker
        picker = Mock(busy=False, rows=[dict(id=36), dict(id=6)], index=0,
                      picks=[36, None, None, None, None], slot=1, editing=False,
                      by_id={36: 0, 6: 1}, columns=2, page_size=2)
        pad = Mock()
        def press(button):
            pad.s.SDL_GameControllerGetButton.side_effect = lambda _, n: n == button
            CharacterPicker.navigate(picker, SDLController._read(pad, None))
        press(0)
        press(0)
        self.assertTrue(picker.editing)
        self.assertIsNone(picker.picks[1])
        press(14)
        press(0)
        self.assertEqual(picker.picks, [36, 6, None, None, None])
        self.assertEqual(picker.slot, 2)

    @patch("launcher_ranked.api_call")
    def test_random_slots_and_shuffle_virtual_pad(self, api):
        from launcher_gamepad import SDLController
        from launcher_ranked import CharacterPicker, read_roster
        api.return_value = dict(characters=[dict(id=36, code="tyy", name="Tayuya")],
                                lineup=[36, 0, 0, 0, 0], shuffle=False)
        rows, message, picks, shuffle = read_roster("demo")
        self.assertIsNone(message)
        self.assertEqual(picks, [36, 0, 0, 0, 0])
        picker = Mock(busy=False, rows=rows, index=0, saved=picks,
                      picks=[36, None, None, None, None], slot=1, editing=False,
                      by_id={0: 0, 36: 1}, shuffle=shuffle)
        picker.save.side_effect = lambda: CharacterPicker.save(picker)
        pad = Mock()
        def press(button):
            pad.s.SDL_GameControllerGetButton.side_effect = lambda _, n: n == button
            CharacterPicker.navigate(picker, SDLController._read(pad, None))
        for _ in range(4):
            press(0)
            press(0)
        self.assertEqual(picker.picks, picks)
        press(14)
        press(0)
        self.assertIs(picker.shuffle, True)
        press(13)
        press(0)
        api.return_value = dict(lineup=picks, shuffle=True)
        job = picker.panel.app._window_task.call_args.args[1]
        self.assertEqual(job(), "lineup.saved")
        self.assertEqual(api.call_args.kwargs["body"], api.return_value)
