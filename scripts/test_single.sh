#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_BIN="${HOME}/venv-zookeeper/bin/python"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="python3"
fi

RESOURCE_FILE="${PROJECT_DIR}/shared/recurso.txt"
rm -f "${RESOURCE_FILE}"

echo "============================================================"
echo "  TESTE 1 – ACESSO INDIVIDUAL (1 processo cliente)"
echo "============================================================"
"${PYTHON_BIN}" "${PROJECT_DIR}/src/client.py" \
  --id "Cliente-1" \
  --hold-seconds 3.0 \
  --resource "${RESOURCE_FILE}"

echo ""
echo "=== Conteúdo final do recurso compartilhado (${RESOURCE_FILE}) ==="
cat "${RESOURCE_FILE}"
