"""Tests for .github/scripts/check_version_bump.py."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / ".github" / "scripts" / "check_version_bump.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_version_bump", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_version_bump"] = module
    spec.loader.exec_module(module)
    return module


check_version_bump = load().check_version_bump


def project(version: str) -> str:
    return f'[project]\nname = "app-template"\nversion = "{version}"\n'


def test_check_version_bump_accepts_a_higher_version() -> None:
    assert check_version_bump(project("1.2.9"), project("1.3.0")) == ("1.2.9", "1.3.0")


@pytest.mark.parametrize(("base", "head"), [("1.0.0", "1.0.0"), ("1.1.0", "1.0.9")])
def test_check_version_bump_rejects_unchanged_or_lower_version(base: str, head: str) -> None:
    with pytest.raises(ValueError, match="must be higher"):
        check_version_bump(project(base), project(head))


@pytest.mark.parametrize("version", ["v1.2.3", "1.2", "1.2.3-rc.1"])
def test_check_version_bump_rejects_non_release_versions(version: str) -> None:
    with pytest.raises(ValueError, match=r"MAJOR\.MINOR\.PATCH"):
        check_version_bump(project("1.2.2"), project(version))


def test_check_version_bump_rejects_missing_project_version() -> None:
    with pytest.raises(ValueError, match=r"\[project\]\.version"):
        check_version_bump("[project]\nname = 'app-template'\n", project("1.2.3"))
