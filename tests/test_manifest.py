"""Tests for the CSV manifest writer."""
import csv
import tempfile
import unittest
from pathlib import Path

from timerforge.render import write_manifest


class ManifestTest(unittest.TestCase):
    def test_writes_header_and_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "jobs.csv"
            write_manifest(
                [
                    {
                        "job": "nightly-csv-export",
                        "service": "units/nightly-csv-export.service",
                        "timer": "units/nightly-csv-export.timer",
                        "schedule": "*-*-* 02:30:00",
                        "persistent": "true",
                    }
                ],
                path,
            )
            with path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["job"], "nightly-csv-export")
        self.assertEqual(rows[0]["persistent"], "true")
