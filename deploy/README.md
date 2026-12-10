# Instalacao como servico

## Linux (systemd)
```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin agente
sudo mkdir -p /opt/agente-coletor && sudo cp -r agente servidor requirements.txt /opt/agente-coletor/
cd /opt/agente-coletor && sudo python3 -m venv .venv && sudo .venv/bin/pip install psutil
sudo cp deploy/linux/*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now servidor-coletor agente-coletor   # servidor so na maquina central
systemctl status agente-coletor
journalctl -u agente-coletor -f                               # logs
# a unit usa Type=notify + WatchdogSec=30: agente travado (nao so morto) tambem e reiniciado
```
Ajuste `--servidor host:porta` no `ExecStart` do agente se o servidor for outra maquina.

## Windows (PowerShell como Administrador)
```powershell
# 1) copie o projeto para C:\agente-coletor e crie o ambiente virtual
py -m venv C:\agente-coletor\.venv
C:\agente-coletor\.venv\Scripts\pip install psutil
# 2) registre a tarefa (inicia no boot, como SYSTEM, reinicia se falhar)
.\deploy\windows\instalar-agente.ps1 -Servidor 192.168.0.10:9000
# remover
.\deploy\windows\desinstalar-agente.ps1
```
No Windows o agente roda como **Tarefa Agendada**, nao como Windows Service nativo: um servico
de verdade precisa responder ao Service Control Manager (por exemplo, empacotando com NSSM ou
pywin32). A tarefa cobre o mesmo objetivo (iniciar no boot e reiniciar) com menos dependencias.
