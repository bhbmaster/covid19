"""Regression checks for changing reporting windows and suppressed mortality."""

import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard.build import build, preserve_windows
from dashboard.model import Section
from dashboard.regions import certificate_history


class RefreshTests(unittest.TestCase):
    def test_season_rollover_and_revision(self):
        history = {}
        key = ("detections", "FluWatch+", "week")
        first = Section()
        first.add("Ontario", *key, "2025-08-23", 23)
        first.add("Ontario", *key, "2025-08-30", 41)
        preserve_windows("canada", first, history)
        fresh = Section()
        fresh.add("Ontario", *key, "2025-08-30", 36)
        fresh.add("Ontario", *key, "2025-09-06", 0)
        preserve_windows("canada", fresh, history)
        self.assertEqual(
            fresh.areas["Ontario"][key],
            {"2025-08-23": 23, "2025-08-30": 36, "2025-09-06": 0},
        )

    def test_suppressed_month_and_independent_year_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = {}
            for period, values in [
                (
                    "month",
                    [
                        ("2020-01-31", ""),
                        ("2020-02-29", "10"),
                        ("2020-12-31", "20"),
                        ("2021-01-31", "12"),
                    ],
                ),
                ("year", [("2020-12-31", "110"), ("2021-12-31", "120")]),
            ]:
                path = Path(tmp) / period
                with path.open("w", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["state", "end_date", "covid_19_deaths"])
                    for day, n in values:
                        w.writerow(["Test state", day, n])
                files["nchs-" + period] = path
            panel = Section()
            certificate_history(panel, files)
            self.assertEqual(
                panel.areas["Test state"][
                    "cert_total", "NCHS certificates", "month end"
                ],
                {"2020-12-31": 110, "2021-01-31": 122, "2021-12-31": 230},
            )

    def test_failed_download_leaves_previous_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            previous = root / "chart-releases/previous"
            previous.mkdir(parents=True)
            (root / "published").symlink_to(previous)
            failing_download = patch(
                "dashboard.build.fetch", side_effect=ValueError("unavailable")
            )
            with failing_download, self.assertRaisesRegex(ValueError, "unavailable"):
                build(root=root)
            self.assertEqual((root / "published").resolve(), previous.resolve())
            self.assertEqual(list((root / "chart-releases").iterdir()), [previous])


if __name__ == "__main__":
    unittest.main()
