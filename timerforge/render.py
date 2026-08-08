"""Parse INI job specs and render systemd unit files."""
from __future__ import annotations

import configparser
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,40}[a-z0-9]$")
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TRUE_VALUES = {"1", "true", "yes", "on"}
FALSE_VALUES = {"0", "false", "no", "off"}
MANIFEST_FIELDS = ("job", "service", "timer", "schedule", "persistent")


class SpecError(ValueError):
    """Raised when a job spec cannot be rendered safely."""


@dataclass(frozen=True)
class JobSpec:
    name: str
    description: str
    command: str
    schedule: str
    persistent: bool
    user: str | None = None
    working_directory: str | None = None
    environment: tuple[tuple[str, str], ...] = ()


def _single_line(value: str, field: str) -> str:
    if "\n" in value or "\r" in value:
        raise SpecError(f"{field} must be a single line")
    return value


def _require(section: configparser.SectionProxy, key: str) -> str:
    value = section.get(key, "").strip()
    if not value:
        raise SpecError(f"missing required key: {key}")
    return _single_line(value, key)


def _optional(section: configparser.SectionProxy, key: str) -> str | None:
    value = section.get(key, "").strip()
    if not value:
        return None
    return _single_line(value, key)


def _parse_bool(raw: str, key: str) -> bool:
    value = raw.strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    raise SpecError(f"{key} must be a boolean")


def _parse_environment(raw: str) -> tuple[tuple[str, str], ...]:
    items: list[tuple[str, str]] = []
    for chunk in re.split(r"[,\n]", raw):
        item = chunk.strip()
        if not item:
            continue
        if "=" not in item:
            raise SpecError(f"environment entry is missing '=': {item}")
        key, value = item.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not ENV_KEY_RE.match(key):
            raise SpecError(f"invalid environment key: {key}")
        items.append((key, _single_line(value, f"environment {key}")))
    return tuple(items)


def parse_spec(path: Path) -> JobSpec:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with Path(path).open(encoding="utf-8") as handle:
            parser.read_file(handle)
    except OSError as exc:
        raise SpecError(f"cannot read {path}: {exc}") from exc
    except configparser.Error as exc:
        raise SpecError(f"invalid INI in {path}: {exc}") from exc

    if not parser.has_section("job"):
        raise SpecError("missing [job] section")

    section = parser["job"]
    name = _require(section, "name")
    if not NAME_RE.match(name):
        raise SpecError(f"invalid job name: {name}")

    persistent_raw = section.get("persistent", "false").strip() or "false"
    return JobSpec(
        name=name,
        description=_require(section, "description"),
        command=_require(section, "command"),
        schedule=_require(section, "schedule"),
        persistent=_parse_bool(persistent_raw, "persistent"),
        user=_optional(section, "user"),
        working_directory=_optional(section, "working_directory"),
        environment=_parse_environment(section.get("environment", "")),
    )


def _quote_environment(value: str) -> str:
    return '"' + value + '"'


def render_service(spec: JobSpec) -> str:
    lines = [
        "[Unit]",
        f"Description={spec.description}",
        "After=network-online.target",
        "Wants=network-online.target",
        "",
        "[Service]",
        "Type=oneshot",
        f"ExecStart={spec.command}",
    ]
    if spec.user:
        lines.append(f"User={spec.user}")
    if spec.working_directory:
        lines.append(f"WorkingDirectory={spec.working_directory}")
    for key, value in spec.environment:
        lines.append(f"Environment={_quote_environment(f'{key}={value}')}")
    return "\n".join(lines) + "\n"


def render_timer(spec: JobSpec) -> str:
    persistent = "true" if spec.persistent else "false"
    lines = [
        "[Unit]",
        f"Description={spec.description} timer",
        "",
        "[Timer]",
        f"OnCalendar={spec.schedule}",
        f"Persistent={persistent}",
        f"Unit={spec.name}.service",
        "",
        "[Install]",
        "WantedBy=timers.target",
    ]
    return "\n".join(lines) + "\n"


def render_units(spec: JobSpec, out_dir: Path) -> tuple[Path, Path]:
    destination = Path(out_dir)
    destination.mkdir(parents=True, exist_ok=True)
    service_path = destination / f"{spec.name}.service"
    timer_path = destination / f"{spec.name}.timer"
    service_path.write_text(render_service(spec), encoding="utf-8")
    timer_path.write_text(render_timer(spec), encoding="utf-8")
    return service_path, timer_path


def write_manifest(rows: Iterable[dict[str, str]], path: Path) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
