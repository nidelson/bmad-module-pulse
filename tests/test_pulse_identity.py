"""One story, one ledger file: "15.3" by hand and "15-3-login" from the loop are the same."""

import json
import sys
from pathlib import Path

import pytest

from .pulse_helpers import end, journal, make_run_dir, start, write_legacy
from .test_pulse_track import DONE, START, cli, entry

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/bmad-pulse-dashboard/scripts"
sys.path.insert(0, str(SCRIPTS))

from pulse_config import resolve  # noqa: E402
from pulse_ledger import (  # noqa: E402
    StoryNotFound, StoryRef, find_story, load_all, new_story, same_story, save_story, short_id,
)
from pulse_legacy import import_legacy  # noqa: E402
from pulse_sync import sync  # noqa: E402


@pytest.mark.parametrize("key, expected", [
    ("15-3-login", "15.3"), ("15.3", "15.3"), ("0-4-3-x", "0.4.3"), ("13-1-19-x", "13.1.19"),
    ("13.1", "13.1"), ("5-3-2fa", "5.3"), ("4-1b-x", "4.1b"), ("4-1", "4.1"),
    ("login", None), ("7", None), ("7-login", None), ("", None),
])
def test_short_id(key, expected):
    assert short_id(key) == expected


def loop_run(root, key, run_id="r1"):
    state = {"source": "sprint-status", "tasks": {key: {"sessions": [
        {"task_id": f"{key}-dev-1", "transcript_path": ""}]}}}
    make_run_dir(root, run_id, state, journal(
        start(f"{key}-dev-1", 0, story_key=key), end(f"{key}-dev-1", 3600),
        {"ts": 4000, "kind": "story-done", "story_key": key}))


def stories(root):
    return load_all(resolve(root).ledger)


def ids(root):
    return [s["identity"]["id"] for s in stories(root)]


def test_manual_then_loop_is_one_story(tmp_path):
    cli(tmp_path, "set", "--story", "15.3", "--fields", START)
    loop_run(tmp_path, "15-3-login")
    report = sync(tmp_path, resolve(tmp_path), recalibrate=False)
    assert report["stories_accepted"] == ["15.3"] and ids(tmp_path) == ["15.3"]
    story, = stories(tmp_path)
    assert story["metrics"]["estimated_hours"] == 4 and len(story["sessions"]) == 1
    before = (resolve(tmp_path).ledger / "stories/15.3.yaml").read_bytes()
    sync(tmp_path, resolve(tmp_path), recalibrate=False)
    assert (resolve(tmp_path).ledger / "stories/15.3.yaml").read_bytes() == before


def test_loop_then_manual_is_one_story(tmp_path):
    loop_run(tmp_path, "15-3-login")
    sync(tmp_path, resolve(tmp_path), recalibrate=False)
    r = cli(tmp_path, "set", "--story", "15.3", "--fields", '{"review_cycles": 2}')
    assert r.returncode == 0 and ids(tmp_path) == ["15-3-login"]
    assert entry(tmp_path, "15.3")["review_cycles"] == 2


def test_a_shorter_id_never_matches_a_longer_one(tmp_path):
    cli(tmp_path, "set", "--story", "13.1", "--fields", START)
    loop_run(tmp_path, "13-1-19-x")
    sync(tmp_path, resolve(tmp_path), recalibrate=False)
    assert ids(tmp_path) == ["13-1-19-x", "13.1"]
    assert json.loads(cli(tmp_path, "get", "--story", "13.1.2").stdout) is None


def test_the_exact_id_wins_over_the_short_one(tmp_path):
    cli(tmp_path, "set", "--story", "15.3", "--fields", START)
    ledger = resolve(tmp_path).ledger
    save_story(ledger, new_story(StoryRef("15-3-login"), "15-3-login", "bmad-loop"))
    loop_run(tmp_path, "15-3-login")
    sync(tmp_path, resolve(tmp_path), recalibrate=False)
    assert {s["identity"]["id"]: len(s["sessions"]) for s in stories(tmp_path)} == {"15.3": 0, "15-3-login": 1}


def test_two_stories_with_the_short_id_match_neither(tmp_path):
    for key in ("15-3-a", "15-3-b"):
        save_story(tmp_path, new_story(StoryRef(key), key, "bmad-loop"))
    with pytest.raises(StoryNotFound):
        find_story(tmp_path, "15.3")


def test_a_story_of_a_spec_folder_is_not_matched_by_its_short_id(tmp_path):
    save_story(tmp_path, new_story(StoryRef("15-3-login", "plans/s"), "k", "bmad-loop"))
    with pytest.raises(StoryNotFound):
        find_story(tmp_path, "15.3")


