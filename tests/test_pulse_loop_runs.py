"""Tests for reading sessions from live and archived bmad-loop runs."""

import io
import json
import sys
import tarfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/bmad-pulse-dashboard/scripts"
sys.path.insert(0, str(SCRIPTS))

from pulse_loop_runs import read_run, read_runs  # noqa: E402


def journal(*events):
    return "\n".join(json.dumps(e) for e in events)


def start(task, ts, role="dev", **extra):
    return {"ts": ts, "kind": "session-start", "task_id": task, "role": role, **extra}


def end(task, ts, status="ok"):
    return {"ts": ts, "kind": "session-end", "task_id": task, "status": status}


def session(task_id, role, plan_halt=False):
    return {"task_id": task_id, "role": role, "adapter": "claude",
            "transcript_path": f"/t/{task_id}.jsonl", "usage": {"input_tokens": 1},
            "result_json": {"plan_halt": plan_halt}}


STATE = {
    "source": "stories", "spec_folder": "plans/s", "run_type": "stories",
    "tasks": {"2": {
        "spec_file": "plans/s/stories/2-x.md", "worktree_path": "/wt/2",
        "sessions": [session("2-dev-1", "dev", True), session("2-dev-2", "dev"),
                     session("2-review-1", "review")],
    }},
}


