"""Tests for `pulse_sync.py set`: manual tracking writes to the ledger."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from .pulse_helpers import write_legacy
from .test_pulse_sync import SYNC

from pulse_config import resolve  # noqa: E402
from pulse_ledger import StoryRef, find_story, load_all, new_story, save_story  # noqa: E402

SKILLS = Path(__file__).resolve().parents[1] / "skills"
START = '{"start_ts": "2026-01-02T10:00:00", "estimated_hours": 4}'
DONE = '{"end_ts": "2026-01-02T12:00:00", "actual_hours": 2}'


def cli(root, command, *args, env=None):
    full_env = {**os.environ, **(env or {})}
    if not env or "BMAD_LOOP_TASK_ID" not in env:
        full_env.pop("BMAD_LOOP_TASK_ID", None)
    root.mkdir(exist_ok=True)
    return subprocess.run([sys.executable, str(SYNC), command, "--project-root", str(root), *args],
                          capture_output=True, text=True, env=full_env)


def entry(root, story):
    return json.loads(cli(root, "get", "--story", story).stdout)


def test_start_then_done(tmp_path):
    cli(tmp_path, "set", "--story", "4.2", "--fields", START)
    r = cli(tmp_path, "set", "--story", "4.2", "--accept", "--fields", DONE)
    assert r.returncode == 0
    e = entry(tmp_path, "4.2")
    assert (e["start_ts"], e["actual_hours"], e["leverage_ratio"]) == ("2026-01-02T10:00:00", 2, 2.0)
    assert json.loads(r.stdout) == e


def test_set_creates_a_manual_story_and_accepts_it(tmp_path):
    cli(tmp_path, "set", "--story", "4.2", "--accept", "--fields", DONE)
    (story,) = load_all(resolve(tmp_path).ledger)
    assert story["identity"]["source"] == "manual" and story["identity"]["key"] == "4.2"
    assert story["status"] == "accepted" and str(story["accepted_at"]).startswith("2026-01-02T12:00:00")


def test_accept_without_end_ts_stamps_now_and_keeps_it_later(tmp_path):
    cli(tmp_path, "set", "--story", "k", "--accept", "--fields", '{"actual_hours": 1}')
    (first,) = load_all(resolve(tmp_path).ledger)
    assert first["accepted_at"]
    cli(tmp_path, "set", "--story", "k", "--accept", "--fields", '{"review_cycles": 2}')
    (second,) = load_all(resolve(tmp_path).ledger)
    assert second["accepted_at"] == first["accepted_at"] and second["metrics"]["review_cycles"] == 2


def test_without_accept_the_status_is_unchanged(tmp_path):
    cli(tmp_path, "set", "--story", "k", "--fields", START)
    assert load_all(resolve(tmp_path).ledger)[0]["status"] == "open"


def test_null_removes_a_field_and_others_merge(tmp_path):
    cli(tmp_path, "set", "--story", "k", "--fields", '{"category": "web", "review_cycles": 1}')
    cli(tmp_path, "set", "--story", "k", "--fields", '{"category": null, "dev_count": 2}')
    assert load_all(resolve(tmp_path).ledger)[0]["metrics"] == {"review_cycles": 1, "dev_count": 2}


def test_spec_folder_files_the_story_under_the_last_dotted_segment(tmp_path):
    cli(tmp_path, "set", "--story", "4.2", "--spec-folder", "plans/s", "--fields", START)
    (story,) = load_all(resolve(tmp_path).ledger)
    assert story["identity"] == {"id": "2", "spec_folder": "plans/s", "key": "4.2", "source": "manual"}
    cli(tmp_path, "set", "--story", "4.2", "--spec-folder", "plans/s", "--fields", '{"task_count": 3}')
    assert len(load_all(resolve(tmp_path).ledger)) == 1


def test_set_reuses_a_story_the_loop_already_filed(tmp_path):
    cfg = resolve(tmp_path)
    save_story(cfg.ledger, new_story(StoryRef("2", "plans/s"), "4.2", "bmad-loop"))
    cli(tmp_path, "set", "--story", "4.2", "--fields", START)
    (story,) = load_all(cfg.ledger)
    assert story["identity"]["source"] == "bmad-loop" and story["metrics"]["estimated_hours"] == 4


def test_ambiguous_story_exits_2_with_candidates_and_writes_nothing(tmp_path):
    cfg = resolve(tmp_path)
    for spec in ("plans/a", "plans/b"):
        save_story(cfg.ledger, new_story(StoryRef("7", spec), f"k-{spec[-1]}", "bmad-loop"))
    r = cli(tmp_path, "set", "--story", "7", "--fields", START)
    assert r.returncode == 2 and "k-a" in r.stderr and "k-b" in r.stderr
    assert all(not s["metrics"] for s in load_all(cfg.ledger))


def test_find_story_matches_the_file_stem(tmp_path):
    cfg = resolve(tmp_path)
    save_story(cfg.ledger, new_story(StoryRef("7", "plans/a"), "same", "bmad-loop"))
    save_story(cfg.ledger, new_story(StoryRef("8", "plans/b"), "same", "bmad-loop"))
    assert find_story(cfg.ledger, "b--8")["identity"]["id"] == "8"


def test_inside_a_loop_session_nothing_is_written(tmp_path):
    p = cli(tmp_path, "set", "--story", "4.2", "--fields", "{}", env={"BMAD_LOOP_TASK_ID": "2-dev-2"})
    assert p.returncode == 0 and p.stdout.startswith("skipped: loop session")
    assert not (tmp_path / "_bmad-output" / "pulse").exists()


def test_set_imports_legacy_history_before_creating_a_story(tmp_path):
    write_legacy(resolve(tmp_path), {"4-1-login": {"end_ts": "2026-01-02T11:00:00", "actual_hours": 1.0}})
    cli(tmp_path, "set", "--story", "other", "--fields", START)
    assert {s["identity"]["key"] for s in load_all(resolve(tmp_path).ledger)} == {"4-1-login", "other"}


@pytest.mark.parametrize("fields", ["not json", "[]", '{"start_ts": "yesterday"}', '{"end_ts": 5}'])
def test_bad_fields_are_refused_and_nothing_is_written(tmp_path, fields):
    r = cli(tmp_path, "set", "--story", "4.2", "--fields", fields)
    assert r.returncode == 2 and r.stderr.strip()
    assert load_all(resolve(tmp_path).ledger) == []


def test_missing_project_root_exits_2(tmp_path):
    r = subprocess.run([sys.executable, str(SYNC), "set", "--project-root", str(tmp_path / "nope"),
                        "--story", "k", "--fields", "{}"], capture_output=True, text=True)
    assert r.returncode == 2


def workflow(skill):
    return (SKILLS / f"bmad-pulse-{skill}" / "workflow.md").read_text()


@pytest.mark.parametrize("skill", ["track-start", "track-done", "track-backfill"])
def test_skills_write_only_through_the_script(skill):
    text = workflow(skill)
    assert "pulse_sync.py set" in text
    assert "pulse_sync.py get" in text
    assert "pulse_metrics:` section of" not in text
    assert "skipped: loop session" in text
    assert "DO NOT write metrics by hand: only through `pulse_sync.py set`" in text


@pytest.mark.parametrize("skill", ["track-start", "track-done", "track-backfill", "dashboard"])
def test_skills_run_the_scripts_with_uv(skill):
    """A stock python3 has no PyYAML: the script would exit 2 and nothing would be recorded."""
    text = workflow(skill)
    assert not re.findall(r"python3 [^`\n]*pulse_(?:sync|dashboard_data)\.py", text)
    assert re.search(r"uv run [^`\n]*pulse_sync\.py", text)
    assert "If `uv` is not available, run the same command with `python3` instead of `uv run`" in text


@pytest.mark.parametrize("skill", ["track-done", "track-backfill"])
def test_the_close_is_what_feeds_the_baseline(skill):
    text = " ".join(workflow(skill).split())
    assert "the `set --accept` call adds the story's sample to the BCP baseline" in text
    assert "belongs to `bmad-bcp-recalibrate`" not in text


def test_replace_discards_the_old_run(tmp_path):
    cli(tmp_path, "set", "--story", "k", "--accept", "--fields", DONE)
    cli(tmp_path, "set", "--story", "k", "--replace", "--fields", START)
    (story,) = load_all(resolve(tmp_path).ledger)
    assert story["metrics"] == {"start_ts": "2026-01-02T10:00:00", "estimated_hours": 4}
    assert story["status"] == "open" and "accepted_at" not in story


def test_replace_with_accept_applies_the_accept(tmp_path):
    cli(tmp_path, "set", "--story", "k", "--fields", START)
    cli(tmp_path, "set", "--story", "k", "--replace", "--accept", "--fields", DONE)
    (story,) = load_all(resolve(tmp_path).ledger)
    assert story["status"] == "accepted" and set(story["metrics"]) == {"end_ts", "actual_hours"}


def test_replace_keeps_the_sessions(tmp_path):
    cfg = resolve(tmp_path)
    s = new_story(StoryRef("k"), "k", "bmad-loop")
    save_story(cfg.ledger, {**s, "sessions": [{"run": "r", "task": "t", "hours": 1.0}]})
    cli(tmp_path, "set", "--story", "k", "--replace", "--fields", START)
    assert load_all(cfg.ledger)[0]["sessions"] == [{"run": "r", "task": "t", "hours": 1.0}]


def test_absolute_spec_folder_is_made_root_relative(tmp_path):
    spec = tmp_path / "plans" / "s"
    r = cli(tmp_path, "set", "--story", "4.2", "--spec-folder", str(spec), "--fields", START)
    assert r.returncode == 0, r.stderr
    assert load_all(resolve(tmp_path).ledger)[0]["identity"]["spec_folder"] == "plans/s"


def test_track_done_accepts_only_after_the_derived_fields():
    text = workflow("track-done")
    execution = text[text.index("## EXECUTION"):]
    derived = execution.index("record them with a single `set` call")
    assert "--accept" not in execution[:derived].replace("without `--accept`", "")
    assert "--accept" in execution[derived:]
    assert "no entry, or an entry without `start_ts`" in execution


def test_set_on_a_story_of_another_spec_with_the_same_name_exits_2(tmp_path):
    cfg = resolve(tmp_path)
    save_story(cfg.ledger, new_story(StoryRef("2", "one/s"), "4.2", "manual"))
    r = cli(tmp_path, "set", "--story", "4.2", "--spec-folder", "two/s", "--fields", START)
    assert r.returncode == 2 and "one/s" in r.stderr and "two/s" in r.stderr
    assert not load_all(cfg.ledger)[0]["metrics"]
