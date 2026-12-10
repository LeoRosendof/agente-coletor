"""Testes do comando de status (host ativo/silencioso) e do watchdog do systemd."""
import asyncio
import os
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agente.cliente import Agente
from agente.fila import Fila
from agente.watchdog import Watchdog, notificar_systemd
from servidor import status
from servidor.armazenamento import Armazenamento


def metrica(host, id_):
    return {"id": id_, "host": host, "timestamp": 1.0, "cpu_percent": 10.0,
            "memoria": {"percent": 20.0}, "disco": {"percent": 30.0}}


# ---------- status ----------

def test_status_ativo_e_silencioso(tmp_path):
    db = str(tmp_path / "m.db")
    banco = Armazenamento(db)
    banco.salvar(metrica("a", "1"))
    banco.salvar(metrica("a", "2"))
    banco.salvar(metrica("b", "3"))
    banco.fechar()
    agora = time.time()
    linhas = {l["host"]: l for l in status.calcular_status(db, silencio=60, agora=agora + 5)}
    assert linhas["a"]["situacao"] == "ATIVO" and linhas["a"]["total"] == 2
    assert linhas["b"]["situacao"] == "ATIVO"
    # 2 minutos depois, sem nada novo: os dois ficam silenciosos
    linhas = status.calcular_status(db, silencio=60, agora=agora + 120)
    assert all(l["situacao"] == "SILENCIOSO" for l in linhas)


def test_status_codigo_de_saida(tmp_path, capsys):
    db = str(tmp_path / "m.db")
    banco = Armazenamento(db)
    banco.salvar(metrica("a", "1"))
    banco.fechar()
    assert status.main(["--db", db, "--silencio", "60"]) == 0
    time.sleep(1.1)
    assert status.main(["--db", db, "--silencio", "1"]) == 2      # silencioso
    assert "SILENCIOSO" in capsys.readouterr().out
    assert status.main(["--db", str(tmp_path / "nao_existe.db")]) == 1


def test_status_nao_cria_nem_altera_o_banco(tmp_path):
    db = tmp_path / "m.db"
    Armazenamento(str(db)).fechar()
    antes = db.read_bytes()
    status.calcular_status(str(db), 60)
    assert db.read_bytes() == antes


# ---------- watchdog ----------

def test_watchdog_desligado_fora_do_systemd(monkeypatch):
    monkeypatch.delenv("WATCHDOG_USEC", raising=False)
    monkeypatch.delenv("NOTIFY_SOCKET", raising=False)
    assert not Watchdog().ativo
    assert notificar_systemd("READY=1") is False


def test_watchdog_so_envia_enquanto_ha_progresso():
    enviados = []
    wd = Watchdog(notificar=enviados.append, periodo=0.2)

    async def cenario():
        parar = asyncio.Event()
        tarefa = asyncio.create_task(wd.executar(parar))
        for _ in range(6):               # laco principal avancando: sinais de vida saem
            wd.progresso()
            await asyncio.sleep(0.05)
        com_progresso = enviados.count("WATCHDOG=1")
        await asyncio.sleep(0.35)        # laco "travado" (ninguem chama progresso()); folga de 1 periodo
        apos_folga = enviados.count("WATCHDOG=1")
        await asyncio.sleep(0.5)         # janela em que o travamento ja esta caracterizado
        parar.set()
        await tarefa
        return com_progresso, apos_folga

    com_progresso, apos_folga = asyncio.run(cenario())
    assert com_progresso >= 1
    assert enviados.count("WATCHDOG=1") == apos_folga   # nenhum sinal novo depois da folga


def test_notificacao_chega_ao_socket_do_systemd(tmp_path, monkeypatch):
    caminho = str(tmp_path / "notify.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as srv:
        srv.bind(caminho)
        srv.settimeout(2)
        monkeypatch.setenv("NOTIFY_SOCKET", caminho)
        monkeypatch.setenv("WATCHDOG_USEC", "400000")
        monkeypatch.delenv("WATCHDOG_PID", raising=False)
        wd = Watchdog()
        assert wd.ativo and wd.periodo == 0.4
        wd.pronto()
        assert srv.recv(100) == b"READY=1"


def test_agente_travado_para_de_dar_sinal_de_vida(tmp_path):
    """Coleta que trava (processo vivo, sem progresso): o watchdog deixa de enviar."""
    enviados = []
    wd = Watchdog(notificar=enviados.append, periodo=0.4)
    chamadas = {"n": 0}

    def coletor_que_trava():
        chamadas["n"] += 1
        if chamadas["n"] > 2:
            time.sleep(1.5)              # trava a coleta
        return metrica("x", None) | {"id": None}

    async def cenario():
        parar = asyncio.Event()
        agente = Agente("127.0.0.1", 1, 0.1, Fila(str(tmp_path / "f.db")),
                        coletor=coletor_que_trava, timeout=0.1, backoff_base=0.01,
                        progresso=wd.progresso)
        t_wd = asyncio.create_task(wd.executar(parar))
        t_ag = asyncio.create_task(agente.executar(parar))
        await asyncio.sleep(0.2)
        assert enviados.count("WATCHDOG=1") >= 1      # saudavel: ha sinais de vida
        await asyncio.sleep(0.7)         # a coleta travou; passa a folga de 1 periodo
        antes = enviados.count("WATCHDOG=1")
        await asyncio.sleep(0.6)         # coleta ainda travada nesse intervalo
        depois = enviados.count("WATCHDOG=1")
        parar.set()
        await asyncio.gather(t_wd, t_ag)
        return antes, depois

    antes, depois = asyncio.run(cenario())
    assert depois == antes               # sinais cessaram durante o travamento
