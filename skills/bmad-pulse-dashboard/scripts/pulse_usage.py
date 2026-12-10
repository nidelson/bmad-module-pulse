#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Tokens per model from one session transcript, counting each API message once.

Reads Claude Code and Codex JSONL transcripts line by line. The caller passes
`seen`, the message ids already counted in the same run, so a message that is
echoed into several sessions is never charged twice.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator, NamedTuple, Optional

FIELDS = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")
SYNTHETIC_MODEL = "<synthetic>"


class Reading(NamedTuple):
    usage: list
    quality: str  # exact | inflated | unknown
    message_ids: frozenset
    skipped_lines: int


def _int(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _json_lines(path: Path) -> Iterator[tuple]:
    """Yield (line_no, object or None). None marks a line that is not a JSON object."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    yield number, None
                    continue
                yield number, obj if isinstance(obj, dict) else None
    except FileNotFoundError:
        return  # a vanished transcript is normal; any other OSError propagates


def _claude_fields(usage: dict) -> dict:
    split = usage.get("cache_creation")
    if isinstance(split, dict):
        write_5m = _int(split.get("ephemeral_5m_input_tokens"))
        write_1h = _int(split.get("ephemeral_1h_input_tokens"))
    else:
        write_5m, write_1h = _int(usage.get("cache_creation_input_tokens")), 0
    return {
        "input": _int(usage.get("input_tokens")),
        "output": _int(usage.get("output_tokens")),
        "cache_read": _int(usage.get("cache_read_input_tokens")),
        "cache_write_5m": write_5m,
        "cache_write_1h": write_1h,
    }


def _read_claude_file(path: Path, messages: dict) -> int:
    """Fold one transcript into `messages` (id -> record, highest value per field)."""
    skipped = 0
    for number, obj in _json_lines(path):
        if obj is None:
            skipped += 1
            continue
        message = obj.get("message")
        usage = message.get("usage") if isinstance(message, dict) else None
        if not isinstance(usage, dict):
            continue
        message_id = message.get("id")
        if not isinstance(message_id, str) or not message_id:
            message_id = f"{path}:{number}"  # no id: unique to this line
        fields = _claude_fields(usage)
        previous = messages.get(message_id)
        if previous:
            fields = {k: max(fields[k], previous[k]) for k in FIELDS}
        model = message.get("model")
        messages[message_id] = {
            **fields,
            "model": model if isinstance(model, str) and model else "unknown",
        }
    return skipped


def _read_claude(transcript: Path) -> tuple:
    messages: dict = {}
    skipped = _read_claude_file(transcript, messages)
    subagents = transcript.with_suffix("") / "subagents"
    if subagents.is_dir():
        for sub in sorted(subagents.glob("*.jsonl")):
            skipped += _read_claude_file(sub, messages)
    return messages, skipped


def _read_codex(transcript: Path) -> tuple:
    """Codex totals are cumulative and carry no id: the path is the message id."""
    model, total, skipped = "unknown", None, 0
    for _, obj in _json_lines(transcript):
        if obj is None:
            skipped += 1
            continue
        payload = obj.get("payload")
        if not isinstance(payload, dict):
            continue
        if obj.get("type") == "turn_context" and isinstance(payload.get("model"), str):
            model = payload["model"]
        info = payload.get("info")
        if payload.get("type") == "token_count" and isinstance(info, dict):
            if isinstance(info.get("total_token_usage"), dict):
                total = (model, info["total_token_usage"])
    if total is None:
        return {}, skipped
    model, usage = total
    cached = _int(usage.get("cached_input_tokens"))
    record = {
        "model": model,
        "input": max(_int(usage.get("input_tokens")) - cached, 0),
        "output": _int(usage.get("output_tokens")),
        "cache_read": cached,
        "cache_write_5m": _int(usage.get("cache_write_input_tokens")),
        "cache_write_1h": 0,
    }
    return {str(transcript): record}, skipped


def _aggregate(messages: dict, seen: frozenset) -> list:
    by_model: dict = {}
    for message_id, record in messages.items():
        if message_id in seen or record["model"] == SYNTHETIC_MODEL:
            continue
        row = by_model.setdefault(record["model"], {"model": record["model"], **dict.fromkeys(FIELDS, 0)})
        for key in FIELDS:
            row[key] += record[key]
    return [by_model[model] for model in sorted(by_model)]


def _loop_total(loop_usage: dict) -> list:
    return [{
        "model": "unknown",
        "input": _int(loop_usage.get("input_tokens")),
        "output": _int(loop_usage.get("output_tokens")),
        "cache_read": _int(loop_usage.get("cache_read_tokens")),
        "cache_write_5m": _int(loop_usage.get("cache_creation_tokens")),
        "cache_write_1h": 0,
    }]


def read_usage(transcript: str, loop_usage: Optional[dict], seen: frozenset = frozenset()) -> Reading:
    """Tokens per model for one session; `seen` ids are left out of `usage` only."""
    messages: dict = {}
    skipped = 0
    if transcript:
        path = Path(transcript)
        reader = _read_codex if "/.codex/" in path.as_posix() else _read_claude
        try:
            messages, skipped = reader(path)
        except OSError:
            # Unreadable, not missing: what was read is untrustworthy. Discard
            # it and count the failure so the sync retries this session.
            messages, skipped = {}, 1
    if messages:
        return Reading(_aggregate(messages, seen), "exact", frozenset(messages), skipped)
    if loop_usage:
        return Reading(_loop_total(loop_usage), "inflated", frozenset(), skipped)
    return Reading([], "unknown", frozenset(), skipped)
