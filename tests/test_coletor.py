import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agente.coletor import coletar_metricas


def test_estrutura_e_valores_validos():
    m = coletar_metricas(top_processos=3)
    for chave in ("host", "sistema", "timestamp", "cpu_percent", "memoria", "disco", "processos"):
        assert chave in m
    assert 0 <= m["cpu_percent"] <= 100
    assert 0 <= m["memoria"]["percent"] <= 100
    assert len(m["processos"]) <= 3


def test_resultado_serializa_em_json():
    # O agente vai enviar isso pela rede, entao precisa virar JSON.
    json.dumps(coletar_metricas())
