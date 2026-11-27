#!/usr/bin/env bash
# Build dc1/dc2 with AVD without connecting to lab devices, then compare outputs to committed files.
#
#   ./ci/offline_build.sh            # Build + drift check (exit 1 on differences)
#   ./ci/offline_build.sh --no-check # Build only
#
# CI (GitHub runners) has neither the lab password nor the vault key. The build does not use
# the real password, but vault_password_file in ansible.cfg and "{{ vault_ansible_password }}"
# references in group_vars require both files to exist. Create dummy values only when missing.
# Never overwrite real .vault_pass.txt / vault.yml files already created in the local lab.
set -euo pipefail
cd "$(dirname "$0")/.."

created=()
if [ ! -e .vault_pass.txt ]; then
  echo "ci-dummy-vault-key" > .vault_pass.txt && created+=(.vault_pass.txt)
fi
for f in sites/dc1/group_vars/dc1/vault.yml sites/dc2/group_vars/dc2/vault.yml; do
  if [ ! -e "$f" ]; then
    echo 'vault_ansible_password: "ci-dummy-not-a-real-password"' > "$f" && created+=("$f")
  fi
done
cleanup() { [ ${#created[@]} -eq 0 ] || rm -f "${created[@]}"; }
trap cleanup EXIT

make build_dc1
make build_dc2

[ "${1:-}" = "--no-check" ] && exit 0

paths=(sites/dc1/intended sites/dc2/intended sites/dc1/documentation sites/dc2/documentation)
changes=$(git status --porcelain -- "${paths[@]}")
if [ -n "$changes" ]; then
  echo
  echo "✘ Build outputs differ from the committed intended/documentation files."
  echo "  After editing group_vars, run 'make build_dc1 build_dc2' and commit the generated files too."
  echo "$changes"
  git --no-pager diff --stat -- "${paths[@]}"
  exit 1
fi
echo "✔ Build outputs match the committed intended/documentation files."
