"""Tests for the measurement ledger: one YAML file per story, merged, never mirrored."""

import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/bmad-pulse-dashboard/scripts"
sys.path.insert(0, str(SCRIPTS))

from pulse_ledger import (  # noqa: E402
    LedgerError,
    StoryRef,
    find_story,
    load_all,
    load_story,
    load_unassigned,
    merge_sessions,
    new_story,
    save_story,
    save_unassigned,
)


def s(**kw):
    return {"run": "r1", "task": "2-dev-1", "phase": "downstream", "hours": 1.0,
            "tokens_quality": "exact", "usage": [{"model": "m", "input": 1}], **kw}


def test_filename_carries_spec_and_id():
    assert StoryRef("5c", "plans/spec-checkout").filename == "spec-checkout--5c.yaml"
    assert StoryRef("4-1-login").filename == "4-1-login.yaml"


@pytest.mark.parametrize("bad", ["", "../x", "a/b", ".hidden", "a b"])
def test_unsafe_id_is_refused(bad):
    with pytest.raises(LedgerError):
        StoryRef(bad).filename


def test_unsafe_spec_part_is_refused():
    with pytest.raises(LedgerError, match="spec x"):
        StoryRef("1", "plans/spec x").filename


def test_spec_folder_is_normalized():
    assert StoryRef("1", "plans/s/") == StoryRef("1", "plans/s")
    assert StoryRef("1", "./plans/s") == StoryRef("1", "plans/s")
    assert StoryRef("1", "plans\\s") == StoryRef("1", "plans/s")


def test_trailing_slash_is_the_same_story(tmp_path):
    save_story(tmp_path, new_story(StoryRef("1", "plans/s/"), "1.1", "bmad-loop"))
    story = load_story(tmp_path, StoryRef("1", "plans/s"))
    assert story["identity"]["spec_folder"] == "plans/s"


def test_saving_twice_changes_nothing(tmp_path):
    story = new_story(StoryRef("1", "plans/spec-a"), key="1.1", source="bmad-loop")
    assert save_story(tmp_path, story) is True
    assert save_story(tmp_path, story) is False


def test_missing_story_is_none(tmp_path):
    assert load_story(tmp_path, StoryRef("9")) is None
    assert load_all(tmp_path) == []


def test_two_specs_with_the_same_folder_name_do_not_merge(tmp_path):
    save_story(tmp_path, new_story(StoryRef("1", "a/spec-x"), "1.1", "bmad-loop"))
    with pytest.raises(LedgerError, match="a/spec-x"):
        load_story(tmp_path, StoryRef("1", "b/spec-x"))
    with pytest.raises(LedgerError, match="a/spec-x"):
        save_story(tmp_path, new_story(StoryRef("1", "b/spec-x"), "2.1", "bmad-loop"))


def test_conflict_markers_stop_the_read_and_survive(tmp_path):
    f = tmp_path / "stories" / "1.yaml"
    f.parent.mkdir()
    f.write_text("<<<<<<< HEAD\nstatus: open\n=======\n")
    with pytest.raises(LedgerError, match="1.yaml"):
        load_all(tmp_path)
    assert f.read_text().startswith("<<<<<<<")


@pytest.mark.parametrize("text", ["- a\n- b\n", "just text\n", "status: open\nsessions: []\n",
                                  "identity: {id: '1'}\n"])
def test_malformed_story_names_the_path(tmp_path, text):
    f = tmp_path / "stories" / "1.yaml"
    f.parent.mkdir()
    f.write_text(text)
    with pytest.raises(LedgerError, match="1.yaml"):
        load_all(tmp_path)


def test_load_all_is_sorted_by_filename(tmp_path):
    for sid in ("b", "a", "c"):
        save_story(tmp_path, new_story(StoryRef(sid), f"{sid}.1", "sprint-status"))
    assert [x["identity"]["id"] for x in load_all(tmp_path)] == ["a", "b", "c"]


