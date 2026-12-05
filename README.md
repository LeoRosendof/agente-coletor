# agente-coletor

Agente que coleta metricas do sistema operacional (CPU, memoria, disco e processos)
e as envia a um servidor central por sockets TCP. Projeto em desenvolvimento.

## Plano
1. [x] Coleta de metricas (`agente/coletor.py`)
2. [x] Servidor TCP (asyncio) que recebe varios agentes e grava em SQLite
3. [ ] Servico em background: unit do systemd (Linux) e tarefa agendada via PowerShell (Windows)
4. [ ] Fila local e reconexao automatica quando o servidor cai
5. [ ] Testes automatizados e documentacao
6. [ ] Opcional: TLS

## Como rodar a etapa 1
```bash
pip install -r requirements.txt
python -m agente.coletor      # imprime uma coleta em JSON
python -m pytest tests -q     # testes
```

## Etapa 2: servidor e envio por sockets
Protocolo: cada mensagem e `[4 bytes com o tamanho][JSON UTF-8]`; o servidor responde com um ACK
(`{"status": "ok"}` ou `{"status": "erro", "motivo": ...}`) depois de gravar.

```bash
# terminal 1: servidor
python -m servidor.servidor --porta 9000 --db metricas.db

# terminal 2: agente (uma coleta a cada 5 s)
python -m agente.cliente --servidor 127.0.0.1:9000 --intervalo 5

# conferir o que foi gravado
sqlite3 metricas.db "select host, cpu_percent, memoria_percent from metricas order by id desc limit 5"
```

Estrutura: `agente/protocolo.py` (formato das mensagens), `servidor/servidor.py` (conexoes),
`servidor/armazenamento.py` (SQLite), `agente/cliente.py` (envio).
