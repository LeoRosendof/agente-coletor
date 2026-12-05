"""Protocolo de mensagens entre agente e servidor.

O TCP entrega um fluxo continuo de bytes, sem marcar onde uma mensagem termina
e outra comeca. Por isso cada mensagem vai assim:

    [4 bytes: tamanho N, big-endian][N bytes: JSON em UTF-8]

O receptor le primeiro os 4 bytes, descobre N e le exatamente N bytes.
"""
import asyncio
import json
import struct

TAMANHO_MAXIMO = 1_000_000  # 1 MB: protege o servidor contra mensagens absurdas
_CABECALHO = struct.Struct(">I")  # inteiro de 4 bytes sem sinal, big-endian


class ProtocoloErro(Exception):
    """Mensagem invalida (grande demais ou JSON quebrado)."""


async def enviar_mensagem(writer: asyncio.StreamWriter, mensagem: dict) -> None:
    corpo = json.dumps(mensagem, ensure_ascii=False).encode("utf-8")
    if len(corpo) > TAMANHO_MAXIMO:
        raise ProtocoloErro("mensagem maior que o limite")
    writer.write(_CABECALHO.pack(len(corpo)) + corpo)
    await writer.drain()  # espera o buffer de envio esvaziar (controle de fluxo)


async def ler_mensagem(reader: asyncio.StreamReader) -> dict | None:
    """Le uma mensagem. Retorna None se a outra ponta fechou a conexao."""
    try:
        cabecalho = await reader.readexactly(_CABECALHO.size)
        (tamanho,) = _CABECALHO.unpack(cabecalho)
        if tamanho > TAMANHO_MAXIMO:
            raise ProtocoloErro(f"tamanho {tamanho} excede o limite")
        corpo = await reader.readexactly(tamanho)
    except asyncio.IncompleteReadError:
        return None  # conexao encerrada (limpa ou no meio de uma mensagem)
    try:
        return json.loads(corpo.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ProtocoloErro(f"JSON invalido: {e}") from e
