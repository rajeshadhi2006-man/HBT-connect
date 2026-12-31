#!/usr/bin/env bash
# HTB Connect — Kali Linux Guest Setup Script (run INSIDE your Kali Linux VM)
# Prepares OpenSSH, OpenVPN, Python venv, and authorized reconnaissance tools without overwriting existing configs.

set -euo pipefail

echo "=== HTB Connect Kali Linux Guest Setup ==="

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "Error: Run this script inside your Kali Linux VM, not on Windows."
  exit 1
fi

echo "[1/4] Updating apt metadata and checking required tools..."
sudo apt-get update -y
sudo apt-get install -y openssh-server openvpn nmap smbclient dnsutils net-tools iproute2 traceroute python3-venv python3-pip

echo "[2/4] Ensuring SSH service is enabled (non-destructive)..."
sudo systemctl enable ssh
sudo systemctl start ssh

echo "[3/4] Preparing Kali agent directory (~/.htb-connect-agent)..."
AGENT_DIR="${HOME}/.htb-connect-agent"
mkdir -p "${AGENT_DIR}/ovpn"
chmod 700 "${AGENT_DIR}" "${AGENT_DIR}/ovpn"

if [[ ! -d "${AGENT_DIR}/.venv" ]]; then
  python3 -m venv "${AGENT_DIR}/.venv"
fi

echo "[4/5] Configuring scoped sudoers rule for OpenVPN (non-destructive)..."
OPENVPN_BIN="$(command -v openvpn || echo /usr/sbin/openvpn)"
KILL_BIN="/usr/bin/kill"
if [[ ! -x "${KILL_BIN}" && -x /bin/kill ]]; then
  KILL_BIN="/bin/kill"
fi
SUDOERS_FILE="/etc/sudoers.d/htb-connect-openvpn"
echo "${USER} ALL=(root) NOPASSWD: ${OPENVPN_BIN}, ${KILL_BIN}" | sudo tee "${SUDOERS_FILE}" >/dev/null
sudo chmod 440 "${SUDOERS_FILE}"
if sudo visudo -cf "${SUDOERS_FILE}" >/dev/null 2>&1; then
  echo "Verified ${SUDOERS_FILE} for passwordless OpenVPN control."
else
  echo "Warning: ${SUDOERS_FILE} failed visudo validation; removing."
  sudo rm -f "${SUDOERS_FILE}"
fi

echo "[5/5] Verifying network interfaces..."
ip -brief addr

echo "Kali setup complete. Note your Kali IP/SSH username for Phase 2 connection."
