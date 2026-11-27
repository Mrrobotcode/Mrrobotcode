import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "signals", Path(__file__).parents[1] / "scripts" / "update_signals.py"
)
signals = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signals)


class CalendarTests(unittest.TestCase):
    def test_github_api_uses_the_workflow_token(self):
        with patch.dict(
            "os.environ", {"GH_TOKEN": "unit-test-value"}, clear=True
        ), patch.object(signals, "urlopen") as opener:
            opener.return_value.__enter__.return_value.read.return_value = b"{}"
            signals.get("https://api.github.com/users/Mrrobotcode")
            request = opener.call_args.args[0]
            self.assertEqual(
                request.get_header("Authorization"), "Bearer unit-test-value"
            )

    def test_workflow_token_is_not_sent_outside_the_https_github_api(self):
        with patch.dict(
            "os.environ", {"GH_TOKEN": "unit-test-value"}, clear=True
        ), patch.object(signals, "urlopen") as opener:
            opener.return_value.__enter__.return_value.read.return_value = b"{}"
            for url in (
                "https://github.com/users/Mrrobotcode/contributions",
                "https://api.github.com.example.com/users/Mrrobotcode",
                "http://api.github.com/users/Mrrobotcode",
            ):
                signals.get(url)
                self.assertIsNone(opener.call_args.args[0].get_header("Authorization"))

    def test_numeric_alt_updates_in_english_and_preserves_other_images(self):
        source = '<img src="./assets/hero.svg" alt="Cover">\n<img src="./assets/signals.svg" width="1200" alt="Old stats">'
        data = {
            "repos": 8,
            "stars": 6,
            "followers": 20,
            "updated": "2026-11-26",
            "days": [{"date": "2026-11-26", "count": 2, "level": 1}],
        }
        english = signals.update_alt(source, data)
        self.assertIn("8 public repositories, 6 stars, 20 followers", english)
        self.assertIn("2 contributions", english)
        self.assertIn('<img src="./assets/hero.svg" alt="Cover">', english)

    def test_missing_stats_image_stops_the_update(self):
        with self.assertRaises(ValueError):
            signals.update_alt("# Profile", {"days": []})

    def test_refresh_does_not_require_a_second_language_file(self):
        data = {
            "repos": 8,
            "stars": 6,
            "followers": 20,
            "updated": "2026-11-26",
            "days": [{"date": "2026-11-26", "count": 2, "level": 1}],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text(
                '<img src="./assets/signals.svg" alt="Stats">', encoding="utf-8"
            )
            with patch.object(signals, "ROOT", root), patch.object(
                signals, "collect", return_value=data
            ):
                signals.main()
            self.assertIn(
                "2 contributions", (root / "README.md").read_text(encoding="utf-8")
            )
            self.assertTrue((root / "assets/signals.svg").is_file())
            self.assertFalse((root / "README.en.md").exists())

    def test_dates_and_tooltips_are_matched_independently_of_dom_order(self):
        markup = """<td data-date="2026-11-26" data-level="3" id="day-b"></td>
        <td data-date="2026-11-25" data-level="0" id="day-a"></td>
        <tool-tip for="day-a">No contributions on November 25th.</tool-tip>
        <tool-tip for="day-b">12 contributions on November 26th.</tool-tip>"""
        days = signals.parse_calendar(markup)
        self.assertEqual([d["date"] for d in days], ["2026-11-25", "2026-11-26"])
        self.assertEqual([d["count"] for d in days], [0, 12])

    def test_missing_counts_fail_instead_of_publishing_invented_zeroes(self):
        with self.assertRaises(ValueError):
            signals.parse_calendar(
                '<td data-date="2026-11-26" data-level="3" id="day"></td>'
            )

    def test_missing_calendar_fails_instead_of_replacing_previous_signal(self):
        with self.assertRaises(ValueError):
            signals.parse_calendar("<html>Sign in required</html>")

    def test_render_escapes_source_and_has_reduced_motion(self):
        data = {
            "repos": 8,
            "stars": 4,
            "followers": 20,
            "updated": "2026-11-26",
            "days": [{"date": "2026-11-26", "count": 2, "level": 1}],
        }
        svg = signals.render(data, mobile=False)
        self.assertIn("2 contributions", svg)
        self.assertIn("prefers-reduced-motion", svg)
        self.assertNotIn("<script", svg)


if __name__ == "__main__":
    unittest.main()
