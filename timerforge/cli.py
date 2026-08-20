"""Command line entry point for timerforge."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .render import SpecError, parse_spec, render_service, render_timer, render_units, write_manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="timerforge",
        description="Render systemd service and timer units from INI job specs.",
    )
    parser.add_argument("specs", nargs="+", type=Path, help="INI job spec files")
    parser.add_argument("--out", required=True, type=Path, help="directory for generated units")
    parser.add_argument("--csv", type=Path, help="write a CSV manifest of rendered jobs")
    parser.add_argument("--dry-run", action="store_true", help="print units without writing files")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.dry_run and args.csv:
        parser.error("--csv cannot be used with --dry-run")

    rows: list[dict[str, str]] = []
    try:
        for spec_path in args.specs:
            spec = parse_spec(spec_path)
            if args.dry_run:
                sys.stdout.write(render_service(spec))
                sys.stdout.write(render_timer(spec))
                continue
            service_path, timer_path = render_units(spec, args.out)
            rows.append(
                {
                    "job": spec.name,
                    "service": str(service_path),
                    "timer": str(timer_path),
                    "schedule": spec.schedule,
                    "persistent": "true" if spec.persistent else "false",
                }
            )
        if args.csv:
            write_manifest(rows, args.csv)
    except SpecError as exc:
        print(f"timerforge: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"timerforge: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
