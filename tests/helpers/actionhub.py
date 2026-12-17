"""The ActionHub contract as this repository keeps it: contract/actionhub/ and task-manifest.json at the root.

validate.py is loaded by its path, never from ActionHub's folder, so the contract tests run on their own.
"""

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_DIR = ROOT / "contract" / "actionhub"
MANIFEST_FILE = ROOT / "task-manifest.json"
WRITE_MANIFEST = "uv run python -m app_template manifest --output task-manifest.json"


def load_validate() -> ModuleType:
    """contract/actionhub/validate.py as a module: manifest_problems, event_problems, build_argv."""
    spec = importlib.util.spec_from_file_location("actionhub_validate", CONTRACT_DIR / "validate.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_events(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
