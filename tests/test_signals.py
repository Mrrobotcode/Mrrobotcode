import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "signals", Path(__file__).parents[1] / "scripts" / "update_signals.py"
)
signals = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signals)


class CalendarTests(unittest.TestCase):
    def test_numeric_alt_updates_each_language_and_preserves_other_images(self):
        source = '<img src="./assets/hero.svg" alt="Cover">\n<img src="./assets/signals.svg" width="1200" alt="Old stats">'
        data = {
            "repos": 8,
            "stars": 6,
            "followers": 20,
            "updated": "2026-11-26",
            "days": [{"date": "2026-11-26", "count": 2, "level": 1}],
        }
        english = signals.update_alt(source, data, "en")
        spanish = signals.update_alt(source, data, "es")
        self.assertIn("8 public repositories, 6 stars, 20 followers", english)
        self.assertIn("2 contributions", english)
        self.assertIn("8 repositorios públicos, 6 estrellas, 20 seguidores", spanish)
        self.assertIn('<img src="./assets/hero.svg" alt="Cover">', english)

    def test_missing_stats_image_stops_the_update(self):
        with self.assertRaises(ValueError):
            signals.update_alt("# Profile", {"days": []}, "en")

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
