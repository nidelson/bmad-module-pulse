#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Measurement ledger: one YAML file per story under `<ledger>/stories/`.

Sessions that could not be tied to a story live in `<ledger>/unassigned.yaml`.
Files are merged on every write and never mirrored from a source, so a source
that vanished (a pruned transcript, a deleted run) removes nothing.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
from dataclasses import dataclass
from itertools import takewhile
from pathlib import Path
from typing import Iterable, Optional

try:
    import yaml
except ImportError:  # same contract as the other scripts in this repo
    print("Error: pyyaml is required (PEP 723 dependency)", file=sys.stderr)
    sys.exit(2)

STORIES_DIR = "stories"
UNASSIGNED_FILE = "unassigned.yaml"
STAGE_DIR = Path(".bmad-loop/cache/pulse")  # git-ignored by `bmad-loop init`
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
CONFLICT_MARKER = re.compile(r"^(<{7}|>{7})(\s|$)", re.MULTILINE)
SHORT_SEGMENT = re.compile(r"\d+[a-z]?")
QUALITY_RANK = {"exact": 2, "inflated": 1, "unknown": 0}


class LedgerError(Exception):
    """A ledger problem. The message always names the path or the bad value."""


class StoryNotFound(LedgerError):
    """No story matches the text given to `find_story`."""


def _normalize_spec(spec_folder: str) -> str:
    text = spec_folder.replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    text = text.rstrip("/")
    return "" if text == "." else text


@dataclass(frozen=True)
class StoryRef:
    id: str
    spec_folder: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "spec_folder", _normalize_spec(self.spec_folder))

    @property
    def filename(self) -> str:
        if not SAFE_ID.match(self.id):
            raise LedgerError(f"unsafe story id: {self.id!r}")
        if not self.spec_folder:
            return f"{self.id}.yaml"
        spec = self.spec_folder.rsplit("/", 1)[-1]
        if not SAFE_ID.match(spec):
            raise LedgerError(f"unsafe spec folder name: {spec!r} (from {self.spec_folder!r})")
        return f"{spec}--{self.id}.yaml"


def short_id(key: str) -> Optional[str]:
    """The story number a key starts with: "15.3" for both "15-3-login" and "15.3"; None without one."""
    segments = list(takewhile(SHORT_SEGMENT.fullmatch, re.split(r"[-.]", key)))
    return ".".join(segments) if len(segments) > 1 else None


def _bare(key: str) -> bool:
    """Whether the key is only its number, as in "15.3" and "15-3"."""
    return short_id(key) == key.replace("-", ".")


def same_story(ids: Iterable[str], key: str) -> str:
    """The id `key` is filed under: itself, or the only one of `ids` with its short id.

    One of the two must be a bare number: two different slugs are two stories.
    `ids` are the stories without a spec folder: inside one, an id is already short.
    """
    known, number = list(ids), short_id(key)
    hits = [i for i in known if number and short_id(i) == number]
    if key in known or len(hits) != 1:
        return key
    return hits[0] if _bare(key) or _bare(hits[0]) else key


def new_story(ref: StoryRef, key: str, source: str) -> dict:
    return {
        "identity": {"id": ref.id, "spec_folder": ref.spec_folder, "key": key, "source": source},
        "status": "open",
        "metrics": {},
        "sessions": [],
    }


def _read_yaml(path: Path) -> object:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise LedgerError(f"{path}: not UTF-8 text ({exc})") from exc
    if CONFLICT_MARKER.search(text):
        raise LedgerError(f"{path}: unresolved merge conflict markers; resolve them by hand")
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise LedgerError(f"{path}: invalid YAML ({exc})") from exc


def _read_story(path: Path) -> dict:
    data = _read_yaml(path)
    if not isinstance(data, dict):
        raise LedgerError(f"{path}: expected a mapping, found {type(data).__name__}")
    if not isinstance(data.get("identity"), dict) or "id" not in data["identity"]:
        raise LedgerError(f"{path}: story has no identity.id")
    if not isinstance(data.get("sessions"), list):
        raise LedgerError(f"{path}: story has no sessions list")
    return data


def _stored_spec(story: dict) -> str:
    return _normalize_spec(str(story["identity"].get("spec_folder") or ""))


def _check_owner(path: Path, stored: dict, ref: StoryRef) -> None:
    if _stored_spec(stored) != ref.spec_folder:
        raise LedgerError(
            f"{path}: belongs to spec {_stored_spec(stored)!r}, not {ref.spec_folder!r}"
        )


def _story_path(ledger: Path, ref: StoryRef) -> Path:
    return ledger / STORIES_DIR / ref.filename


def load_story(ledger: Path, ref: StoryRef) -> Optional[dict]:
    path = _story_path(ledger, ref)
    if not path.exists():
        return None
    story = _read_story(path)
    _check_owner(path, story, ref)
    return story


def load_all(ledger: Path) -> list:
    folder = ledger / STORIES_DIR
    if not folder.is_dir():
        return []
    return [_read_story(p) for p in sorted(folder.glob("*.yaml"), key=lambda p: p.name)]


def _dump(data: dict) -> bytes:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True).encode("utf-8")


def _write_if_changed(path: Path, data: dict) -> bool:
    payload = _dump(data)
    if path.exists() and path.read_bytes() == payload:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return True


