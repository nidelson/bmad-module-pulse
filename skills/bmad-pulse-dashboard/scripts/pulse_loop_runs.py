#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Sessions of the bmad-loop runs a project left behind.

Pure reading: opens `.bmad-loop/runs/<id>/{journal.jsonl,state.json}` and the
archived `.bmad-loop/archive/<id>.tar.gz` (as a stream, never unpacked). Nothing
malformed raises: every skipped item lands in `LoopRun.warnings`, prefixed with
the run id, so one damaged run never hides the others.
"""

from __future__ import annotations

import json
import os
import re
import tarfile
import zlib
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

STORY_KEY = re.compile(r"^\d+-\d+[a-z]?-.+$")
TASK_SUFFIX = re.compile(r"-(dev|review)-\d+$")
ARCHIVE_ERRORS = (tarfile.TarError, EOFError, OSError, zlib.error)


@dataclass(frozen=True)
class LoopSession:
    run: str
    task: str
    story_key: str
    role: str
    adapter: str
    phase: str
    started_at: str
    hours: Optional[float]
    transcript: str
    loop_usage: Optional[dict]
    is_story: bool


@dataclass(frozen=True)
class LoopRun:
    id: str
    spec_folder: str
    sessions: tuple
    done: dict
    spec_files: dict
    warnings: tuple


def _iso(ts) -> Optional[str]:
    if isinstance(ts, bool) or not isinstance(ts, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(ts, timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def _events(text: str) -> tuple:
    """Return (events, unreadable): objects with a usable `ts`, and a count of the rest."""
    events, bad = [], 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            bad += 1
            continue
        if isinstance(event, dict) and _iso(event.get("ts")) is not None:
            events.append(event)
        else:
            bad += 1
    return events, bad


def _state_index(run_id: str, state: dict) -> tuple:
    """Return ({task_id: (story key, session)}, warnings) from the state's tasks."""
    index, warnings = {}, []
    tasks = state.get("tasks")
    if not isinstance(tasks, dict):
        if "tasks" in state:
            warnings.append(f"{run_id}: state tasks is not a mapping")
        return index, warnings
    for key, task in tasks.items():
        if not isinstance(task, dict):
            warnings.append(f"{run_id}: task {key} is not an object")
            continue
        sessions = task.get("sessions")
        if not isinstance(sessions, list):
            if sessions is not None:
                warnings.append(f"{run_id}: task {key} has sessions that are not a list")
            continue
        for item in sessions:
            if isinstance(item, dict) and isinstance(item.get("task_id"), str):
                if item.get("result_json") is not None and not isinstance(item["result_json"], dict):
                    warnings.append(f"{run_id}: session {item['task_id']} has a result_json that is not an object")
                index.setdefault(item["task_id"], (str(key), item))
            else:
                warnings.append(f"{run_id}: task {key} has a session that is not an object")
    return index, warnings


def _spec_files(run_id: str, state: dict) -> dict:
    out = {}
    tasks = state.get("tasks")
    for key, task in (tasks.items() if isinstance(tasks, dict) else ()):
        spec = task.get("spec_file") if isinstance(task, dict) else None
        if not isinstance(spec, str) or not spec:
            continue
        worktree = task.get("worktree_path")
        if os.path.isabs(spec) or not isinstance(worktree, str) or not worktree:
            out[str(key)] = (spec,)
        else:
            out[str(key)] = (os.path.join(worktree, spec), spec)
    return out


def _fold_pairs(events: list) -> dict:
    """Group start/end events by task: first start, closed hours, open flag, first start event."""
    tasks = {}
    for event in events:
        task = event.get("task_id")
        kind = event.get("kind")
        if not isinstance(task, str) or kind not in ("session-start", "session-end"):
            continue
        entry = tasks.get(task)
        if kind == "session-start":
            if entry is None:
                tasks[task] = {"first": event, "open": event["ts"], "seconds": 0.0}
            else:
                entry["open"] = event["ts"]  # an earlier unclosed start is dropped
        elif entry is not None and entry["open"] is not None:
            entry["seconds"] += max(0.0, event["ts"] - entry["open"])
            entry["open"] = None
    return tasks


def _key_for(task: str, first: dict, found) -> str:
    key = first.get("story_key")
    if isinstance(key, str) and key:
        return key
    if found:
        return found[0]
    return TASK_SUFFIX.sub("", task)