@pytest.mark.parametrize("filed, old", [("15.3", "15-3-login"), ("15-3-login", "15.3")])
def test_a_legacy_entry_of_a_story_already_filed_is_skipped_aloud(tmp_path, filed, old):
    cfg = resolve(tmp_path)
    save_story(cfg.ledger, new_story(StoryRef(filed), filed, "manual"))
    write_legacy(cfg, {old: {"end_ts": "2026-01-02T11:00:00", "actual_hours": 1.0}})
    notes = []
    assert import_legacy(cfg, notes.append) == [] and ids(tmp_path) == [filed]
    assert len(notes) == 1 and filed in notes[0] and old in notes[0]


def test_two_entries_of_the_old_file_stay_two_stories(tmp_path):
    """The old dashboard counted both, so the import moves no number."""
    cfg = resolve(tmp_path)
    write_legacy(cfg, {"15.3": {"actual_hours": 1.0}, "15-3-login": {"actual_hours": 2.0}})
    assert import_legacy(cfg) == ["15.3", "15-3-login"]
    assert import_legacy(cfg) == []


# ── two keys with a slug are one story only when they are identical ──────────


@pytest.mark.parametrize("ids, key, expected", [
    (["15.3"], "15-3-login", "15.3"), (["15-3"], "15-3-login", "15-3"), (["15-3-login"], "15.3", "15-3-login"),
    (["15-3-login"], "15-3", "15-3-login"), (["15.3"], "15-3", "15.3"), (["0.4.3"], "0-4-3-x", "0.4.3"),
    (["15-3-login"], "15-3-logout", "15-3-logout"), (["5-3-2fa"], "5-3-login", "5-3-login"),
    (["15.3", "15-3-login"], "15-3-logout", "15-3-logout"),
])
def test_a_short_id_matches_only_against_a_bare_number(ids, key, expected):
    assert same_story(ids, key) == expected


def test_two_loop_stories_with_one_number_stay_two(tmp_path):
    loop_run(tmp_path, "1-1-login", "r1")
    sync(tmp_path, resolve(tmp_path), recalibrate=False)
    loop_run(tmp_path, "1-1-onboarding", "r2")
    report = sync(tmp_path, resolve(tmp_path), recalibrate=False)
    assert ids(tmp_path) == ["1-1-login", "1-1-onboarding"] and report["stories_accepted"] == ["1-1-onboarding"]
    assert [len(s["sessions"]) for s in stories(tmp_path)] == [1, 1]
    assert not any("filed under" in w for w in report["warnings"])


def test_a_dated_key_does_not_overwrite_another_of_the_same_day(tmp_path):
    cli(tmp_path, "set", "--story", "2026-12-09-fix-login", "--accept", "--fields", DONE)
    r = cli(tmp_path, "set", "--story", "2026-12-09-add-search", "--accept", "--fields", '{"actual_hours": 9}')
    assert (r.returncode, r.stderr) == (0, "")
    assert {s["identity"]["id"]: s["metrics"]["actual_hours"] for s in stories(tmp_path)} == {
        "2026-12-09-add-search": 9, "2026-12-09-fix-login": 2}


def test_an_open_legacy_story_is_not_closed_by_another_with_its_number(tmp_path):
    cfg = resolve(tmp_path)
    write_legacy(cfg, {"1-1-login": {"start_ts": "2026-01-02T10:00:00"}})
    import_legacy(cfg)
    write_legacy(cfg, {"1-1-login": {"start_ts": "2026-01-02T10:00:00"}, "1-1-onboarding": {"actual_hours": 5.0}})
    assert import_legacy(cfg) == ["1-1-onboarding"]
    assert {s["identity"]["id"]: s["status"] for s in stories(tmp_path)} == {
        "1-1-login": "open", "1-1-onboarding": "accepted"}


def test_a_short_id_match_never_closes_a_legacy_story(tmp_path):
    cfg = resolve(tmp_path)
    write_legacy(cfg, {"1.1": {"start_ts": "2026-01-02T10:00:00"}})
    import_legacy(cfg)
    write_legacy(cfg, {"1-1-login": {"actual_hours": 5.0}})
    notes = []
    assert import_legacy(cfg, notes.append) == [] and "1.1" in notes[0] and "1-1-login" in notes[0]
    story, = stories(tmp_path)
    assert story["status"] == "open" and "actual_hours" not in story["metrics"]


def filed(report):
    return [w for w in report["warnings"] if "filed under" in w]


def test_the_sync_says_once_that_it_filed_a_run_under_another_id(tmp_path):
    cfg = resolve(tmp_path)
    cli(tmp_path, "set", "--story", "15.3", "--fields", START)
    loop_run(tmp_path, "15-3-login")
    assert filed(sync(tmp_path, cfg, recalibrate=False)) == ["r1: 15-3-login filed under the existing story 15.3"]
    assert filed(sync(tmp_path, cfg, recalibrate=False)) == []
    loop_run(tmp_path, "15-3-login", "r2")
    assert filed(sync(tmp_path, cfg, recalibrate=False)) == ["r2: 15-3-login filed under the existing story 15.3"]


