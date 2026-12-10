#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"  # for BMAD's resolve_config.py; the code itself runs on 3.9 (plain `python3` fallback)
# dependencies = ["pyyaml>=6.0"]
# ///
"""Sync bmad-loop runs into the measurement ledger. No LLM, no network.

The whole ledger is loaded before anything is written, so a damaged file stops
the sync with nothing changed. Runs and transcripts may vanish later: sessions
are merged into the ledger, never mirrored from it.

Exit codes: 0=success, 2=ledger or I/O error (or, for `get` and `set`, an ambiguous story or a bad argument).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_config import Config, resolve  # noqa: E402
from pulse_ledger import (  # noqa: E402
    LedgerError, StoryRef, heal_stage, is_stage, load_all, load_stage, load_unassigned,
    merge_sessions, new_story, relative_spec, same_story, save_story, save_unassigned,
    stem_of, with_staged_tokens,
)
from pulse_legacy import add_baseline_samples, import_legacy  # noqa: E402
from pulse_loop_runs import read_runs  # noqa: E402
from pulse_story_metrics import epic_of, read_story_file, refresh_metrics  # noqa: E402
from pulse_track import SKIPPED, get, ident as _ident, in_loop_session, set_fields  # noqa: E402
from pulse_usage import read_usage  # noqa: E402

SOURCE = "bmad-loop"
LOOP_SESSION = "skipped: loop session; nothing was written, the next sync in the main checkout reads this run"


@dataclass
class _State:
    root: Path
    cfg: Config
    stories: dict
    owners: dict
    unassigned: list
    loaded_unassigned: list
    staged: dict = field(default_factory=dict)
    touched: set = field(default_factory=set)
    warnings: list = field(default_factory=list)
    accepted: list = field(default_factory=list)
    added: int = 0
    updated: int = 0

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)


def _load(root: Path, cfg: Config) -> _State:
    stories = {_ident(s): s for s in load_all(cfg.ledger)}
    owners = {StoryRef(i, spec).filename: spec for spec, i in stories}
    loaded = load_unassigned(cfg.ledger)
    return _State(root, cfg, stories, owners, list(loaded), loaded)


def _say_refiled(state: _State, run, key: str, ref: StoryRef) -> None:
    """Warn that the key goes to a story of another id, until the run is in that story."""
    if ref.id == key:
        return
    story = state.stories[(ref.spec_folder, ref.id)]
    if any(s.story_key == key for s in run.sessions):
        new = all(s["run"] != run.id for s in story["sessions"])
    else:  # a run that only closes the story
        new = story.get("status") != "accepted"
    if new:
        state.warn(f"{run.id}: {key} filed under the existing story {ref.id}")


def _ref(state: _State, run, key: str):
    """The story a session belongs to, or None (with a warning) when it cannot be filed."""
    ref = StoryRef(key, relative_spec(state.root, run.spec_folder))
    if not ref.spec_folder:
        ref = StoryRef(same_story((i for spec, i in state.stories if not spec), key))
        _say_refiled(state, run, key, ref)
    try:
        name = ref.filename
    except LedgerError as exc:
        state.warn(f"{run.id}: {exc}; its sessions are unassigned")
        return None
    other = state.owners.setdefault(name, ref.spec_folder)
    if other != ref.spec_folder:
        state.warn(f"spec folders {other!r} and {ref.spec_folder!r} have the same name, so a story of each would "
                   f"share {name}; the sessions of {ref.spec_folder!r} are unassigned. Give the folders distinct names")
        return None
    return ref


def _story(state: _State, ref: StoryRef) -> dict:
    key = ref.filename[: -len(".yaml")] if ref.spec_folder else ref.id
    return state.stories.get((ref.spec_folder, ref.id)) or new_story(ref, key, SOURCE)


def _stored(state: _State, ref) -> list:
    return state.unassigned if ref is None else _story(state, ref)["sessions"]


def _put(state: _State, story: dict) -> None:
    state.stories[_ident(story)] = story
    state.touched.add(_ident(story))


def _entry(session, reading, unassigned: bool) -> dict:
    entry = {"run": session.run, "task": session.task, "role": session.role,
             "adapter": session.adapter, "phase": session.phase, "started_at": session.started_at,
             "hours": session.hours, "tokens_quality": reading.quality, "usage": reading.usage}
    return {**entry, "story_key": session.story_key} if unassigned else entry


def _final(stored: list, session) -> bool:
    mine = next((x for x in stored if (x["run"], x["task"]) == (session.run, session.task)), None)
    return bool(mine) and mine.get("hours") is not None and mine.get("tokens_quality") == "exact"


def _merge(state: _State, old: list, new: list) -> list:
    merged = merge_sessions(old, new)
    before = {(x["run"], x["task"]): x for x in old}
    after = {(x["run"], x["task"]): x for x in merged}
    for entry in new:
        key = (entry["run"], entry["task"])
        if key not in before:
            state.added += 1
        elif after[key] != before[key]:
            state.updated += 1
    return merged


def _read_sessions(state: _State, run, refs: dict) -> None:
    """Read every session of the run, in order, counting each message once."""
    seen: frozenset = frozenset()
    fresh: dict = {}
    for session in run.sessions:
        reading = read_usage(session.transcript, session.loop_usage, seen)
        seen = seen | reading.message_ids
        if reading.skipped_lines:
            state.warn(f"{run.id}/{session.task}: {reading.skipped_lines} unreadable transcript line(s)")
        ref = refs.get(session.task)
        entry = with_staged_tokens(_entry(session, reading, ref is None), state.staged)
        fresh.setdefault(ref, []).append(entry)
    for ref, entries in fresh.items():
        if ref is None:
            state.unassigned = _merge(state, state.unassigned, entries)
        else:
            story = _story(state, ref)
            _put(state, {**story, "sessions": _merge(state, story["sessions"], entries)})


def _accept(state: _State, story: dict, stamp: str, front) -> dict:
    key = story["identity"]["key"]
    if front is None:
        state.warn(f"{key}: no story file found; its estimate is empty")
    for s in story["sessions"]:
        if s.get("hours") is None:
            state.warn(f"{key}: session {s['run']}/{s['task']} has no end; its hours are not counted")
    state.accepted.append(key)
    rest = {k: v for k, v in story.items() if k not in ("status", "accepted_at")}
    return {"identity": rest.pop("identity"), "status": "accepted", "accepted_at": stamp, **rest}


def _settle(state: _State, run, key: str, ref: StoryRef) -> None:
    story = _story(state, ref)
    if story.get("status") == "accepted":
        return
    identity = story["identity"]
    label = f"{run.id}/{key}"
    front, problems = read_story_file(state.root, run.spec_files.get(key, ()), label)
    for problem in problems:
        state.warn(problem)
    if front is not None:
        metrics, problems = refresh_metrics(story.get("metrics") or {}, front, state.cfg, stem_of(story))
        story = {**story, "metrics": metrics}
        for problem in problems:
            state.warn(problem)
        epic = epic_of(front)
        if epic and run.spec_folder and identity.get("source") == SOURCE:
            story = {**story, "identity": {**identity, "key": f"{epic}.{ref.id}"}}
    if key in run.done:
        story = _accept(state, story, run.done[key], front)
    _put(state, story)


def _sync_run(state: _State, run) -> None:
    for warning in run.warnings:
        state.warn(warning)
    refs = {s.task: _ref(state, run, s.story_key) if s.is_story else None for s in run.sessions}
    by_key = {s.story_key: refs[s.task] for s in run.sessions if refs[s.task] is not None}
    for key in run.done:
        if key not in by_key and (ref := _ref(state, run, key)) is not None:
            by_key[key] = ref
    if not all(_final(_stored(state, refs[s.task]), s) for s in run.sessions):
        _read_sessions(state, run, refs)
    for key, ref in by_key.items():
        _settle(state, run, key, ref)


def _skipped() -> dict:
    """The report of a sync that did nothing: the ledger is written only in the main checkout."""
    return {"legacy_imported": [], "runs_read": 0, "sessions_added": 0, "sessions_updated": 0,
            "stories_accepted": [], "baseline_samples": 0, "unassigned": 0, "warnings": [LOOP_SESSION]}


def sync(project_root: Path, cfg: Config, recalibrate: bool = True) -> dict:
    root = Path(project_root)
    notes: list = []
    into_stage = is_stage(root, cfg.ledger)
    if in_loop_session() and not into_stage:
        return _skipped()
    imported = [] if into_stage else import_legacy(cfg, notes.append)
    if into_stage:
        notes += heal_stage(root)
    state = _load(root, cfg)
    if not into_stage:
        state.staged, stage_notes = load_stage(root)
        notes += stage_notes
    for note in notes:
        state.warn(note)
    runs = sorted(read_runs(root), key=lambda r: r.id)
    for run in runs:
        _sync_run(state, run)
    for ident in sorted(state.touched):
        save_story(cfg.ledger, state.stories[ident])
    if state.unassigned != state.loaded_unassigned:
        save_unassigned(cfg.ledger, state.unassigned)
    samples = 0
    if recalibrate:
        fresh = [state.stories[i] for i in sorted(state.touched)
                 if state.stories[i]["identity"]["key"] in state.accepted]
        samples, notes = add_baseline_samples(root, cfg, fresh)
        for note in notes:
            state.warn(note)
    return {"legacy_imported": imported, "runs_read": len(runs), "sessions_added": state.added,
            "sessions_updated": state.updated, "stories_accepted": state.accepted,
            "baseline_samples": samples, "unassigned": len(state.unassigned), "warnings": state.warnings}


def format_report(report: dict) -> str:
    lines = [f"Runs read: {report['runs_read']}",
             f"Sessions added: {report['sessions_added']}, updated: {report['sessions_updated']}",
             "Stories accepted: " + (", ".join(report["stories_accepted"]) or "none"),
             f"Unassigned sessions: {report['unassigned']}"]
    if report["baseline_samples"]:
        lines.append(f"BCP baseline samples added: {report['baseline_samples']}")
    if report["legacy_imported"]:
        lines.insert(0, f"Legacy entries imported: {len(report['legacy_imported'])}")
    if report["warnings"]:
        lines += ["Warnings:"] + [f"  - {w}" for w in report["warnings"]]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    two = sub.add_parser("get", help="print the ledger as pulse_metrics entries (JSON)")
    two.add_argument("--story", help="story key or id; prints null when nothing matches")
    one = sub.add_parser("sync", help="read loop runs into the ledger")
    three = sub.add_parser("set", help="record one story's measurements by hand (prints the entry)")
    three.add_argument("--story", required=True, help="story key or id")
    three.add_argument("--spec-folder", default="", help="spec folder the story belongs to")
    three.add_argument("--fields", required=True, help="JSON object merged into the metrics; null removes a field")
    three.add_argument("--replace", action="store_true", help="discard the stored metrics and reopen the story first")
    three.add_argument("--accept", action="store_true", help="mark the story accepted")
    for each in (one, two, three):
        each.add_argument("--project-root", type=Path, required=True)
        each.add_argument("--ledger-dir", type=Path, help="override the configured ledger folder")
    for each in (one, three):
        each.add_argument("--no-recalibrate", action="store_true", help="do not add samples to the BCP baseline")
    one.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    try:
        if not args.project_root.is_dir():
            raise LedgerError(f"project root is not a folder: {args.project_root}")
        cfg = resolve(args.project_root)
        if args.ledger_dir:
            cfg = cfg._replace(ledger=args.ledger_dir)
        if args.command == "get":
            print(json.dumps(get(cfg, args.story), indent=2, ensure_ascii=False, default=str))
            return 0
        if args.command == "set":
            entry = set_fields(cfg, args.project_root, args.story, args.spec_folder, args.fields,
                               args.accept, args.replace, not args.no_recalibrate)
            print(SKIPPED if entry is None else json.dumps(entry, indent=2, ensure_ascii=False, default=str))
            return 0
        report = sync(args.project_root, cfg, not args.no_recalibrate)
    except (LedgerError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2) if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
