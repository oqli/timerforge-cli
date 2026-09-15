# timerforge-cli

Small generator for systemd service and timer pairs. I built it to keep
scheduled CSV exports repeatable without hand-editing unit files.

## What it does

- Reads one INI job spec and writes `<name>.service` plus `<name>.timer`.
- Validates unit names, schedules, environment keys, and booleans before writing.
- Quotes environment entries and emits `Persistent=true` when requested.
- Can export a CSV manifest of rendered jobs with `--csv`.
- Refuses to render when `[job]` is missing or a required key is empty.

## Spec format

```ini
[job]
name = nightly-csv-export
description = Export orders table to CSV
command = /usr/bin/python3 -m exporter --table orders --out /srv/exports/orders.csv
schedule = *-*-* 02:30:00
persistent = true
user = exporter
working_directory = /srv/exports
environment = EXPORT_BATCH=500, EXPORT_FORMAT=csv
```

## Usage

```sh
python -m timerforge.cli job.ini --out units/
```

The output directory is created if needed. Add `--csv units/jobs.csv` to
write a manifest with job, service, timer, schedule, and persistent columns.

## Caveats

- The command line is passed through as written; shell pipes and redirects
  are not interpreted.
- Unit names must be lowercase letters, digits, and hyphens.
- Existing unit files are overwritten.
- The tool does not call `systemctl daemon-reload` or enable timers.

## Tests

```sh
python -m unittest discover -s tests
```
