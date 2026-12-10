"""Tests for importing the old `pulse_metrics` section and feeding the BCP baseline."""

import datetime
import sys
from pathlib import Path

import pytest
import yaml

from .pulse_helpers import baseline_ids, write_legacy
from .test_pulse_sync import SYNC, project, run_script, snapshot, sync

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/bmad-pulse-dashboard/scripts"
sys.path.insert(0, str(SCRIPTS))

from pulse_config import resolve  # noqa: E402
from pulse_ledger import LedgerError, StoryRef, load_all, load_story  # noqa: E402
from pulse_legacy import add_baseline_samples, import_legacy  # noqa: E402

ENTRY = {"4-1-login": {"start_ts": "2026-01-02T10:00:00", "end_ts": "2026-01-02T11:00:00",
                       "actual_hours": 1.0, "category": "web"}}


def project_with_legacy(tmp_path, entries=None, raw=None):
    root = tmp_path / "proj"
    root.mkdir()
    cfg = resolve(root)
    write_legacy(cfg, entries, raw)
    return root, cfg


def collect(cfg, **kw):
    notes = []
    return import_legacy(cfg, notes.append, **kw), notes


def test_an_entry_is_copied_whole_and_the_old_file_is_untouched(tmp_path):
    root, cfg = project_with_legacy(tmp_path, {"4-1-login": {**ENTRY["4-1-login"], "my_note": "kept"}})
    before = cfg.sprint_status.read_bytes()
    assert import_legacy(cfg) == ["4-1-login"]
    story, = load_all(cfg.ledger)
    assert story["identity"] == {"id": "4-1-login", "spec_folder": "", "key": "4-1-login",
                                 "source": "legacy"}
    assert story["status"] == "accepted" and story["accepted_at"] == "2026-01-02T11:00:00"
    assert story["metrics"]["my_note"] == "kept" and story["metrics"]["actual_hours"] == 1.0
    assert cfg.sprint_status.read_bytes() == before


def test_importing_twice_overwrites_nothing(tmp_path):
    root, cfg = project_with_legacy(tmp_path, ENTRY)
    import_legacy(cfg)
    before = snapshot(cfg.ledger)
    assert import_legacy(cfg) == [] and snapshot(cfg.ledger) == before


def test_a_story_already_in_the_ledger_is_never_touched(tmp_path):
    root, cfg = project_with_legacy(tmp_path, ENTRY)
    import_legacy(cfg)
    path = cfg.ledger / "stories" / "4-1-login.yaml"
    story = yaml.safe_load(path.read_text())
    path.write_text(yaml.safe_dump({**story, "metrics": {"actual_hours": 9.0}}))
    before = path.read_bytes()
    assert import_legacy(cfg) == [] and path.read_bytes() == before


def test_a_spec_folder_entry_lands_where_the_loop_will_write(tmp_path):
    root, cfg = project_with_legacy(tmp_path, {"4-2-x": {"start_ts": "2026-01-02T10:00:00", "identity": {
        "story_id": "4.2", "source": "spec-folder", "spec_folder": "plans/s"}}})
    import_legacy(cfg)
    story = load_story(cfg.ledger, StoryRef("2", "plans/s"))
    assert story["status"] == "open" and story["identity"]["key"] == "4-2-x"
    assert "accepted_at" not in story and "identity" not in story["metrics"]


def test_a_sprint_status_identity_is_keyed_by_the_entry(tmp_path):
    root, cfg = project_with_legacy(tmp_path, {"4-3-y": {"actual_hours": 2, "identity": {
        "story_id": "4.3", "source": "sprint-status"}}})
    import_legacy(cfg)
    story = load_story(cfg.ledger, StoryRef("4-3-y"))
    assert story["status"] == "accepted" and "accepted_at" not in story


def test_dates_become_text_and_keep_their_offset(tmp_path):
    raw = "pulse_metrics:\n  4-1-a:\n    start_ts: 2026-01-02T10:00:00-03:00\n    end_ts: 2026-01-02T11:00:00-03:00\n"
    root, cfg = project_with_legacy(tmp_path, raw=raw)
    import_legacy(cfg)
    story, = load_all(cfg.ledger)
    assert story["metrics"]["start_ts"] == "2026-01-02T10:00:00-03:00"
    assert story["accepted_at"] == "2026-01-02T11:00:00-03:00"
    assert not any(isinstance(v, datetime.date) for v in story["metrics"].values())


