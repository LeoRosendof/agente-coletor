# agente-coletor

Agente que coleta metricas do sistema operacional (CPU, memoria, disco e processos)
e as envia a um servidor central por sockets TCP. Projeto em desenvolvimento.

## Plano
1. [x] Coleta de metricas (`agente/coletor.py`)
2. [ ] Servidor TCP que recebe varios agentes e grava em SQLite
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
