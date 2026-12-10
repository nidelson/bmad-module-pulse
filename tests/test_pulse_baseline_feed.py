"""Closing a story by hand feeds the BCP baseline, as the sync does for the loop's stories."""

import json
import sys
from pathlib import Path

import pytest
import yaml

from .conftest import run_script
from .pulse_helpers import baseline_ids, write_baseline
from .test_pulse_sync import SYNC, project, snapshot, sync
from .test_pulse_track import cli

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/bmad-pulse-dashboard/scripts"
sys.path.insert(0, str(SCRIPTS))

from pulse_config import resolve  # noqa: E402
from pulse_metrics_view import as_pulse_metrics, bcp_total  # noqa: E402

START = {"start_ts": "2026-01-02T10:00:00", "estimated_hours": 4, "category": "web", "bcp_at_start": {"total": 8}}
DONE = {"end_ts": "2026-01-02T12:00:00", "actual_hours": 2}


def close(root, *args, story="4.2", **fields):
    cli(root, "set", "--story", story, "--fields", json.dumps(START))
    return cli(root, "set", "--story", story, "--accept", "--fields", json.dumps({**DONE, **fields}), *args)


def sample(root):
    data = yaml.safe_load(resolve(root).baseline.read_text(encoding="utf-8"))
    one, = data["categories"]["web"]["samples"]
    return one


def test_closing_a_story_by_hand_adds_its_sample(tmp_path):
    write_baseline(resolve(tmp_path))
    r = close(tmp_path)
    assert (r.returncode, r.stderr) == (0, "") and json.loads(r.stdout)["actual_hours"] == 2
    assert {k: sample(tmp_path)[k] for k in ("id", "bcp_total", "actual_hours", "at")} == {
        "id": "4.2", "bcp_total": 8, "actual_hours": 2, "at": "2026-01-02T12:00:00"}


def test_only_the_call_that_accepts_feeds(tmp_path):
    cfg = resolve(tmp_path)
    write_baseline(cfg)
    cli(tmp_path, "set", "--story", "4.2", "--fields", json.dumps({**START, **DONE}))
    assert baseline_ids(cfg) == []
    cli(tmp_path, "set", "--story", "4.2", "--accept", "--fields", "{}")
    assert baseline_ids(cfg) == ["4.2"]


def test_a_story_accepted_already_is_not_fed_again(tmp_path):
    cfg = resolve(tmp_path)
    close(tmp_path)
    write_baseline(cfg)
    r = cli(tmp_path, "set", "--story", "4.2", "--accept", "--fields", '{"review_cycles": 2}')
    assert r.returncode == 0 and baseline_ids(cfg) == []


def test_no_recalibrate_on_set_skips_the_baseline(tmp_path):
    cfg = resolve(tmp_path)
    write_baseline(cfg)
    assert close(tmp_path, "--no-recalibrate").returncode == 0 and baseline_ids(cfg) == []


@pytest.mark.parametrize("baseline", [None, "categories: [unclosed\n"])
def test_a_baseline_problem_is_a_warning_and_the_story_is_recorded(tmp_path, baseline):
    cfg = resolve(tmp_path)
    if baseline:
        cfg.baseline.parent.mkdir(parents=True)
        cfg.baseline.write_text(baseline, encoding="utf-8")
    r = close(tmp_path)
    assert r.returncode == 0 and json.loads(r.stdout)["actual_hours"] == 2
    assert r.stderr.startswith("warning: baseline")


def test_a_story_without_bcp_says_nothing(tmp_path):
    r = cli(tmp_path, "set", "--story", "k", "--accept", "--fields", json.dumps(DONE))
    assert (r.returncode, r.stderr) == (0, "")


@pytest.mark.parametrize("metrics, total", [
    ({"bcp_total": 5, "bcp_recorded": {"total": 6}, "bcp_at_start": {"total": 8}}, 5),
    ({"bcp_recorded": {"total": 6}, "bcp_at_start": {"total": 8}}, 6),
    ({"bcp_recorded": {}, "bcp_at_start": {"total": 8}}, 8),
    ({"bcp_recorded": "odd", "bcp_at_start": None}, None),
])
def test_the_total_is_the_final_one(metrics, total):
    assert bcp_total(metrics) == total


def test_the_sample_and_the_view_agree_on_a_rescored_story(tmp_path):
    write_baseline(resolve(tmp_path))
    close(tmp_path, bcp_recorded={"total": 10, "h_per_bcp_actual": 0.2})
    assert sample(tmp_path)["bcp_total"] == 10
    story = {"identity": {"id": "k", "key": "k"}, "status": "accepted", "sessions": [],
             "metrics": {"actual_hours": 2, "estimated_hours": 4, "bcp_at_start": {"total": 8}}}
    assert as_pulse_metrics([story])["k"]["bcp_recorded"]["total"] == 8


def test_the_sync_report_counts_the_samples_it_added(tmp_path):
    root, cfg = project(tmp_path, baseline=True)
    assert sync(root, cfg)["baseline_samples"] == 1
    before = snapshot(root)
    assert sync(root, cfg)["baseline_samples"] == 0 and snapshot(root) == before


def test_a_sample_the_baseline_already_had_is_not_counted(tmp_path):
    root, cfg = project(tmp_path, baseline=True)
    sync(root, cfg)
    for path in (cfg.ledger / "stories").iterdir():
        path.unlink()
    report = sync(root, cfg)
    assert report["stories_accepted"] == ["4.2"] and report["baseline_samples"] == 0


def test_the_text_report_shows_the_samples_only_when_there_are_some(tmp_path):
    root, _ = project(tmp_path, baseline=True)
    assert "baseline samples added: 1" in run_script(SYNC, "sync", "--project-root", str(root)).stdout
    assert "baseline" not in run_script(SYNC, "sync", "--project-root", str(root)).stdout
