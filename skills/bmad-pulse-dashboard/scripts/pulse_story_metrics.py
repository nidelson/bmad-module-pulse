#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Read a story file's frontmatter (never write it) and fold it into ledger metrics."""

from __future__ import annotations

import datetime
import math
import sys
from pathlib import Path
from typing import Optional

try:
    import yaml
except ImportError:  # same contract as the other scripts in this repo
    print("Error: pyyaml is required (PEP 723 dependency)", file=sys.stderr)
    sys.exit(2)

BCP_SCHEMA = "1.0"
TSHIRT_HOURS = {"S": 2.0, "M": 4.0, "L": 8.0, "XL": 16.0}  # the table of bmad-pulse-track-done
_SKIP = object()


def _scalar(value):
    """A JSON-like scalar, with dates as text; `_SKIP` for anything else."""
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return _SKIP


def _frontmatter(path: Path) -> dict:
    """Parse the frontmatter; raise ValueError with the reason when there is none."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"cannot be read ({exc})") from exc
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("has no frontmatter")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ValueError("has an unterminated frontmatter") from None
    try:
        data = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError as exc:
        raise ValueError(f"has invalid frontmatter ({exc})") from exc
    if not isinstance(data, dict):
        raise ValueError("has a frontmatter that is not a mapping")
    return data


def read_story_file(root: Path, candidates: tuple, label: str) -> tuple:
    """Return (frontmatter or None, warnings). The first candidate that exists wins."""
    for candidate in candidates:
        path = Path(candidate)
        path = path if path.is_absolute() else root / path
        if path.is_file():
            try:
                return _frontmatter(path), []
            except ValueError as exc:
                return None, [f"{label}: story file {path.name} {exc}"]
    return None, []


def epic_of(front: Optional[dict]) -> Optional[str]:
    epic = (front or {}).get("epic")
    return None if epic is None or epic == "" else str(epic)


def _positive(value) -> Optional[float]:
    try:
        number = float(value) if not isinstance(value, bool) else 0.0
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def _estimate_in_hours(value, cfg):
    """The estimate as `bmad-pulse-track-done` converts it; None when it does not give hours."""
    if cfg.estimation_method == "story_points":
        points, factor = _positive(value), _positive(cfg.story_point_hours_factor)
        return round(points * factor, 4) if points and factor else None
    if cfg.estimation_method in ("tshirt", "t-shirt"):
        return TSHIRT_HOURS.get(str(value).strip().upper())
    return value


def _bcp_block(metrics: dict, block: dict) -> dict:
    out = {}
    total = _scalar(block.get("total"))
    if "bcp_at_start" not in metrics:
        start = {k: _scalar(block[k]) for k in ("total", "rule_version", "scored_by") if k in block}
        out["bcp_at_start"] = {k: v for k, v in start.items() if v is not _SKIP}
        out["estimation_basis"] = "bcp"
    if total is not _SKIP and total is not None:
        out["bcp_total"] = total
    return out


def refresh_metrics(metrics: dict, front: dict, cfg, label: str) -> tuple:
    """Return (new metrics, warnings): stored values survive what the frontmatter lacks."""
    warnings, found = [], {}
    for source, name in ((cfg.field_estimated_hours, "estimated_hours"),
                         (cfg.field_category, "category"),
                         (cfg.field_dev_count, "dev_count"),
                         ("estimated_hours_reference", "estimated_hours_reference")):
        value = _scalar(front.get(source))
        if value is _SKIP or value is None:
            continue
        hours = _estimate_in_hours(value, cfg) if name == "estimated_hours" else value
        if hours is None:
            warnings.append(f"{label}: estimate {value!r} cannot be converted to hours "
                            f"({cfg.estimation_method}, {cfg.story_point_hours_factor!r} h/point); left out")
        else:
            found[name] = hours
    block = front.get("bcp")
    if isinstance(block, dict) and str(block.get("schema_version")) == BCP_SCHEMA:
        found.update(_bcp_block({**metrics, **found}, block))
    elif block is not None:
        warnings.append(f"{label}: bcp block ignored (schema_version is not {BCP_SCHEMA!r})")
    return {**metrics, **found}, warnings
