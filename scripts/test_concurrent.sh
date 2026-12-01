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
echo "  TESTE 2 – ACESSO CONCORRENTE (3 processos independentes)"
echo "============================================================"
echo "Disparando Cliente-1, Cliente-2 e Cliente-3 em intervalos próximos..."
echo ""

"${PYTHON_BIN}" "${PROJECT_DIR}/src/client.py" \
  --id "Cliente-1" \
  --delay 0.0 \
  --hold-seconds 3.0 \
  --resource "${RESOURCE_FILE}" &
PID1=$!

"${PYTHON_BIN}" "${PROJECT_DIR}/src/client.py" \
  --id "Cliente-2" \
  --delay 0.4 \
  --hold-seconds 3.0 \
  --resource "${RESOURCE_FILE}" &
PID2=$!

"${PYTHON_BIN}" "${PROJECT_DIR}/src/client.py" \
  --id "Cliente-3" \
  --delay 0.8 \
  --hold-seconds 3.0 \
  --resource "${RESOURCE_FILE}" &
PID3=$!

echo "PIDs dos processos clientes independentes: ${PID1}, ${PID2}, ${PID3}"
echo ""

wait "${PID1}" "${PID2}" "${PID3}"

echo ""
echo "============================================================"
echo "  RESULTADO FINAL DO RECURSO COMPARTILHADO"
echo "============================================================"
cat "${RESOURCE_FILE}"
