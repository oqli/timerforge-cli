"""Tests for timerforge spec parsing, rendering, and CLI behaviour."""
import csv
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from timerforge.cli import main
from timerforge.render import (
    SpecError,
    parse_spec,
    render_service,
    render_timer,
    render_units,
    write_manifest,
)

SPEC = """[job]
name = nightly-csv-export
description = Export orders table to CSV
command = /usr/bin/python3 -m exporter --table orders --out /srv/exports/orders.csv
schedule = *-*-* 02:30:00
persistent = true
user = exporter
working_directory = /srv/exports
environment = EXPORT_BATCH=500, EXPORT_FORMAT=csv
"""


def write_spec(root: Path, text: str = SPEC, name: str = "job.ini") -> Path:
    path = root / name
    path.write_text(text, encoding="utf-8")
    return path


class RendererTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.root = Path(self.tempdir.name)

    def test_parse_spec_reads_environment(self) -> None:
        spec = parse_spec(write_spec(self.root))
        self.assertEqual(spec.name, "nightly-csv-export")
        self.assertTrue(spec.persistent)
        self.assertEqual(
            spec.environment,
            (("EXPORT_BATCH", "500"), ("EXPORT_FORMAT", "csv")),
        )

    def test_render_service_quotes_environment(self) -> None:
        spec = parse_spec(write_spec(self.root))
        service = render_service(spec)
        self.assertIn("ExecStart=/usr/bin/python3", service)
        self.assertIn('Environment="EXPORT_BATCH=500"', service)
        self.assertIn("WorkingDirectory=/srv/exports", service)

    def test_render_timer_sets_unit_and_persistence(self) -> None:
        spec = parse_spec(write_spec(self.root))
        timer = render_timer(spec)
        self.assertIn("OnCalendar=*-*-* 02:30:00", timer)
        self.assertIn("Persistent=true", timer)
        self.assertIn("Unit=nightly-csv-export.service", timer)

    def test_render_units_writes_pair(self) -> None:
        spec = parse_spec(write_spec(self.root))
        service_path, timer_path = render_units(spec, self.root / "units")
        self.assertTrue(service_path.exists())
        self.assertTrue(timer_path.exists())
        self.assertIn("[Timer]", timer_path.read_text(encoding="utf-8"))

    def test_invalid_name_is_rejected(self) -> None:
        text = SPEC.replace("name = nightly-csv-export", "name = Nightly Export")
        with self.assertRaises(SpecError):
            parse_spec(write_spec(self.root, text))

    def test_invalid_environment_is_rejected(self) -> None:
        text = SPEC.replace("environment = EXPORT_BATCH=500, EXPORT_FORMAT=csv", "environment = BAD-KEY=1")
        with self.assertRaises(SpecError):
            parse_spec(write_spec(self.root, text))

    def test_write_manifest_creates_csv(self) -> None:
        path = self.root / "jobs.csv"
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


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.root = Path(self.tempdir.name)

    def test_cli_writes_units_and_manifest(self) -> None:
        spec_path = write_spec(self.root)
        out_dir = self.root / "units"
        csv_path = self.root / "manifest.csv"
        code = main([str(spec_path), "--out", str(out_dir), "--csv", str(csv_path)])
        self.assertEqual(code, 0)
        self.assertTrue((out_dir / "nightly-csv-export.service").exists())
        self.assertTrue((out_dir / "nightly-csv-export.timer").exists())
        self.assertTrue(csv_path.exists())

    def test_cli_dry_run_prints_units(self) -> None:
        spec_path = write_spec(self.root)
        out_dir = self.root / "units"
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main([str(spec_path), "--out", str(out_dir), "--dry-run"])
        self.assertEqual(code, 0)
        self.assertIn("[Timer]", buffer.getvalue())
        self.assertFalse(out_dir.exists())

    def test_cli_bad_spec_returns_two(self) -> None:
        spec_path = write_spec(self.root, "[job]\nname = bad\n")
        error = io.StringIO()
        with redirect_stderr(error):
            code = main([str(spec_path), "--out", str(self.root / "units")])
        self.assertEqual(code, 2)
        self.assertIn("missing required key", error.getvalue())
