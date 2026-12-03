#!/usr/bin/env bash
set -euo pipefail

ZK_VERSION="${ZK_VERSION:-3.9.7}"
ZK_DIR="/opt/zookeeper"
ZK_DATA_DIR="/var/lib/zookeeper"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_DIR="${HOME}/venv-zookeeper"

echo "=== [1/5] Atualizando pacotes e instalando OpenJDK 17 e Python 3 ==="
# Logo após o boot da VM o unattended-upgrades segura o lock do dpkg; espera até 10 min
APT_GET="sudo apt-get -o DPkg::Lock::Timeout=600"
${APT_GET} update -qq
${APT_GET} install -y -qq openjdk-17-jre-headless python3 python3-venv python3-pip curl tar

echo "=== [2/5] Baixando Apache ZooKeeper ${ZK_VERSION} ==="
TARBALL="apache-zookeeper-${ZK_VERSION}-bin.tar.gz"
TMP_TAR="/tmp/${TARBALL}"
URL_CDN="https://dlcdn.apache.org/zookeeper/zookeeper-${ZK_VERSION}/${TARBALL}"
URL_ARCHIVE="https://archive.apache.org/dist/zookeeper/zookeeper-${ZK_VERSION}/${TARBALL}"

if [[ ! -f "${TMP_TAR}" ]]; then
  curl -fL --retry 3 -o "${TMP_TAR}.partial" "${URL_CDN}" \
    || curl -fL --retry 3 -o "${TMP_TAR}.partial" "${URL_ARCHIVE}"
  mv "${TMP_TAR}.partial" "${TMP_TAR}"
fi

echo "=== [3/5] Instalando em ${ZK_DIR} e aplicando config/zoo.cfg ==="
sudo rm -rf "${ZK_DIR}"
sudo mkdir -p "${ZK_DIR}" "${ZK_DATA_DIR}"
sudo tar -xzf "${TMP_TAR}" -C "${ZK_DIR}" --strip-components=1
sudo cp "${PROJECT_DIR}/config/zoo.cfg" "${ZK_DIR}/conf/zoo.cfg"
sudo chown -R "$(id -u):$(id -g)" "${ZK_DIR}" "${ZK_DATA_DIR}"

echo "=== [4/5] Configurando PATH do ZooKeeper ==="
sudo tee /etc/profile.d/zookeeper.sh >/dev/null <<EOF
export ZOOKEEPER_HOME=${ZK_DIR}
export PATH=\${ZOOKEEPER_HOME}/bin:\${PATH}
EOF
sudo chmod +x /etc/profile.d/zookeeper.sh

echo "=== [5/5] Criando ambiente virtual Python (${VENV_DIR}) e instalando Kazoo ==="
python3 -m venv "${VENV_DIR}"
"${VENV_DIR}/bin/pip" install --quiet --upgrade pip
"${VENV_DIR}/bin/pip" install --quiet -r "${PROJECT_DIR}/requirements.txt"

echo ""
echo "Instalação concluída com sucesso!"
echo "- Versão instalada:"
"${ZK_DIR}/bin/zkServer.sh" version
echo ""
echo "Para carregar zkServer.sh e zkCli.sh no PATH da sessão atual, execute:"
echo "  source /etc/profile.d/zookeeper.sh"
