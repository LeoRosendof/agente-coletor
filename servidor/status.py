"""Mostra, para cada host, quando chegou a ultima metrica e se ele esta ativo ou silencioso.

Uso:  python -m servidor.status --db metricas.db --silencio 60
Codigo de saida: 0 = todos ativos, 2 = ha host silencioso, 1 = erro (banco ausente).
(O codigo de saida permite usar o comando em cron ou em um monitor externo.)

Limite: so enxerga hosts que ja enviaram pelo menos uma metrica; um agente que nunca
conseguiu se conectar nao aparece aqui.
"""
import argparse
import sqlite3
import sys
import time
from pathlib import Path

_SQL = """
SELECT m.host, m.recebido_em, m.cpu_percent, m.memoria_percent, m.disco_percent, c.total
FROM metricas m
JOIN (SELECT host, MAX(id) AS ultimo, COUNT(*) AS total FROM metricas GROUP BY host) c
  ON m.id = c.ultimo
ORDER BY m.host
"""


def calcular_status(caminho: str, silencio: float, agora: float | None = None) -> list[dict]:
    """Uma linha por host. 'silencioso' = sem metrica nova ha mais de `silencio` segundos.

    Usa o relogio do SERVIDOR (recebido_em): se o relogio do agente estiver errado,
    o diagnostico continua correto.
    """
    agora = time.time() if agora is None else agora
    # Somente leitura: o comando de status nunca altera nem cria o banco.
    conn = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)
    try:
        linhas = conn.execute(_SQL).fetchall()
    finally:
        conn.close()
    resultado = []
    for host, recebido, cpu, mem, disco, total in linhas:
        idade = max(0.0, agora - recebido)
        resultado.append({
            "host": host, "idade": idade, "cpu": cpu, "memoria": mem, "disco": disco,
            "total": total, "situacao": "ATIVO" if idade <= silencio else "SILENCIOSO",
        })
    return resultado


def formatar(linhas: list[dict]) -> str:
    cab = f"{'HOST':<24}{'ULTIMA METRICA':>16}{'CPU%':>7}{'MEM%':>7}{'DISCO%':>8}{'REGISTROS':>11}  SITUACAO"
    out = [cab, "-" * len(cab)]
    for l in linhas:
        out.append(f"{l['host']:<24}{'ha ' + format(l['idade'], '.0f') + ' s':>16}{l['cpu']:>7.1f}"
                   f"{l['memoria']:>7.1f}{l['disco']:>8.1f}{l['total']:>11}  {l['situacao']}")
    return "\n".join(out)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Situacao dos agentes")
    p.add_argument("--db", default="metricas.db")
    p.add_argument("--silencio", type=float, default=60.0,
                   help="segundos sem metrica para considerar o host silencioso (padrao 60)")
    args = p.parse_args(argv)
    if not Path(args.db).exists():
        print(f"banco nao encontrado: {args.db}", file=sys.stderr)
        return 1
    linhas = calcular_status(args.db, args.silencio)
    if not linhas:
        print("nenhum agente registrado ainda")
        return 0
    print(formatar(linhas))
    silenciosos = [l["host"] for l in linhas if l["situacao"] == "SILENCIOSO"]
    if silenciosos:
        print(f"\nATENCAO: {len(silenciosos)} host(s) silencioso(s): {', '.join(silenciosos)}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
