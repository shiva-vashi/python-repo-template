"""ActionHub progress events: what a run writes while ActionHub watches it (see the contract's
progress-event.schema.json in contract/actionhub/).

ActionHub starts the console with ACTIONHUB_RUN_ID and ACTIONHUB_EVENTS_FILE set. The executor then appends
run.started and run.finished, and each step of the task is one item: item.started, item.finished and run.progress.
Without both variables nothing is written, so a run started by hand behaves as it always did.

Events are best effort: the exit code decides how ActionHub sees the run, so a file that can't be written stops the
events, never the run.
"""

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app_template.core.clock import Clock, SystemClock

EVENTS_FILE_VARIABLE = "ACTIONHUB_EVENTS_FILE"
RUN_ID_VARIABLE = "ACTIONHUB_RUN_ID"
SCHEMA_VERSION = "1"


@dataclass
class ActionHubEvents:
    """Appends one JSON line per event to `path`, all for ActionHub's run `run_id`."""

    path: Path
    run_id: str
    clock: Clock = field(default_factory=SystemClock)
    done: int = 0  # items finished so far
    broken: bool = False  # set once the file can't be written: no more events are tried

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None, clock: Clock | None = None
    ) -> ActionHubEvents | None:
        """The events of a run ActionHub started, or None when it didn't (either variable unset or empty)."""
        env = os.environ if environ is None else environ
        path, run_id = env.get(EVENTS_FILE_VARIABLE, "").strip(), env.get(RUN_ID_VARIABLE, "").strip()
        if not path or not run_id:
            return None
        return cls(path=Path(path), run_id=run_id, clock=clock or SystemClock())

    def run_started(self) -> None:
        self._write("run.started")

    def run_finished(self, outcome: str) -> None:
        """`outcome`: succeeded, failed, crashed, busy, cancelled or invalid_input."""
        self._write("run.finished", outcome=outcome)

    def item_started(self, name: str) -> None:
        self._write("item.started", item={"id": name, "name": name})

    def item_finished(self, name: str, status: str, *, error: str | None = None, error_code: str | None = None) -> None:
        """`status`: succeeded, failed or skipped; `error` and `error_code` say why an item failed. Also writes
        run.progress, since the count of finished items changed."""
        self.done += 1
        progress = {"done": self.done, "total": None}
        extra: dict[str, Any] = {}
        if error:
            extra["error"] = {"message": error} | ({"code": error_code} if error_code else {})
        self._write("item.finished", item={"id": name, "name": name, "status": status}, progress=progress, **extra)
        self._write("run.progress", progress=progress)

    def log(self, message: str, level: str = "info") -> None:
        """`level`: debug, info, warning or error."""
        self._write("log", message=message, level=level)

    def _write(self, event: str, **fields: Any) -> None:
        if self.broken:
            return
        line = {
            "schema_version": SCHEMA_VERSION,
            "time": self.clock.now().astimezone().isoformat(timespec="milliseconds"),
            "run_id": self.run_id,
            "event": event,
            **fields,
        }
        try:
            with self.path.open("a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(line, ensure_ascii=False) + "\n")
        except OSError:
            self.broken = True