def save_story(ledger: Path, story: dict) -> bool:
    identity = story.get("identity") or {}
    ref = StoryRef(str(identity.get("id", "")), str(identity.get("spec_folder") or ""))
    path = _story_path(ledger, ref)
    if path.exists():
        _check_owner(path, _read_story(path), ref)
    normalized = {**story, "identity": {**identity, "spec_folder": ref.spec_folder}}
    return _write_if_changed(path, normalized)


def load_unassigned(ledger: Path) -> list:
    path = ledger / UNASSIGNED_FILE
    if not path.exists():
        return []
    data = _read_yaml(path)
    if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
        raise LedgerError(f"{path}: expected a mapping with a sessions list")
    return data["sessions"]


def save_unassigned(ledger: Path, sessions: list) -> bool:
    load_unassigned(ledger)  # refuse to overwrite a damaged file
    return _write_if_changed(ledger / UNASSIGNED_FILE, {"sessions": list(sessions)})


def _rank(session: dict) -> int:
    return QUALITY_RANK.get(session.get("tokens_quality"), 0)


def _better_tokens(old: dict, new: dict) -> dict:
    return new if _rank(new) >= _rank(old) else old


def _merge_one(old: dict, new: dict) -> dict:
    base = new if old.get("hours") is None else old
    tokens_from = _better_tokens(old, new)
    merged = dict(base)
    for field in ("usage", "tokens_quality"):
        if field in tokens_from:
            merged[field] = tokens_from[field]
        else:
            merged.pop(field, None)
    return merged


def merge_sessions(old: list, new: list) -> list:
    by_key = {(x["run"], x["task"]): dict(x) for x in old}
    for session in new:
        key = (session["run"], session["task"])
        by_key[key] = _merge_one(by_key[key], session) if key in by_key else dict(session)
    return [by_key[k] for k in sorted(by_key)]


def stage_dir(root: Path) -> Path:
    return Path(root) / STAGE_DIR


def is_stage(root: Path, ledger: Path) -> bool:
    return Path(ledger).resolve() == stage_dir(root).resolve()


def _stage_files(stage: Path) -> list:
    return sorted((stage / STORIES_DIR).glob("*.yaml")) + [stage / UNASSIGNED_FILE]


def _read_stage_file(path: Path) -> list:
    """The sessions of one stage file; raises LedgerError, OSError or UnicodeDecodeError."""
    if path.name == UNASSIGNED_FILE:
        return load_unassigned(path.parent)
    return _read_story(path)["sessions"]


def load_stage(root: Path) -> tuple:
    """Sessions the loop hook staged, by (run, task), and one warning per damaged file.

    The stage is a disposable cache: a file that cannot be read is skipped, never fatal.
    """
    found, warnings = {}, []
    for path in _stage_files(stage_dir(root)):
        if not path.exists():
            continue
        try:
            sessions = _read_stage_file(path)
        except (LedgerError, OSError, UnicodeDecodeError) as exc:
            warnings.append(f"staging cache ignored for {path}: {exc}")
            continue
        for session in sessions:
            key = (session.get("run"), session.get("task")) if isinstance(session, dict) else None
            if key and all(isinstance(part, str) for part in key):
                found[key] = _better_tokens(found[key], session) if key in found else session
    return found, warnings


def heal_stage(root: Path) -> list:
    """Delete the damaged files of the stage, one warning each. Only ever the stage."""
    warnings = []
    for path in _stage_files(stage_dir(root)):
        if not path.exists():
            continue
        try:
            _read_stage_file(path)
        except (LedgerError, OSError, UnicodeDecodeError) as exc:
            path.unlink()
            warnings.append(f"staging cache: deleted damaged {path}: {exc}")
    return warnings


def with_staged_tokens(entry: dict, staged: dict) -> dict:
    """The entry with the staged token reading when that one is better; hours stay the run's."""
    other = staged.get((entry["run"], entry["task"]))
    if other is None or _better_tokens(other, entry) is entry:
        return entry
    kept = {k: v for k, v in entry.items() if k not in ("usage", "tokens_quality")}
    return {**kept, **{k: other[k] for k in ("usage", "tokens_quality") if k in other}}


def stem_of(story: dict) -> str:
    """The ledger file name without `.yaml`: unique per story, even when two share a key."""
    identity = story["identity"]
    return StoryRef(str(identity["id"]), str(identity.get("spec_folder") or "")).filename[:-len(".yaml")]


def relative_spec(root: Path, spec: str) -> str:
    """A spec folder as the ledger files it: relative to the project root when it lies inside it."""
    if spec and os.path.isabs(spec):
        try:
            return Path(spec).resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return spec
    return spec


def find_story(ledger: Path, text: str) -> dict:
    stories = load_all(ledger)
    for field in ("key", "id", "stem"):
        value = stem_of if field == "stem" else (lambda x: str(x["identity"].get(field)))
        hits = [x for x in stories if value(x) == text]
        if len(hits) == 1:
            return hits[0]
        if hits:
            names = ", ".join(
                f"{x['identity'].get('key')} ({x['identity'].get('spec_folder') or 'no spec'})"
                for x in hits
            )
            raise LedgerError(f"{text!r} matches several stories by {field}: {names}")
    loose = {str(x["identity"]["id"]): x for x in stories if not _stored_spec(x)}
    match = same_story(loose, text)
    if match in loose:
        return loose[match]
    raise StoryNotFound(f"no story matches {text!r} by key, id or file name")
