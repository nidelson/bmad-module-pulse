#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Bring the old `pulse_metrics` section into the ledger, and feed the BCP baseline.

The import reads the whole ledger first and never touches a story that is already
there, except to close one it imported open and the old file closed since. So running
it on every sync is safe. The old file is never written.
"""

from __future__ import annotations

import datetime
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_config import Config  # noqa: E402
from pulse_ledger import (  # noqa: E402
    SAFE_ID, LedgerError, StoryRef, load_all, new_story, same_story, save_story,
)
from pulse_metrics_view import actual_hours, bcp_total, read_date  # noqa: E402

try:
    import yaml
except ImportError:  # same contract as the other scripts in this repo
    print("Error: pyyaml is required (PEP 723 dependency)", file=sys.stderr)
    sys.exit(2)

SOURCE = "legacy"
RECALIBRATE = Path(__file__).resolve().parents[2] / "bmad-bcp-recalibrate" / "scripts" / "recalibrate.py"


def _text(value):
    """The value with every date as text (a timestamp keeps its offset)."""
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _text(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_text(v) for v in value]
    return value


def _entries(cfg: Config, warn: Callable[[str], None]) -> dict:
    """The `pulse_metrics` mapping; empty (silent when absent, warned when broken)."""
    path = cfg.sprint_status
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        warn(f"{path}: sprint-status is unreadable ({exc}); legacy metrics were not imported")
        return {}
    if data is None:
        return {}
    if not isinstance(data, dict):
        warn(f"{path}: sprint-status is not a mapping; legacy metrics were not imported")
        return {}
    section = data.get("pulse_metrics")
    if section is not None and not isinstance(section, dict):
        warn(f"{path}: pulse_metrics is not a mapping; legacy metrics were not imported")
        return {}
    return section or {}


def _ref(key: str, entry: dict) -> StoryRef:
    identity = entry.get("identity")
    identity = identity if isinstance(identity, dict) else {}
    if identity.get("source") == "spec-folder" and identity.get("story_id") and identity.get("spec_folder"):
        return StoryRef(str(identity["story_id"]).split(".")[-1], str(identity["spec_folder"]))
    return StoryRef(key)


def _story(key: str, ref: StoryRef, entry: dict) -> dict:
    metrics = {k: _text(v) for k, v in entry.items() if k != "identity"}
    story = new_story(ref, key, SOURCE)
    end = metrics.get("end_ts")
    if end is None and metrics.get("actual_hours") is None:
        return {**story, "metrics": metrics}
    closing = {} if end is None else {"accepted_at": end}
    return {"identity": story["identity"], "status": "accepted", **closing,
            "metrics": metrics, "sessions": []}


def _closed(stored: dict, fresh: dict) -> Optional[dict]:
    """A story imported open, with the closing the old file recorded since; None when there is none."""
    identity = stored["identity"]
    if identity.get("source") != SOURCE or stored.get("status") == "accepted" or fresh["status"] != "accepted":
        return None
    recorded = {k: v for k, v in fresh["metrics"].items() if v is not None}
    return {**fresh, "identity": identity, "sessions": stored["sessions"],
            "metrics": {**(stored.get("metrics") or {}), **recorded}}


def _plan(cfg: Config, warn: Callable[[str], None]) -> list:
    """The stories to add or close; raises LedgerError when the ledger itself is damaged."""
    owners, known = {}, {}
    for story in load_all(cfg.ledger):
        ref = StoryRef(str(story["identity"]["id"]), str(story["identity"].get("spec_folder") or ""))
        owners[ref.filename] = ref.spec_folder
        known[ref] = story
    planned = {}
    for raw_key, entry in _entries(cfg, warn).items():
        key = str(raw_key)
        if not SAFE_ID.match(key):
            warn(f"legacy entry {key!r}: not a safe story id; skipped")
        elif not isinstance(entry, dict):
            warn(f"legacy entry {key!r}: not a mapping; skipped")
        else:
            _add(planned, owners, known, key, entry, warn)
    return list(planned.values())


def _check_dates(key: str, metrics: dict, warn) -> None:
    for field in ("start_ts", "end_ts"):
        value = metrics.get(field)
        if value is not None and read_date(value) is None:
            warn(f"legacy entry {key!r}: {field} {value!r} is not a date; the story is imported "
                 f"but sorts as undated")


def _add(planned: dict, owners: dict, known: dict, key: str, entry: dict, warn) -> None:
    ref = _ref(key, entry)
    try:
        name = ref.filename
    except LedgerError as exc:
        warn(f"legacy entry {key!r}: {exc}; skipped")
        return
    if owners.setdefault(name, ref.spec_folder) != ref.spec_folder:
        warn(f"legacy entry {key!r}: spec folders {owners[name]!r} and {ref.spec_folder!r} have the same name, "
             f"so a story of each would share {name}; skipped. Give the folders distinct names")
        return
    if ref in planned:
        warn(f"legacy entries {planned[ref]['identity']['key']!r} and {key!r} are the same story; "
             f"the first one was kept")
        return
    filed = ref if ref.spec_folder else StoryRef(same_story((r.id for r in known if not r.spec_folder), key))
    if filed != ref:
        warn(f"legacy entry {key!r} is the story {filed.id!r}, already in the ledger; it was not imported")
        return
    fresh = _story(key, ref, entry)
    story = _closed(known[ref], fresh) if ref in known else fresh
    if story is not None:
        planned[ref] = story
        _check_dates(key, fresh["metrics"], warn)


def import_legacy(cfg: Config, warn: Optional[Callable[[str], None]] = None) -> list:
    """Import entries that are not yet in the ledger, close those closed since; return their keys."""
    stories = _plan(cfg, warn or (lambda message: None))
    for story in stories:
        save_story(cfg.ledger, story)
    return [s["identity"]["key"] for s in stories]


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _sample(story: dict) -> Optional[dict]:
    metrics = story.get("metrics") or {}
    hours, total, category = actual_hours(story), bcp_total(metrics), metrics.get("category")
    if not (_number(hours) and _number(total) and category):
        return None
    sample = {"category": category, "bcp_total": total, "actual_hours": hours,
              "id": story["identity"]["key"]}
    return {**sample, "at": story["accepted_at"]} if story.get("accepted_at") else sample


def _recalibrate(project_root: Path, cfg: Config, samples: list) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "samples.json"
        file.write_text(json.dumps(samples), encoding="utf-8")
        return subprocess.run([sys.executable, str(RECALIBRATE), "--baseline", str(cfg.baseline),
                               "--samples", str(file)], capture_output=True, text=True,
                              timeout=60, cwd=project_root)


def add_baseline_samples(project_root: Path, cfg: Config, accepted: list) -> tuple:
    """Feed newly accepted stories to the recalibrate script; return (samples added, warnings)."""
    samples = [s for s in map(_sample, accepted) if s]
    if not samples:
        return 0, []
    if not cfg.baseline.is_file():
        return 0, [f"baseline not found at {cfg.baseline}; {len(samples)} sample(s) were not added"]
    if not RECALIBRATE.is_file():
        return 0, [f"baseline not updated: recalibrate script not found at {RECALIBRATE}"]
    try:
        proc = _recalibrate(project_root, cfg, samples)
    except (OSError, subprocess.SubprocessError) as exc:
        return 0, [f"baseline not updated: recalibrate could not run ({exc})"]
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        return 0, [f"baseline not updated: recalibrate exited {proc.returncode}: {detail}"]
    return sum(c["applied"] for c in json.loads(proc.stdout)["categories"].values()), []
