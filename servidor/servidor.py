"""Servidor TCP que recebe metricas de varios agentes e grava em SQLite.

Uso:  python -m servidor.servidor --porta 9000 --db metricas.db
"""
import argparse
import asyncio
import logging
import signal

from agente.protocolo import ProtocoloErro, enviar_mensagem, ler_mensagem
from servidor.armazenamento import Armazenamento, validar

log = logging.getLogger("servidor")


async def atender_agente(reader, writer, banco: Armazenamento) -> None:
    """Uma corrotina por conexao: le mensagens ate o agente desconectar."""
    par = writer.get_extra_info("peername")
    log.info("agente conectado: %s", par)
    try:
        while True:
            try:
                msg = await ler_mensagem(reader)
            except ProtocoloErro as e:
                await enviar_mensagem(writer, {"status": "erro", "motivo": str(e)})
                break  # apos erro de protocolo nao da para ressincronizar o fluxo
            if msg is None:
                break  # agente fechou a conexao
            motivo = validar(msg)
            if motivo:
                await enviar_mensagem(writer, {"status": "erro", "motivo": motivo})
                continue
            novo = banco.salvar(msg)
            # O ACK avisa o agente que a metrica esta gravada: ele so descarta o dado
            # local depois de receber isto (base da tolerancia a falhas). Um reenvio
            # duplicado tambem recebe "ok", para o agente poder limpar a sua fila.
            await enviar_mensagem(writer, {"status": "ok", "duplicada": not novo})
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        log.info("agente desconectado: %s", par)
        writer.close()


async def iniciar(host: str, porta: int, banco: Armazenamento) -> asyncio.AbstractServer:
    return await asyncio.start_server(
        lambda r, w: atender_agente(r, w, banco), host, porta
    )


async def _main(args) -> None:
    banco = Armazenamento(args.db)
    server = await iniciar(args.host, args.porta, banco)
    enderecos = ", ".join(str(s.getsockname()) for s in server.sockets)
    log.info("escutando em %s", enderecos)
    parar = asyncio.Event()
    try:
        # SIGTERM e o que o systemd envia em "systemctl stop": encerramos de forma limpa.
        for sinal in (signal.SIGINT, signal.SIGTERM):
            asyncio.get_running_loop().add_signal_handler(sinal, parar.set)
    except NotImplementedError:
        pass  # Windows nao suporta add_signal_handler; Ctrl+C cai no KeyboardInterrupt
    async with server:
        await parar.wait()
    banco.fechar()
    log.info("encerrado")


def main() -> None:
    p = argparse.ArgumentParser(description="Servidor de metricas")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--porta", type=int, default=9000)
    p.add_argument("--db", default="metricas.db")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    try:
        asyncio.run(_main(args))
    except KeyboardInterrupt:
        log.info("encerrado")


if __name__ == "__main__":
    main()
