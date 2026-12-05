"""Persistencia das metricas em SQLite."""
import json
import sqlite3
import time

_SCHEMA = """
CREATE TABLE IF NOT EXISTS metricas (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    host             TEXT    NOT NULL,
    sistema          TEXT,
    coletado_em      REAL    NOT NULL,   -- horario da coleta (relogio do agente)
    recebido_em      REAL    NOT NULL,   -- horario de chegada (relogio do servidor)
    cpu_percent      REAL    NOT NULL,
    memoria_percent  REAL    NOT NULL,
    disco_percent    REAL    NOT NULL,
    processos_json   TEXT
);
CREATE INDEX IF NOT EXISTS idx_metricas_host_tempo ON metricas (host, coletado_em);
"""

CAMPOS_OBRIGATORIOS = ("host", "timestamp", "cpu_percent", "memoria", "disco")


def validar(m: dict) -> str | None:
    """Retorna o motivo da rejeicao, ou None se a mensagem esta ok."""
    if not isinstance(m, dict):
        return "mensagem nao e um objeto JSON"
    for campo in CAMPOS_OBRIGATORIOS:
        if campo not in m:
            return f"campo ausente: {campo}"
    if not isinstance(m["memoria"], dict) or "percent" not in m["memoria"]:
        return "memoria.percent ausente"
    if not isinstance(m["disco"], dict) or "percent" not in m["disco"]:
        return "disco.percent ausente"
    return None


class Armazenamento:
    def __init__(self, caminho: str = "metricas.db"):
        self._conn = sqlite3.connect(caminho)
        self._conn.executescript(_SCHEMA)

    def salvar(self, m: dict) -> int:
        # Placeholders (?) evitam SQL injection: os valores nunca viram parte do SQL.
        cur = self._conn.execute(
            "INSERT INTO metricas (host, sistema, coletado_em, recebido_em, "
            "cpu_percent, memoria_percent, disco_percent, processos_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                m["host"], m.get("sistema"), m["timestamp"], time.time(),
                m["cpu_percent"], m["memoria"]["percent"], m["disco"]["percent"],
                json.dumps(m.get("processos", []), ensure_ascii=False),
            ),
        )
        self._conn.commit()
        return cur.lastrowid

    def ultimas(self, host: str | None = None, limite: int = 10) -> list:
        sql = "SELECT host, coletado_em, cpu_percent, memoria_percent, disco_percent FROM metricas"
        params: tuple = ()
        if host:
            sql += " WHERE host = ?"
            params = (host,)
        sql += " ORDER BY id DESC LIMIT ?"
        return self._conn.execute(sql, params + (limite,)).fetchall()

    def fechar(self) -> None:
        self._conn.close()