def make_run_dir(root, run_id, state=STATE, body=""):
    folder = root / ".bmad-loop/runs" / run_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "journal.jsonl").write_text(body, encoding="utf-8")
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def make_archive(root, run_id, prefix="", reverse=False, body=""):
    folder = root / ".bmad-loop/archive"
    folder.mkdir(parents=True, exist_ok=True)
    members = [("journal.jsonl", body.encode()), ("state.json", json.dumps(STATE).encode()),
               ("worktrees/big", b"x" * 1000)]
    with tarfile.open(folder / f"{run_id}.tar.gz", "w:gz") as tar:
        for name, data in (reversed(members) if reverse else members):
            info = tarfile.TarInfo(f"{prefix}{run_id}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def test_hours_exclude_the_wait_between_sessions():
    run = read_run("r1", journal(start("2-dev-1", 0), end("2-dev-1", 900),
                                 start("2-dev-2", 9000), end("2-dev-2", 11700)), STATE)
    assert [(x.phase, x.hours) for x in run.sessions] == [("upstream", 0.25), ("downstream", 0.75)]


def test_a_run_in_progress_has_no_hours_and_is_not_done():
    run = read_run("r1", journal(start("2-dev-2", 0)) + '\n{"ts": 1, "ki', STATE)
    assert run.sessions[0].hours is None and run.done == {}
    assert "1 unreadable journal line" in run.warnings[0]


def test_failed_attempts_are_kept():
    run = read_run("r1", journal(start("2-dev-2", 0), end("2-dev-2", 3600, status="timeout")), STATE)
    assert run.sessions[0].hours == 1.0


def test_old_journal_gets_the_key_from_the_task_id():
    run = read_run("r1", journal({"ts": 0, "kind": "session-start", "task_id": "4-1-login-dev-3", "role": "dev"}),
                   {"source": "sprint-status", "tasks": {}})
    assert (run.sessions[0].story_key, run.sessions[0].is_story) == ("4-1-login", True)


def test_a_sweep_is_not_a_story():
    run = read_run("r1", journal(start("dw-fix-dev-1", 0, story_key="dw-fix")),
                   {"run_type": "sweep", "tasks": {}})
    assert run.sessions[0].is_story is False


def test_spec_file_is_looked_up_in_the_worktree_first():
    assert read_run("r1", "", STATE).spec_files["2"] == ("/wt/2/plans/s/stories/2-x.md", "plans/s/stories/2-x.md")


def test_absolute_spec_file_is_the_only_candidate():
    state = {"tasks": {"2": {"spec_file": "/abs/2.md", "worktree_path": "/wt/2"}}}
    assert read_run("r1", "", state).spec_files == {"2": ("/abs/2.md",)}


def test_task_without_spec_file_has_no_entry():
    assert read_run("r1", "", {"tasks": {"2": {"worktree_path": "/wt"}}}).spec_files == {}


def test_a_relaunched_task_is_one_session():
    body = journal(start("2-dev-2", 0), end("2-dev-2", 3600),
                   start("2-dev-2", 7200), start("2-dev-2", 7300), end("2-dev-2", 10900))
    run = read_run("r1", body, STATE)
    assert len(run.sessions) == 1
    assert run.sessions[0].hours == 2.0
    assert run.sessions[0].started_at == "1970-01-01T00:00:00+00:00"


def test_a_start_still_open_at_the_end_makes_hours_none():
    body = journal(start("2-dev-2", 0), end("2-dev-2", 3600), start("2-dev-2", 7200))
    assert read_run("r1", body, STATE).sessions[0].hours is None


def test_times_are_utc_and_story_done_is_recorded():
    run = read_run("r1", journal(start("2-dev-2", 86400), {"ts": 90000, "kind": "story-done", "story_key": "2"}), STATE)
    assert run.sessions[0].started_at == "1970-01-02T00:00:00+00:00"
    assert run.done == {"2": "1970-01-02T01:00:00+00:00"}


def test_session_fields_come_from_the_journal_then_the_state():
    run = read_run("r1", journal(start("2-dev-2", 0, adapter="codex")), STATE)
    s = run.sessions[0]
    assert (s.adapter, s.role, s.story_key, s.transcript) == ("codex", "dev", "2", "/t/2-dev-2.jsonl")
    assert s.loop_usage == {"input_tokens": 1}


def test_a_session_only_in_state_is_ignored_and_order_is_journal_order():
    run = read_run("r1", journal(start("2-review-1", 0), start("2-dev-2", 5)), STATE)
    assert [s.task for s in run.sessions] == ["2-review-1", "2-dev-2"]


def test_usage_that_is_not_a_mapping_is_none():
    state = {"tasks": {"2": {"sessions": [{"task_id": "2-dev-1", "usage": "x"}]}}}
    assert read_run("r1", journal(start("2-dev-1", 0)), state).sessions[0].loop_usage is None


def test_malformed_state_does_not_crash():
    for tasks in (None, [], "x", {"2": None}, {"2": {"sessions": None}}, {"2": {"sessions": "x"}},
                  {"2": {"sessions": [7, {"task_id": "2-dev-1", "result_json": "x"}]}}):
        run = read_run("r1", journal(start("2-dev-1", 0)), {"tasks": tasks})
        assert len(run.sessions) == 1


def test_journal_lines_that_are_not_events_are_counted():
    body = journal(start("2-dev-1", 0)) + '\n[1]\n{"kind": "session-start"}\n'
    run = read_run("r1", body, STATE)
    assert len(run.sessions) == 1
    assert run.warnings == ("r1: 2 unreadable journal lines",)


def test_archived_run_is_read_without_unpacking_the_worktree(tmp_path):
    make_archive(tmp_path, "r0"); make_run_dir(tmp_path, "r1")
    assert [r.id for r in read_runs(tmp_path)] == ["r1", "r0"]


def test_archive_with_dot_prefix_and_reversed_order(tmp_path):
    make_archive(tmp_path, "r0", prefix="./", reverse=True, body=journal(start("2-dev-2", 0)))
    run = list(read_runs(tmp_path))[0]
    assert (run.id, len(run.sessions), run.warnings) == ("r0", 1, ())


def test_a_corrupt_archive_is_reported_and_others_survive(tmp_path):
    make_run_dir(tmp_path, "r1")
    (tmp_path / ".bmad-loop/archive").mkdir(parents=True)
    (tmp_path / ".bmad-loop/archive/bad.tar.gz").write_bytes(b"not a tar")
    runs = list(read_runs(tmp_path))
    assert [r.id for r in runs] == ["r1", "bad"]
    assert "bad: unreadable archive" in runs[1].warnings[0]


def test_a_run_directory_wins_over_its_archive(tmp_path):
    make_archive(tmp_path, "r1"); make_run_dir(tmp_path, "r1")
    assert [r.id for r in read_runs(tmp_path)] == ["r1"]


def test_a_run_without_state_is_reported(tmp_path):
    (tmp_path / ".bmad-loop/runs/r9").mkdir(parents=True)
    assert list(read_runs(tmp_path))[0].warnings == ("r9: no readable state.json",)


def test_non_object_state_and_missing_journal_are_reported(tmp_path):
    folder = tmp_path / ".bmad-loop/runs/r8"
    folder.mkdir(parents=True)
    (folder / "state.json").write_text("[1]", encoding="utf-8")
    assert list(read_runs(tmp_path))[0].warnings == ("r8: no readable state.json",)
    (folder / "state.json").write_text("{}", encoding="utf-8")
    assert list(read_runs(tmp_path))[0].warnings == ("r8: no readable journal.jsonl",)


def test_no_loop_folder_yields_nothing(tmp_path):
    assert list(read_runs(tmp_path)) == []


def test_deeply_nested_json_is_unreadable_not_fatal(tmp_path):
    deep = "[" * 200000
    run = read_run("r", deep + "\n" + journal(start("2-dev-1", 0)), {})
    assert len(run.sessions) == 1 and "1 unreadable journal line" in run.warnings[0]
    folder = tmp_path / ".bmad-loop/runs/rd"
    folder.mkdir(parents=True)
    (folder / "journal.jsonl").write_text("", encoding="utf-8")
    (folder / "state.json").write_text(deep, encoding="utf-8")
    assert list(read_runs(tmp_path))[0].warnings == ("rd: no readable state.json",)


def test_pending_task_without_sessions_is_not_warned():
    for task in ({}, {"sessions": None}, {"spec_file": "a.md"}):
        assert read_run("r", "", {"tasks": {"2": task}}).warnings == ()
    assert read_run("r", "", {"tasks": {"2": {"sessions": "x"}}}).warnings != ()


def test_a_task_that_is_not_an_object_is_warned():
    for task in ("x", 5, [], None):
        run = read_run("r", "", {"tasks": {"2": task}})
        assert run.warnings == ("r: task 2 is not an object",)
