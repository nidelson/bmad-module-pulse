#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"  # for BMAD's resolve_config.py; the code itself runs on 3.9 (plain `python3` fallback)
# dependencies = ["pyyaml>=6.0"]
# ///
"""`post_commit` hook of the PULSE plugin: stage the loop's token readings.

Runs the dashboard's `pulse_sync.py` into `<root>/.bmad-loop/cache/pulse`, a
folder `bmad-loop init` git-ignores. Transcripts are deleted after some weeks;
this captures exact token counts while they still exist, and the next normal
sync (the dashboard's) takes them from there. Nothing is written in the main
checkout: a dirty tree makes `bmad-loop` refuse to start and skip its sweep.

The root comes from BMAD_LOOP_RUN_DIR (`<root>/.bmad-loop/runs/<id>`). The hook
ignores BMAD_LOOP_REPO_ROOT, which is the worktree, and the worktree's cwd.

Every problem goes to stderr and the hook exits 0: a missing measurement must
not fail a build, and the next sync recovers it. The sync is cut off after
SYNC_TIMEOUT_SEC; if `uv` itself is slow, the loop kills the hook at its
`timeout_sec` and carries on without failing the run.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SYNC_TIMEOUT_SEC = 60  # well below `timeout_sec` in plugin.toml: `uv` start-up comes on top
SKILL = "bmad-pulse-dashboard"


def _say(message: str) -> int:
    print(f"pulse: {message}", file=sys.stderr)
    return 0


def _project_root(run_dir: str):
    path = Path(run_dir)
    if len(path.parents) < 3 or path.parent.name != "runs" or path.parents[1].name != ".bmad-loop":
        return None
    return path.parents[2]


def _find_sync(root: Path):
    found = sorted(root.glob(f".*/skills/{SKILL}/scripts/pulse_sync.py"))
    return found[0] if found else None


def main() -> int:
    run_dir = os.environ.get("BMAD_LOOP_RUN_DIR", "")
    root = _project_root(run_dir) if run_dir else None
    if root is None:
        return _say(f"BMAD_LOOP_RUN_DIR is not <root>/.bmad-loop/runs/<id> ({run_dir!r}); nothing staged")
    script = _find_sync(root)
    if script is None:
        return _say(f"{SKILL} not found under {root}/.*/skills; nothing staged")
    cmd = [sys.executable, str(script), "sync", "--project-root", str(root),
           "--ledger-dir", str(root / ".bmad-loop/cache/pulse"), "--no-recalibrate"]
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=SYNC_TIMEOUT_SEC)
    except subprocess.TimeoutExpired:
        return _say(f"sync took more than {SYNC_TIMEOUT_SEC}s; nothing staged this time")
    except OSError as exc:
        return _say(f"could not start the sync: {exc}")
    if proc.returncode != 0:
        return _say(f"sync failed (exit {proc.returncode}): {proc.stderr.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
