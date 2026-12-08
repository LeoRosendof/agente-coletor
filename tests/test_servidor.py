import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agente.cliente import Agente
from agente.fila import Fila
from agente.protocolo import enviar_mensagem, ler_mensagem
from servidor.armazenamento import Armazenamento
from servidor.servidor import iniciar


async def enviar_uma_vez(porta):
    """Um agente faz uma coleta e entrega; retorna quantas mensagens sobraram na fila."""
    fila = Fila()
    await Agente("127.0.0.1", porta, 0.01, fila).executar(asyncio.Event(), ciclos=1)
    return len(fila)


def _rodar(corpo, tmp_path):
    """Sobe o servidor numa porta livre (0), executa `corpo` e derruba tudo."""
    async def principal():
        banco = Armazenamento(str(tmp_path / "t.db"))
        server = await iniciar("127.0.0.1", 0, banco)
        porta = server.sockets[0].getsockname()[1]
        try:
            return await corpo(porta, banco)
        finally:
            server.close()
            await server.wait_closed()
            banco.fechar()
    return asyncio.run(principal())


def test_agente_envia_e_servidor_grava(tmp_path):
    async def corpo(porta, banco):
        assert await enviar_uma_vez(porta) == 0  # fila vazia = servidor confirmou
        assert len(banco.ultimas()) == 1
    _rodar(corpo, tmp_path)


def test_varios_agentes_ao_mesmo_tempo(tmp_path):
    async def corpo(porta, banco):
        sobras = await asyncio.gather(*[enviar_uma_vez(porta) for _ in range(5)])
        assert sobras == [0] * 5
        assert len(banco.ultimas(limite=100)) == 5
    _rodar(corpo, tmp_path)


def test_mensagem_invalida_e_rejeitada_e_conexao_continua(tmp_path):
    async def corpo(porta, banco):
        reader, writer = await asyncio.open_connection("127.0.0.1", porta)
        await enviar_mensagem(writer, {"oi": "mundo"})
        r1 = await ler_mensagem(reader)
        assert r1["status"] == "erro" and "campo ausente" in r1["motivo"]
        # a mesma conexao ainda aceita uma mensagem valida depois do erro
        await enviar_mensagem(writer, {
            "host": "h", "timestamp": 1.0, "cpu_percent": 1.0,
            "memoria": {"percent": 2.0}, "disco": {"percent": 3.0},
        })
        r2 = await ler_mensagem(reader)
        assert r2["status"] == "ok"
        writer.close()
        await writer.wait_closed()
        assert len(banco.ultimas()) == 1
    _rodar(corpo, tmp_path)


def test_protocolo_nao_confunde_mensagens_coladas(tmp_path):
    # Duas mensagens enviadas em sequencia sem esperar resposta nao podem se misturar.
    async def corpo(porta, banco):
        reader, writer = await asyncio.open_connection("127.0.0.1", porta)
        valida = {"host": "h", "timestamp": 1.0, "cpu_percent": 1.0,
                  "memoria": {"percent": 2.0}, "disco": {"percent": 3.0}}
        await enviar_mensagem(writer, valida)
        await enviar_mensagem(writer, valida)
        assert (await ler_mensagem(reader))["status"] == "ok"
        assert (await ler_mensagem(reader))["status"] == "ok"
        writer.close()
        await writer.wait_closed()
        assert len(banco.ultimas()) == 2
    _rodar(corpo, tmp_path)
