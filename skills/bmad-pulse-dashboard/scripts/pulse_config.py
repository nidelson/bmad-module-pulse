#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pyyaml>=6.0"]
# ///
"""Where the ledger and its inputs live, resolved like `bcp_config.py` does.

Layers, per key: the core `resolve_config.py` (`[modules.pulse]`, then the
legacy `[modules.bcp]` for the baseline), the legacy `pulse:` / `bcp:` sections
of `_bmad/config.yaml`, then the module.yaml default. Kept self-contained on
purpose: a skill may be installed without its siblings.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

try:
    import yaml
except ImportError:  # same contract as the other scripts in this repo
    print("Error: pyyaml is required (PEP 723 dependency)", file=sys.stderr)
    sys.exit(2)

DEFAULTS = {
    "output_folder": "{project-root}/_bmad-output",
    "pulse_data_folder": "{output_folder}/implementation-artifacts",
    "pulse_sprint_status_filename": "sprint-status.yaml",
    "bcp_baseline_path": "{output_folder}/implementation-artifacts/bcp-baseline.yaml",
    "pulse_field_estimated_hours": "estimated_hours",
    "pulse_field_dev_count": "dev_count",
    "pulse_field_category": "category",
}


class Config(NamedTuple):
    ledger: Path
    sprint_status: Path
    baseline: Path
    field_estimated_hours: str
    field_dev_count: str
    field_category: str


def _core_values(root: Path) -> dict:
    """Ask the core resolver; a resolver that exists but fails is reported, not ignored."""
    resolver = root / "_bmad" / "scripts" / "resolve_config.py"
    if not resolver.exists() or not (root / "_bmad" / "config.toml").exists():
        return {}
    cmd = [sys.executable, str(resolver), "--project-root", str(root),
           "--key", "core.output_folder", "--key", "modules.pulse", "--key", "modules.bcp"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            raise RuntimeError(f"exit {proc.returncode}: {proc.stderr.strip()}")
        parsed = json.loads(proc.stdout or "{}")
        if not isinstance(parsed, dict):
            raise ValueError("output is not a mapping")
        return parsed
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as exc:
        print(f"warning: {resolver} failed ({exc}); using the yaml bridge and defaults, "
              "so the ledger may not be where the rest of the project expects it",
              file=sys.stderr)
        return {}


def _yaml_values(root: Path) -> dict:
    path = root / "_bmad" / "config.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        print(f"warning: {path} is unreadable ({exc}); using defaults, so the ledger may not be "
              "where the rest of the project expects it", file=sys.stderr)
        return {}
    return data if isinstance(data, dict) else {}


def _table(value) -> dict:
    return value if isinstance(value, dict) else {}


def _layers(root: Path) -> list:
    core, legacy = _core_values(root), _yaml_values(root)
    return [
        {"output_folder": core.get("core.output_folder")},
        _table(core.get("modules.pulse")),
        _table(core.get("modules.bcp")),
        {"output_folder": legacy.get("output_folder")},
        _table(legacy.get("pulse")),
        _table(legacy.get("bcp")),
    ]


def _pick(layers: list, key: str) -> str:
    for layer in layers:
        if layer.get(key) is not None:
            return str(layer[key])
    return DEFAULTS[key]


def resolve(project_root: Path) -> Config:
    root = Path(project_root).resolve()
    layers = _layers(root)
    values = {key: _pick(layers, key) for key in DEFAULTS}

    def expand(text: str) -> str:
        text = text.replace("{output_folder}", values["output_folder"])
        return text.replace("{project-root}", str(root))

    def under_root(text: str) -> Path:
        return root / expand(text)  # an absolute value replaces the root

    return Config(
        ledger=under_root(values["output_folder"]) / "pulse",
        sprint_status=under_root(values["pulse_data_folder"]) / values["pulse_sprint_status_filename"],
        baseline=under_root(values["bcp_baseline_path"]),
        field_estimated_hours=values["pulse_field_estimated_hours"],
        field_dev_count=values["pulse_field_dev_count"],
        field_category=values["pulse_field_category"],
    )
