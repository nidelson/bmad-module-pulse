#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Read and write one story's measurements in the ledger: `get` and `set` of `pulse_sync.py`.

`set` is how the manual tracking skills record a story. Inside a loop session it writes
nothing: the sync records that story. No LLM, no network.
"""

from __future__ import annotations

import datetime
import json
import os
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pulse_config import Config  # noqa: E402
from pulse_ledger import (  # noqa: E402
    LedgerError, StoryNotFound, StoryRef, find_story, load_all, load_story, new_story, relative_spec,
    save_story, stem_of,
)
from pulse_legacy import SOURCE as LEGACY, add_baseline_samples, import_legacy  # noqa: E402
from pulse_metrics_view import as_pulse_metrics, read_date, story_names  # noqa: E402

SKIPPED = "skipped: loop session; nothing was written, the sync records this story"
DATES = ("start_ts", "end_ts")


def ident(story: dict) -> tuple:
    identity = story["identity"]
    ref = StoryRef(str(identity["id"]), str(identity.get("spec_folder") or ""))
    return ref.spec_folder, ref.id


def in_loop_session() -> bool:
    return bool(os.environ.get("BMAD_LOOP_TASK_ID"))


def _warn(note: str) -> None:
    print(f"warning: {note}", file=sys.stderr)


def _import_legacy(cfg: Config) -> None:
    import_legacy(cfg, _warn)


def _view(cfg: Config, found: dict) -> dict:
    stories = load_all(cfg.ledger)
    names = story_names(stories)
    return as_pulse_metrics(stories)[names[next(i for i, s in enumerate(stories) if ident(s) == ident(found))]]


def get(cfg: Config, story: Optional[str]) -> object:
    """The ledger as `pulse_metrics` entries: all of them, or the one for `story` (None if unknown)."""
    if not in_loop_session():  # inside a loop worktree nothing is written
        _import_legacy(cfg)
    if story is None:
        return as_pulse_metrics(load_all(cfg.ledger))
    try:
        return _view(cfg, find_story(cfg.ledger, story))
    except StoryNotFound:
        return None


def parse_fields(text: str) -> dict:
    try:
        fields = json.loads(text)
    except ValueError as exc:
        raise LedgerError(f"--fields is not valid JSON: {exc}") from exc
    if not isinstance(fields, dict):
        raise LedgerError("--fields must be a JSON object")
    for name in DATES:
        if fields.get(name) is not None and read_date(fields[name]) is None:
            raise LedgerError(f"--fields {name} is not a readable date: {fields[name]!r}")
    return fields


def _locate(cfg: Config, root: Path, key: str, spec_folder: str) -> dict:
    if spec_folder:
        ref = StoryRef(key.rsplit(".", 1)[-1], relative_spec(root, spec_folder))
        return load_story(cfg.ledger, ref) or new_story(ref, key, "manual")
    try:
        story = find_story(cfg.ledger, key)
    except StoryNotFound:
        return new_story(StoryRef(key), key, "manual")
    identity = story["identity"]
    if key not in (str(identity.get("key")), str(identity["id"]), stem_of(story)):
        _warn(f"{key} filed under the existing story {identity['id']}")
    return story


def _replaced(identity: dict) -> dict:
    """A new run of a legacy story is no longer what the old file recorded, which must not close it."""
    return {**identity, "source": "manual"} if identity.get("source") == LEGACY else identity


def _merged(story: dict, fields: dict, accept: bool, replace: bool) -> dict:
    if replace:  # a new run: nothing of the old one stays, but identity and sessions do
        story = {k: v for k, v in story.items() if k != "accepted_at"}
        story = {**story, "status": "open", "metrics": {}, "identity": _replaced(story["identity"])}
    metrics = {k: v for k, v in {**(story.get("metrics") or {}), **fields}.items() if v is not None}
    merged = {**story, "metrics": metrics}
    if accept:
        stamp = fields.get("end_ts") or story.get("accepted_at") \
            or datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        merged = {**merged, "status": "accepted", "accepted_at": stamp}
    return merged


def set_fields(cfg: Config, root: Path, key: str, spec_folder: str, fields_text: str,
               accept: bool, replace: bool = False, recalibrate: bool = True) -> object:
    """Merge `fields` into the story's metrics; returns the entry, or None inside a loop session.

    Closing an open story adds its sample to the BCP baseline; a problem there is only a warning.
    """
    fields = parse_fields(fields_text)
    if in_loop_session():
        return None
    _import_legacy(cfg)
    before = _locate(cfg, root, key, spec_folder)
    story = _merged(before, fields, accept, replace)
    save_story(cfg.ledger, story)
    if recalibrate and accept and before.get("status") != "accepted":
        for note in add_baseline_samples(root, cfg, [story])[1]:
            _warn(note)
    return _view(cfg, story)
