"""ActionHub contract tests: the committed task-manifest.json is valid and current, every task's command line reaches
the console's real parser, and a run started the way ActionHub starts it writes valid progress events."""

import json
from pathlib import Path
from typing import Any

import pytest
import typer
from typer.core import TyperGroup

from app_template.core.tasking import EXIT_OK, RunStatus
from app_template.core.tasking.actionhub import EVENTS_FILE_VARIABLE, RUN_ID_VARIABLE
from app_template.interfaces import console
from app_template.interfaces.console.cli import cli as console_cli
from app_template.interfaces.console.cli import parse_params
from helpers.actionhub import MANIFEST_FILE, WRITE_MANIFEST, load_validate, read_events
from helpers.app import clear_app_environment, make_config_dir

validate = load_validate()


def committed_manifest() -> dict[str, Any]:
    loaded = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def sample_inputs(task: dict[str, Any]) -> list[dict[str, Any]]:
    """Every required input with a value of its type, then the same with each optional input set once."""
    properties: dict[str, Any] = task["inputs"]["properties"]
    required = set(task["inputs"].get("required", []))
    base = {name: sample_value(spec) for name, spec in properties.items() if name in required}
    return [base, *({**base, name: sample_value(spec)} for name, spec in properties.items() if name not in required)]


def sample_value(spec: dict[str, Any]) -> Any:
    if "enum" in spec:
        return spec["enum"][0]
    samples: dict[str, Any] = {"string": "sample", "integer": 1, "number": 1.5, "boolean": True}
    if spec["type"] == "array":
        return [sample_value(spec["items"])]
    return samples[spec["type"]]


def parse_console(argv: list[str]) -> tuple[str, dict[str, Any]]:
    """The console command `argv` selects and the values typer parses for it, without running it."""
    group = typer.main.get_command(console_cli)
    assert isinstance(group, TyperGroup)
    command = group.get_command(typer.Context(group), argv[0])
    assert command is not None, f"the console has no command {argv[0]!r}"
    context = command.make_context(argv[0], argv[1:])
    return argv[0], context.params


@pytest.fixture
def config_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    clear_app_environment(monkeypatch)
    for name in (EVENTS_FILE_VARIABLE, RUN_ID_VARIABLE):
        monkeypatch.delenv(name, raising=False)
    return make_config_dir(tmp_path)


def test_manifest_committed_file_follows_the_contract() -> None:
    # Act
    problems = validate.manifest_problems(committed_manifest())

    # Assert
    assert problems == []


def test_manifest_committed_file_matches_what_the_console_writes(capsys: pytest.CaptureFixture[str]) -> None:
    # Act
    code = console.main(["manifest"])
    written = capsys.readouterr().out

    # Assert
    assert code == EXIT_OK
    assert written == MANIFEST_FILE.read_text(encoding="utf-8"), f"task-manifest.json is stale: run {WRITE_MANIFEST}"


def test_manifest_output_option_writes_the_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Arrange
    target = tmp_path / "task-manifest.json"

    # Act
    code = console.main(["manifest", "--output", str(target)])

    # Assert
    assert code == EXIT_OK
    assert target.read_bytes() == MANIFEST_FILE.read_bytes()
    assert f"Wrote {target}" in capsys.readouterr().out


def test_manifest_every_task_command_line_reaches_run_with_its_inputs() -> None:
    # Arrange
    manifest = committed_manifest()
    prefix = len(manifest["invoke"]["command"])
    cases = [(task, inputs) for task in manifest["tasks"] for inputs in sample_inputs(task)]

    for task, inputs in cases:
        dry_run = bool(task.get("supports_dry_run"))
        argv = validate.build_argv(manifest, task["name"], inputs, dry_run=dry_run)[prefix:]

        # Act
        command, params = parse_console(argv)

        # Assert
        assert (command, params["task"], params["now"], params["dry_run"]) == ("run", task["name"], True, dry_run)
        assert parse_params(params["params_json"], params["param"] or []) == inputs


def test_events_run_started_by_actionhub_writes_valid_events(
    config_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Arrange
    events_file = tmp_path / "events.jsonl"
    monkeypatch.setenv(EVENTS_FILE_VARIABLE, str(events_file))
    monkeypatch.setenv(RUN_ID_VARIABLE, "ah-20261217-0600-3f2a")
    argv = validate.build_argv(committed_manifest(), "word-count", {"pattern": "*.txt"})

    # Act
    code = console.main(["--config-dir", str(config_dir), *argv[len(committed_manifest()["invoke"]["command"]) :]])

    # Assert
    lines = events_file.read_text(encoding="utf-8").splitlines()
    events = read_events(events_file)
    assert code == EXIT_OK
    assert validate.event_problems(lines) == []
    assert (events[0]["event"], events[-1]["event"], events[-1]["outcome"]) == (
        "run.started",
        "run.finished",
        "succeeded",
    )
    assert {e["run_id"] for e in events} == {"ah-20261217-0600-3f2a"}
    assert [e["item"]["name"] for e in events if e["event"] == "item.finished"] == ["find", "count", "write"]
    assert events[-2] == {**events[-2], "event": "run.progress", "progress": {"done": 3, "total": None}}
    capsys.readouterr()
    assert console.main(["--config-dir", str(config_dir), "runs", "--json"]) == EXIT_OK
    (run,) = json.loads(capsys.readouterr().out)
    assert (run["status"], run["tracking_id"]) == (RunStatus.SUCCEEDED, "ah-20261217-0600-3f2a")


def test_events_run_started_by_hand_writes_nothing(config_dir: Path, tmp_path: Path) -> None:
    # Act
    code = console.main(["--config-dir", str(config_dir), "run", "word-count", "--now"])

    # Assert
    assert code == EXIT_OK
    assert list(tmp_path.glob("*.jsonl")) == []
