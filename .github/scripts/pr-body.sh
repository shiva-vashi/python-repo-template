#!/usr/bin/env bash
# Builds a pull request body from .github/pull_request_template.md. Under "What and why" it puts the
# CHANGELOG.md lines that <head-ref> adds over <base-ref>, under their "### Added"-style headings, between two
# hidden markers. With --update it rewrites only the lines between those markers in an existing body, so the rest
# (testing notes, ticked checklist boxes) stays as written. Used by create-pr.yml and pr-body.yml; run it locally to
# preview a body. The template's <!-- pr-body:checks:start/end --> section is kept for pr_checks.py to fill.
#
# Usage: .github/scripts/pr-body.sh <base-ref> <head-ref> [issue-number] > body.md
#        .github/scripts/pr-body.sh --update <body-file> <base-ref> <head-ref> > body.md
set -euo pipefail

start_marker="<!-- pr-body:changelog:start -->"
end_marker="<!-- pr-body:changelog:end -->"

usage() {
  echo "Usage: $0 <base-ref> <head-ref> [issue-number]" >&2
  echo "       $0 --update <body-file> <base-ref> <head-ref>" >&2
  exit 2
}

update_file=""
if [ "${1:-}" = "--update" ]; then
  [ $# -eq 4 ] || usage
  update_file="$2"
  shift 2
fi
[ $# -ge 2 ] || usage
base="$1"
head="$2"
issue="${3:-}"
template=".github/pull_request_template.md"

base_log="$(mktemp)"
head_log="$(mktemp)"
changes="$(mktemp)"
trap 'rm -f "$base_log" "$head_log" "$changes"' EXIT

# A branch without a CHANGELOG.md counts as an empty one.
git show "$base:CHANGELOG.md" > "$base_log" 2> /dev/null || : > "$base_log"
git show "$head:CHANGELOG.md" > "$head_log" 2> /dev/null || : > "$head_log"

# Head lines the base doesn't have, kept under their "###" heading. Lines in a version section other than
# [Unreleased] get the version in bold above them, so a PR that cuts a release shows where entries went.
awk -v base_file="$base_log" '
  function heading(text) { if (out) print ""; print text; print ""; out = 1 }
  { sub(/\r$/, "") }
  FILENAME == base_file { seen[$0] = 1; next }
  /^## /            { h2 = $0; h3 = ""; next }
  /^### /           { h3 = $0; next }
  /^[[:space:]]*$/  { next }
  h2 == ""          { next }
  !($0 in seen) {
    if (h2 != shown_h2) {
      shown_h2 = h2; shown_h3 = ""
      if (h2 != "## [Unreleased]") { label = h2; sub(/^## +/, "", label); heading("**" label "**") }
    }
    if (h3 != shown_h3) { shown_h3 = h3; if (h3 != "") heading(h3) }
    print; out = 1
  }
' "$base_log" "$head_log" > "$changes"
[ -s "$changes" ] || echo "_No new entries in CHANGELOG.md._" > "$changes"

if [ -n "$update_file" ]; then
  # Keep every line of the body except those between the markers, which become the current changes.
  tr -d '\r' < "$update_file" | awk -v changes="$changes" -v start="$start_marker" -v end="$end_marker" '
    $0 == start { print; while ((getline line < changes) > 0) print line; skipping = 1; found = 1; next }
    $0 == end   { skipping = 0; closed = 1 }
    !skipping   { print }
    END { if (!found || !closed) { print "The body has no " start " ... " end " section." > "/dev/stderr"; exit 3 } }
  '
  exit 0
fi

# Fill the template: drop its one-line <!-- hints --> (but keep <!-- pr-body:... --> markers), put the issue link and
# the changes (between the markers) under "## What and why", then squeeze the blank lines the removed hints leave behind.
awk -v changes="$changes" -v issue="$issue" -v start="$start_marker" -v end="$end_marker" '
  { sub(/\r$/, "") }
  /^[[:space:]]*<!--.*-->[[:space:]]*$/ && !/^<!-- pr-body:/ { next }
  { print }
  $0 == "## What and why" {
    print ""
    if (issue != "") { print "Fixes #" issue; print "" }
    print start
    while ((getline line < changes) > 0) print line
    print end
  }
' "$template" | cat -s | sed '/./,$!d'
