#!/usr/bin/env bash
# Reinstall lab dependencies that are lost when ATD restarts.
# Installs the Ansible AVD/CVP collections, pyavd/anta Python packages, and Claude Code CLI.
set -euo pipefail

AVD_VERSION="6.5.0"
CVP_VERSION="3.12.0"

echo "== [1/3] Install Ansible collections (arista.avd:==${AVD_VERSION}, arista.cvp:==${CVP_VERSION}) =="
ansible-galaxy collection install "arista.avd:==${AVD_VERSION}" "arista.cvp:==${CVP_VERSION}"

echo "== [2/3] Install Python packages (pyavd, anta, dependencies) =="
python3 -m pip install --upgrade \
  "pyavd==${AVD_VERSION}" \
  "pyavd-utils==0.0.13" \
  "python-socks[asyncio]>=2.7.2" \
  "anta[cli]==1.11.0" \
  "distlib>=0.3.9"

echo "== [3/3] Install Claude Code CLI =="
if command -v claude >/dev/null 2>&1; then
  echo "The claude command already exists ($(command -v claude)). To reinstall, run this manually:"
  echo "  curl -fsSL https://claude.ai/install.sh | bash"
else
  curl -fsSL https://claude.ai/install.sh | bash
fi

echo
echo "Installation complete. Set LABPASSPHRASE and encrypt it with ansible-vault separately (see README.md STEP #3):"
echo '  export LABPASSPHRASE=`cat /home/coder/.config/code-server/config.yaml| grep "password:" | awk '"'"'{print $2}'"'"'`'
echo '  openssl rand -base64 24 > .vault_pass.txt && chmod 600 .vault_pass.txt'
echo '  for f in sites/dc1/group_vars/dc1/vault.yml sites/dc2/group_vars/dc2/vault.yml \'
echo '           sites/srv6-dc1/group_vars/dc1_srv6/vault.yml; do'
echo '    ansible-vault encrypt_string \'
echo '      "$LABPASSPHRASE" --name '"'"'vault_ansible_password'"'"' > "$f"'
echo '  done'
