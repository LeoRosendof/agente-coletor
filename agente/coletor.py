"""Coleta de metricas do sistema operacional.

Le CPU, memoria, disco e os processos que mais consomem recursos e devolve
tudo em um dicionario pronto para virar JSON. Funciona em Linux e Windows
porque usa a biblioteca psutil, que abstrai as diferencas entre os sistemas.
"""
import os
import platform
import socket
import time

import psutil


def coletar_metricas(top_processos: int = 5) -> dict:
    """Tira uma "foto" do estado da maquina neste instante."""
    memoria = psutil.virtual_memory()
    # No Windows a raiz do disco e a letra da unidade (ex.: C:\), no Linux e "/".
    raiz = os.path.abspath(os.sep)
    disco = psutil.disk_usage(raiz)

    return {
        "host": socket.gethostname(),
        "sistema": f"{platform.system()} {platform.release()}",
        "timestamp": time.time(),
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "memoria": {
            "total": memoria.total,
            "usada": memoria.used,
            "percent": memoria.percent,
        },
        "disco": {
            "total": disco.total,
            "usado": disco.used,
            "percent": disco.percent,
        },
        "processos": _top_processos(top_processos),
    }


def _top_processos(n: int) -> list:
    """Retorna os n processos com maior uso de memoria."""
    lista = []
    for p in psutil.process_iter(["pid", "name", "memory_percent"]):
        try:
            info = p.info
            lista.append({
                "pid": info["pid"],
                "nome": info["name"],
                "memoria_percent": round(info["memory_percent"] or 0.0, 2),
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            # O processo pode ter terminado ou ser protegido: ignoramos e seguimos.
            continue
    lista.sort(key=lambda x: x["memoria_percent"], reverse=True)
    return lista[:n]


if __name__ == "__main__":
    import json
    print(json.dumps(coletar_metricas(), indent=2, ensure_ascii=False))
