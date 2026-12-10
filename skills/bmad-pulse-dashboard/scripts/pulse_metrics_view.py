#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pyyaml>=6.0"]
# ///
"""The ledger seen as the old `pulse_metrics` section: one entry per story.

The aggregations (`pulse_aggregations`, `pulse_forecast`, `pulse_process`) read
entries of that shape, so they need no change. The derived fields use the formulas
of `bmad-pulse-track-done`, and a field the story already records is never replaced.
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_ledger import StoryRef  # noqa: E402

__all__ = ["actual_hours", "as_pulse_metrics", "bcp_total", "read_date", "story_names"]


def _num(value) -> Optional[float]:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    return value if ok else None


def _downstream(story: dict) -> list:
    sessions = [s for s in story.get("sessions") or [] if isinstance(s, dict)]
    return [s for s in sessions if s.get("phase") != "upstream"]


def actual_hours(story: dict) -> Optional[float]:
    """The hours recorded, else the downstream sessions' hours of an accepted story."""
    recorded = (story.get("metrics") or {}).get("actual_hours")
    if recorded is not None or story.get("status") != "accepted":
        return recorded
    hours = [_num(s.get("hours")) for s in _downstream(story)]
    if all(h is None for h in hours):
        return None
    return sum(h or 0 for h in hours)


def bcp_total(metrics: dict) -> Optional[float]:
    """The story's final BCP: refreshed from the story file, else recorded at the close, else at the start."""
    blocks = [metrics.get("bcp_recorded"), metrics.get("bcp_at_start")]
    totals = [metrics.get("bcp_total"), *(b.get("total") for b in blocks if isinstance(b, dict))]
    return next((t for t in map(_num, totals) if t is not None), None)


def _bcp_recorded(metrics: dict, hours: float, estimated: float) -> Optional[dict]:
    total = bcp_total(metrics)
    if total is None or total <= 0:
        return None
    actual, planned = round(hours / total, 4), round(estimated / total, 4)
    drift = round((actual - planned) / planned * 100, 1) if planned else 0.0
    return {"total": total, "h_per_bcp_actual": actual,
            "h_per_bcp_estimated": planned, "drift_pct": drift}


def _from_hours(metrics: dict, hours: float) -> dict:
    """Fields computed from the hours worked and the estimates."""
    floored = max(0.01, hours)
    estimated, reference = _num(metrics.get("estimated_hours")), _num(metrics.get("estimated_hours_reference"))
    out = {}
    if estimated is not None:
        out["leverage_ratio"] = round(estimated / floored, 1)
        out["estimate_error_pct"] = round(abs(hours - estimated) / max(0.01, estimated) * 100, 1)
        out["bcp_recorded"] = _bcp_recorded(metrics, hours, estimated)
    if reference is not None and reference > 0:
        out["leverage_vs_reference"] = round(reference / floored, 1)
    return {k: v for k, v in out.items() if v is not None}


def _from_sessions(story: dict) -> dict:
    sessions = _downstream(story)
    if story.get("status") != "accepted" or not sessions:
        return {}
    cycles = sum(1 for s in sessions if s.get("role") == "review")
    return {"review_cycles": cycles, "first_pass": cycles <= 1,
            "dev_count": sum(1 for s in sessions if s.get("role") == "dev")}


def _times(story: dict) -> dict:
    started = next((s["started_at"] for s in story.get("sessions") or []
                    if isinstance(s, dict) and s.get("started_at")), None)
    return {k: v for k, v in (("start_ts", started), ("end_ts", story.get("accepted_at"))) if v}


def _entry(story: dict) -> dict:
    metrics = dict(story.get("metrics") or {})
    if story["identity"].get("source") == "legacy" and metrics.get("actual_hours") is not None:
        return metrics  # an old entry is what it recorded; completing it would move published numbers
    hours = actual_hours(story)
    derived = {"actual_hours": hours, **_times(story), **_from_sessions(story)}
    if _num(hours) is not None:
        derived.update(_from_hours({**metrics, "actual_hours": hours}, hours))
    return {**{k: v for k, v in derived.items() if v is not None}, **{
        k: v for k, v in metrics.items() if v is not None}}


def read_date(value) -> Optional[datetime.datetime]:
    """A recorded time as an aware datetime (no zone means local); None when it is not a date."""
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        moment = value
    elif isinstance(value, datetime.date):
        moment = datetime.datetime.combine(value, datetime.time())
    else:
        try:
            moment = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    return moment if moment.tzinfo else moment.astimezone()


def _date(story: dict) -> Optional[datetime.datetime]:
    """The story's date; an unreadable one leaves the story undated."""
    metrics = story.get("metrics") or {}
    return read_date(story.get("accepted_at") or metrics.get("end_ts") or metrics.get("start_ts"))


def story_names(stories: list) -> list:
    """The entry name of each story: its key, or its file name when the key is taken."""
    taken: set = set()
    names = []
    for story in stories:
        identity = story["identity"]
        name = str(identity.get("key"))
        if name in taken:
            ref = StoryRef(str(identity["id"]), str(identity.get("spec_folder") or ""))
            name = ref.filename[: -len(".yaml")]
            while name in taken:
                name += "+"
        taken.add(name)
        names.append(name)
    return names


def as_pulse_metrics(stories: list) -> dict:
    """Entries keyed by story name, oldest first; undated after dated, open stories last."""
    names = story_names(stories)
    far = datetime.datetime.max.replace(tzinfo=datetime.timezone.utc)

    def order(i: int) -> tuple:
        moment = _date(stories[i])
        return stories[i].get("status") != "accepted", moment is None, moment or far, i

    return {names[i]: _entry(stories[i]) for i in sorted(range(len(stories)), key=order)}