def test_timestamps_round_trip_as_strings(tmp_path):
    story = new_story(StoryRef("1"), "1.1", "bmad-loop")
    story["accepted_at"] = "2026-12-11T10:02:00-03:00"
    story["sessions"] = [s(started_at="2026-12-11T09:00:00-03:00")]
    save_story(tmp_path, story)
    back = load_story(tmp_path, StoryRef("1"))
    assert back == story
    assert isinstance(back["accepted_at"], str)


def test_save_does_not_mutate_the_argument(tmp_path):
    story = new_story(StoryRef("1"), "1.1", "bmad-loop")
    before = repr(story)
    save_story(tmp_path, story)
    assert repr(story) == before


def test_unassigned_round_trip(tmp_path):
    assert load_unassigned(tmp_path) == []
    assert save_unassigned(tmp_path, [s()]) is True
    assert save_unassigned(tmp_path, [s()]) is False
    assert load_unassigned(tmp_path) == [s()]


def test_a_vanished_source_removes_nothing():
    assert merge_sessions([s()], []) == [s()]


def test_worse_tokens_never_replace_better():
    assert merge_sessions([s()], [s(tokens_quality="inflated", usage=[])]) == [s()]


def test_better_tokens_replace_worse():
    old = s(tokens_quality="inflated", usage=[{"model": "unknown", "input": 9}])
    assert merge_sessions([old], [s()]) == [s()]


def test_a_tie_goes_to_the_new_reading():
    new = s(usage=[{"model": "m", "input": 2}])
    assert merge_sessions([s()], [new]) == [new]


def test_an_unfinished_session_is_completed():
    assert merge_sessions([s(hours=None)], [s(phase="upstream")]) == [s(phase="upstream")]


def test_unfinished_session_never_takes_worse_tokens():
    got = merge_sessions([s(hours=None)], [s(phase="upstream", tokens_quality="inflated", usage=[])])
    assert got == [s(phase="upstream")]


def test_finished_session_keeps_its_hours():
    assert merge_sessions([s()], [s(hours=9.0)])[0]["hours"] == 1.0


def test_sessions_are_keyed_and_sorted_by_run_and_task():
    out = merge_sessions([s(run="r2")], [s(run="r1", task="b"), s(run="r1", task="a")])
    assert [(x["run"], x["task"]) for x in out] == [("r1", "a"), ("r1", "b"), ("r2", "2-dev-1")]


def test_merge_does_not_mutate_inputs():
    old, new = [s(hours=None)], [s(phase="upstream")]
    merge_sessions(old, new)
    assert old == [s(hours=None)] and new == [s(phase="upstream")]


def test_find_story_reports_every_candidate(tmp_path):
    for spec in ("a", "b"):
        save_story(tmp_path, new_story(StoryRef("1", spec), f"{spec}.1", "bmad-loop"))
    assert find_story(tmp_path, "a.1")["identity"]["spec_folder"] == "a"
    with pytest.raises(LedgerError, match="a.1.*b.1"):
        find_story(tmp_path, "1")


def test_find_story_unknown_names_the_text(tmp_path):
    with pytest.raises(LedgerError, match="nope"):
        find_story(tmp_path, "nope")


@pytest.mark.parametrize("text", ["<<<<<<< HEAD\nsessions: []\n=======\n", "a: [\n", "- x\n", "sessions: 3\n"])
def test_a_damaged_unassigned_file_survives_a_save(tmp_path, text):
    f = tmp_path / "unassigned.yaml"
    f.write_text(text)
    with pytest.raises(LedgerError, match="unassigned.yaml"):
        save_unassigned(tmp_path, [s()])
    assert f.read_text() == text


@pytest.mark.parametrize("name, read", [("stories/s--2.yaml", load_all), ("unassigned.yaml", load_unassigned)])
def test_a_file_that_is_not_utf8_is_a_ledger_error_naming_it(tmp_path, name, read):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"identity: {id: caf\xe9}\n")
    with pytest.raises(LedgerError, match=name):
        read(tmp_path)
