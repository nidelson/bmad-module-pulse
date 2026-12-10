"""Tests for reading tokens per model from a session transcript."""

import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/bmad-pulse-dashboard/scripts"
sys.path.insert(0, str(SCRIPTS))

from pulse_usage import read_usage  # noqa: E402

USAGE = dict(input_tokens=10, output_tokens=5, cache_read_input_tokens=100,
             cache_creation_input_tokens=7,
             cache_creation={"ephemeral_5m_input_tokens": 3, "ephemeral_1h_input_tokens": 4})
EXPECTED = {"model": "claude-x", "input": 10, "output": 5, "cache_read": 100,
            "cache_write_5m": 3, "cache_write_1h": 4}
LOOP = {"input_tokens": 1, "output_tokens": 2, "cache_read_tokens": 3, "cache_creation_tokens": 4}


def write(folder, lines, name="t.jsonl", tail=""):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    body = "".join(json.dumps(line) + "\n" for line in lines)
    path.write_text(body + tail, encoding="utf-8")
    return str(path)


def assistant(message_id, model, **usage):
    message = {"model": model, "usage": usage}
    if message_id is not None:
        message["id"] = message_id
    return {"type": "assistant", "message": message}


def count(i, c, o):
    return {"payload": {"type": "token_count", "info": {"total_token_usage": {
        "input_tokens": i, "cached_input_tokens": c, "cache_write_input_tokens": 0,
        "output_tokens": o}}}}


def codex(tmp_path, name="rollout.jsonl"):
    return write(tmp_path / ".codex" / "sessions", [
        {"type": "turn_context", "payload": {"model": "gpt-x"}}, count(50, 40, 2), count(100, 90, 7)],
        name=name)


def test_a_message_on_three_lines_counts_once(tmp_path):
    r = read_usage(write(tmp_path, [assistant("m1", "claude-x", **USAGE)] * 3), None)
    assert (r.usage, r.quality) == ([EXPECTED], "exact")


def test_growing_output_keeps_the_highest_value(tmp_path):
    lines = [assistant("m1", "claude-x", **{**USAGE, "output_tokens": n}) for n in (2, 9, 5)]
    assert read_usage(write(tmp_path, lines), None).usage[0]["output"] == 9


def test_messages_already_counted_are_left_out(tmp_path):
    t = write(tmp_path, [assistant("m1", "claude-x", **USAGE)])
    assert read_usage(t, None, seen=frozenset({"m1"})).usage == []


def test_message_ids_include_seen_ones(tmp_path):
    t = write(tmp_path, [assistant("m1", "claude-x", **USAGE), assistant("m2", "claude-x", **USAGE)])
    r = read_usage(t, None, seen=frozenset({"m1"}))
    assert r.message_ids == frozenset({"m1", "m2"})
    assert r.usage[0]["input"] == 10


def test_all_seen_is_exact_and_empty_even_with_loop_usage(tmp_path):
    t = write(tmp_path, [assistant("m1", "claude-x", **USAGE)])
    r = read_usage(t, LOOP, seen=frozenset({"m1"}))
    assert (r.usage, r.quality) == ([], "exact")


def test_subagents_are_included_by_model(tmp_path):
    t = write(tmp_path, [assistant("m1", "claude-x", **USAGE)], name="sess.jsonl")
    write(tmp_path / "sess" / "subagents", [assistant("m2", "claude-y", **USAGE)])
    assert [u["model"] for u in read_usage(t, None).usage] == ["claude-x", "claude-y"]


def test_cache_without_a_duration_split_is_5m(tmp_path):
    flat = {k: v for k, v in USAGE.items() if k != "cache_creation"}
    u = read_usage(write(tmp_path, [assistant("m1", "claude-x", **flat)]), None).usage[0]
    assert (u["cache_write_5m"], u["cache_write_1h"]) == (7, 0)


def test_synthetic_messages_are_not_spend(tmp_path):
    t = write(tmp_path, [assistant("m1", "<synthetic>", **USAGE), assistant("m2", "claude-x", **USAGE)])
    assert [u["model"] for u in read_usage(t, None).usage] == ["claude-x"]


def test_broken_line_is_skipped_and_counted(tmp_path):
    t = write(tmp_path, [assistant("m1", "claude-x", **USAGE)], tail='{"type": "assis')
    r = read_usage(t, None)
    assert (r.usage, r.skipped_lines) == ([EXPECTED], 1)


def test_json_that_is_not_an_object_does_not_crash(tmp_path):
    t = write(tmp_path, [[1, 2], "text", 3, assistant("m1", "claude-x", **USAGE)])
    r = read_usage(t, None)
    assert (r.usage, r.skipped_lines) == ([EXPECTED], 3)


def test_message_without_an_id_counts_once_per_line(tmp_path):
    t = write(tmp_path, [assistant(None, "claude-x", **USAGE)] * 2)
    r = read_usage(t, None)
    assert r.usage[0]["input"] == 20
    assert len(r.message_ids) == 2


def test_non_utf8_bytes_do_not_crash(tmp_path):
    path = Path(write(tmp_path, [assistant("m1", "claude-x", **USAGE)]))
    path.write_bytes(path.read_bytes() + b'\xff\xfe{"x": 1}\n')
    assert read_usage(str(path), None).usage == [EXPECTED]


def test_codex_total_is_cumulative_and_input_includes_cache(tmp_path):
    assert read_usage(codex(tmp_path), None).usage == [{"model": "gpt-x", "input": 10, "output": 7,
        "cache_read": 90, "cache_write_5m": 0, "cache_write_1h": 0}]


def test_a_second_session_sharing_a_codex_transcript_gets_nothing(tmp_path):
    t = codex(tmp_path)
    first = read_usage(t, None)
    second = read_usage(t, None, seen=first.message_ids)
    assert first.message_ids == frozenset({t})
    assert (second.usage, second.quality) == ([], "exact")


def test_an_unreadable_subagent_file_discards_the_reading(tmp_path):
    t = write(tmp_path, [assistant("m1", "claude-x", **USAGE)], name="sess.jsonl")
    (tmp_path / "sess" / "subagents" / "x.jsonl").mkdir(parents=True)
    r = read_usage(t, None)
    assert (r.usage, r.quality, r.message_ids, r.skipped_lines) == ([], "unknown", frozenset(), 1)
    assert read_usage(t, LOOP).quality == "inflated"


def test_without_transcript_the_loop_total_is_marked_inflated(tmp_path):
    r = read_usage(str(tmp_path / "gone.jsonl"), LOOP)
    assert r.quality == "inflated"
    assert r.usage == [{"model": "unknown", "input": 1, "output": 2, "cache_read": 3,
                        "cache_write_5m": 4, "cache_write_1h": 0}]


def test_with_nothing_to_read_tokens_are_unknown():
    r = read_usage("", None)
    assert (r.usage, r.quality) == ([], "unknown")
