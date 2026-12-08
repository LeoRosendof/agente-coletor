# agente-coletor

Agente que coleta metricas do sistema operacional (CPU, memoria, disco e processos) e as entrega
a um servidor central por sockets TCP, com tolerancia a falhas. Roda como servico em Linux
(systemd) e Windows (Tarefa Agendada via PowerShell).

```
 [agente]  coleta -> fila local (SQLite) --TCP--> [servidor asyncio] -> SQLite
   |                    ^  remove so apos ACK            |
   |                    +--------------- ACK ------------+
   +-- servidor fora? continua coletando, reconecta com backoff exponencial
```

## Como rodar
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m servidor.servidor --porta 9000 --db metricas.db        # terminal 1
.venv/bin/python -m agente.cliente --servidor 127.0.0.1:9000 --intervalo 5  # terminal 2
sqlite3 metricas.db "select host, cpu_percent, memoria_percent from metricas order by id desc limit 5"
.venv/bin/python -m pytest tests -q                                         # 12 testes
```
Como servico: veja [deploy/README.md](deploy/README.md).

## Protocolo
Cada mensagem e `[4 bytes: tamanho, big-endian][JSON UTF-8]` (limite de 1 MB). O prefixo de
tamanho e necessario porque o TCP e um fluxo de bytes e nao preserva as fronteiras das mensagens.
O servidor responde com `{"status": "ok", "duplicada": bool}` ou `{"status": "erro", "motivo": ...}`.

## Decisoes de projeto
| Decisao | Motivo |
|---|---|
| Fila local persistente (SQLite) | Coleta nunca se perde se o servidor cair ou o agente reiniciar |
| Remocao da fila so apos o ACK | Garante entrega "pelo menos uma vez" |
| `id` unico por mensagem + `UNIQUE` no servidor | Reenvio apos ACK perdido nao duplica registro (idempotencia) |
| Backoff exponencial (1 s a 60 s) com jitter | Nao sobrecarrega o servidor; agentes nao reconectam todos juntos |
| `asyncio` no servidor | Uma corrotina por conexao; atende muitos agentes sem uma thread cada |
| Mensagem invalida rejeitada e descartada | Uma mensagem "venenosa" nao trava a fila inteira |
| Limite da fila (10 mil mensagens) | Servidor fora por muito tempo nao enche o disco |
| `SIGTERM` tratado | `systemctl stop` encerra de forma limpa |

## Limitacoes conhecidas
- Sem TLS nem autenticacao: qualquer um que alcance a porta pode enviar metricas (proximo passo: TLS).
- `INSERT` no SQLite e sincrono no loop do servidor; para milhares de agentes, mover para uma
  thread (`asyncio.to_thread`) ou usar outro banco.
- Entrega "pelo menos uma vez": a deduplicacao depende do `id`; nao ha ordenacao global entre agentes.
- A instalacao no Windows foi escrita para o Task Scheduler, mas ainda nao foi testada em uma maquina Windows.
- Fila descarta as mensagens mais antigas ao passar do limite.

## Etapas
1. [x] Coleta de metricas (`agente/coletor.py`)
2. [x] Servidor TCP (asyncio) com SQLite (`servidor/`)
3. [x] Servico em background: systemd e PowerShell (`deploy/`)
4. [x] Fila local, ACK, reconexao com backoff e deduplicacao (`agente/fila.py`, `agente/cliente.py`)
5. [x] Testes automatizados (12) e documentacao
6. [ ] Opcional: TLS