def test_nothing_to_import_is_silent(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    cfg = resolve(root)
    assert collect(cfg) == ([], [])
    write_legacy(cfg, None, raw="other: 1\n")
    assert collect(cfg) == ([], [])


@pytest.mark.parametrize("raw, word", [
    ("a: [unclosed\n", "sprint-status"),
    ("- not\n- a mapping\n", "sprint-status"),
    ("pulse_metrics: [1, 2]\n", "pulse_metrics"),
    ("pulse_metrics:\n  4-1-a: oops\n", "4-1-a"),
    ("pulse_metrics:\n  ../evil: {actual_hours: 1}\n", "../evil"),
])
def test_problems_become_warnings_and_import_nothing(tmp_path, raw, word):
    root, cfg = project_with_legacy(tmp_path, raw=raw)
    imported, notes = collect(cfg)
    assert imported == [] and len(notes) == 1 and word in notes[0]


def test_one_bad_entry_does_not_stop_the_others(tmp_path):
    root, cfg = project_with_legacy(tmp_path, {"4-1-a": "oops", "4-2-b": {"actual_hours": 1}})
    imported, notes = collect(cfg)
    assert imported == ["4-2-b"] and len(notes) == 1


def test_two_entries_for_one_story_keep_the_first(tmp_path):
    ident = {"story_id": "4.2", "source": "spec-folder", "spec_folder": "plans/s"}
    root, cfg = project_with_legacy(tmp_path, {"4-2-a": {"actual_hours": 1, "identity": ident},
                                               "4-2-b": {"actual_hours": 2, "identity": ident}})
    imported, notes = collect(cfg)
    assert imported == ["4-2-a"] and "4-2-b" in notes[0] and "4-2-a" in notes[0]


def test_two_specs_sharing_a_file_name_keep_the_first_and_skip_the_second(tmp_path):
    def entry(spec):
        return {"actual_hours": 1, "identity": {"story_id": "1.2", "source": "spec-folder",
                                                "spec_folder": spec}}
    root, cfg = project_with_legacy(tmp_path, {"1-2-a": entry("one/s"), "1-2-b": entry("two/s"),
                                               "1-3-c": {"actual_hours": 1}})
    imported, notes = collect(cfg)
    assert imported == ["1-2-a", "1-3-c"] and len(notes) == 1
    assert all(word in notes[0] for word in ("1-2-b", "one/s", "two/s", "distinct names"))
    assert load_story(cfg.ledger, StoryRef("2", "one/s"))["identity"]["key"] == "1-2-a"


def test_a_damaged_ledger_stops_the_import(tmp_path):
    root, cfg = project_with_legacy(tmp_path, ENTRY)
    (cfg.ledger / "stories").mkdir(parents=True)
    (cfg.ledger / "stories" / "bad.yaml").write_text("identity: [unclosed\n")
    with pytest.raises(LedgerError):
        import_legacy(cfg)


def test_a_lost_closing_is_recovered_from_the_run(tmp_path):  # issue #129
    root, cfg = project(tmp_path, legacy_start_only=True)
    report = sync(root, cfg)
    assert report["legacy_imported"] == ["4-2-x"] and report["stories_accepted"] == ["4-2-x"]
    story = load_story(cfg.ledger, StoryRef("2", "plans/s"))
    assert story["identity"]["key"] == "4-2-x" and story["metrics"]["start_ts"] == "2026-01-02T10:00:00"


def test_only_a_newly_accepted_story_feeds_the_baseline(tmp_path):
    root, cfg = project(tmp_path, baseline=True, legacy_done="4-1-login")
    sync(root, cfg)
    sync(root, cfg)
    assert baseline_ids(cfg) == ["4.2"]


def test_a_missing_baseline_is_a_warning(tmp_path):
    root, cfg = project(tmp_path)
    assert any("baseline" in w for w in sync(root, cfg)["warnings"])


def test_no_recalibrate_skips_the_baseline(tmp_path):
    root, cfg = project(tmp_path, baseline=True)
    report = sync(root, cfg, recalibrate=False)
    assert report["stories_accepted"] == ["4.2"] and baseline_ids(cfg) == []
    assert not any("baseline" in w for w in report["warnings"])


def test_a_project_without_bcp_sees_no_baseline_warning(tmp_path):
    root, cfg = project(tmp_path)
    (root / "plans/s/stories/2-x.md").write_text("---\nepic: 4\n---\n# Story\n")
    report = sync(root, cfg)
    assert report["stories_accepted"] == ["4.2"]
    assert not any("baseline" in w for w in report["warnings"])


def accepted(**metrics):
    return {"identity": {"key": "k"}, "status": "accepted", "accepted_at": "2026-02-01T00:00:00Z",
            "metrics": {"bcp_total": 10, "category": "web", **metrics},
            "sessions": [{"hours": 0.5}, {"hours": None}, {"hours": 1.0}]}


def test_the_hours_fall_back_to_the_sessions(tmp_path):
    root, cfg = project(tmp_path, baseline=True)
    assert add_baseline_samples(root, cfg, [accepted()]) == (1, [])
    data = yaml.safe_load(cfg.baseline.read_text())
    assert data["categories"]["web"]["samples"][0]["actual_hours"] == 1.5


def test_upstream_hours_do_not_enter_the_baseline_sample(tmp_path):
    root, cfg = project(tmp_path, baseline=True)
    story = accepted()
    story["sessions"] = [{"hours": 9.0, "phase": "upstream"}, {"hours": 1.5, "phase": "downstream"}]
    assert add_baseline_samples(root, cfg, [story]) == (1, [])
    data = yaml.safe_load(cfg.baseline.read_text())
    assert data["categories"]["web"]["samples"][0]["actual_hours"] == 1.5


@pytest.mark.parametrize("metrics", [{"bcp_total": 0}, {"category": ""}, {"actual_hours": 0}])
def test_a_story_without_a_complete_sample_is_skipped_silently(tmp_path, metrics):
    root, cfg = project(tmp_path)  # no baseline file: it would warn if a sample existed
    assert add_baseline_samples(root, cfg, [accepted(**metrics)]) == (0, [])


def test_a_failing_script_is_a_warning_with_its_message(tmp_path):
    root, cfg = project(tmp_path)
    cfg.baseline.parent.mkdir(parents=True, exist_ok=True)
    cfg.baseline.write_text("categories: [unclosed\n")
    added, warnings = add_baseline_samples(root, cfg, [accepted()])
    assert added == 0 and len(warnings) == 1 and "baseline" in warnings[0] and "error" in warnings[0]


def test_a_missing_script_is_a_warning(tmp_path, monkeypatch):
    import pulse_legacy
    root, cfg = project(tmp_path, baseline=True)
    monkeypatch.setattr(pulse_legacy, "RECALIBRATE", tmp_path / "nope.py")
    added, warnings = add_baseline_samples(root, cfg, [accepted()])
    assert added == 0 and len(warnings) == 1 and "recalibrate" in warnings[0]


def test_the_samples_file_never_lands_in_the_project(tmp_path):
    root, cfg = project(tmp_path, baseline=True)
    before = sorted(p for p in root.rglob("*"))
    add_baseline_samples(root, cfg, [accepted()])
    assert sorted(p for p in root.rglob("*")) == before


def test_cli_no_recalibrate_flag(tmp_path):
    root, cfg = project(tmp_path, baseline=True)
    result = run_script(SYNC, "sync", "--project-root", str(root), "--no-recalibrate", "--json")
    assert result.returncode == 0 and baseline_ids(cfg) == []


@pytest.mark.parametrize("field", ["start_ts", "end_ts"])
def test_an_unreadable_date_is_imported_whole_with_a_warning(tmp_path, field):
    root, cfg = project_with_legacy(tmp_path, {"4-1-login": {"actual_hours": 1.0, field: "yesterday"}})
    keys, notes = collect(cfg)
    assert keys == ["4-1-login"] and load_all(cfg.ledger)[0]["metrics"][field] == "yesterday"
    assert len(notes) == 1 and "4-1-login" in notes[0] and "yesterday" in notes[0] and field in notes[0]


def test_readable_dates_are_not_warned_about(tmp_path):
    root, cfg = project_with_legacy(tmp_path, ENTRY)
    assert collect(cfg)[1] == []
