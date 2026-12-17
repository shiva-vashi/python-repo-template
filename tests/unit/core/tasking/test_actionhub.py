"""Tests for ActionHub progress events: when they're written, and what execute_run() and its steps write."""

import dataclasses
from pathlib import Path
from typing import Any

import pytest

from app_template.core.tasking import (
    EXIT_BUSY,
    EXIT_CANCELLED,
    EXIT_FAILED,
    EXIT_OK,
    TaskRegistry,
    execute_run,
)
from app_template.core.tasking.actionhub import EVENTS_FILE_VARIABLE, RUN_ID_VARIABLE, ActionHubEvents
from helpers.actionhub import load_validate, read_events
from helpers.clock import FakeClock
from helpers.engine import claim, make_engine, submit

RUN_ID = "ah-test-run"


@pytest.fixture
def events_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "events.jsonl"
    monkeypatch.setenv(EVENTS_FILE_VARIABLE, str(path))
    monkeypatch.setenv(RUN_ID_VARIABLE, RUN_ID)
    return path


def valid_events(path: Path) -> list[dict[str, Any]]:
    assert load_validate().event_problems(path.read_text(encoding="utf-8").splitlines()) == []
    return read_events(path)


def kinds(events: list[dict[str, Any]]) -> list[str]:
    return [e["event"] for e in events]


@pytest.mark.parametrize(
    "environ",
    [
        {},
        {EVENTS_FILE_VARIABLE: "events.jsonl"},
        {RUN_ID_VARIABLE: RUN_ID},
        {EVENTS_FILE_VARIABLE: " ", RUN_ID_VARIABLE: RUN_ID},
    ],
)
def test_from_environment_without_both_variables_returns_none(environ: dict[str, str]) -> None:
    # Act
    events = ActionHubEvents.from_environment(environ)

    # Assert
    assert events is None


def test_from_environment_with_both_variables_targets_the_file_and_run(tmp_path: Path) -> None:
    # Arrange
    environ = {EVENTS_FILE_VARIABLE: str(tmp_path / "e.jsonl"), RUN_ID_VARIABLE: RUN_ID}

    # Act
    events = ActionHubEvents.from_environment(environ)

    # Assert
    assert events is not None
    assert (events.path, events.run_id) == (tmp_path / "e.jsonl", RUN_ID)


def test_item_finished_with_error_message_only_omits_the_code(tmp_path: Path) -> None:
    # Arrange
    events = ActionHubEvents(path=tmp_path / "e.jsonl", run_id=RUN_ID, clock=FakeClock())

    # Act
    events.item_finished("step", "failed", error="it broke")

    # Assert
    item, progress = valid_events(events.path)
    assert item["error"] == {"message": "it broke"}
    assert (progress["event"], progress["progress"]) == ("run.progress", {"done": 1, "total": None})


def test_write_to_unwritable_file_stops_events_without_raising(tmp_path: Path) -> None:
    # Arrange
    events = ActionHubEvents(path=tmp_path, run_id=RUN_ID, clock=FakeClock())  # a folder: opening it fails

    # Act
    events.run_started()
    events.log("never written")

    # Assert
    assert events.broken


def test_execute_run_cancelled_between_steps_writes_items_and_outcome(tmp_path: Path, events_file: Path) -> None:
    # Arrange
    engine = make_engine(tmp_path)
    run = claim(engine, submit(engine, "cancel-me"))

    # Act
    code = execute_run(engine, run.run_id)

    # Assert
    events = valid_events(events_file)
    assert code == EXIT_CANCELLED
    assert kinds(events) == ["run.started", "item.started", "item.finished", "run.progress", "log", "run.finished"]
    assert events[2]["item"] == {"id": "first", "name": "first", "status": "succeeded"}
    assert (events[4]["level"], events[-1]["outcome"]) == ("warning", "cancelled")


def test_execute_run_failed_step_writes_failed_item_error_log_and_outcome(tmp_path: Path, events_file: Path) -> None:
    # Arrange
    engine = make_engine(tmp_path, max_attempts=1)
    run = claim(engine, submit(engine, "steps"))

    # Act
    code = execute_run(engine, run.run_id)

    # Assert
    events = valid_events(events_file)
    failed = [e for e in events if e["event"] == "item.finished" and e["item"]["status"] == "failed"]
    assert code == EXIT_FAILED
    assert [e["item"]["name"] for e in failed] == ["publish"]
    assert failed[0]["error"]["message"] == "refused"
    assert [e["level"] for e in events if e["event"] == "log"] == ["error"]
    assert events[-1]["outcome"] == "failed"


def test_execute_run_retryable_failure_logs_a_retry_warning(tmp_path: Path, events_file: Path) -> None:
    # Arrange
    engine = make_engine(tmp_path)
    run = claim(engine, submit(engine, "flaky"))

    # Act
    code = execute_run(engine, run.run_id)

    # Assert
    events = valid_events(events_file)
    assert code == EXIT_FAILED
    assert [(e["level"], "retrying" in e["message"]) for e in events if e["event"] == "log"] == [("warning", True)]


def test_execute_run_cancel_inside_step_marks_item_failed_as_cancelled(tmp_path: Path, events_file: Path) -> None:
    # Arrange
    engine = make_engine(tmp_path)
    run = claim(engine, submit(engine, "stop-inside"))

    # Act
    execute_run(engine, run.run_id)

    # Assert
    finished = next(e for e in valid_events(events_file) if e["event"] == "item.finished")
    assert (finished["item"]["status"], finished["error"]) == ("failed", {"message": "Cancelled", "code": "cancelled"})


def test_execute_run_unknown_task_logs_the_error(tmp_path: Path, events_file: Path) -> None:
    # Arrange
    engine = make_engine(tmp_path)
    run = claim(engine, submit(engine, "echo", {"text": "a"}))
    without_tasks = dataclasses.replace(engine, registry=TaskRegistry())

    # Act
    code = execute_run(without_tasks, run.run_id)

    # Assert
    events = valid_events(events_file)
    assert code == EXIT_FAILED
    assert kinds(events) == ["run.started", "log", "run.finished"]
    assert "No task 'echo'" in events[1]["message"]


def test_execute_run_unclaimed_run_finishes_busy(tmp_path: Path, events_file: Path) -> None:
    # Arrange
    engine = make_engine(tmp_path)
    run = submit(engine, "echo", {"text": "a"})

    # Act
    code = execute_run(engine, run.run_id)

    # Assert
    assert code == EXIT_BUSY
    assert [(e["event"], e.get("outcome")) for e in valid_events(events_file)] == [
        ("run.started", None),
        ("run.finished", "busy"),
    ]


def test_execute_run_interrupted_still_writes_run_finished(tmp_path: Path, events_file: Path) -> None:
    # Arrange
    engine = make_engine(tmp_path)
    run = claim(engine, submit(engine, "interrupt"))

    # Act
    with pytest.raises(KeyboardInterrupt):
        execute_run(engine, run.run_id)

    # Assert
    assert valid_events(events_file)[-1]["outcome"] == "crashed"


def test_execute_run_without_actionhub_writes_no_events(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.delenv(EVENTS_FILE_VARIABLE, raising=False)
    engine = make_engine(tmp_path)
    run = claim(engine, submit(engine, "echo", {"text": "a"}))

    # Act
    code = execute_run(engine, run.run_id)

    # Assert
    assert code == EXIT_OK
    assert list(tmp_path.rglob("*.jsonl")) == []