def test_a_run_that_only_closes_the_story_says_it_once_too(tmp_path):
    cfg = resolve(tmp_path)
    cli(tmp_path, "set", "--story", "15.3", "--fields", START)
    make_run_dir(tmp_path, "r1", {"source": "sprint-status", "tasks": {}},
                 journal({"ts": 5, "kind": "story-done", "story_key": "15-3-login"}))
    assert len(filed(sync(tmp_path, cfg, recalibrate=False))) == 1
    assert filed(sync(tmp_path, cfg, recalibrate=False)) == []


def test_set_says_that_it_filed_the_story_under_another_id(tmp_path):
    loop_run(tmp_path, "15-3-login")
    sync(tmp_path, resolve(tmp_path), recalibrate=False)
    r = cli(tmp_path, "set", "--story", "15.3", "--fields", '{"review_cycles": 2}')
    assert r.stderr == "warning: 15.3 filed under the existing story 15-3-login\n"
    assert cli(tmp_path, "set", "--story", "15-3-login", "--fields", "{}").stderr == ""


# ── a legacy story the old file closes after the import ──────────────────────

IDENTITY = {"story_id": "4.2", "source": "spec-folder", "spec_folder": "plans/s"}
OPEN = {"start_ts": "2026-01-02T10:00:00", "estimated_hours": 4, "category": "web", "identity": IDENTITY}
CLOSED = {**OPEN, "end_ts": "2026-01-02T12:00:00", "actual_hours": 2.0, "estimated_hours": 5, "category": None}


def imported_open(tmp_path):
    cfg = resolve(tmp_path)
    write_legacy(cfg, {"4-2-x": OPEN})
    import_legacy(cfg)
    return cfg


def test_a_legacy_story_closed_after_the_import_is_accepted(tmp_path):
    cfg = imported_open(tmp_path)
    write_legacy(cfg, {"4-2-x": CLOSED})
    assert sync(tmp_path, cfg)["legacy_imported"] == ["4-2-x"]
    story, = load_all(cfg.ledger)
    assert (story["status"], story["accepted_at"]) == ("accepted", "2026-01-02T12:00:00")
    assert story["metrics"] == {"start_ts": "2026-01-02T10:00:00", "estimated_hours": 5, "category": "web",
                                "end_ts": "2026-01-02T12:00:00", "actual_hours": 2.0}
    assert sync(tmp_path, cfg)["legacy_imported"] == []


def test_hours_alone_close_it_and_the_sessions_stay(tmp_path):
    cfg = imported_open(tmp_path)
    story, = load_all(cfg.ledger)
    save_story(cfg.ledger, {**story, "sessions": [{"run": "r", "task": "t", "hours": 1.0}]})
    write_legacy(cfg, {"4-2-x": {**OPEN, "actual_hours": 3}})
    assert import_legacy(cfg) == ["4-2-x"]
    story, = load_all(cfg.ledger)
    assert story["status"] == "accepted" and "accepted_at" not in story and len(story["sessions"]) == 1


def test_an_entry_still_open_changes_nothing(tmp_path):
    cfg = imported_open(tmp_path)
    write_legacy(cfg, {"4-2-x": {**OPEN, "estimated_hours": 9}})
    assert import_legacy(cfg) == [] and load_all(cfg.ledger)[0]["metrics"]["estimated_hours"] == 4


@pytest.mark.parametrize("source, status", [("manual", "open"), ("bmad-loop", "open"), ("legacy", "accepted")])
def test_no_other_story_is_touched(tmp_path, source, status):
    cfg = imported_open(tmp_path)
    story, = load_all(cfg.ledger)
    save_story(cfg.ledger, {**story, "status": status, "identity": {**story["identity"], "source": source}})
    write_legacy(cfg, {"4-2-x": CLOSED})
    path, = (cfg.ledger / "stories").iterdir()
    before = path.read_bytes()
    assert import_legacy(cfg) == [] and path.read_bytes() == before


def test_a_replaced_legacy_story_is_not_closed_by_the_run_it_replaced(tmp_path):
    cfg = resolve(tmp_path)
    write_legacy(cfg, {"4-1-x": {"start_ts": "2025-01-01T10:00:00", "end_ts": "2025-01-01T12:00:00",
                                 "actual_hours": 2.0}})
    cli(tmp_path, "set", "--story", "4-1-x", "--replace", "--fields", START)
    assert entry(tmp_path, "4-1-x")["start_ts"] == "2026-01-02T10:00:00"
    story, = load_all(cfg.ledger)
    assert story["status"] == "open"
    cli(tmp_path, "set", "--story", "4-1-x", "--accept", "--fields", DONE)
    assert entry(tmp_path, "4-1-x")["leverage_ratio"] == 2.0
