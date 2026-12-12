"""Writes the CI checks section of a pull request body.

Reads the GitHub Actions runs for the pull request's head commit, plus two facts from its diff (a new CHANGELOG entry,
a changed page under docs/), and rewrites the lines between the <!-- pr-body:checks:start/end --> markers with one
checkbox per check. A body without the markers gets the section appended. Used by pr-body.yml, which runs it from the
default branch: it only reads the pull request's files through git and never runs them.

Usage: python3 .github/scripts/pr_checks.py --repo <owner/name> --sha <head-sha> --base <base-ref> --body <file>

Runs on the runner's own python3, so it sticks to the standard library and Python 3.11 syntax. Calls `gh api`, which
reads the token from GH_TOKEN.
"""

import argparse
import json
import shutil
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

START = "<!-- pr-body:checks:start -->"
END = "<!-- pr-body:checks:end -->"


@dataclass(frozen=True)
class Check:
    """One line of the section: a job (or matrix jobs named `<job> (...)`) of a workflow, or one step of it."""

    label: str
    workflow: str
    job: str
    step: str = ""


# Workflow and job names must match the `name:` keys in .github/workflows/, and each workflow must be listed under
# workflow_run in pr-body.yml so the section is rewritten when it starts and ends.
CHECKS = (
    Check("Lint (`ruff check`)", "Build and Test", "Lint, types and tests", "Lint (ruff)"),
    Check("Format (`ruff format --check`)", "Build and Test", "Lint, types and tests", "Format (ruff)"),
    Check("Types (`mypy`, strict)", "Build and Test", "Lint, types and tests", "Types (mypy, strict)"),
    Check("Tests, coverage at least 80%", "Build and Test", "Lint, types and tests", "Tests with coverage"),
    Check("Workflow lint (actionlint)", "Workflow Lint", "actionlint"),
    Check("CodeQL", "CodeQL", "Analyze"),
    Check("Dependency review", "Dependency Review", "Dependency Review"),
    Check("Version is bumped", "Version Bump", "Version bumped"),
    # The job has continue-on-error, so it always passes; the step shows the real result.
    Check("Dependency audit (report only)", "Dependency audit", "pip-audit (report only)", "Audit uv.lock"),
    Check("Source branch is `stage`", "Enforce Branch Rule", "Source must be stage"),
)


class State(Enum):
    PASSED = "✅"
    FAILED = "❌"
    PENDING = "⏳"
    NOT_RUN = "\N{HEAVY MINUS SIGN}"


@dataclass(frozen=True)
class Result:
    label: str
    state: State
    note: str = ""
    url: str = ""


NOT_RUN_CONCLUSIONS = {"skipped", "neutral"}


def _state_of(status: str, conclusion: str | None) -> tuple[State, str]:
    if status != "completed":
        return State.PENDING, ""
    if conclusion == "success":
        return State.PASSED, ""
    if conclusion == "action_required":
        return State.PENDING, "waiting for a maintainer to approve the run"
    if conclusion in NOT_RUN_CONCLUSIONS:
        return State.NOT_RUN, "skipped"
    return State.FAILED, "" if conclusion == "failure" else (conclusion or "")


def resolve(check: Check, runs: Sequence[Mapping[str, Any]], jobs: Mapping[int, Sequence[Mapping[str, Any]]]) -> Result:
    """The state of one check from the head commit's workflow runs and each run's jobs."""
    matching = [run for run in runs if run["name"] == check.workflow]
    if not matching:
        return Result(check.label, State.NOT_RUN, "not run for this change")
    run = max(matching, key=lambda run: run["id"])
    run_state, run_note = _state_of(run["status"], run["conclusion"])
    selected = [
        job for job in jobs.get(run["id"], ()) if job["name"] == check.job or job["name"].startswith(f"{check.job} (")
    ]
    if not selected:
        # The run hasn't created its jobs yet, or it's waiting for approval, or it skipped this job.
        if run_state is State.PENDING:
            return Result(check.label, State.PENDING, run_note, run["html_url"])
        return Result(check.label, State.NOT_RUN, "skipped", run["html_url"])

    states: list[tuple[State, str]] = []
    for job in selected:
        if check.step:
            step = next((step for step in job.get("steps") or () if step["name"] == check.step), None)
            if step is not None:
                states.append(_state_of(step["status"], step["conclusion"]))
            elif job["status"] == "completed":
                states.append((State.NOT_RUN, "skipped"))
            else:
                states.append((State.PENDING, ""))
        else:
            states.append(_state_of(job["status"], job["conclusion"]))

    url = selected[0]["html_url"]
    for state in (State.FAILED, State.PENDING, State.PASSED):
        notes = [note for found, note in states if found is state]
        if notes:
            return Result(check.label, state, next((note for note in notes if note), ""), url)
    return Result(check.label, State.NOT_RUN, states[0][1], url)


