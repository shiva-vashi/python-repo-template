"""Tests for .github/scripts/pr_checks.py, which writes the checks section of a pull request body."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / ".github" / "scripts" / "pr_checks.py"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("pr_checks", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["pr_checks"] = module
    spec.loader.exec_module(module)
    return module


pr_checks = load()
State = pr_checks.State


def run(run_id: int, name: str, status: str = "completed", conclusion: str | None = "success") -> dict[str, Any]:
    return {"id": run_id, "name": name, "status": status, "conclusion": conclusion, "html_url": f"run/{run_id}"}


def job(name: str, status: str = "completed", conclusion: str | None = "success", **steps: str) -> dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "html_url": f"job/{name}",
        "steps": [{"name": step, "status": "completed", "conclusion": result} for step, result in steps.items()],
    }


def check(label: str) -> Any:
    return next(item for item in pr_checks.CHECKS if item.label.startswith(label))


def test_resolve_step_results_after_a_failed_step_fail_then_not_run() -> None:
    # Arrange
    steps = {"Lint (ruff)": "success", "Types (mypy, strict)": "failure", "Tests with coverage": "skipped"}
    runs = [run(1, "Build and Test", conclusion="failure")]
    jobs = {1: [job("Lint, types and tests", conclusion="failure", **steps)]}

    # Act
    lint, types, tests = (pr_checks.resolve(check(label), runs, jobs) for label in ("Lint", "Types", "Tests"))

    # Assert
    assert (lint.state, types.state, tests.state) == (State.PASSED, State.FAILED, State.NOT_RUN)
    assert types.url == "job/Lint, types and tests"


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        (job("Analyze (actions)", "in_progress", None), State.PENDING),
        (job("Analyze (actions)", conclusion="failure"), State.FAILED),
        (job("Analyze (actions)"), State.PASSED),
    ],
)
def test_resolve_matrix_jobs_take_the_worst_state(second: dict[str, Any], expected: Any) -> None:
    # Arrange
    jobs = {1: [job("Check repository visibility", conclusion="failure"), job("Analyze (python)"), second]}

    # Act
    result = pr_checks.resolve(check("CodeQL"), [run(1, "CodeQL")], jobs)

    # Assert
    assert result.state is expected


@pytest.mark.parametrize(
    ("runs", "expected", "note"),
    [
        ([], State.NOT_RUN, "not run for this change"),
        ([run(1, "CodeQL", "queued", None)], State.PENDING, ""),
        (
            [run(1, "CodeQL", conclusion="action_required")],
            State.PENDING,
            "waiting for a maintainer to approve the run",
        ),
        ([run(1, "CodeQL")], State.NOT_RUN, "skipped"),
    ],
)
def test_resolve_without_jobs_uses_the_run(runs: list[dict[str, Any]], expected: Any, note: str) -> None:
    # Act
    result = pr_checks.resolve(check("CodeQL"), runs, {})

    # Assert
    assert (result.state, result.note) == (expected, note)


def test_resolve_several_runs_uses_the_latest() -> None:
    # Arrange
    runs = [run(2, "Workflow Lint"), run(1, "Workflow Lint")]
    jobs = {1: [job("actionlint")], 2: [job("actionlint", conclusion="cancelled")]}

    # Act
    result = pr_checks.resolve(check("Workflow lint"), runs, jobs)

    # Assert
    assert (result.state, result.note) == (State.FAILED, "cancelled")


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        ("# Changelog\n\n## [Unreleased]\n\n### Added\n\n- old\n- new\n", True),
        ("# Changelog\n\n## [Unreleased]\n\n### Added\n\n- old\n", False),
        ("# Changelog\nIntro line\n\n## [Unreleased]\n\n### Fixed\n\n- old\n", False),
    ],
)
def test_has_new_entry_counts_only_new_entry_lines(head: str, expected: bool) -> None:
    # Arrange
    base = "# Changelog\r\n\r\n## [Unreleased]\r\n\r\n### Added\r\n\r\n- old\r\n"

    # Act / Assert
    assert pr_checks.has_new_entry(base, head) is expected


def test_render_ticks_passed_and_not_run_checks_only() -> None:
    # Arrange
    results = [
        pr_checks.Result("A", State.PASSED, url="u"),
        pr_checks.Result("B", State.FAILED, "why"),
        pr_checks.Result("C", State.PENDING),
        pr_checks.Result("D", State.NOT_RUN, "skipped"),
    ]

    # Act
    lines = pr_checks.render(results, "0123456789abcdef").split("\n")

    # Assert
    assert lines[0] == pr_checks.START
    assert lines[-1] == pr_checks.END
    assert "`0123456`" in lines[1]
    assert lines[3:7] == [
        "- [x] ✅ A · [details](u)",
        "- [ ] ❌ B: why",
        "- [ ] ⏳ C",
        f"- [x] {State.NOT_RUN.value} D: skipped",
    ]


def test_replace_section_rewrites_only_the_lines_between_the_markers() -> None:
    # Arrange
    start, end = pr_checks.START, pr_checks.END
    body = f"## Notes\r\nmine\r\n\r\n## Checks\r\n\r\n{start}\r\nold\r\n{end}\r\n\r\n- [x] ticked\r\n"

    # Act
    updated = pr_checks.replace_section(body, f"{start}\nnew\n{end}")

    # Assert
    assert updated == f"## Notes\nmine\n\n## Checks\n\n{start}\nnew\n{end}\n\n- [x] ticked\n"


def test_replace_section_without_markers_appends_the_section() -> None:
    # Act
    updated = pr_checks.replace_section("Bumps x from 1 to 2.\n\n", "SECTION")

    # Assert
    assert updated == "Bumps x from 1 to 2.\n\n## Checks\n\nSECTION\n"
