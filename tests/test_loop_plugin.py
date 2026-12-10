"""The loop plugin keeps PULSE's ledger current after review, and loads at all.

WHY THIS FILE EXISTS. `track-done` used to hang off the `on_complete` of
`bmad-build-auto`, which fires at the end of the DEV session. Under `bmad-loop`
the review runs after that, as independent orchestrator sessions, so the
measurement closed before review had started: one real story recorded 1.05h
against a 3.05h span and `first_pass: true` on a story that took three review
cycles. Under-measured by 2.9x.

The plugin now syncs the loop's own runs instead of closing a story by hand, and
it writes into a git-ignored staging ledger: a hook that left files in the main
checkout would make `bmad-loop` refuse the next run (a tree that is not clean)
and skip its automatic sweep and retrospective.

The tests pin the boundary itself, not prose: `post_commit` for the hook, never
`pre_story`, and never the dev-session hook. They assert structure and
behaviour instead of wording.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

from .test_pulse_sync import project

REPO_ROOT = Path(__file__).parents[1]
PLUGIN_DIR = REPO_ROOT / "skills/bmad-pulse-setup/assets/loop-plugin"
MANIFEST = PLUGIN_DIR / "plugin.toml"
SCRIPT = PLUGIN_DIR / "sync-ledger.py"
DASHBOARD = REPO_ROOT / "skills/bmad-pulse-dashboard"
SETUP = (REPO_ROOT / "skills/bmad-pulse-setup/SKILL.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def manifest() -> dict:
    return tomllib.loads(MANIFEST.read_text(encoding="utf-8"))


# ── the seam: post_commit — after review, before the worktree is destroyed ───


def test_the_hook_is_post_commit(manifest: dict):
    """`post_commit` is emitted from `_finalize` on the line right after the
    journal records `story-done` (`engine.py`), and it is reached only through
    `_review_and_commit` — so review has run and every field this plugin needs
    is already on disk.

    It replaced `post_story`, which is emitted later and is structurally unable
    to run: the loop launches a declarative hook with
    `cwd = ctx.worktree or ctx.repo_root` (`plugins/bus.py`), and by `post_story`
    the worktree has been deleted by `unit-merged`, so `subprocess.run` dies with
    ENOENT before the command's first byte. Measured on one real run:

        23:18:53  review-result
        23:19:15  story-done       <- post_commit fires here, worktree alive
        23:19:15  unit-merged      <- worktree removed
        23:19:36  plugin-hook-error   "[Errno 2] ... /worktrees/<key>"

    The run still reported `1 done`. Reported upstream as bmad-loop#779; this
    hook does not wait for that fix, because `post_commit` is a correct seam on
    its own terms — it is simply earlier than the destruction.
    """
    assert list(manifest["hooks"]) == ["post_commit"]


def test_the_plugin_never_binds_a_stage_that_precedes_review(manifest: dict):
    """The bug the first version of this plugin fixed was a hook that closed the
    measurement before review had run; staging mid-flight readings would repeat it. `post_dev_phase` and
    `post_review_result` both fire
    while the story can still take another review cycle — binding either would
    stage readings of a story that can still change."""
    for stage in ("post_dev_phase", "post_review_result", "pre_commit"):
        assert stage not in manifest["hooks"], (
            f"{stage} can fire before the story is final — token readings "
            "would be captured mid-flight"
        )


def test_the_plugin_never_binds_post_story(manifest: dict):
    """Regression pin for bmad-loop#779. `post_story` reads as the natural seam
    and is what this plugin used to declare; the worktree is gone by then."""
    assert "post_story" not in manifest["hooks"]


def test_the_plugin_never_claims_pre_story(manifest: dict):
    """`pre_story` fires before everything, including the planning leg of a
    `spec_checkpoint` run. Anchoring track-start there would fold the human
    approval wait — minutes, or a weekend — into the measured hours: a
    mis-measurement at the other end of the story."""
    assert "pre_story" not in manifest["hooks"]
    assert "pre_dev_phase" not in manifest["hooks"]
    assert "post_dev_phase" not in manifest["hooks"]


def test_hook_does_not_block_the_run(manifest: dict):
    """A missing reading is a gap in the stage that the next sync recovers; a failed build is a gap
    in the product. An observability hook never gets to cause the second."""
    h = manifest["hooks"]["post_commit"]
    assert h.get("blocking", False) is False
    assert h.get("fail_closed", False) is False


def test_command_is_deterministic_not_an_agent(manifest: dict):
    """No `claude -p`. An agent session costs tokens, needs auth, and can
    paraphrase a file into a wrong number. During the work that produced this
    plugin an expiring OAuth session killed four separate processes, each with
    a silent 73-byte stderr — a measurement that fails that way is missing
    exactly when the run was long enough to matter."""
    cmd = manifest["hooks"]["post_commit"]["cmd"]
    assert "claude" not in cmd
    assert "sync-ledger.py" in cmd
    assert "{scripts}" in cmd, "must use the loop's own placeholder for its dir"


# ── it actually loads: a plugin that does not is silent ──────────────────────


def test_manifest_parses_with_the_loops_own_loader(tmp_path: Path):
    """The registry rejects a bad plugin by DISABLING it and journalling —
    "the run survives". No console error, no `plugin-loaded` event, and the
    story ships unmeasured. A spike lost a whole run's measurement to exactly
    this before anyone noticed, so the load is asserted rather than assumed.

    Skipped when `bmad-loop` is not installed: this repo does not depend on it,
    and a skip is honest where a pass would not be.
    """
    loader = pytest.importorskip(
        "bmad_loop.plugins", reason="bmad-loop not installed in this environment"
    )
    dest = tmp_path / ".bmad-loop" / "plugins" / "pulse"
    dest.mkdir(parents=True)
    for f in PLUGIN_DIR.iterdir():
        if f.is_file():
            (dest / f.name).write_bytes(f.read_bytes())

    found = loader.load_plugins(tmp_path)
    assert "pulse" in found, "the loop's loader did not discover the plugin"
    p = found["pulse"]
    assert [h.stage for h in p.hooks] == ["post_commit"]
    assert p.render(p.hooks[0].cmd).endswith("sync-ledger.py")


def test_manifest_declares_api_version(manifest: dict):
    """Required by the loader, and version-checked against the build. A
    third-party plugin on an unsupported api_version is SKIPPED silently."""
    assert manifest["plugin"]["api_version"] == 1


def test_the_manifest_is_the_second_generation_of_the_plugin(manifest: dict):
    assert manifest["plugin"]["version"] == "2.0.0"


def test_the_retired_script_is_gone_from_both_places():
    for folder in ("assets/loop-plugin", "scripts"):
        assert not (REPO_ROOT / "skills/bmad-pulse-setup" / folder / "track-done-from-journal.py").exists()


def load_hook_module():
    spec = importlib.util.spec_from_file_location("sync_ledger", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_sync_that_outlasts_the_limit_is_reported_and_does_not_fail_the_run(tmp_path, monkeypatch, capsys):
    root = installed_project(tmp_path)
    stub = root / ".claude/skills/bmad-pulse-dashboard/scripts/pulse_sync.py"
    stub.write_text("import time\ntime.sleep(30)\n")
    module = load_hook_module()
    monkeypatch.setattr(module, "SYNC_TIMEOUT_SEC", 1)
    monkeypatch.setenv("BMAD_LOOP_RUN_DIR", str(root / ".bmad-loop/runs/r1"))
    assert module.main() == 0
    assert "took more than 1s" in capsys.readouterr().err


def test_the_hook_outlasts_neither_its_timeout_nor_the_main_checkout(manifest: dict):
    module = load_hook_module()
    assert module.SYNC_TIMEOUT_SEC < manifest["hooks"]["post_commit"]["timeout_sec"]


def test_the_script_never_resolves_paths_relative_to_the_worktree():
    """`bmad-loop` runs a declarative hook with `cwd = ctx.worktree or
    ctx.repo_root`, and the worktree is deleted before `post_story`. The root
    comes from `BMAD_LOOP_RUN_DIR`, which lives in the main checkout."""
    src = SCRIPT.read_text(encoding="utf-8")
    assert "BMAD_LOOP_WORKTREE" not in src


# ── behaviour: the hook syncs into the staging ledger ────────────────────────


def installed_project(tmp_path: Path, skills_dir: str = ".claude/skills") -> Path:
    root, _ = project(tmp_path)
    install_skill(root, skills_dir)
    return root


def install_skill(root: Path, skills_dir: str) -> Path:
    dest = root / skills_dir / "bmad-pulse-dashboard"
    shutil.copytree(DASHBOARD, dest, ignore=shutil.ignore_patterns("__pycache__"))
    return dest


def run_hook(root: Path, cwd: Path | None = None, run_dir: Path | None = None, repo: Path | None = None):
    """Drives the script as the loop does: cwd and REPO_ROOT are the worktree."""
    where = cwd or root
    env = {
        "PATH": os.environ["PATH"],
        "BMAD_LOOP_RUN_DIR": str(run_dir if run_dir is not None else root / ".bmad-loop/runs/r1"),
        "BMAD_LOOP_REPO_ROOT": str(repo or where),
    }
    return subprocess.run([sys.executable, str(SCRIPT)], cwd=where, env=env,
                          capture_output=True, text=True, timeout=120)


def test_the_hook_stages_the_ledger_and_leaves_the_checkouts_alone(tmp_path: Path):  # issue #129
    root = installed_project(tmp_path)
    worktree = root / ".bmad-loop/runs/r1/worktrees/2"
    worktree.mkdir(parents=True)
    p = run_hook(root, cwd=worktree)
    assert p.returncode == 0, p.stderr
    assert (root / ".bmad-loop/cache/pulse/stories/s--2.yaml").exists()
    assert not (root / "_bmad-output").exists()
    assert list(worktree.iterdir()) == []


@pytest.mark.parametrize("skills_dir", [".claude/skills", ".agents/skills"])
def test_the_hook_finds_the_skill_in_any_agent_folder(tmp_path: Path, skills_dir: str):
    root = installed_project(tmp_path, skills_dir)
    assert run_hook(root).returncode == 0
    assert (root / ".bmad-loop/cache/pulse/stories/s--2.yaml").exists()


def test_with_several_installed_copies_the_first_in_sorted_order_runs(tmp_path: Path):
    root = installed_project(tmp_path)
    stub = install_skill(root, ".agents/skills") / "scripts/pulse_sync.py"
    stub.write_text("import pathlib, sys\npathlib.Path(sys.argv[sys.argv.index('--project-root') + 1], 'ran').write_text('x')\n")
    assert run_hook(root).returncode == 0
    assert (root / "ran").exists()


def test_without_the_skill_the_hook_says_so_and_does_not_fail_the_run(tmp_path: Path):
    root, _ = project(tmp_path)
    p = run_hook(root)
    assert p.returncode == 0 and "bmad-pulse-dashboard not found" in p.stderr


@pytest.mark.parametrize("run_dir", [Path("elsewhere"), Path("/")])
def test_an_odd_run_dir_is_reported_and_does_not_fail_the_run(tmp_path: Path, run_dir: Path):
    root = installed_project(tmp_path)
    p = run_hook(root, run_dir=run_dir)
    assert p.returncode == 0 and "BMAD_LOOP_RUN_DIR" in p.stderr
    assert not (root / ".bmad-loop/cache").exists()


def test_a_missing_run_dir_variable_is_reported_and_does_not_fail_the_run(tmp_path: Path):
    root = installed_project(tmp_path)
    p = subprocess.run([sys.executable, str(SCRIPT)], cwd=root, env={"PATH": os.environ["PATH"]},
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0 and "BMAD_LOOP_RUN_DIR" in p.stderr


def test_a_failing_sync_is_reported_and_does_not_fail_the_run(tmp_path: Path):
    root = installed_project(tmp_path)
    stub = root / ".claude/skills/bmad-pulse-dashboard/scripts/pulse_sync.py"
    stub.write_text("import sys\nprint('error: ledger is broken', file=sys.stderr)\nsys.exit(2)\n")
    p = run_hook(root)
    assert p.returncode == 0 and "ledger is broken" in p.stderr


def test_setup_removes_the_retired_script():
    assert 'rm -f "{project-root}/.bmad-loop/plugins/pulse/track-done-from-journal.py"' in SETUP
