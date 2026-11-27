#!/usr/bin/env bash
# Print a Markdown summary of deployed device configuration changes relative to the PR base branch.
# Uses rendered configurations (.cfg), rather than group_vars (YAML), to show changes from the device perspective.
#
#   ./ci/config_diff_summary.sh origin/main >> "$GITHUB_STEP_SUMMARY"
set -euo pipefail
cd "$(dirname "$0")/.."
base="${1:-origin/main}"
max_lines="${MAX_DIFF_LINES:-400}"

paths=(sites/dc1/intended/configs sites/dc2/intended/configs
       sites/dc1/dci_configs sites/dc2/dci_configs sites/dc1/host_configs sites/dc2/host_configs)
files=$(git diff --name-only "$base"...HEAD -- "${paths[@]}")

echo "## Device configuration changes (base: \`$base\`)"
echo
if [ -z "$files" ]; then
  echo "No device configuration changes — this PR does not change configurations deployed to devices."
  exit 0
fi
echo "| Device | Added | Deleted |"
echo "|---|---:|---:|"
git diff --numstat "$base"...HEAD -- "${paths[@]}" | while read -r add del f; do
  echo "| \`$(basename "$f" .cfg)\` | +$add | -$del |"
done
echo
echo "<details><summary>View full configuration diff</summary>"
echo
echo '```diff'
# If head exits first, git exits with SIGPIPE (141); guard against triggering pipefail.
{ git --no-pager diff --no-color "$base"...HEAD -- "${paths[@]}" || true; } | head -n "$max_lines" || true
echo '```'
total=$(git diff "$base"...HEAD -- "${paths[@]}" | wc -l)
if [ "$total" -gt "$max_lines" ]; then
  echo "_(Showing ${max_lines} of ${total} lines — see config-diff.patch in Artifacts for the full diff)_"
fi
echo "</details>"
