#!/usr/bin/env python3
"""
Processo cliente independente que disputa acesso a um recurso compartilhado
usando exclusão mútua coordenada pelo Apache ZooKeeper.

Fluxo de cada processo:
  1. Conecta-se ao servidor ZooKeeper
  2. Solicita acesso ao recurso compartilhado (criando znode efêmero sequencial)
  3. Aguarda sua vez caso o recurso esteja ocupado (via Watch no predecessor)
  4. Executa a seção crítica (leitura, espera simulada e incremento do contador em arquivo)
  5. Libera o recurso (remove seu znode efêmero) e encerra a conexão
"""

from __future__ import annotations

import argparse
from datetime import datetime
import logging
import os
from pathlib import Path
import sys
import time

from kazoo.client import KazooClient

# Permite executar tanto via `python3 src/client.py` quanto `python3 -m src.client`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.zk_lock import DistributedLock


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s.%(msecs)03d | %(levelname)-5s | %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )
    # Reduz ruído interno do Kazoo para deixar os logs do experimento limpos no vídeo
    logging.getLogger("kazoo").setLevel(logging.WARNING)


def read_counter_and_history(resource_file: Path) -> tuple[int, list[str]]:
    """Lê o valor atual do contador e o histórico de acessos do arquivo compartilhado."""
    if not resource_file.exists():
        return 0, []

    lines = resource_file.read_text(encoding="utf-8").splitlines()
    if not lines:
        return 0, []

    counter = 0
    history_lines: list[str] = []
    for line in lines:
        if line.startswith("CONTADOR="):
            counter = int(line.split("=", 1)[1].strip())
        elif line.strip():
            history_lines.append(line)

    return counter, history_lines


def execute_critical_section(
    client_id: str,
    znode_name: str,
    resource_file: Path,
    hold_seconds: float,
    round_num: int,
) -> None:
    """
    Executa uma operação não-atômica (ler -> processar -> escrever) sobre o arquivo
    compartilhado. Sem exclusão mútua, execuções concorrentes perderiam incrementos
    (lost update) e teriam intervalos sobrepostos no log.
    """
    resource_file.parent.mkdir(parents=True, exist_ok=True)

    entry_ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    current_value, history = read_counter_and_history(resource_file)
    logging.info(
        "[%s] >>> ENTRANDO NA SEÇÃO CRÍTICA (rodada %d) | contador lido = %d | mantendo recurso por %.1fs...",
        client_id,
        round_num,
        current_value,
        hold_seconds,
    )

    # Simula processamento dentro da seção crítica (torna a disputa visível nos terminais e no zkCli.sh)
    time.sleep(hold_seconds)

    new_value = current_value + 1
    exit_ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]

    audit_entry = (
        f"[{entry_ts} -> {exit_ts}] "
        f"cliente={client_id:<10} pid={os.getpid():<6} "
        f"znode={znode_name} rodada={round_num} "
        f"contador: {current_value} -> {new_value}"
    )
    history.append(audit_entry)

    content = f"CONTADOR={new_value}\n" + "\n".join(history) + "\n"
    resource_file.write_text(content, encoding="utf-8")

    logging.info(
        "[%s] <<< SAINDO DA SEÇÃO CRÍTICA   (rodada %d) | contador atualizado: %d -> %d",
        client_id,
        round_num,
        current_value,
        new_value,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Cliente de exclusão mútua distribuída com Apache ZooKeeper."
    )
    parser.add_argument(
        "--id",
        required=True,
        help="Identificador único do processo cliente (ex.: C1, C2, C3).",
    )
    parser.add_argument(
        "--hosts",
        default="127.0.0.1:2181",
        help="Endereço do servidor ZooKeeper (padrão: 127.0.0.1:2181).",
    )
    parser.add_argument(
        "--lock-path",
        default="/locks",
        help="Znode pai usado para coordenar os locks (padrão: /locks).",
    )
    parser.add_argument(
        "--resource",
        default=str(PROJECT_ROOT / "shared" / "recurso.txt"),
        help="Caminho do arquivo que representa o recurso compartilhado.",
    )
    parser.add_argument(
        "--hold-seconds",
        type=float,
        default=4.0,
        help="Tempo (em segundos) dentro da seção crítica (padrão: 4.0).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Atraso inicial (em segundos) antes de solicitar o lock (padrão: 0.0).",
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=1,
        help="Quantidade de vezes que o cliente solicita o recurso (padrão: 1).",
    )
    return parser.parse_args()


def main() -> int:
    configure_logging()
    args = parse_args()
    resource_file = Path(args.resource)

    if args.delay > 0:
        logging.info(
            "[%s] Aguardando %.1fs antes de iniciar solicitação...",
            args.id,
            args.delay,
        )
        time.sleep(args.delay)

    logging.info(
        "[%s] (PID=%d) Conectando ao ZooKeeper em %s...",
        args.id,
        os.getpid(),
        args.hosts,
    )
    zk = KazooClient(hosts=args.hosts, timeout=10.0)
    try:
        zk.start(timeout=10.0)
        logging.info("[%s] Conectado ao servidor ZooKeeper com sucesso.", args.id)

        for round_num in range(1, args.rounds + 1):
            lock = DistributedLock(
                zk=zk,
                lock_root=args.lock_path,
                client_id=args.id,
            )
            with lock:
                execute_critical_section(
                    client_id=args.id,
                    znode_name=lock.node_name or "",
                    resource_file=resource_file,
                    hold_seconds=args.hold_seconds,
                    round_num=round_num,
                )

        logging.info("[%s] Todas as operações concluídas com sucesso.", args.id)
        return 0
    except KeyboardInterrupt:
        logging.warning("[%s] Execução interrompida pelo usuário (Ctrl+C).", args.id)
        return 130
    finally:
        if zk.connected:
            zk.stop()
        zk.close()
        logging.info("[%s] Conexão com o ZooKeeper encerrada.", args.id)


if __name__ == "__main__":
    raise SystemExit(main())
