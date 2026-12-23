"""Perfil: estados por origem, preço só com preço publicado, proveniência por campo, confiança explicada e formato compacto ida e volta."""
from datetime import datetime, timezone

from inteligencia.formato import compactar, expandir
from inteligencia.perfil import Construtor, faixa_de_preco, texto_origem
from inteligencia.vocab import Vocabulario
from tests.inteligencia.ajuda import LUGARES, REV

AGORA = datetime(2026, 12, 23, tzinfo=timezone.utc)
V = Vocabulario(distritos=[{"codigo": "7", "nome": "Bela Vista", "zona": "Centro"}])
C = Construtor(V, AGORA)
POR_ID = {l["id"]: l for l in LUGARES}


def perfil(i, **ctx):
    base = {"revisao": {i: REV(i)}, "territorio": {i: {"d": "7", "s": "confirmed", "p": "precisa", "o": "poligono"}}}
    base.update(ctx)
    return C.perfil(POR_ID[i], base)


def test_estados_pela_origem():
    p = perfil(1)
    assert {"slug": "ramen", "estado": "observado", "origem": "osm:cuisine=ramen", "outras": ["nome:lamen"]} in p["pratos"]     # a evidência mais forte fica na frente
    assert p["especialidades"] == [{"slug": "japonesa", "estado": "observado", "origem": "osm:cuisine=ramen", "outras": []}]   # cuisine=ramen é culinária japonesa no OSM
    q = C.perfil({**POR_ID[1], "culinaria": "", "nome": "Casa do Ramen"}, {})
    assert q["pratos"][0]["estado"] == "inferido" and q["especialidades"] == [{"slug": "japonesa", "estado": "inferido", "origem": "prato:ramen", "outras": []}]
    r = perfil(5)
    assert any(t["slug"] == "lanchonete" and t["estado"] == "declarado" for t in r["tipos"])
    assert texto_origem("rf:Lanchonete") == 'Receita Federal: atividade "Lanchonete"'
    t = perfil(11)
    assert any(e["slug"] == "tematico" and e["estado"] == "inferido" for e in t["experiencias"])


def test_experiencias_e_acessibilidade_do_osm():
    p = perfil(3)
    slugs = {e["slug"]: e["estado"] for e in p["experiencias"]}
    assert slugs["musica_ao_vivo"] == "observado" and slugs["acessivel"] == "observado"
    assert p["acessibilidade"] == {"cadeira_de_rodas": "yes"}


def test_preco_nunca_inventado():
    assert faixa_de_preco([]) is None and faixa_de_preco([{"preco": 30}, {"preco": 40}]) is None        # menos de 3 preços: sem faixa
    assert faixa_de_preco([{"preco": 60}, {"preco": 72}, {"preco": 80}])["faixa"] == 3
    assert perfil(1)["preco"] is None
    card = {"osm:node/3": [{"url": "u", "plataforma": "site", "status": "confirmado", "atualizado_em": "2025-01-01",
                            "itens": [{"nome": "Pizza", "preco": 60}, {"nome": "Lasanha", "preco": 72}, {"nome": "Risoto", "preco": 80}]}]}
    p = perfil(3, cardapios=card)
    assert p["preco"]["estado"] == "desatualizado" and p["preco"]["n_precos"] == 3     # cardápio velho: faixa marcada como desatualizada


def test_proveniencia_nao_informado_e_conflito():
    cf = {"osm:node/4": [{"campo": "telefone", "valores": [{"valor": "11 3333-0000", "fonte": "osm", "status": "observado"},
                                                            {"valor": "11 3333-1111", "fonte": "sites", "status": "observado"}]}]}
    p = perfil(4, conflitos=cf)
    assert p["proveniencia"]["site"] == {"estado": "nao_informado"}
    assert p["proveniencia"]["telefone"]["estado"] == "nao_informado"                 # campo vazio: o conflito não inventa valor
    p2 = C.perfil({**POR_ID[4], "telefone": "11 3333-0000"}, {"revisao": {4: REV(4)}, "conflitos": cf})
    assert p2["proveniencia"]["telefone"]["estado"] == "em_conflito" and len(p2["proveniencia"]["telefone"]["valores"]) == 2


def test_confianca_explicada_soma_os_fatores():
    c = perfil(1)["confianca"]
    assert c["score"] == sum(f["pontos"] for f in c["fatores"])
    assert [f["fator"] for f in c["fatores"]][:2] == ["fontes", "nome"] and all(f["explicacao"] for f in c["fatores"])
    assert C.perfil(POR_ID[1], {})["confianca"]["faixa"] == "aguardando_revisao"


def test_formato_compacto_ida_e_volta():
    facetas = {f: list(V.d[f]) for f in ("tipos", "culinarias", "pratos", "experiencias")}
    cod = {f: {s: i for i, s in enumerate(l)} for f, l in facetas.items()}
    for i in (1, 3, 5, 11):
        p = perfil(i)
        e = expandir(compactar(p, cod), facetas)
        for campo in ("tipos", "especialidades", "pratos", "experiencias", "acessibilidade", "preco", "endereco", "cep"):
            assert e[campo] == p[campo], (i, campo)
        assert e["confianca"]["score"] == p["confianca"]["score"] and e["confianca"]["fatores"] == p["confianca"]["fatores"]
        assert {k: v["estado"] for k, v in e["proveniencia"].items()} == {k: v["estado"] for k, v in p["proveniencia"].items()}
