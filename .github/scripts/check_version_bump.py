"""Fail unless the project's version is higher than the version on the pull request's base branch."""

import argparse
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

VERSION_PATTERN = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def _project_version(contents: str, label: str) -> tuple[str, tuple[int, int, int]]:
    try:
        project: Any = tomllib.loads(contents).get("project")
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{label} pyproject.toml is invalid TOML: {error}") from error

    version = project.get("version") if isinstance(project, dict) else None
    if not isinstance(version, str):
        raise ValueError(f"{label} pyproject.toml must define [project].version.")

    match = VERSION_PATTERN.fullmatch(version)
    if match is None:
        raise ValueError(f"{label} project version {version!r} must use MAJOR.MINOR.PATCH without a prefix or suffix.")

    return version, (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def check_version_bump(base_contents: str, head_contents: str) -> tuple[str, str]:
    """Return the base and head versions, or fail unless the head version is strictly higher."""
    base_version, base_parts = _project_version(base_contents, "Base")
    head_version, head_parts = _project_version(head_contents, "Pull request")

    if head_parts <= base_parts:
        raise ValueError(
            f"Pull request version {head_version} must be higher than the base version {base_version}. "
            "Bump [project].version in pyproject.toml."
        )
    return base_version, head_version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="pyproject.toml from the pull request's base commit")
    parser.add_argument("head", type=Path, help="pyproject.toml from the pull request")
    args = parser.parse_args(argv)

    try:
        base_version, head_version = check_version_bump(
            args.base.read_text(encoding="utf-8"),
            args.head.read_text(encoding="utf-8"),
        )
    except ValueError as error:
        sys.stderr.write(f"::error::{error}\n")
        return 1

    sys.stdout.write(f"Project version increased from {base_version} to {head_version}.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
