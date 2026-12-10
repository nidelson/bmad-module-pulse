"""Config of the ledger: a resolver that fails stops PULSE, and estimates are read in hours."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

from .conftest import run_script
from .test_pulse_sync import SYNC, install_core_resolver, project, set_frontmatter, sync, the_story

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/bmad-pulse-dashboard/scripts"
sys.path.insert(0, str(SCRIPTS))

import pulse_config  # noqa: E402
from pulse_config import resolve  # noqa: E402
from pulse_ledger import LedgerError  # noqa: E402

MODULE_YAML = SCRIPTS.parents[1] / "bmad-pulse-setup/assets/module.yaml"


# ── a resolver that fails never falls back to the default folder ─────────────


def broken_resolver(root, code="import sys\nsys.stderr.write('tomllib not found')\nsys.exit(3)\n"):
    path = root / "broken.py"
    path.write_text(code, encoding="utf-8")
    install_core_resolver(root, "{project-root}/out", resolver=path)


@pytest.mark.parametrize("code, why", [
    ("import sys\nsys.stderr.write('tomllib not found')\nsys.exit(3)\n", "tomllib not found"),
    ("print('not json')\n", "Expecting value"),
    ("print('[]')\n", "not a mapping"),
])
def test_a_failing_core_resolver_stops_with_the_reason_and_the_fix(tmp_path, code, why):
    broken_resolver(tmp_path, code)
    with pytest.raises(LedgerError) as error:
        resolve(tmp_path)
    message = str(error.value)
    assert why in message and "resolve_config.py" in message
    assert "uv run" in message and "3.11" in message


def test_a_core_resolver_that_hangs_stops_too(tmp_path, monkeypatch):
    broken_resolver(tmp_path)

    def hang(cmd, **_):
        raise subprocess.TimeoutExpired(cmd, 30)

    monkeypatch.setattr(pulse_config.subprocess, "run", hang)
    with pytest.raises(LedgerError, match="timed out"):
        resolve(tmp_path)


@pytest.mark.parametrize("raw", [b"output_folder: [unclosed\n", b"- a\n- list\n", b"a: caf\xe9\n"])
def test_a_damaged_yaml_config_stops(tmp_path, raw):
    (tmp_path / "_bmad").mkdir()
    (tmp_path / "_bmad" / "config.yaml").write_bytes(raw)
    with pytest.raises(LedgerError, match="config.yaml"):
        resolve(tmp_path)


@pytest.mark.parametrize("command", [("sync",), ("get",), ("set", "--story", "k", "--fields", "{}")])
def test_the_cli_exits_2_and_writes_nothing(tmp_path, command):
    broken_resolver(tmp_path)
    r = run_script(SYNC, *command, "--project-root", str(tmp_path))
    assert r.returncode == 2 and "resolve_config.py" in r.stderr
    assert not (tmp_path / "_bmad-output").exists() and not (tmp_path / "out").exists()


def test_absent_config_files_are_silent(tmp_path, capsys):
    (tmp_path / "_bmad").mkdir()
    assert resolve(tmp_path).ledger == tmp_path / "_bmad-output" / "pulse"
    (tmp_path / "_bmad" / "config.yaml").write_text("", encoding="utf-8")
    assert resolve(tmp_path).ledger == tmp_path / "_bmad-output" / "pulse"
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("script", [SYNC, SCRIPTS.parents[1] / "bmad-pulse-setup/assets/loop-plugin/sync-ledger.py"])
def test_uv_gives_the_entry_points_a_python_the_core_resolver_accepts(script):
    """With `>=3.9`, uv may pick an old Python: the resolver fails and nothing is recorded."""
    header = re.search(r"^# /// script\n(.*?)^# ///$", script.read_text(encoding="utf-8"), re.M | re.S).group(1)
    assert tomllib.loads(re.sub(r"^# ?", "", header, flags=re.M))["requires-python"] == ">=3.11"


# ── estimates that are not hours ─────────────────────────────────────────────


def test_the_estimation_defaults_are_the_module_s(tmp_path):
    module = yaml.safe_load(MODULE_YAML.read_text(encoding="utf-8"))
    cfg = resolve(tmp_path)
    assert cfg.estimation_method == module["pulse_estimation_method"]["default"]
    assert cfg.story_point_hours_factor == module["pulse_story_point_hours_factor"]["default"]


def test_the_estimation_settings_are_read(tmp_path):
    (tmp_path / "_bmad").mkdir()
    (tmp_path / "_bmad" / "config.yaml").write_text(
        "pulse:\n  pulse_estimation_method: story_points\n  pulse_story_point_hours_factor: 6\n", encoding="utf-8")
    cfg = resolve(tmp_path)
    assert (cfg.estimation_method, cfg.story_point_hours_factor) == ("story_points", "6")


def estimate(tmp_path, method, value, factor="4.0", **run):
    root, cfg = project(tmp_path, **run)
    set_frontmatter(root, estimated_hours=value)
    report = sync(root, cfg._replace(estimation_method=method, story_point_hours_factor=factor), recalibrate=False)
    return the_story(cfg)["metrics"].get("estimated_hours"), [w for w in report["warnings"] if "estimate" in w]


@pytest.mark.parametrize("method, value, hours", [
    ("story_points", 3, 12), ("story_points", "0.5", 2), ("tshirt", "M", 4), ("t-shirt", " xl ", 16),
    ("hours", 3, 3), ("bcp", 3, 3),
])
def test_an_estimate_is_stored_in_hours(tmp_path, method, value, hours):
    assert estimate(tmp_path, method, value) == (hours, [])


@pytest.mark.parametrize("method, value, factor", [
    ("story_points", "many", "4.0"), ("story_points", 0, "4.0"), ("story_points", True, "4.0"),
    ("story_points", 3, "lots"), ("story_points", 3, "-1"), ("story_points", 3, "nan"),
    ("tshirt", "XXL", "4.0"), ("tshirt", 3, "4.0"),
])
def test_an_estimate_that_is_not_hours_is_left_out_with_one_warning(tmp_path, method, value, factor):
    stored, warnings = estimate(tmp_path, method, value, factor, extra_run="deferred")
    assert stored is None and len(warnings) == 1
    assert method in warnings[0] and "s--2" in warnings[0]


def test_an_estimate_without_hours_keeps_the_one_already_stored(tmp_path):
    root, cfg = project(tmp_path, finished=False)
    cfg = cfg._replace(estimation_method="story_points")
    sync(root, cfg)
    set_frontmatter(root, estimated_hours="unknown")
    sync(root, cfg)
    assert the_story(cfg)["metrics"]["estimated_hours"] == 8
