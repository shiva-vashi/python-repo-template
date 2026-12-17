"""execute_run(): runs one claimed attempt of a run in this process and records how it ended.

The worker starts a process per run that calls this; a console command can also call it directly (hold_slots=True),
taking the lock slots itself. Exit codes: 0 succeeded, 1 failed, 2 crashed (a bug in the engine), 3 busy (the run or
its slots were taken), 4 cancelled. When ActionHub started the process, the run also writes its progress events
(core.tasking.actionhub).
"""

import os
from typing import Any

from pydantic import ValidationError

from app_template.core.config import load_config
from app_template.core.exceptions import TaskCancelledError
from app_template.core.logging import Category, ErrorCode, ErrorInfo, LogContext
from app_template.core.tasking.actionhub import ActionHubEvents
from app_template.core.tasking.context import TaskContext
from app_template.core.tasking.engine import Engine
from app_template.core.tasking.locks import FileLock, release_all
from app_template.core.tasking.models import RunRecord, RunStatus

EXIT_OK, EXIT_FAILED, EXIT_CRASHED, EXIT_BUSY, EXIT_CANCELLED = 0, 1, 2, 3, 4
# Each exit code as an ActionHub outcome (contract/actionhub): the manifest's exit_codes and run.finished.
OUTCOMES: dict[int, str] = {
    EXIT_OK: "succeeded",
    EXIT_FAILED: "failed",
    EXIT_CRASHED: "crashed",
    EXIT_BUSY: "busy",
    EXIT_CANCELLED: "cancelled",
}
RUN_LOCK_WAIT_SECONDS = 5.0


def execute_run(engine: Engine, run_id: str, *, hold_slots: bool = False) -> int:
    """Execute the claimed (running) attempt of `run_id`. Returns the exit code."""
    events = ActionHubEvents.from_environment(clock=engine.clock)
    if events is None:
        return _execute_run(engine, run_id, hold_slots=hold_slots, events=None)
    events.run_started()
    code = EXIT_CRASHED  # unless _execute_run returns
    try:
        code = _execute_run(engine, run_id, hold_slots=hold_slots, events=events)
    finally:
        events.run_finished(OUTCOMES.get(code, "failed"))
    return code


def _execute_run(engine: Engine, run_id: str, *, hold_slots: bool, events: ActionHubEvents | None) -> int:
    run_lock = FileLock(engine.locks.run_lock_path(run_id))
    if not run_lock.acquire(RUN_LOCK_WAIT_SECONDS):
        return EXIT_BUSY  # another process is executing it
    slots: list[FileLock] = []
    try:
        record = engine.store.get(run_id)
        if record.status is not RunStatus.RUNNING:
            return EXIT_BUSY  # not claimed, or already finished
        settings = engine.config.settings.tasks
        if hold_slots and settings.lock_enabled:
            taken = engine.locks.slots.acquire(exclusive=record.exclusive)
            if taken is None:
                engine.store.release_claim(run_id)
                return EXIT_BUSY
            slots = taken
        engine.store.set_pid(run_id, os.getpid())
        log = LogContext.start(record.tracking_id).child(run_id=run_id, task=record.task, scope=record.scope)
        return _execute(engine, record, log, events)
    finally:
        release_all(slots)
        run_lock.release()


def _execute(engine: Engine, record: RunRecord, log: LogContext, events: ActionHubEvents | None) -> int:
    spec = engine.registry.find(record.task)
    if spec is None:
        return _fail(engine, record, log, events, ErrorCode.CONFIG, f"No task {record.task!r} is registered")
    try:
        params = spec.params.model_validate(record.params)
    except ValidationError as exc:
        return _fail(engine, record, log, events, ErrorCode.VALIDATION, f"Invalid inputs: {exc}")

    config = engine.config
    if record.scope:
        config = load_config(config_dir=config.config_dir, environment=config.environment.value, scope=record.scope)
    output_dir = config.paths.output_dir / record.run_id
    output_dir.mkdir(parents=True, exist_ok=True)
    ctx = TaskContext(run=record, log=log, config=config, output_dir=output_dir, store=engine.store, events=events)

    try:
        with log.span(f"task.{record.task}", Category.RUN, attempt=record.attempt, dry_run=record.dry_run):
            ctx.check_cancelled()
            result: Any = spec.run(ctx, params)
    except TaskCancelledError:
        engine.store.finish(
            record.run_id,
            RunStatus.CANCELLED,
            exit_code=EXIT_CANCELLED,
            error_code="cancelled",
            error_message="Cancelled while running",
        )
        log.warning(f"{record.task} cancelled", "task.cancelled")
        if events:
            events.log(f"{record.task} cancelled", "warning")
        return EXIT_CANCELLED
    except Exception as exc:  # any failure of the task is recorded, not raised
        return _failed_attempt(engine, record, log, events, exc)
    except BaseException as exc:  # Ctrl+C or SystemExit: record it, then let it end the process
        info = ErrorInfo.from_exception(exc, with_stack=False)
        engine.store.finish(
            record.run_id,
            RunStatus.FAILED,
            exit_code=EXIT_FAILED,
            error_code=info.code,
            error_message=info.message or type(exc).__name__,
        )
        raise
    engine.store.finish(record.run_id, RunStatus.SUCCEEDED, exit_code=EXIT_OK, result=result)
    log.info(f"{record.task} succeeded", "task.succeeded", attempt=record.attempt)
    return EXIT_OK


def _failed_attempt(
    engine: Engine, record: RunRecord, log: LogContext, events: ActionHubEvents | None, exc: Exception
) -> int:
    """Retry a retryable failure while attempts are left; otherwise record the run failed."""
    info = ErrorInfo.from_exception(exc)
    settings = engine.config.settings.tasks
    if info.retryable and record.attempt < record.max_attempts:
        delay = settings.retry_backoff_seconds * 2 ** (record.attempt - 1)
        engine.store.requeue(record.run_id, delay_seconds=delay, error_code=info.code, error_message=info.message)
        message = (
            f"{record.task} attempt {record.attempt}/{record.max_attempts} failed ({info.code});"
            f" retrying in {delay:g} s"
        )
        log.warning(message, "task.retry")
        if events:
            events.log(message, "warning")
        return EXIT_FAILED
    engine.store.finish(
        record.run_id, RunStatus.FAILED, exit_code=EXIT_FAILED, error_code=info.code, error_message=info.message
    )
    log.error(f"{record.task} failed", "task.failed", exc=exc, attempt=record.attempt)
    if events:
        events.log(f"{record.task} failed ({info.code}): {info.message}", "error")
    return EXIT_FAILED


def _fail(  # noqa: PLR0913, PLR0917 - the run, where to report, and why it failed
    engine: Engine, record: RunRecord, log: LogContext, events: ActionHubEvents | None, code: str, message: str
) -> int:
    engine.store.finish(record.run_id, RunStatus.FAILED, exit_code=EXIT_FAILED, error_code=code, error_message=message)
    log.error(message, "task.failed", code=code)
    if events:
        events.log(message, "error")
    return EXIT_FAILED