def has_new_entry(base_changelog: str, head_changelog: str) -> bool:
    """True when the head's CHANGELOG.md has an entry line, under a version heading, that the base doesn't."""
    known = set(base_changelog.splitlines())
    in_version = False
    for line in head_changelog.splitlines():
        if line.startswith("## "):
            in_version = True
        elif in_version and line.strip() and not line.startswith("#") and line not in known:
            return True
    return False


def diff_results(changelog_entry: bool, docs_changed: bool) -> list[Result]:
    return [
        Result("CHANGELOG.md has a new entry", State.PASSED)
        if changelog_entry
        else Result("CHANGELOG.md has a new entry", State.FAILED, "add one under `[Unreleased]`"),
        Result("Docs updated", State.PASSED)
        if docs_changed
        else Result("Docs updated", State.NOT_RUN, "no page under `docs/` changed"),
    ]


def render(results: Iterable[Result], sha: str) -> str:
    """The section, markers included. Passing and not-run checks are ticked, so a finished pull request is complete."""
    lines = [
        START,
        f"_Filled in by CI for `{sha[:7]}` and rewritten on every run: edits here are lost._",
        "",
    ]
    for result in results:
        box = "x" if result.state in (State.PASSED, State.NOT_RUN) else " "
        line = f"- [{box}] {result.state.value} {result.label}"
        if result.note:
            line += f": {result.note}"
        if result.url:
            line += f" · [details]({result.url})"
        lines.append(line)
    lines.append(END)
    return "\n".join(lines)


def replace_section(body: str, section: str) -> str:
    """The body with the lines between the markers replaced by the section, or with the section appended."""
    body = body.replace("\r", "")
    lines = body.split("\n")
    if START in lines and END in lines and lines.index(START) < lines.index(END):
        start, end = lines.index(START), lines.index(END)
        return "\n".join([*lines[:start], section, *lines[end + 1 :]])
    return f"{body.rstrip()}\n\n## Checks\n\n{section}\n".lstrip()


def _run(command: Sequence[str]) -> str:
    tool = shutil.which(command[0])
    if tool is None:
        raise SystemExit(f"{command[0]} is not installed.")
    # The tools are fixed and the arguments come from the workflow, not from the pull request. UTF-8 throughout: the
    # CHANGELOG and the section hold non-ASCII text whatever the runner's locale is.
    return subprocess.run([tool, *command[1:]], capture_output=True, encoding="utf-8", check=True).stdout  # noqa: S603


def _api(path: str) -> Any:
    return json.loads(_run(["gh", "api", "-H", "Accept: application/vnd.github+json", path]))


def _git_show(ref: str, path: str) -> str:
    try:
        return _run(["git", "show", f"{ref}:{path}"])
    except subprocess.CalledProcessError:
        return ""


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--sha", required=True, help="the pull request's head commit")
    parser.add_argument("--base", required=True, help="git ref of the base branch, such as origin/stage")
    parser.add_argument("--body", required=True, help="file with the current body")
    args = parser.parse_args(argv)

    runs = _api(f"repos/{args.repo}/actions/runs?head_sha={args.sha}&event=pull_request&per_page=100")["workflow_runs"]
    wanted = {check.workflow for check in CHECKS}
    jobs = {
        run["id"]: _api(f"repos/{args.repo}/actions/runs/{run['id']}/jobs?filter=latest&per_page=100")["jobs"]
        for run in runs
        if run["name"] in wanted
    }
    results = [resolve(check, runs, jobs) for check in CHECKS]

    changelog_entry = has_new_entry(_git_show(args.base, "CHANGELOG.md"), _git_show(args.sha, "CHANGELOG.md"))
    docs_changed = bool(_run(["git", "diff", "--name-only", f"{args.base}...{args.sha}", "--", "docs"]).strip())
    results += diff_results(changelog_entry, docs_changed)

    body = Path(args.body).read_text(encoding="utf-8")
    sys.stdout.buffer.write(replace_section(body, render(results, args.sha)).encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
