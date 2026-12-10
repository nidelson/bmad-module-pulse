"""Synthetic bmad-loop runs shared by the ledger tests."""

import json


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


def write_legacy(cfg, entries, raw=None):
    """Write the old `pulse_metrics` section of sprint-status.yaml (or `raw` text instead)."""
    import yaml
    cfg.sprint_status.parent.mkdir(parents=True, exist_ok=True)
    text = raw if raw is not None else yaml.safe_dump({"pulse_metrics": entries}, sort_keys=False)
    cfg.sprint_status.write_text(text, encoding="utf-8")


def write_baseline(cfg):
    import yaml
    cfg.baseline.parent.mkdir(parents=True, exist_ok=True)
    cfg.baseline.write_text(yaml.safe_dump({"config_snapshot": {"seed": 5.0, "min_samples": 5,
                                                                "rolling_window": 10},
                                            "categories": {}}), encoding="utf-8")


def baseline_ids(cfg):
    import yaml
    data = yaml.safe_load(cfg.baseline.read_text(encoding="utf-8"))
    return sorted(s["id"] for c in data["categories"].values() for s in c["samples"])
