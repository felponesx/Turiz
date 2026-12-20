"""Agente de busca (app/agente/busca.py): correção de digitação, gírias e premissas explícitas."""
from app.agente import busca as ag


def test_corrige_digitacao_e_giria():
    t, tr = ag.corrigir("festivl de jazs hj no fds")
    assert "festival" in t and "hoje" in t and "fim de semana" in t
    assert {"de": "hj", "para": "hoje"} in [{"de": a, "para": b} for a, b in tr]


def test_nao_mexe_em_palavra_que_nao_parece_com_nada():
    t, tr = ag.corrigir("Ivete Sangalo")
    assert t == "Ivete Sangalo" and tr == []


def test_barato_vira_premissa_visivel(db_session=None):
    import re
    from types import SimpleNamespace
    f_db = SimpleNamespace(scalars=lambda q: [])
    f, info = ag.interpretar(f_db, "shows baratos amanhã")
    assert f.preco_max == 60.0 and info["premissas"] == ['"barato" = até R$ 60'] and info["interpretado_por"] == "agente_turiz"
