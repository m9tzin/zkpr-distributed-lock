# Exclusão Mútua Distribuída com Apache ZooKeeper

Trabalho Final da disciplina **Sistemas Distribuídos I** — implementação e testes de um mecanismo de exclusão mútua distribuída utilizando **Apache ZooKeeper** em ambiente **Linux (Ubuntu 24.04 LTS)**.

## Arquitetura e Funcionamento

A coordenação entre os processos clientes independentes ocorre **exclusivamente via Apache ZooKeeper**, sem uso de mutexes, semáforos ou travas locais de sistema operacional:

1. Cada processo cliente conecta-se ao servidor ZooKeeper (`127.0.0.1:2181`) e garante o znode pai `/locks`.
2. Ao solicitar acesso ao recurso compartilhado (`shared/recurso.txt`), o processo cria um **znode efêmero e sequencial** (`/locks/lock-0000000000`, `/locks/lock-0000000001`, ...).
   - **Efêmero (`ephemeral=True`)**: se o processo falhar inesperadamente, o ZooKeeper remove o znode ao expirar a sessão, evitando *deadlock*.
   - **Sequencial (`sequence=True`)**: define uma ordem FIFO global e única entre solicitações concorrentes.
3. O processo lista os filhos de `/locks`:
   - Se o seu znode for o **menor** número sequencial, ele **adquire o lock** e entra na seção crítica.
   - Caso contrário, instala um **Watch** apenas sobre o **predecessor imediato** (evitando *herd effect*) e aguarda a notificação de remoção.
4. Na seção crítica, o processo lê o contador atual de `shared/recurso.txt`, simula trabalho (`--hold-seconds`), incrementa o contador e registra os timestamps de entrada e saída.
5. Ao terminar, remove seu znode efêmero (`delete`), acordando imediatamente o próximo processo da fila.

## Estrutura do Repositório

```text
zookeeper/
├── config/
│   └── zoo.cfg                 # Configuração do servidor Apache ZooKeeper
├── scripts/
│   ├── start_vm.sh             # Sobe a VM Ubuntu 24.04 no macOS via Lima
│   ├── install_zookeeper.sh    # Instala OpenJDK 17, Apache ZooKeeper e Kazoo no Ubuntu
│   ├── test_single.sh          # Teste 1: Acesso individual (1 processo)
│   └── test_concurrent.sh      # Teste 2: Acesso concorrente (3 processos)
├── src/
│   ├── zk_lock.py              # Implementação do lock distribuído (primitivas do ZooKeeper)
│   └── client.py               # Processo cliente independente
├── requirements.txt            # Dependência Python (kazoo)
└── README.md
```

---

## 1. Preparação do Ambiente Linux (macOS + Lima)

No macOS, criamos uma VM **Ubuntu 24.04 LTS** usando [Lima](https://lima-vm.io/):

```bash
chmod +x scripts/*.sh
./scripts/start_vm.sh
limactl shell zookeeper-vm
```

Dentro da VM Ubuntu, navegue até a pasta do projeto (montada com o mesmo caminho do macOS) e execute o instalador:

```bash
cd /caminho/para/zkpr-distributed-lock
./scripts/install_zookeeper.sh
source /etc/profile.d/zookeeper.sh
```

---

## 2. Etapa 1 – Demonstração do ZooKeeper no Linux

Dentro da VM Ubuntu (`limactl shell zookeeper-vm`):

```bash
# Confirmar ambiente Linux
uname -a
cat /etc/os-release

# 1. Versão do ZooKeeper
zkServer.sh version

# 2. Inicialização e status do servidor ZooKeeper
zkServer.sh start
zkServer.sh status

# 3. Conexão com o cliente de linha de comando
zkCli.sh -server 127.0.0.1:2181
```

Dentro do prompt interativo do `zkCli.sh`:

```text
# 4. Criação de um znode
create /teste "sistemas-distribuidos"

# 5. Consulta e remoção do znode
ls /
get /teste
delete /teste
ls /
quit
```

---

## 3. Etapa 3 – Execução dos Testes

### Teste 1 – Acesso individual
```bash
./scripts/test_single.sh
```

### Teste 2 – Acesso concorrente (3 processos independentes)

**Opção A – Script automatizado (em 1 terminal):**
```bash
./scripts/test_concurrent.sh
```

**Opção B – 3 terminais lado a lado (recomendado para o vídeo demonstrativo):**

Abra 3 terminais no macOS, entre na VM (`limactl shell zookeeper-vm`) em cada um e rode quase ao mesmo tempo:

- **Terminal 1:**
  ```bash
  ~/venv-zookeeper/bin/python src/client.py --id Cliente-1 --hold-seconds 5
  ```
- **Terminal 2:**
  ```bash
  ~/venv-zookeeper/bin/python src/client.py --id Cliente-2 --hold-seconds 5
  ```
- **Terminal 3:**
  ```bash
  ~/venv-zookeeper/bin/python src/client.py --id Cliente-3 --hold-seconds 5
  ```
- **Terminal 4 (opcional — observar a fila de znodes em tempo real):**
  ```bash
  zkCli.sh -server 127.0.0.1:2181 ls /locks
  ```

Ao final, confira `cat shared/recurso.txt` para verificar que:
- Os intervalos `[entrada -> saída]` de cada cliente são completamente disjuntos (exclusão mútua garantida).
- O contador avança sequencialmente (`0 -> 1`, `1 -> 2`, `2 -> 3`) sem perda de atualização.