def _is_story(state: dict, key: str) -> bool:
    if state.get("run_type") == "sweep" or not key:
        return False
    return not (state.get("source") == "sprint-status" and not STORY_KEY.match(key))


def _text(value, fallback) -> str:
    return value if isinstance(value, str) and value else (fallback if isinstance(fallback, str) else "")


def _build_session(run_id: str, state: dict, task: str, entry: dict, found) -> LoopSession:
    first, saved = entry["first"], (found[1] if found else {})
    key = _key_for(task, first, found)
    result = saved.get("result_json")
    halted = isinstance(result, dict) and result.get("plan_halt") is True
    usage = saved.get("usage")
    return LoopSession(
        run=run_id, task=task, story_key=key,
        role=_text(first.get("role"), saved.get("role")),
        adapter=_text(first.get("adapter"), saved.get("adapter")),
        phase="upstream" if halted else "downstream",
        started_at=_iso(first["ts"]),
        hours=None if entry["open"] is not None else round(entry["seconds"] / 3600, 4),
        transcript=_text(saved.get("transcript_path"), ""),
        loop_usage=usage if isinstance(usage, dict) else None,
        is_story=_is_story(state, key),
    )


def read_run(run_id: str, journal: str, state: dict) -> LoopRun:
    events, bad = _events(journal)
    index, warnings = _state_index(run_id, state)
    if bad:
        warnings.append(f"{run_id}: {bad} unreadable journal line{'s' if bad != 1 else ''}")
    sessions = tuple(_build_session(run_id, state, t, e, index.get(t))
                     for t, e in _fold_pairs(events).items())
    done = {event["story_key"]: _iso(event["ts"]) for event in events
            if event.get("kind") == "story-done" and isinstance(event.get("story_key"), str)
            and _is_story(state, event["story_key"])}
    folder = state.get("spec_folder")
    return LoopRun(id=run_id, spec_folder=folder if isinstance(folder, str) else "",
                   sessions=sessions, done=done, spec_files=_spec_files(run_id, state),
                   warnings=tuple(warnings))


def _parse_state(raw) -> Optional[dict]:
    try:
        state = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        return None
    return state if isinstance(state, dict) else None


def _load_dir(folder: Path) -> tuple:
    """Return (journal text or None, state or None, warnings) for a run directory."""
    def read(name):
        try:
            return (folder / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    return read("journal.jsonl"), _parse_state(read("state.json")), []


def _load_archive(path: Path, run_id: str) -> tuple:
    """Stream the archive until both files are found; never extract to disk."""
    wanted = {f"{run_id}/journal.jsonl": "journal", f"{run_id}/state.json": "state"}
    found, warnings = {}, []
    try:
        with tarfile.open(path, "r|gz") as tar:
            for member in tar:
                name = wanted.get(os.path.normpath(member.name))
                handle = tar.extractfile(member) if name and member.isfile() else None
                if handle is not None:
                    found[name] = handle.read().decode("utf-8", errors="replace")
                if len(found) == len(wanted):
                    break
    except ARCHIVE_ERRORS as exc:
        warnings.append(f"{run_id}: unreadable archive ({type(exc).__name__}: {exc})")
    return found.get("journal"), _parse_state(found.get("state")), warnings


def _finish(run_id: str, journal, state, warnings: list) -> LoopRun:
    if state is None:  # without it a session's spec folder is unknown, so nothing can be filed yet
        return LoopRun(id=run_id, spec_folder="", sessions=(), done={}, spec_files={},
                       warnings=(*warnings, f"{run_id}: no readable state.json"))
    if journal is None and not warnings:
        warnings.append(f"{run_id}: no readable journal.jsonl")
    run = read_run(run_id, journal or "", state)
    return replace(run, warnings=tuple(warnings) + run.warnings)


def read_runs(project_root: Path) -> Iterator[LoopRun]:
    base = Path(project_root) / ".bmad-loop"
    live = sorted(p for p in (base / "runs").glob("*") if p.is_dir())
    for folder in live:
        journal, state, warnings = _load_dir(folder)
        yield _finish(folder.name, journal, state, warnings)
    seen = {p.name for p in live}
    for archive in sorted((base / "archive").glob("*.tar.gz")):
        run_id = archive.name[: -len(".tar.gz")]
        if run_id not in seen:
            yield _finish(run_id, *_load_archive(archive, run_id))
