import unittest
from unittest.mock import Mock, patch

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
