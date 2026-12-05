"""Agente: coleta metricas periodicamente e envia ao servidor.

Uso:  python -m agente.cliente --servidor 127.0.0.1:9000 --intervalo 5
"""
import argparse
import asyncio
import logging

from agente.coletor import coletar_metricas
from agente.protocolo import enviar_mensagem, ler_mensagem

log = logging.getLogger("agente")


async def enviar_uma_vez(host: str, porta: int) -> dict:
    """Conecta, envia uma coleta, espera o ACK e fecha. Retorna a resposta."""
    reader, writer = await asyncio.open_connection(host, porta)
    try:
        # coletar_metricas bloqueia ~0.5 s (mede CPU): to_thread evita travar o loop.
        metricas = await asyncio.to_thread(coletar_metricas)
        await enviar_mensagem(writer, metricas)
        return await ler_mensagem(reader)
    finally:
        writer.close()
        await writer.wait_closed()


async def executar(host: str, porta: int, intervalo: float, repeticoes: int | None = None) -> None:
    """Mantem uma conexao e envia a cada `intervalo` segundos."""
    reader, writer = await asyncio.open_connection(host, porta)
    log.info("conectado a %s:%d", host, porta)
    n = 0
    try:
        while repeticoes is None or n < repeticoes:
            metricas = await asyncio.to_thread(coletar_metricas)
            await enviar_mensagem(writer, metricas)
            resposta = await ler_mensagem(reader)
            log.info("resposta do servidor: %s", resposta)
            n += 1
            if repeticoes is None or n < repeticoes:
                await asyncio.sleep(intervalo)
    finally:
        writer.close()
        await writer.wait_closed()


def main() -> None:
    p = argparse.ArgumentParser(description="Agente coletor")
    p.add_argument("--servidor", default="127.0.0.1:9000", help="host:porta")
    p.add_argument("--intervalo", type=float, default=5.0, help="segundos entre coletas")
    args = p.parse_args()
    host, _, porta = args.servidor.rpartition(":")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    try:
        asyncio.run(executar(host, int(porta), args.intervalo))
    except KeyboardInterrupt:
        log.info("encerrado")


if __name__ == "__main__":
    main()
