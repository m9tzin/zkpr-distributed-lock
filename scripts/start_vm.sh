#!/usr/bin/env bash
set -euo pipefail

VM_NAME="zookeeper-vm"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

if limactl list -q | grep -qx "${VM_NAME}"; then
  echo "Iniciando VM existente '${VM_NAME}'..."
  limactl start "${VM_NAME}"
else
  echo "Criando e iniciando VM Ubuntu 24.04 '${VM_NAME}' com a pasta do projeto montada..."
  limactl start --name="${VM_NAME}" \
    --cpus=2 \
    --memory=2 \
    --containerd=none \
    --mount-only "${PROJECT_DIR}:w" \
    --tty=false \
    template:ubuntu-24.04
fi

echo ""
echo "VM '${VM_NAME}' pronta!"
echo "Para acessar a VM Linux, execute:"
echo "  limactl shell ${VM_NAME}"
echo "Dentro da VM, a pasta do projeto está em:"
echo "  cd ${PROJECT_DIR}"
