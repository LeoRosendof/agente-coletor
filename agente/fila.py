"""Fila local persistente do agente (SQLite).

Toda coleta entra aqui antes de ser enviada e so sai quando o servidor confirma
(ACK). Assim, se o servidor cair ou o agente for reiniciado, nenhuma metrica se
perde: ela continua na fila ate ser entregue.
"""
import json
import sqlite3
import uuid

_SCHEMA = """
CREATE TABLE IF NOT EXISTS fila (
    seq     INTEGER PRIMARY KEY AUTOINCREMENT,   -- ordem de chegada
    msg_id  TEXT NOT NULL UNIQUE,
    corpo   TEXT NOT NULL
);
"""


class Fila:
    def __init__(self, caminho: str = ":memory:", limite: int = 10_000):
        self._conn = sqlite3.connect(caminho)
        self._conn.executescript(_SCHEMA)
        self.limite = limite

    def adicionar(self, mensagem: dict) -> str:
        """Enfileira a mensagem, gerando um id unico (usado para deduplicar no servidor)."""
        msg_id = uuid.uuid4().hex
        mensagem["id"] = msg_id
        self._conn.execute(
            "INSERT INTO fila (msg_id, corpo) VALUES (?, ?)",
            (msg_id, json.dumps(mensagem, ensure_ascii=False)),
        )
        # Se o servidor ficar fora por muito tempo, a fila nao pode crescer sem limite
        # e encher o disco: descartamos as mais antigas.
        self._conn.execute(
            "DELETE FROM fila WHERE seq <= (SELECT MAX(seq) FROM fila) - ?", (self.limite,)
        )
        self._conn.commit()
        return msg_id

    def proxima(self) -> dict | None:
        """Mensagem mais antiga (sem remover), ou None se a fila esta vazia."""
        linha = self._conn.execute("SELECT corpo FROM fila ORDER BY seq LIMIT 1").fetchone()
        return json.loads(linha[0]) if linha else None

    def remover(self, msg_id: str) -> None:
        self._conn.execute("DELETE FROM fila WHERE msg_id = ?", (msg_id,))
        self._conn.commit()

    def __len__(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM fila").fetchone()[0]

    def fechar(self) -> None:
        self._conn.close()
