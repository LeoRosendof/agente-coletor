"""Agente: coleta metricas periodicamente e as entrega ao servidor com tolerancia a falhas.

Garantias (entrega "pelo menos uma vez"):
  * toda coleta vai para a fila local antes de qualquer envio;
  * uma mensagem so sai da fila depois do ACK do servidor;
  * se a conexao falhar, o agente continua coletando e tenta reconectar com
    backoff exponencial (1 s, 2 s, 4 s ... ate 60 s) mais um pouco de aleatoriedade;
  * reenvios nao geram registros duplicados: o servidor deduplica pelo id da mensagem.

Uso:  python -m agente.cliente --servidor 127.0.0.1:9000 --intervalo 5 --fila fila.db
"""
import argparse
import asyncio
import logging
import random
import signal
import time

from agente.coletor import coletar_metricas
from agente.fila import Fila
from agente.protocolo import ProtocoloErro, enviar_mensagem, ler_mensagem
from agente.watchdog import Watchdog

log = logging.getLogger("agente")

_ERROS_DE_REDE = (OSError, ConnectionError, asyncio.TimeoutError, ProtocoloErro)


class Agente:
    def __init__(self, host: str, porta: int, intervalo: float, fila: Fila,
                 coletor=coletar_metricas, backoff_base: float = 1.0,
                 backoff_max: float = 60.0, timeout: float = 5.0,
                 progresso=lambda: None):
        self.host, self.porta, self.intervalo = host, porta, intervalo
        self.fila, self.coletor = fila, coletor
        self.backoff_base, self.backoff_max, self.timeout = backoff_base, backoff_max, timeout
        self.progresso = progresso  # avisa o watchdog que o laco esta andando
        self._reader = self._writer = None
        self._falhas = 0
        self._proxima_tentativa = 0.0  # relogio monotonico: nao tenta antes disso

    async def _conectar(self) -> None:
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.porta), self.timeout
        )
        log.info("conectado a %s:%d", self.host, self.porta)

    def _desconectar(self) -> None:
        if self._writer:
            self._writer.close()
        self._reader = self._writer = None

    async def _descarregar_fila(self) -> None:
        """Envia, em ordem, tudo o que esta na fila. Levanta erro de rede se algo falhar."""
        if self._writer is None:
            await self._conectar()
        while (msg := self.fila.proxima()) is not None:
            await enviar_mensagem(self._writer, msg)
            resposta = await asyncio.wait_for(ler_mensagem(self._reader), self.timeout)
            if resposta is None:
                raise ConnectionError("servidor fechou a conexao")
            if resposta.get("status") != "ok":
                # O servidor rejeitou a mensagem por ela ser invalida. Reenviar nunca vai
                # funcionar, entao descartamos para nao travar a fila inteira.
                log.warning("mensagem rejeitada e descartada: %s", resposta.get("motivo"))
            self.fila.remover(msg["id"])
            self.progresso()

    def _registrar_falha(self, erro: Exception) -> None:
        self._falhas += 1
        espera = min(self.backoff_max, self.backoff_base * 2 ** (self._falhas - 1))
        espera *= random.uniform(0.8, 1.2)  # jitter: evita todos os agentes reconectarem juntos
        self._proxima_tentativa = time.monotonic() + espera
        log.warning("falha de envio (%s); %d na fila; nova tentativa em %.1fs",
                    erro or type(erro).__name__, len(self.fila), espera)
        self._desconectar()

    async def executar(self, parar: asyncio.Event, ciclos: int | None = None) -> None:
        n = 0
        while not parar.is_set() and (ciclos is None or n < ciclos):
            # to_thread: a coleta bloqueia ~0.5 s (mede CPU) e nao pode travar o loop.
            self.fila.adicionar(await asyncio.to_thread(self.coletor))
            self.progresso()
            n += 1
            if time.monotonic() >= self._proxima_tentativa:
                try:
                    await self._descarregar_fila()
                    if self._falhas:
                        log.info("conexao restabelecida")
                    self._falhas = 0
                except _ERROS_DE_REDE as e:
                    self._registrar_falha(e)
                    self.progresso()
            try:
                await asyncio.wait_for(parar.wait(), self.intervalo)
            except asyncio.TimeoutError:
                pass
        self._desconectar()


async def _main(args) -> None:
    host, _, porta = args.servidor.rpartition(":")
    fila = Fila(args.fila)
    watchdog = Watchdog()
    agente = Agente(host, int(porta), args.intervalo, fila, progresso=watchdog.progresso)
    parar = asyncio.Event()
    try:
        # SIGTERM e o que o systemd envia em "systemctl stop".
        for sinal in (signal.SIGINT, signal.SIGTERM):
            asyncio.get_running_loop().add_signal_handler(sinal, parar.set)
    except NotImplementedError:
        pass  # Windows: Ctrl+C cai no KeyboardInterrupt
    log.info("agente iniciado; %d mensagens pendentes na fila", len(fila))
    watchdog.pronto()
    tarefa_watchdog = asyncio.create_task(watchdog.executar(parar))
    await agente.executar(parar)
    watchdog.encerrando()
    await tarefa_watchdog
    fila.fechar()
    log.info("encerrado")


def main() -> None:
    p = argparse.ArgumentParser(description="Agente coletor")
    p.add_argument("--servidor", default="127.0.0.1:9000", help="host:porta")
    p.add_argument("--intervalo", type=float, default=5.0, help="segundos entre coletas")
    p.add_argument("--fila", default="fila.db", help="arquivo da fila local")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    try:
        asyncio.run(_main(args))
    except KeyboardInterrupt:
        log.info("encerrado")


if __name__ == "__main__":
    main()
