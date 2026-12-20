from omnidata import badalados


def _e(nome, bairro, coord, premios=None):
    return {"nome": [nome, "osm", "observado", 0.7], "bairro": [bairro, "osm", "observado", 0.7], "coordenada": [coord, "osm", "observado", 0.7], **({"premios": premios} if premios else {})}


def test_so_entra_com_evidencia_e_separa_melhor_por_bairro_zona_cidade():
    base = {"entidades": {"a": _e("Casa Estrela", "Pinheiros", [-23.565, -46.683], ["Michelin star"]), "b": _e("Boteco Citado", "Pinheiros", [-23.566, -46.684]),
                          "c": _e("Sem Prova", "Mooca", [-23.55, -46.6]), "d": _e("Sesc Qualquer", "Pinheiros", [-23.56, -46.68], ["x"]),
                          "e": _e("Pizza Norte", "Santana", [-23.50, -46.62])}}
    ind = {"b": {"veiculos": ["Veja"], "recentes": 1, "mencoes": 2, "recomendacoes": 1}, "e": {"veiculos": ["Folha", "Veja"], "recentes": 2, "mencoes": 2}}
    r = badalados.calcular(base, ind)
    assert r["total_com_evidencia"] == 3                                  # "Sem Prova" e o Sesc ficam de fora
    assert r["melhor_da_cidade"][0]["nome"] == "Casa Estrela"
    assert r["melhor_por_bairro"]["Pinheiros"]["nome"] == "Casa Estrela"
    assert r["melhor_por_zona"]["Zona Oeste"]["nome"] == "Casa Estrela" and r["melhor_por_zona"]["Zona Norte"]["nome"] == "Pizza Norte"
    assert all(p.get("tipo") for x in r["cidade"] for p in x["provas"])   # toda posição traz a prova
