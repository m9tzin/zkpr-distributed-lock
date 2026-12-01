"""
Implementação manual de Lock Distribuído (Exclusão Mútua) usando Apache ZooKeeper.

Utiliza exclusivamente operações primitivas do ZooKeeper:
  - create(..., ephemeral=True, sequence=True)  -> znode efêmero e sequencial
  - get_children(...)                           -> descoberta da fila de solicitações
  - exists(..., watch=...)                      -> monitoramento do predecessor imediato
  - delete(...)                                 -> liberação explícita do lock

Nenhum mecanismo local de sincronização entre processos (mutex, flock, semáforo)
é usado para coordenar os clientes. Toda a coordenação acontece via ZooKeeper.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Optional

from kazoo.client import KazooClient
from kazoo.exceptions import NoNodeError
from kazoo.protocol.states import WatchedEvent


logger = logging.getLogger(__name__)


def _sequence_number(znode_name: str, prefix: str) -> int:
    """Extrai o número sequencial atribuído pelo ZooKeeper ao znode."""
    suffix = znode_name[len(prefix) :]
    return int(suffix)


class DistributedLock:
    """Lock distribuído FIFO baseado em znodes efêmeros e sequenciais no ZooKeeper."""

    def __init__(
        self,
        zk: KazooClient,
        lock_root: str = "/locks",
        client_id: str = "cliente",
        node_prefix: str = "lock-",
    ) -> None:
        self.zk = zk
        self.lock_root = lock_root.rstrip("/")
        self.client_id = client_id
        self.node_prefix = node_prefix
        self.node_path: Optional[str] = None
        self.node_name: Optional[str] = None

    def acquire(self) -> str:
        """
        Solicita o lock distribuído no ZooKeeper e bloqueia até que este processo
        seja o detentor do menor znode sequencial na fila.
        """
        # Garante a existência do znode pai persistente (ex.: /locks)
        self.zk.ensure_path(self.lock_root)

        # Cria um znode EFÊMERO e SEQUENCIAL representando a solicitação deste processo.
        # - Efêmero: se o processo cair/travar, o ZooKeeper remove o znode ao expirar a sessão.
        # - Sequencial: o ZooKeeper garante ordem global única (FIFO).
        prefix_path = f"{self.lock_root}/{self.node_prefix}"
        payload = f"client={self.client_id};pid={os.getpid()}".encode("utf-8")
        self.node_path = self.zk.create(
            prefix_path,
            value=payload,
            ephemeral=True,
            sequence=True,
        )
        self.node_name = self.node_path.rsplit("/", 1)[-1]
        logger.info(
            "[%s] Znode efêmero sequencial criado: %s",
            self.client_id,
            self.node_path,
        )

        # Loop de verificação da posição na fila
        while True:
            children = self.zk.get_children(self.lock_root)
            lock_nodes = [c for c in children if c.startswith(self.node_prefix)]
            lock_nodes.sort(key=lambda name: _sequence_number(name, self.node_prefix))

            if self.node_name not in lock_nodes:
                raise RuntimeError(
                    f"Znode {self.node_path} desapareceu antes de adquirir o lock "
                    "(possível perda de sessão com o ZooKeeper)."
                )

            position = lock_nodes.index(self.node_name)

            # Se este processo possui o menor znode sequencial, ele detém o lock
            if position == 0:
                logger.info(
                    "[%s] LOCK ADQUIRIDO! (%s é o menor znode da fila: %s)",
                    self.client_id,
                    self.node_name,
                    lock_nodes,
                )
                return self.node_path

            # Caso contrário, observa APENAS o predecessor imediato (evita efeito manada / herd effect)
            predecessor_name = lock_nodes[position - 1]
            predecessor_path = f"{self.lock_root}/{predecessor_name}"

            # Evento local usado apenas para aguardar o callback assíncrono do Watch do ZooKeeper
            predecessor_released = threading.Event()

            def on_predecessor_event(event: WatchedEvent) -> None:
                logger.info(
                    "[%s] Watch notificado em %s (tipo=%s). Reavaliando fila...",
                    self.client_id,
                    event.path,
                    event.type,
                )
                predecessor_released.set()

            logger.info(
                "[%s] Recurso ocupado (posição %d/%d). Aguardando liberação do predecessor %s...",
                self.client_id,
                position + 1,
                len(lock_nodes),
                predecessor_path,
            )

            stat = self.zk.exists(predecessor_path, watch=on_predecessor_event)
            if stat is None:
                # O predecessor já foi removido entre get_children() e exists();
                # reavalia imediatamente sem bloquear.
                continue

            # Aguarda a notificação do ZooKeeper indicando remoção do predecessor
            while not predecessor_released.wait(timeout=0.5):
                if not self.zk.connected:
                    raise ConnectionError(
                        f"[{self.client_id}] Conexão com o ZooKeeper perdida enquanto aguardava o lock."
                    )

    def release(self) -> None:
        """Libera o lock removendo o znode efêmero deste processo."""
        if not self.node_path:
            return

        path_to_delete = self.node_path
        self.node_path = None
        self.node_name = None

        try:
            self.zk.delete(path_to_delete)
            logger.info(
                "[%s] LOCK LIBERADO (znode removido: %s)",
                self.client_id,
                path_to_delete,
            )
        except NoNodeError:
            logger.warning(
                "[%s] Znode %s já havia sido removido.",
                self.client_id,
                path_to_delete,
            )

    def __enter__(self) -> "DistributedLock":
        self.acquire()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()
