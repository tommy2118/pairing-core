#!/usr/bin/env bash
# Lists what a reviewer's eye goes to first in a branch: every new name, every comment that sits on
# a new method, every foreign key, query keys in URL helpers, and new views beside siblings.
# Usage: extract.sh [base]   (default: the open PR's base, else origin/master)
set -u
cd "$(git rev-parse --show-toplevel)"
base="${1:-}"
if [[ -z "$base" ]]; then
  base="origin/$(gh pr view --json baseRefName -q .baseRefName 2>/dev/null || echo master)"
fi
mb=$(git merge-base "$base" HEAD)
paths=(app config lib db)
added() { git diff --unified=0 "$mb"..HEAD -- "${paths[@]}" | awk '
  /^\+\+\+ b\// { file = substr($0, 7); next }
  /^@@/ { split($3, a, ","); line = substr(a[1], 2); next }
  /^\+/ { print file ":" line ":" substr($0, 2); line++ }'; }
ADDED=$(added)
section() { printf '\n## %s\n\n' "$1"; }

printf '# Pre-review extraction\n\nBase: `%s` (merge base `%s`), head `%s`.\n' "$base" "${mb:0:7}" "$(git rev-parse --short HEAD)"

section "New names, and whether they appear anywhere else"
glossary=$(ls docs/UBIQUITOUS_LANGUAGE.md 2>/dev/null || true)
printf '%s\n' "$ADDED" | awk -F: '
  { loc = $1 ":" $2; body = $0; sub(/^[^:]+:[0-9]+:/, "", body); n = "" }
  match(body, /^[[:space:]]*def (self\.)?[A-Za-z_][A-Za-z0-9_?!=]*/) {
    n = substr(body, RSTART, RLENGTH); sub(/^[[:space:]]*def (self\.)?/, "", n)
    if (n !~ /^(initialize|up|down|change)$/) print loc, n
    next }
  match(body, /^[[:space:]]*(class|module) [A-Za-z:]+/) {
    n = substr(body, RSTART, RLENGTH); sub(/^[[:space:]]*(class|module) /, "", n); print loc, n; next }
  match(body, /^[[:space:]]*[A-Z][A-Z0-9_]+ *=([^=~]|$)/) {
    n = substr(body, RSTART, RLENGTH); sub(/^[[:space:]]*/, "", n); sub(/[ =].*$/, "", n); print loc, n; next }
  { if (match(body, /param: *:[a-z_]+/)) { n = substr(body, RSTART, RLENGTH); sub(/^param: *:/, "", n); print loc, n }
    while (match(body, /data-[a-z0-9-]+/)) { print loc, substr(body, RSTART, RLENGTH); body = substr(body, RSTART + RLENGTH) } }' \
  | while read -r loc name; do
      [[ -z "${name:-}" ]] && continue
      before=$(git grep -w -c -- "$name" "$mb" -- app config lib 2>/dev/null | awk -F: '{s+=$NF} END {print s+0}')
      in_glossary=$([[ -n "$glossary" ]] && grep -qw -- "$name" "$glossary" && echo "in glossary" || echo "not in glossary")
      printf -- '- `%s` at %s: %s uses before this branch, %s\n' "$name" "$loc" "$before" "$in_glossary"
    done | sort -u

section "Comments added directly above a new method (does the name need them?)"
printf '%s\n' "$ADDED" | awk -F: '
  { body = $0; sub(/^[^:]+:[0-9]+:/, "", body) }
  $1 != pf || $2 != pl + 1 { text = ""; start = "" }  # a gap between added lines ends a comment block
  { pf = $1; pl = $2 }
  body ~ /^[[:space:]]*#/ { if (start == "") start = $1 ":" $2; text = text body "\n"; next }
  body ~ /^[[:space:]]*def / && text != "" { printf "- %s\n```\n%s%s\n```\n", start, text, body }
  { text = ""; start = "" }'

section "Every comment added in Ruby and JavaScript (could a name, a test or the commit message say it?)"
printf '%s\n' "$ADDED" | awk -F: '
  { body = $0; sub(/^[^:]+:[0-9]+:/, "", body) }
  $1 ~ /\.(rb|rake)$/ && body ~ /^[[:space:]]*#/ && body !~ /^[[:space:]]*#[[:space:]]*(frozen_string_literal|encoding|typed|rubocop:)/ && body !~ /^#!/ { print "- " $1 ":" $2 ":" body; next }
  $1 ~ /\.(js|ts)$/ && body ~ /^[[:space:]]*\/\// { print "- " $1 ":" $2 ":" body }'

section "Class methods (does each one use its class?)"
printf '%s\n' "$ADDED" | grep -E ':[[:space:]]*def self\.' | sed -E 's/^([^:]+:[0-9]+):[[:space:]]*/- \1 `/; s/$/`/' || true

section "Foreign keys and dependents added"
printf '%s\n' "$ADDED" | grep -E 'foreign_key|add_reference|references|dependent:' | sed 's/^/- /' || true

section "Keys passed to URL helpers (context that a caller could drop?)"
printf '%s\n' "$ADDED" | grep -E '_(path|url)\(' | grep -oE '^[^:]+:[0-9]+|[a-z_]+: ' | paste -sd' ' - | sed 's/ \([a-z][^ ]*:[0-9]\)/\n\1/g' | sed 's/^/- /' || true

section "Params handed to forms and buttons"
printf '%s\n' "$ADDED" | grep -E 'params: *\{' | sed 's/^/- /' || true

section "Template comments added (does one explain what a caller must remember?)"
printf '%s\n' "$ADDED" | grep -E '<%#' | sed 's/^/- /' || true

section "New views and their siblings (a shared partial already used nearby?)"
git diff --name-only --diff-filter=A "$mb"..HEAD -- app/views app/components | while read -r f; do
  d=$(dirname "$f"); printf -- '- %s; siblings: %s\n' "$f" "$(ls "$d" | tr '\n' ' ')"
done

section "Changed files no section above scans (read them in the diff)"
outside=$(git diff --name-only "$mb"..HEAD | grep -vE "^($(IFS='|'; echo "${paths[*]}"))/" || true)
if [[ -n "$outside" ]]; then printf '%s\n' "$outside" | sed 's/^/- /'; else echo "- none"; fi

section "Files changed"
git diff --stat "$mb"..HEAD | tail -1
