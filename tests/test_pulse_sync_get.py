"""Tests for `pulse_sync.py get`: the per-story entries the dashboard prose refers to."""

import json
import os
import subprocess
import sys

from .pulse_helpers import write_legacy
from .test_pulse_sync import SYNC, project, sync

from pulse_config import resolve  # noqa: E402
from pulse_ledger import StoryRef, new_story, save_story  # noqa: E402

LEGACY = {"4-1-login": {"end_ts": "2026-01-02T11:00:00", "actual_hours": 1.0, "category": "web"}}


def get(root, *args, env=None):
    return subprocess.run([sys.executable, str(SYNC), "get", "--project-root", str(root), *args],
                          capture_output=True, text=True, env=env)


def legacy_root(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    write_legacy(resolve(root), LEGACY)
    return root


def test_get_sees_a_legacy_entry_that_was_never_synced(tmp_path):
    root = legacy_root(tmp_path)
    r = get(root)
    assert r.returncode == 0
    assert json.loads(r.stdout)["4-1-login"]["actual_hours"] == 1.0


def test_get_prints_the_view_of_a_synced_story(tmp_path):
    root, cfg = project(tmp_path)
    sync(root, cfg)
    entries = json.loads(get(root).stdout)
    assert list(entries) == ["4.2"] and entries["4.2"]["estimated_hours"] == 2.0
    assert json.loads(get(root, "--story", "4.2").stdout) == entries["4.2"]
    assert json.loads(get(root, "--story", "2").stdout) == entries["4.2"]


def test_an_unknown_story_prints_null_and_exits_zero(tmp_path):
    root, cfg = project(tmp_path)
    sync(root, cfg)
    r = get(root, "--story", "nope")
    assert r.returncode == 0 and json.loads(r.stdout) is None


def test_an_ambiguous_story_exits_2_with_the_candidates(tmp_path):
    root, cfg = project(tmp_path)
    for spec in ("plans/a", "plans/b"):
        save_story(cfg.ledger, new_story(StoryRef("7", spec), f"k-{spec[-1]}", "bmad-loop"))
    r = get(root, "--story", "7")
    assert r.returncode == 2 and "k-a" in r.stderr and "k-b" in r.stderr


def test_a_story_sharing_a_key_is_found_by_its_own_entry(tmp_path):
    root, cfg = project(tmp_path)
    for spec, cat in (("plans/a", "a"), ("plans/b", "b")):
        story = new_story(StoryRef("1", spec), "4.1", "bmad-loop")
        save_story(cfg.ledger, {**story, "metrics": {"category": cat}})
    entries = json.loads(get(root).stdout)
    assert sorted(e["category"] for e in entries.values()) == ["a", "b"]


def test_inside_a_loop_worktree_nothing_is_written(tmp_path):
    root = legacy_root(tmp_path)
    cfg = resolve(root)
    r = get(root, env={**os.environ, "BMAD_LOOP_TASK_ID": "2-dev-1"})
    assert r.returncode == 0 and json.loads(r.stdout) == {}
    assert not cfg.ledger.exists()


def test_a_damaged_ledger_exits_2(tmp_path):
    root = legacy_root(tmp_path)
    bad = resolve(root).ledger / "stories" / "bad.yaml"
    bad.parent.mkdir(parents=True)
    bad.write_text("identity: [unclosed\n", encoding="utf-8")
    r = get(root)
    assert r.returncode == 2 and "bad.yaml" in r.stderr
