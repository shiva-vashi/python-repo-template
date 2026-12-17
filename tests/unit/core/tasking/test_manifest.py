"""Tests for the ActionHub task manifest builder: inputs from params models, task flags and what it refuses."""

from enum import StrEnum
from typing import Any

import pytest
from pydantic import BaseModel, Field

from app_template.core.exceptions import ManifestError
from app_template.core.tasking import TaskContext, TaskRegistry
from app_template.core.tasking.manifest import EXIT_CODES, INPUTS_JSON, build_manifest, task_inputs
from helpers.actionhub import load_validate


class Color(StrEnum):
    RED = "red"
    BLUE = "blue"


class RichParams(BaseModel):
    name: str = Field(description="Who to greet")
    times: int | None = Field(default=None, ge=1, description="How often")
    color: Color = Field(default=Color.RED, description="Ink color")
    tags: list[Color] = Field(default_factory=list, description="Extra colors")


class NoDescription(BaseModel):
    name: str


class Nested(BaseModel):
    inner: NoDescription = Field(description="A nested model")


class TwoTypes(BaseModel):
    value: int | str = Field(description="A number or a word")


def build(registry: TaskRegistry) -> dict[str, Any]:
    return build_manifest(
        registry,
        name="demo",
        description="A demo app",
        command=["uv", "run", "python", "-m", "demo"],
        task_argv=lambda name: ["run", name, "--params", INPUTS_JSON, "--now"],
        dry_run_args=["--dry-run"],
    )


def registry_with(params: type[BaseModel], **options: Any) -> TaskRegistry:
    registry = TaskRegistry()

    @registry.task("demo-task", params=params, help="Do the demo", **options)
    def demo_task(ctx: TaskContext, params: BaseModel) -> None:  # pragma: no cover - never run
        pass

    return registry


def test_task_inputs_rich_model_keeps_types_defaults_and_enums_without_titles() -> None:
    # Act
    inputs = task_inputs("demo-task", RichParams)

    # Assert
    assert inputs == {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Who to greet"},
            "times": {"type": "integer", "minimum": 1, "default": None, "description": "How often"},
            "color": {"type": "string", "enum": ["red", "blue"], "default": "red", "description": "Ink color"},
            "tags": {
                "type": "array",
                "items": {"type": "string", "enum": ["red", "blue"]},
                "description": "Extra colors",
            },
        },
        "required": ["name"],
    }


@pytest.mark.parametrize(
    ("params", "message"),
    [
        (NoDescription, "has no description"),
        (Nested, "has type 'object'"),
        (TwoTypes, "takes more than one type"),
    ],
)
def test_task_inputs_unsupported_field_raises_manifest_error(params: type[BaseModel], message: str) -> None:
    # Act / Assert
    with pytest.raises(ManifestError, match=message):
        task_inputs("demo-task", params)


def test_build_manifest_task_flags_follow_the_registry_and_the_contract() -> None:
    # Arrange
    registry = registry_with(RichParams, exclusive=True, supports_dry_run=True)

    # Act
    manifest = build(registry)

    # Assert
    (task,) = manifest["tasks"]
    assert (task["name"], task["description"], task["exclusive"], task["supports_dry_run"]) == (
        "demo-task",
        "Do the demo",
        True,
        True,
    )
    assert task["argv"] == ["run", "demo-task", "--params", INPUTS_JSON, "--now"]
    assert manifest["invoke"]["exit_codes"] == EXIT_CODES
    assert load_validate().manifest_problems(manifest) == []


def test_build_manifest_plain_task_leaves_out_false_flags() -> None:
    # Act
    (task,) = build(registry_with(RichParams))["tasks"]

    # Assert
    assert "exclusive" not in task
    assert "supports_dry_run" not in task


def test_build_manifest_task_kept_out_is_not_listed() -> None:
    # Arrange
    registry = registry_with(RichParams)

    @registry.task("internal", params=Nested, help="Not for ActionHub", needs_scope=True, in_manifest=False)
    def internal(ctx: TaskContext, params: BaseModel) -> None:  # pragma: no cover - never run
        pass

    # Act
    manifest = build(registry)

    # Assert
    assert [task["name"] for task in manifest["tasks"]] == ["demo-task"]


def test_build_manifest_no_listed_task_raises_manifest_error() -> None:
    # Act / Assert
    with pytest.raises(ManifestError, match="at least one"):
        build(registry_with(RichParams, in_manifest=False))


def test_build_manifest_task_needing_a_scope_raises_manifest_error() -> None:
    # Act / Assert
    with pytest.raises(ManifestError, match="needs a scope"):
        build(registry_with(RichParams, needs_scope=True))
