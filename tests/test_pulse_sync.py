"""Tests for syncing loop runs into the measurement ledger."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from .conftest import FIXTURES_ROOT, run_script
from .pulse_helpers import end, journal, make_run_dir, start, write_baseline, write_legacy

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/bmad-pulse-dashboard/scripts"
sys.path.insert(0, str(SCRIPTS))

from pulse_config import resolve  # noqa: E402
from pulse_ledger import LedgerError, load_all, load_unassigned  # noqa: E402
from pulse_sync import sync  # noqa: E402

SYNC = SCRIPTS / "pulse_sync.py"
STORY = "plans/s/stories/2-x.md"
BCP = {"schema_version": "1.0", "total": 14, "rule_version": "1.0", "scored_by": "x"}
FRONT = {"epic": 4, "estimated_hours": 2.0, "category": "backend", "bcp": BCP}
TASKS = ("2-dev-1", "2-dev-2", "2-review-1")


def message(message_id, tokens):
    return {"type": "assistant", "message": {"id": message_id, "model": "claude-x",
                                              "usage": {"input_tokens": tokens}}}


def write_transcript(path, *messages):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(m) + "\n" for m in messages), encoding="utf-8")
    return str(path)


def state_for(root, shared, spec="plans/s", tasks=("2",), only=TASKS):
    sessions = []
    for number, task in enumerate(only, 1):
        path = root / "t" / ("shared.jsonl" if shared else f"{task}.jsonl")
        if not path.exists():
            msgs = [message("m1", 4), message("m2", 6)] if shared else [message(f"m-{task}", number)]
            write_transcript(path, *msgs)
        sessions.append({"task_id": task, "role": "review" if "review" in task else "dev",
                         "adapter": "claude", "transcript_path": str(path),
                         "result_json": {"plan_halt": task == "2-dev-1"}})
    return {"source": "stories", "spec_folder": spec, "run_type": "stories",
            "tasks": {t: {"spec_file": STORY, "sessions": sessions} for t in tasks}}


def run_body(finished, ts0=0, done=True):
    events = [start("2-dev-1", ts0), end("2-dev-1", ts0 + 900),
              start("2-dev-2", ts0 + 1000), end("2-dev-2", ts0 + 2800), start("2-review-1", ts0 + 3000)]
    if finished:
        events.append(end("2-review-1", ts0 + 3900))
        if done:
            events.append({"ts": ts0 + 4000, "kind": "story-done", "story_key": "2"})
    return journal(*events)


def set_frontmatter(root, **fields):
    path = root / STORY
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\n" + yaml.safe_dump({**FRONT, **fields}) + "---\n# Story\n", encoding="utf-8")


def project(tmp_path, extra_run=None, finished=True, shared_transcript=False, *,
            baseline=False, legacy_start_only=False, legacy_done=None):
    root = tmp_path / "proj"
    root.mkdir()
    set_frontmatter(root)
    make_run_dir(root, "r1", state_for(root, shared_transcript), run_body(finished))
    if extra_run == "deferred":
        make_run_dir(root, "r0", state_for(root, False, only=("2-dev-1",)),
                     journal(start("2-dev-1", 0), end("2-dev-1", 3600)))
    if extra_run == "sweep":
        make_run_dir(root, "r0", {"run_type": "sweep", "tasks": {}},
                     journal(start("dw-fix-dev-1", 0, story_key="dw-fix"), end("dw-fix-dev-1", 60)))
    cfg = resolve(root)
    if baseline:
        write_baseline(cfg)
    if legacy_start_only:
        write_legacy(cfg, {"4-2-x": {"start_ts": "2026-01-02T10:00:00", "identity": {
            "story_id": "4.2", "source": "spec-folder", "spec_folder": "plans/s"}}})
    if legacy_done:
        write_legacy(cfg, {legacy_done: {"end_ts": "2026-01-01T10:00:00", "actual_hours": 3.0,
                                         "category": "backend", "bcp_total": 8}})
    return root, cfg


def finish_run(root):
    make_run_dir(root, "r1", state_for(root, False), run_body(True))


def snapshot(ledger):
    return {str(p.relative_to(ledger)): p.read_bytes() for p in sorted(ledger.rglob("*")) if p.is_file()}


def story_bytes(root):
    return (root / STORY).read_bytes()


def corrupt(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("identity: [unclosed\n", encoding="utf-8")


def install_core_resolver(root, output_folder, resolver=None):
    scripts = root / "_bmad" / "scripts"
    scripts.mkdir(parents=True)
    shutil.copy(resolver or FIXTURES_ROOT / "bmad-core" / "resolve_config.py", scripts / "resolve_config.py")
    (root / "_bmad" / "config.toml").write_text(f'[core]\noutput_folder = "{output_folder}"\n', encoding="utf-8")


def the_story(cfg):
    story, = load_all(cfg.ledger)
    return story


def test_a_finished_story_is_measured_and_accepted(tmp_path):
    root, cfg = project(tmp_path)
    assert sync(root, cfg)["stories_accepted"] == ["4.2"]
    story = load_all(cfg.ledger)[0]
    assert (story["status"], story["identity"]["key"]) == ("accepted", "4.2")
    assert story["metrics"]["bcp_at_start"]["total"] == 14
    assert sum(x["hours"] for x in story["sessions"] if x["phase"] == "downstream") == 0.75


def test_the_story_has_the_documented_shape(tmp_path):
    root, cfg = project(tmp_path)
    sync(root, cfg)
    story = the_story(cfg)
    assert story["identity"] == {"id": "2", "spec_folder": "plans/s", "key": "4.2", "source": "bmad-loop"}
    assert story["accepted_at"] == "1970-01-01T01:06:40+00:00"
    assert story["metrics"] == {
        "estimated_hours": 2.0, "category": "backend",
        "bcp_at_start": {"total": 14, "rule_version": "1.0", "scored_by": "x"},
        "estimation_basis": "bcp", "bcp_total": 14}
    assert list(story["sessions"][0]) == ["run", "task", "role", "adapter", "phase", "started_at",
                                          "hours", "tokens_quality", "usage"]


def test_syncing_twice_gives_identical_files(tmp_path):
    root, cfg = project(tmp_path)
    sync(root, cfg)
    before = snapshot(cfg.ledger)
    report = sync(root, cfg)
    assert snapshot(cfg.ledger) == before
    assert (report["sessions_added"], report["stories_accepted"]) == (0, [])


def test_deleting_the_run_changes_nothing(tmp_path):
    root, cfg = project(tmp_path)
    sync(root, cfg)
    before = snapshot(cfg.ledger)
    shutil.rmtree(root / ".bmad-loop")
    sync(root, cfg)
    assert snapshot(cfg.ledger) == before


def test_a_deferred_run_and_its_retry_add_up(tmp_path):
    root, cfg = project(tmp_path, extra_run="deferred")
    sync(root, cfg)
    story = the_story(cfg)
    assert story["status"] == "accepted" and {x["run"] for x in story["sessions"]} == {"r0", "r1"}


def test_the_next_sync_completes_a_run_in_progress(tmp_path):
    root, cfg = project(tmp_path, finished=False)
    sync(root, cfg)
    assert the_story(cfg)["status"] == "open"
    finish_run(root)
    assert sync(root, cfg)["stories_accepted"] == ["4.2"]


def test_resumed_sessions_sharing_a_transcript_count_it_once(tmp_path):
    root, cfg = project(tmp_path, shared_transcript=True)
    sync(root, cfg)
    usages = [x["usage"] for x in the_story(cfg)["sessions"]]
    assert sum(u["input"] for us in usages for u in us) == 10


def test_a_session_resuming_a_shared_transcript_is_not_counted_twice(tmp_path):
    root, cfg = project(tmp_path)
    shared = root / "t" / "shared.jsonl"
    path = write_transcript(shared, message("m1", 4))
    first = {"task_id": "2-dev-1", "role": "dev", "adapter": "claude", "transcript_path": path}
    second = {**first, "task_id": "2-dev-2"}
    state = {"source": "stories", "spec_folder": "plans/s",
             "tasks": {"2": {"spec_file": STORY, "sessions": [first, second]}}}
    make_run_dir(root, "r1", state, journal(start("2-dev-1", 0), end("2-dev-1", 900)))
    sync(root, cfg)
    write_transcript(shared, message("m1", 4), message("m2", 6))
    make_run_dir(root, "r1", state, journal(start("2-dev-1", 0), end("2-dev-1", 900),
                                           start("2-dev-2", 1000), end("2-dev-2", 1900)))
    sync(root, cfg)
    sessions = the_story(cfg)["sessions"]
    assert len(sessions) == 2
    assert sum(u["input"] for x in sessions for u in x["usage"]) == 10


def test_the_estimate_freezes_when_the_story_is_accepted(tmp_path):
    root, cfg = project(tmp_path)
    sync(root, cfg)
    set_frontmatter(root, estimated_hours=99)
    sync(root, cfg)
    assert the_story(cfg)["metrics"]["estimated_hours"] == 2.0


def test_an_open_story_follows_the_frontmatter_and_keeps_what_it_lost(tmp_path):
    root, cfg = project(tmp_path, finished=False)
    sync(root, cfg)
    set_frontmatter(root, estimated_hours=3.0, bcp={**BCP, "total": 20}, category=None)
    sync(root, cfg)
    metrics = the_story(cfg)["metrics"]
    assert (metrics["estimated_hours"], metrics["bcp_total"], metrics["bcp_at_start"]["total"]) == (3.0, 20, 14)
    assert metrics["category"] == "backend"


def test_the_key_follows_the_epic_while_the_story_is_open(tmp_path):
    root, cfg = project(tmp_path, finished=False)
    (root / STORY).write_text("# no frontmatter yet\n", encoding="utf-8")
    report = sync(root, cfg)
    assert the_story(cfg)["identity"]["key"] == "s--2"
    assert any("frontmatter" in w for w in report["warnings"])
    set_frontmatter(root)
    sync(root, cfg)
    assert the_story(cfg)["identity"]["key"] == "4.2"


def test_a_bcp_block_of_another_schema_is_ignored_and_reported(tmp_path):
    root, cfg = project(tmp_path)
    set_frontmatter(root, bcp={**BCP, "schema_version": "9.9"})
    report = sync(root, cfg)
    assert "bcp_at_start" not in the_story(cfg)["metrics"]
    assert any("schema_version" in w for w in report["warnings"])


def test_dates_in_the_frontmatter_are_stored_as_text(tmp_path):
    root, cfg = project(tmp_path)
    (root / STORY).write_text("---\nepic: 4\ncategory: 2026-12-10\n---\n", encoding="utf-8")
    sync(root, cfg)
    assert the_story(cfg)["metrics"]["category"] == "2026-12-10"


def test_a_sweep_goes_to_unassigned(tmp_path):
    root, cfg = project(tmp_path, extra_run="sweep")
    sync(root, cfg)
    assert [x["run"] for x in load_unassigned(cfg.ledger)] == ["r0"]
    assert load_unassigned(cfg.ledger)[0]["story_key"] == "dw-fix"


def test_a_story_done_without_sessions_is_still_accepted(tmp_path):
    root, cfg = project(tmp_path)
    make_run_dir(root, "r1", {"source": "stories", "spec_folder": "plans/s", "tasks": {}},
                 journal({"ts": 5, "kind": "story-done", "story_key": "2"}))
    assert sync(root, cfg)["stories_accepted"] == ["s--2"]
    assert the_story(cfg)["sessions"] == []


def test_accepting_a_story_with_an_unfinished_session_says_so(tmp_path):
    root, cfg = project(tmp_path)
    make_run_dir(root, "r1", state_for(root, False),
                 journal(start("2-dev-2", 0), {"ts": 5, "kind": "story-done", "story_key": "2"}))
    report = sync(root, cfg)
    assert "4.2: session r1/2-dev-2 has no end; its hours are not counted" in report["warnings"]


def test_a_missing_story_file_is_reported_when_accepting(tmp_path):
    root, cfg = project(tmp_path)
    (root / STORY).unlink()
    assert any("no story file" in w for w in sync(root, cfg)["warnings"])


def test_an_unsafe_story_id_goes_to_unassigned_with_a_warning(tmp_path):
    root, cfg = project(tmp_path)
    state = {"source": "stories", "spec_folder": "plans/s", "tasks": {"a b": {"sessions": [
        {"task_id": "a b-dev-1", "transcript_path": ""}]}}}
    make_run_dir(root, "r2", state, journal(start("a b-dev-1", 0, story_key="a b"), end("a b-dev-1", 60)))
    report = sync(root, cfg)
    assert [x["task"] for x in load_unassigned(cfg.ledger)] == ["a b-dev-1"]
    assert any("unsafe story id" in w for w in report["warnings"])
    assert len(load_all(cfg.ledger)) == 1


def test_sprint_status_mode_uses_the_story_key(tmp_path):
    root, cfg = project(tmp_path)
    shutil.rmtree(root / ".bmad-loop")
    state = {"source": "sprint-status", "tasks": {"4-1-login": {"spec_file": STORY, "sessions": [
        {"task_id": "4-1-login-dev-1", "transcript_path": ""}]}}}
    make_run_dir(root, "r1", state, journal(start("4-1-login-dev-1", 0, story_key="4-1-login"),
                                           end("4-1-login-dev-1", 60),
                                           {"ts": 90, "kind": "story-done", "story_key": "4-1-login"}))
    assert sync(root, cfg)["stories_accepted"] == ["4-1-login"]
    assert (cfg.ledger / "stories" / "4-1-login.yaml").exists()


def test_an_absolute_spec_folder_inside_the_project_is_made_relative(tmp_path):
    root, cfg = project(tmp_path)
    shutil.rmtree(root / ".bmad-loop")
    make_run_dir(root, "r1", state_for(root, False, spec=str(root / "plans" / "s")), run_body(True))
    sync(root, cfg)
    assert the_story(cfg)["identity"]["spec_folder"] == "plans/s"


def test_two_specs_with_one_name_are_never_merged(tmp_path):
    root, cfg = project(tmp_path)
    make_run_dir(root, "r2", state_for(root, False, spec="other/s"), run_body(True))
    report = sync(root, cfg)
    assert report["stories_accepted"] == ["4.2"]
    assert the_story(cfg)["identity"]["spec_folder"] == "plans/s"
    assert {x["run"] for x in the_story(cfg)["sessions"]} == {"r1"}
    assert {x["run"] for x in load_unassigned(cfg.ledger)} == {"r2"}
    clash, = [w for w in report["warnings"] if "other/s" in w]
    assert "plans/s" in clash and "distinct names" in clash
    before = snapshot(cfg.ledger)
    sync(root, cfg)
    assert snapshot(cfg.ledger) == before


def test_a_run_whose_state_was_unreadable_is_read_whole_later(tmp_path):
    root, cfg = project(tmp_path)
    state = root / ".bmad-loop/runs/r1/state.json"
    readable = state.read_text(encoding="utf-8")
    state.write_text("{broken", encoding="utf-8")
    assert sync(root, cfg)["sessions_added"] == 0 and load_all(cfg.ledger) == []
    state.write_text(readable, encoding="utf-8")
    assert sync(root, cfg)["sessions_added"] == 3
    assert the_story(cfg)["identity"]["spec_folder"] == "plans/s" and load_unassigned(cfg.ledger) == []


def test_the_story_file_is_never_written(tmp_path):
    root, cfg = project(tmp_path)
    before = story_bytes(root)
    sync(root, cfg)
    assert story_bytes(root) == before


def test_the_report_carries_runs_counts_and_skipped_lines(tmp_path):
    root, cfg = project(tmp_path)
    (root / "t" / "2-dev-2.jsonl").write_text("{broken\n" + (root / "t" / "2-dev-2.jsonl").read_text())
    report = sync(root, cfg)
    assert (report["runs_read"], report["sessions_added"], report["unassigned"]) == (1, 3, 0)
    assert any("2-dev-2" in w and "unreadable transcript line" in w for w in report["warnings"])


def test_cli_stops_on_a_broken_ledger_file(tmp_path):
    root, cfg = project(tmp_path)
    corrupt(cfg.ledger / "stories" / "s--2.yaml")
    p = run_script(SYNC, "sync", "--project-root", str(root))
    assert p.returncode == 2 and "s--2.yaml" in p.stderr


def test_cli_prints_json_and_honours_the_ledger_dir(tmp_path):
    root, cfg = project(tmp_path)
    out = tmp_path / "elsewhere"
    p = run_script(SYNC, "sync", "--project-root", str(root), "--ledger-dir", str(out), "--json")
    assert p.returncode == 0 and json.loads(p.stdout)["stories_accepted"] == ["4.2"]
    assert (out / "stories" / "s--2.yaml").exists() and not cfg.ledger.exists()


def test_cli_text_summary_lists_warnings(tmp_path):
    root, _ = project(tmp_path)
    (root / STORY).unlink()
    p = run_script(SYNC, "sync", "--project-root", str(root))
    assert p.returncode == 0 and "Warnings" in p.stdout and "no story file" in p.stdout


def test_cli_rejects_a_missing_project_root(tmp_path):
    p = run_script(SYNC, "sync", "--project-root", str(tmp_path / "nope"))
    assert p.returncode == 2 and "nope" in p.stderr


def test_config_defaults_and_toml_override(tmp_path):
    assert resolve(tmp_path).ledger == tmp_path / "_bmad-output" / "pulse"
    install_core_resolver(tmp_path, output_folder="{project-root}/out")
    assert resolve(tmp_path).ledger == tmp_path / "out" / "pulse"


def test_config_reads_pulse_fields_and_paths_from_toml(tmp_path):
    install_core_resolver(tmp_path, output_folder="{project-root}/out")
    with open(tmp_path / "_bmad" / "config.toml", "a", encoding="utf-8") as handle:
        handle.write('[modules.pulse]\npulse_field_category = "area"\n'
                     'pulse_data_folder = "{output_folder}/data"\n')
    cfg = resolve(tmp_path)
    assert cfg.field_category == "area" and cfg.field_estimated_hours == "estimated_hours"
    assert cfg.sprint_status == tmp_path / "out" / "data" / "sprint-status.yaml"
    assert cfg.baseline == tmp_path / "out" / "implementation-artifacts" / "bcp-baseline.yaml"


def test_config_falls_back_to_the_yaml_bridge(tmp_path):
    (tmp_path / "_bmad").mkdir()
    (tmp_path / "_bmad" / "config.yaml").write_text("output_folder: '{project-root}/yy'\n", encoding="utf-8")
    assert resolve(tmp_path).ledger == tmp_path / "yy" / "pulse"


def test_a_failing_core_resolver_is_reported_not_swallowed(tmp_path, capsys):
    broken = tmp_path / "broken.py"
    broken.write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    install_core_resolver(tmp_path, "{project-root}/out", resolver=broken)
    assert resolve(tmp_path).ledger == tmp_path / "_bmad-output" / "pulse"
    assert "resolve_config.py" in capsys.readouterr().err


def test_a_sweep_done_event_accepts_nothing(tmp_path):
    root, cfg = project(tmp_path)
    shutil.rmtree(root / ".bmad-loop")
    done = {"ts": 90, "kind": "story-done", "story_key": "dw-fix"}
    make_run_dir(root, "r0", {"run_type": "sweep", "tasks": {}}, journal(done))
    assert sync(root, cfg)["stories_accepted"] == [] and not (cfg.ledger / "stories").exists()
    make_run_dir(root, "r0", {"run_type": "sweep", "tasks": {}},
                 journal(start("dw-fix-dev-1", 0, story_key="dw-fix"), end("dw-fix-dev-1", 60), done))
    assert sync(root, cfg)["stories_accepted"] == [] and not (cfg.ledger / "stories").exists()


def test_a_damaged_yaml_bridge_is_reported_not_swallowed(tmp_path, capsys):
    (tmp_path / "_bmad").mkdir()
    (tmp_path / "_bmad" / "config.yaml").write_text("output_folder: [unclosed\n", encoding="utf-8")
    assert resolve(tmp_path).ledger == tmp_path / "_bmad-output" / "pulse"
    assert "config.yaml" in capsys.readouterr().err


def test_stories_without_an_epic_are_keyed_by_spec_and_id(tmp_path):
    root, cfg = project(tmp_path)
    shutil.rmtree(root / ".bmad-loop")
    (root / STORY).write_text("---\ncategory: backend\n---\n", encoding="utf-8")
    for run_id, spec in (("r1", "plans/a"), ("r2", "plans/b")):
        make_run_dir(root, run_id, state_for(root, False, spec=spec), run_body(True))
    assert sync(root, cfg)["stories_accepted"] == ["a--2", "b--2"]


# ── the staging ledger the loop hook fills while transcripts still exist ─────


def stage_of(root, cfg):
    stage = root / ".bmad-loop/cache/pulse"
    return stage, cfg._replace(ledger=stage)


def stage_sync(root, cfg):
    stage, stage_cfg = stage_of(root, cfg)
    sync(root, stage_cfg, recalibrate=False)
    return stage


def total_input(story):
    return sum(u["input"] for x in story["sessions"] for u in x["usage"])


def test_a_token_reading_captured_in_the_stage_survives_the_transcript(tmp_path):
    root, cfg = project(tmp_path)
    stage_sync(root, cfg)
    shutil.rmtree(root / "t")
    sync(root, cfg)
    story = the_story(cfg)
    assert {x["tokens_quality"] for x in story["sessions"]} == {"exact"}
    assert total_input(story) == 6


def test_without_a_stage_a_deleted_transcript_is_not_exact(tmp_path):
    root, cfg = project(tmp_path)
    shutil.rmtree(root / "t")
    sync(root, cfg)
    assert "exact" not in {x["tokens_quality"] for x in the_story(cfg)["sessions"]}


def test_a_worse_reading_in_the_stage_never_replaces_a_better_one(tmp_path):
    root, cfg = project(tmp_path)
    shutil.rmtree(root / "t")
    stage_sync(root, cfg)
    state_for(root, False)  # the transcripts come back
    sync(root, cfg)
    assert {x["tokens_quality"] for x in the_story(cfg)["sessions"]} == {"exact"}


def test_hours_and_everything_else_still_come_from_the_run(tmp_path):
    root, cfg = project(tmp_path)
    stage = stage_sync(root, cfg)
    staged = yaml.safe_load((stage / "stories/s--2.yaml").read_text(encoding="utf-8"))
    staged["sessions"][0]["hours"] = 99.0
    (stage / "stories/s--2.yaml").write_text(yaml.safe_dump(staged), encoding="utf-8")
    shutil.rmtree(root / "t")
    sync(root, cfg)
    assert sum(x["hours"] for x in the_story(cfg)["sessions"]) == 0.25 + 0.5 + 0.25


def test_stage_sessions_of_runs_that_no_longer_exist_are_not_imported(tmp_path):
    root, cfg = project(tmp_path)
    stage_sync(root, cfg)
    shutil.rmtree(root / ".bmad-loop/runs")
    report = sync(root, cfg)
    assert load_all(cfg.ledger) == [] and report["sessions_added"] == 0


def test_a_damaged_stage_file_is_a_warning_and_the_sync_succeeds(tmp_path):
    root, cfg = project(tmp_path)
    stage = stage_sync(root, cfg)
    corrupt(stage / "stories" / "s--2.yaml")
    report = sync(root, cfg)
    assert report["stories_accepted"] == ["4.2"]
    assert any("s--2.yaml" in w for w in report["warnings"])


def test_a_damaged_stage_unassigned_file_is_a_warning_too(tmp_path):
    root, cfg = project(tmp_path)
    stage = stage_sync(root, cfg)
    (stage / "unassigned.yaml").write_text("sessions: oops\n", encoding="utf-8")
    report = sync(root, cfg)
    assert report["stories_accepted"] == ["4.2"]
    assert any("unassigned.yaml" in w for w in report["warnings"])


def test_syncing_into_the_stage_does_not_read_it_as_a_stage(tmp_path):
    root, cfg = project(tmp_path)
    stage, stage_cfg = stage_of(root, cfg)
    sync(root, stage_cfg, recalibrate=False)
    shutil.rmtree(root / "t")
    report = sync(root, stage_cfg, recalibrate=False)
    assert report["warnings"] == [] and report["sessions_updated"] == 0


def test_the_stage_does_not_import_the_legacy_section(tmp_path):
    root, cfg = project(tmp_path, legacy_done="4-1-old")
    stage = stage_sync(root, cfg)
    assert not (stage / "stories").exists() or all("old" not in p.name for p in (stage / "stories").iterdir())


def test_a_damaged_file_in_the_stage_is_deleted_with_a_warning_when_syncing_into_it(tmp_path):
    root, cfg = project(tmp_path)
    stage = stage_sync(root, cfg)
    corrupt(stage / "stories" / "s--2.yaml")
    (stage / "unassigned.yaml").write_text("sessions: oops\n", encoding="utf-8")
    report = sync(root, cfg._replace(ledger=stage), recalibrate=False)
    assert sorted(w.rsplit("/", 1)[-1].split(":")[0].split(" ")[-1] for w in report["warnings"]
                  if "deleted" in w) == ["s--2.yaml", "unassigned.yaml"]
    assert yaml.safe_load((stage / "stories/s--2.yaml").read_text(encoding="utf-8"))["sessions"]
    assert not (stage / "unassigned.yaml").exists() or load_unassigned(stage) == []


def test_a_damaged_file_in_the_real_ledger_still_stops_the_sync_and_survives(tmp_path):
    root, cfg = project(tmp_path)
    sync(root, cfg)
    path = cfg.ledger / "stories" / "s--2.yaml"
    corrupt(path)
    with pytest.raises(LedgerError):
        sync(root, cfg)
    assert path.read_text(encoding="utf-8") == "identity: [unclosed\n"


def test_relative_toml_paths_resolve_against_the_project_root(tmp_path, monkeypatch):
    install_core_resolver(tmp_path, output_folder="docs")
    with open(tmp_path / "_bmad" / "config.toml", "a", encoding="utf-8") as handle:
        handle.write('[modules.pulse]\npulse_data_folder = "data"\nbcp_baseline_path = "base/b.yaml"\n')
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    cfg = resolve(tmp_path)
    assert cfg.ledger == tmp_path / "docs" / "pulse"
    assert cfg.sprint_status == tmp_path / "data" / "sprint-status.yaml"
    assert cfg.baseline == tmp_path / "base" / "b.yaml"


def test_relative_yaml_paths_and_a_relative_root_resolve_against_the_project_root(tmp_path, monkeypatch):
    (tmp_path / "_bmad").mkdir()
    (tmp_path / "_bmad" / "config.yaml").write_text(
        "output_folder: docs\npulse:\n  pulse_data_folder: data\nbcp:\n  bcp_baseline_path: base/b.yaml\n",
        encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    cfg = resolve(Path("."))
    assert cfg.ledger.is_absolute() and cfg.ledger == tmp_path.resolve() / "docs" / "pulse"
    assert cfg.sprint_status == tmp_path.resolve() / "data" / "sprint-status.yaml"
    assert cfg.baseline == tmp_path.resolve() / "base" / "b.yaml"


def test_cli_from_another_folder_imports_the_legacy_entries(tmp_path):
    root, _ = project(tmp_path)
    (root / "_bmad").mkdir()
    (root / "_bmad" / "config.yaml").write_text("pulse:\n  pulse_data_folder: data\n", encoding="utf-8")
    write_legacy(resolve(root), {"4-1-old": {"end_ts": "2026-01-01T10:00:00", "actual_hours": 3.0,
                                              "category": "backend", "bcp_total": 8}})
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    proc = subprocess.run([sys.executable, str(SYNC), "sync", "--project-root", "../proj", "--json"],
                          capture_output=True, text=True, cwd=elsewhere)
    assert proc.returncode == 0, proc.stderr
    assert len(json.loads(proc.stdout)["legacy_imported"]) == 1


# ── inside a loop session the sync writes nothing ────────────────────────────


def test_a_sync_inside_a_loop_session_writes_nothing(tmp_path, monkeypatch):
    root, cfg = project(tmp_path, baseline=True, legacy_done="4-1-old")
    before = snapshot(root)
    monkeypatch.setenv("BMAD_LOOP_TASK_ID", "2-dev-2")
    report = sync(root, cfg)
    assert snapshot(root) == before
    assert len(report["warnings"]) == 1 and report["warnings"][0].startswith("skipped: loop session")
    assert not any(v for k, v in report.items() if k != "warnings")
    monkeypatch.delenv("BMAD_LOOP_TASK_ID")
    assert list(sync(root, cfg)) == list(report)


def test_the_hook_still_syncs_into_the_stage_inside_a_loop_session(tmp_path, monkeypatch):
    root, cfg = project(tmp_path)
    monkeypatch.setenv("BMAD_LOOP_TASK_ID", "2-dev-2")
    stage = stage_sync(root, cfg)
    assert (stage / "stories/s--2.yaml").exists()
