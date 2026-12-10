"""Integracao com o watchdog do systemd (sem dependencias externas).

Com `Type=notify` e `WatchdogSec=N` na unit, o systemd espera um sinal de vida ("WATCHDOG=1")
a cada N segundos e reinicia o servico se ele parar de chegar. Isso cobre o caso que o
`Restart=on-failure` sozinho nao cobre: o processo continua vivo, mas travado.

O sinal de vida NAO e enviado so porque o processo existe: so e enviado se o laco principal
do agente registrou progresso recentemente (coletou ou enviou algo). Assim um travamento na
coleta ou na rede, mesmo com o event loop vivo, interrompe os sinais e o systemd reinicia.

Fora do systemd (variaveis de ambiente ausentes, Windows, execucao manual) tudo aqui vira no-op.
"""
import asyncio
import os
import socket
import time


def notificar_systemd(mensagem: str) -> bool:
    """Envia uma mensagem ao socket de notificacao do systemd. False se nao ha systemd."""
    caminho = os.environ.get("NOTIFY_SOCKET")
    if not caminho:
        return False
    if caminho.startswith("@"):  # socket abstrato do Linux
        caminho = "\0" + caminho[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.connect(caminho)
            s.sendall(mensagem.encode())
        return True
    except OSError:
        return False


class Watchdog:
    def __init__(self, notificar=notificar_systemd, periodo: float | None = None):
        self._notificar = notificar
        if periodo is None:
            usec = os.environ.get("WATCHDOG_USEC")
            pid = os.environ.get("WATCHDOG_PID")
            if usec and (not pid or int(pid) == os.getpid()):
                periodo = int(usec) / 1_000_000
        self.periodo = periodo  # None = watchdog desligado
        self._ultimo_progresso = time.monotonic()

    @property
    def ativo(self) -> bool:
        return self.periodo is not None

    def progresso(self) -> None:
        """O laco principal chama isto sempre que avanca (coleta, envio, falha tratada)."""
        self._ultimo_progresso = time.monotonic()

    def saudavel(self) -> bool:
        return self.periodo is None or time.monotonic() - self._ultimo_progresso < self.periodo

    def pronto(self) -> None:
        self._notificar("READY=1")

    def encerrando(self) -> None:
        self._notificar("STOPPING=1")

    async def executar(self, parar: asyncio.Event) -> None:
        """Envia WATCHDOG=1 a cada meio periodo, mas so enquanto houver progresso."""
        if not self.ativo:
            return
        while not parar.is_set():
            if self.saudavel():
                self._notificar("WATCHDOG=1")
            try:
                await asyncio.wait_for(parar.wait(), self.periodo / 2)
            except asyncio.TimeoutError:
                pass
