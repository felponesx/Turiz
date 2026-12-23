"""Busca por intenção: vocabulário, erros de digitação, facetas combinadas, motivos e honestidade (prato só 'relacionado' fica marcado)."""
import pytest

from inteligencia import busca
from inteligencia.vocab import Vocabulario, distancia, norm

DIST = [{"codigo": "53", "nome": "Mooca", "zona": "Leste"}, {"codigo": "62", "nome": "Pinheiros", "zona": "Oeste"}, {"codigo": "7", "nome": "Bela Vista", "zona": "Centro"}]


@pytest.fixture(scope="module")
def v():
    return Vocabulario(distritos=DIST)


def doc(i, nome, tipos=None, esp=None, pratos=None, exp=None, distrito="7", zona="Centro", lat=-23.56, lon=-46.65, conf=66, rede=False, foto=False, horario="", inicio=""):
    n = norm(nome)
    return {"id": i, "nome": n, "tokens": n.split(), "end": "", "bairro": "", "tipos": tipos or {"restaurante": "observado"}, "esp": esp or {}, "pratos": pratos or {},
            "exp": exp or {}, "distrito": distrito, "zona": zona, "lat": lat, "lon": lon, "foto": foto, "rede": rede, "conf": conf, "inicio": inicio, "horario": horario,
            "riqueza": len(esp or {}) + len(pratos or {}) + 2 * len(exp or {})}


def test_normalizacao_e_distancia():
    assert norm("  Pão de Queijo! ") == "pao de queijo"
    assert distancia("ramem", "ramen") == 1 and distancia("pizaria", "pizzaria") == 1
    assert distancia("lamne", "lamen") == 1                    # transposição conta 1
    assert distancia("sushi", "pizza", 2) == 3                 # corta no limite


@pytest.mark.parametrize("q,espera", [
    ("restaurantes coreanos", {"tipos": ["restaurante"], "culinarias": ["coreana"]}),
    ("lugares que servem ramen", {"pratos": ["ramen"]}),
    ("bares com música ao vivo na zona oeste", {"tipos": ["bar"], "experiencias": ["musica_ao_vivo"], "zonas": ["Oeste"]}),
    ("cardápio vegetariano", {"experiencias": ["vegetariano"]}),
    ("cafeteria diferente perto de mim", {"tipos": ["cafeteria"], "intencoes": ["perto"]}),
    ("lugares interessantes na zona norte", {"zonas": ["Norte"], "intencoes": ["interessante"]}),
    ("sushi pinheiros", {"pratos": ["sushi"], "distritos": ["62"]}),
])
def test_interpreta_frases_do_prompt(v, q, espera):
    c = busca.interpretar(q, v)
    for campo, valores in espera.items():
        assert set(valores) <= set(getattr(c, campo)), (q, campo, getattr(c, campo))
    assert not c.livres


def test_erro_de_digitacao_vira_correcao_visivel(v):
    c = busca.interpretar("ramem", v)
    assert c.pratos == ["ramen"] and c.correcoes == [{"de": "ramem", "para": "ramen"}]
    c = busca.interpretar("pizaria na mooca", v)
    assert "pizzaria" in c.tipos and "pizza" in c.pratos and c.distritos == ["53"]


def test_show_nao_e_musica_ao_vivo(v):
    assert "musica_ao_vivo" not in busca.interpretar("cacau show", v).experiencias


def test_observado_vem_antes_de_inferido_e_relacionado_e_marcado(v):
    docs = [doc(1, "Casa Japonesa", esp={"japonesa": "observado"}), doc(2, "Ramen Nobre", pratos={"ramen": "inferido"}),
            doc(3, "Lamen Bar", pratos={"ramen": "observado"})]
    r = busca.buscar("ramen", docs, v)
    assert [i["id"] for i in r["itens"]] == [3, 2, 1]
    assert "não confirmado que sirva ramen" in r["itens"][-1]["motivos"][-1]


def test_facetas_combinadas_e_regiao(v):
    docs = [doc(1, "A", tipos={"bar": "observado"}, exp={"musica_ao_vivo": "observado"}, distrito="62", zona="Oeste"),
            doc(2, "B", tipos={"bar": "observado"}, exp={"musica_ao_vivo": "observado"}, distrito="53", zona="Leste"),
            doc(3, "C", tipos={"bar": "observado"}, distrito="62", zona="Oeste")]
    r = busca.buscar("bares com música ao vivo na zona oeste", docs, v)
    assert [i["id"] for i in r["itens"]] == [1]
    assert r["itens"][0]["motivos"][0] == "na Zona Oeste" and "bar" in r["itens"][0]["motivos"]


def test_nome_inteiro_ganha_de_pedaco(v):
    docs = [doc(1, "Zeus Lanches", tipos={"bar": "observado"}), doc(2, "Bar do Zé", tipos={"bar": "observado"})]
    r = busca.buscar("bar do zé", docs, v)
    assert r["itens"][0]["id"] == 2


def test_palavra_curta_no_fim_nao_vira_prefixo(v):
    # achado no app com os dados reais: "bar do ze" punha "Bar do Zero" e "Bar do Zebra" na frente de "Bar do Zé Gordo"
    docs = [doc(1, "Bar do Zero", tipos={"bar": "observado"}), doc(2, "Bar do Zebra", tipos={"bar": "observado"}),
            doc(3, "Bar do Zé Gordo", tipos={"bar": "observado"})]
    r = busca.buscar("bar do ze", docs, v)
    assert r["itens"][0]["id"] == 3


def test_perto_exige_localizacao_e_raio(v):
    docs = [doc(1, "Perto", tipos={"cafeteria": "observado"}, lat=-23.5615, lon=-46.6560), doc(2, "Longe", tipos={"cafeteria": "observado"}, lat=-23.70, lon=-46.80)]
    r = busca.buscar("cafeteria perto de mim", docs, v, perto=(-23.5614, -46.6559))
    assert [i["id"] for i in r["itens"]] == [1] and r["itens"][0]["motivos"][-1].startswith("a 0,")
    sem = busca.buscar("cafeteria perto de mim", docs, v)
    assert sem["total"] == 2 and "sem sua localização" in sem["itens"][0]["motivos"][-1]


def test_aberto_agora_so_com_horario_interpretavel(v):
    docs = [doc(1, "Sempre", horario="Mo-Su 00:00-24:00"), doc(2, "Sem horario"), doc(3, "Estranho", horario="sunrise-sunset")]
    assert [i["id"] for i in busca.buscar("restaurante aberto agora", docs, v)["itens"]] == [1]


def test_pouco_conhecido_tira_redes(v):
    docs = [doc(1, "Rede", esp={"japonesa": "observado"}, rede=True), doc(2, "Casa", esp={"japonesa": "observado"})]
    assert [i["id"] for i in busca.buscar("japonesa pouco conhecida", docs, v)["itens"]] == [2]


def test_consulta_vazia_nao_devolve_tudo(v):
    assert busca.buscar("o de a", [doc(1, "X")], v)["total"] == 0
