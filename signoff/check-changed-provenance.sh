#!/usr/bin/env bash
# Compare the pull request trial merge with its first parent.
set -euo pipefail
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT

git diff --name-only -z --diff-filter=ACMT --no-renames HEAD^1 HEAD -- \
  ':(glob)sim/*/records/*.md' ':(glob)sim/*/klt-sim/**' \
  ':(glob)sim/*/netlist-snapshots/**' ':(glob)signoff/**' > "$scratch/paths"

# Materialize each blob as a regular file. For a symlink the committed
# evidence is the target string, even if the destination exists locally.
while IFS= read -r -d '' file; do
  mkdir -p "$scratch/${file%/*}"
  git cat-file blob "HEAD:$file" > "$scratch/$file"
done < "$scratch/paths"

git diff --name-only -z --diff-filter=ACMT --no-renames HEAD^1 HEAD -- \
  ':(glob)sim/*/klt-sim/**/report.json' > "$scratch/reports"
(
  cd "$scratch"
  xargs -0 -r "${KLT:-klt}" env-provenance scan --format json -- < paths \
    | jq -c '{status, leak_count, files: [.files[]? | select(.leaks | length > 0) | .file]}'
  xargs -0 -r "${KLT:-klt}" env-provenance lint-envelope --format json -- < reports \
    | jq -c '{status, finding_count, files: [.files[]? | select(.findings | length > 0) | {file, fields: [.findings[].field]}]}'
)
