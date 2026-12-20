import unittest
from threading import Event
from unittest.mock import patch

from launcher_account import profile_stats


class ProfileStatsTests(unittest.TestCase):
    @patch("launcher_account.api_call")
    def test_all_pages_both_sides_and_draws(self, request):
        own = {"name": "Me", "character": "Kakashi"}
        rival = {"name": "Rival", "character": "Naruto"}
        request.side_effect = [
            {"page": 1, "pages": 2, "fights": [
                {"outcome": "Victoria", "players": [own, rival], "rival": "Rival"},
                {"outcome": "Empate", "players": [rival, own], "rival": "Rival"},
            ]},
            {"page": 2, "pages": 2, "fights": [
                {"outcome": "Derrota", "players": [rival, rival], "rival": "Rival"},
                {"outcome": "Victoria", "players": [rival, dict(own, character=None)], "rival": "Rival"},
            ]},
        ]
        self.assertEqual(profile_stats("session", Event()), dict(
            total=4, wins=2, losses=1, rate=50,
            favorites=[dict(name="Kakashi", uses=2, wins=1, rate=50, portrait=None)]))

    @patch("launcher_account.api_call")
    def test_empty_history(self, request):
        request.return_value = {"page": 1, "pages": 1, "fights": []}
        stats = profile_stats("session", Event())
        self.assertEqual(stats["rate"], 0)
        self.assertEqual(stats["favorites"], [])

    @patch("launcher_account.api_call")
    def test_top_five_by_usage_with_individual_rates(self, request):
        fights = [
            {"outcome": "Victoria" if n == 0 else "Derrota", "rival": "R",
             "players": [{"name": "R"}, {"name": "Me", "character": str(count)}]}
            for count in range(1, 7) for n in range(count)
        ]
        request.return_value = {"page": 1, "pages": 1, "fights": fights}
        top = profile_stats("session", Event())["favorites"]
        self.assertEqual([item["uses"] for item in top], [6, 5, 4, 3, 2])
        self.assertEqual(top[1]["rate"], 20)
        self.assertEqual(top[-1]["rate"], 50)

    @patch("launcher_account.api_call")
    def test_summary_only_needs_one_request(self, request):
        request.return_value = {"stats": {"total": 500}}
        self.assertEqual(profile_stats("session", Event()), {"total": 500})
        request.assert_called_once()
        self.assertIn("summary=1", request.call_args.args[2])

    def test_prefetch_reopen_refresh_and_change_account(self):
        from launcher_account import ProfileCache
        from unittest.mock import Mock
        app, done = Mock(), Mock()
        app.backend.session = 'first'
        cache = ProfileCache()
        cache.load(app)
        cache.load(app, done)
        app._window_task.assert_called_once()
        app._window_task.call_args.args[-1]({"total": 123}, None)
        cache.load(app, done)
        self.assertEqual(done.call_count, 2)
        app._window_task.assert_called_once()
        cache.load(app, done, force=True)
        self.assertEqual(app._window_task.call_count, 2)
        stale = app._window_task.call_args.args[-1]
        app.backend.session = 'second'
        cache.load(app, done)
        stale({"total": 321}, None)
        self.assertIsNone(cache.stats)
        self.assertEqual(done.call_count, 2)

    def test_legacy_character_names_have_portraits(self):
        from launcher_account import portrait_paths
        paths = portrait_paths()
        for name in ('Hinata Byakugan', 'Tsunade', 'Ino Yamanaka', 'Kimimaro', 'Hanabi Hyuga'):
            self.assertRegex(paths[name], r'^/static/characters/[0-9]+\.png$')
