"""Testes de tolerancia a falhas: fila local, reconexao e deduplicacao."""
import asyncio
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agente.cliente import Agente
from agente.fila import Fila
from agente.protocolo import enviar_mensagem, ler_mensagem
from servidor.armazenamento import Armazenamento
from servidor.servidor import iniciar


def metrica_falsa():
    # Um dicionario novo a cada chamada (a fila acrescenta o campo "id" nele).
    return {"host": "teste", "timestamp": 1.0, "cpu_percent": 1.0,
            "memoria": {"percent": 2.0}, "disco": {"percent": 3.0}}


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def esperar(condicao, limite=5.0):
    """Espera ate a condicao ficar verdadeira (evita sleeps fixos nos testes)."""
    fim = asyncio.get_running_loop().time() + limite
    while not condicao():
        assert asyncio.get_running_loop().time() < fim, "tempo esgotado esperando a condicao"
        await asyncio.sleep(0.02)


# ---------- fila ----------

def test_fila_ordem_remocao_e_limite():
    fila = Fila(limite=3)
    ids = [fila.adicionar({"n": i}) for i in range(5)]
    assert len(fila) == 3                      # as 2 mais antigas foram descartadas
    assert fila.proxima()["id"] == ids[2]      # sai na ordem de chegada
    fila.remover(ids[2])
    assert fila.proxima()["id"] == ids[3]


def test_fila_sobrevive_a_reinicio(tmp_path):
    caminho = str(tmp_path / "fila.db")
    fila = Fila(caminho)
    msg_id = fila.adicionar({"x": 1})
    fila.fechar()                              # simula o agente sendo desligado
    reaberta = Fila(caminho)
    assert len(reaberta) == 1 and reaberta.proxima()["id"] == msg_id


# ---------- reconexao ----------

def test_agente_guarda_na_fila_com_servidor_fora_e_entrega_quando_volta(tmp_path):
    async def cenario():
        porta = porta_livre()                  # ninguem escutando nessa porta ainda
        fila = Fila()
        agente = Agente("127.0.0.1", porta, intervalo=0.05, fila=fila,
                        coletor=metrica_falsa, backoff_base=0.05, backoff_max=0.1)
        parar = asyncio.Event()
        tarefa = asyncio.create_task(agente.executar(parar))

        await esperar(lambda: len(fila) >= 3)  # servidor fora: as coletas se acumulam
        banco = Armazenamento(str(tmp_path / "t.db"))
        server = await iniciar("127.0.0.1", porta, banco)   # servidor "volta"
        try:
            await esperar(lambda: len(fila) == 0 and len(banco.ultimas(limite=1000)) >= 3)
        finally:
            parar.set()
            await tarefa
            server.close()
            await server.wait_closed()
        total = len(banco.ultimas(limite=1000))
        assert total >= 3                      # nada foi perdido durante a queda
        banco.fechar()
    asyncio.run(cenario())


def test_agente_reconecta_apos_servidor_cair_no_meio(tmp_path):
    async def cenario():
        banco = Armazenamento(str(tmp_path / "t.db"))
        server = await iniciar("127.0.0.1", 0, banco)
        porta = server.sockets[0].getsockname()[1]
        fila = Fila()
        agente = Agente("127.0.0.1", porta, intervalo=0.05, fila=fila,
                        coletor=metrica_falsa, backoff_base=0.05, backoff_max=0.1)
        parar = asyncio.Event()
        tarefa = asyncio.create_task(agente.executar(parar))
        await esperar(lambda: len(banco.ultimas(limite=1000)) >= 2)

        server.close()                         # derruba o servidor com o agente conectado
        await server.wait_closed()
        agente._writer.close()                 # e a conexao existente junto com ele
        antes = len(banco.ultimas(limite=1000))
        server = await iniciar("127.0.0.1", porta, banco)
        try:
            await esperar(lambda: len(banco.ultimas(limite=1000)) >= antes + 2)
        finally:
            parar.set()
            await tarefa
            server.close()
            await server.wait_closed()
        banco.fechar()
    asyncio.run(cenario())


# ---------- deduplicacao e rejeicao ----------

def test_reenvio_com_mesmo_id_nao_duplica_registro(tmp_path):
    async def cenario():
        banco = Armazenamento(str(tmp_path / "t.db"))
        server = await iniciar("127.0.0.1", 0, banco)
        porta = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", porta)
        msg = metrica_falsa() | {"id": "abc123"}
        await enviar_mensagem(writer, msg)
        r1 = await ler_mensagem(reader)
        await enviar_mensagem(writer, msg)     # como se o ACK tivesse se perdido
        r2 = await ler_mensagem(reader)
        assert r1 == {"status": "ok", "duplicada": False}
        assert r2 == {"status": "ok", "duplicada": True}
        assert len(banco.ultimas(limite=100)) == 1
        writer.close()
        server.close()
        await server.wait_closed()
        banco.fechar()
    asyncio.run(cenario())


def test_mensagem_invalida_e_descartada_e_nao_trava_a_fila(tmp_path):
    async def cenario():
        banco = Armazenamento(str(tmp_path / "t.db"))
        server = await iniciar("127.0.0.1", 0, banco)
        porta = server.sockets[0].getsockname()[1]
        fila = Fila()
        fila.adicionar({"lixo": True})         # invalida: o servidor vai rejeitar
        fila.adicionar(metrica_falsa())        # valida: precisa chegar mesmo assim
        agente = Agente("127.0.0.1", porta, 0.05, fila, coletor=metrica_falsa)
        await agente.executar(asyncio.Event(), ciclos=1)
        assert len(fila) == 0
        assert len(banco.ultimas(limite=100)) == 2   # a valida + a coleta do ciclo
        server.close()
        await server.wait_closed()
        banco.fechar()
    asyncio.run(cenario())
