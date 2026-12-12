#!/usr/bin/env bash
# Builds a pull request body from .github/pull_request_template.md. Under "What and why" it puts the
# CHANGELOG.md lines that <head-ref> adds over <base-ref>, under their "### Added"-style headings.
# Used by create-pr.yml; run it locally to preview a body.
#
# Usage: .github/scripts/pr-body.sh <base-ref> <head-ref> [issue-number] > body.md
set -euo pipefail

if [ $# -lt 2 ]; then
  echo "Usage: $0 <base-ref> <head-ref> [issue-number]" >&2
  exit 2
fi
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

# Fill the template: drop its one-line <!-- hints -->, put the issue link and the changes under
# "## What and why", then squeeze the blank lines the removed hints leave behind.
awk -v changes="$changes" -v issue="$issue" '
  { sub(/\r$/, "") }
  /^[[:space:]]*<!--.*-->[[:space:]]*$/ { next }
  { print }
  $0 == "## What and why" {
    print ""
    if (issue != "") { print "Fixes #" issue; print "" }
    while ((getline line < changes) > 0) { print line; any = 1 }
    if (!any) print "_No new entries in CHANGELOG.md._"
  }
' "$template" | cat -s | sed '/./,$!d'
