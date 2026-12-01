import gzip
import json

from mapeamento import itens


def escrever(d, nome, obj, gz=False):
    p = d / (nome + (".json.gz" if gz else ".json"))
    if gz:
        with gzip.open(p, "wt", encoding="utf-8") as f:
            json.dump(obj, f)
    else:
        p.write_text(json.dumps(obj), encoding="utf-8")


def L(i, **kw):
    return {"id": i, "fonte": "osm", "fonte_id": f"n/{i}", "nome": f"L{i}", "tipo": "restaurante", "lat": -23.5, "lon": -46.6, "endereco": "Rua A, 1", "bairro": "X", "cep": "01000-000", "telefone": "", "site": "", "horario": "", "culinaria": "", "extra": {}, **kw}


def montar(tmp_path):
    d = tmp_path / "data"; d.mkdir()
    ls = [L(1, telefone="1130000000", site="https://a.com", culinaria="pizza"), L(2), L(3, fonte="receita", extra={"coordenada_aproximada": True}), L(4, endereco="")]
    escrever(d, "lugares", ls)
    escrever(d, "redes_sociais", [{"lugar_fonte": "osm", "lugar_fonte_id": "n/1", "rede": "instagram", "status": "provavel"}, {"lugar_fonte": "osm", "lugar_fonte_id": "n/2", "rede": "instagram", "status": "provavel"}])
    escrever(d, "imagens", [{"id": 1, "lugar_fonte": "osm", "lugar_fonte_id": "n/1", "status": "aprovada", "licenca": "CC", "creditos_url": "https://x"}])
    escrever(d, "cardapios", [{"lugar_fonte": "osm", "lugar_fonte_id": "n/1", "status": "confirmado", "itens": []}])
    escrever(d, "eventos", [{"id": 1, "data_incerta": False, "local_nome": "Casa", "preco_min": 10}, {"id": 2, "data_incerta": True, "local_nome": ""}])
    escrever(d, "coverage_places", {"lugares": [{"id": i, "d": "1", "s": "confirmed", "p": "precisa", "o": "x", "bd": None} for i in (1, 2, 3, 4)]}, gz=True)
    escrever(d, "coverage_neighborhoods", {"distritos": [{"id": "1", "zone": "Centro"}]}, gz=True)
    return d


def test_itens_por_bot_com_numeros_reais(tmp_path):
    r = itens.calcular(str(montar(tmp_path)))
    ig = {i["id"]: i for i in r["bots"]["instagram"]["itens"]}
    assert ig["instagram"]["n"] == 2 and ig["instagram"]["total"] == 4 and ig["instagram"]["pct"] == 50.0 and ig["instagram"]["coletado"] is True
    assert ig["facebook"]["coletado"] is False and ig["facebook"]["n"] == 0                 # rede que o bot ainda não coleta: não é "0% encontrado", é "não coletado"
    assert ig["instagram"]["zonas"]["Centro"] == {"n": 2, "total": 4, "pct": 50.0}
    end = {i["id"]: i for i in r["bots"]["enderecos"]["itens"]}
    assert end["rua"]["n"] == 3 and end["numero"]["n"] == 3
    ev = {i["id"]: i for i in r["bots"]["eventos"]["itens"]}
    assert ev["data"]["n"] == 1 and ev["data"]["total"] == 2 and ev["preco"]["n"] == 1 and ev["local"]["pct"] == 50.0
    assert r["bots"]["imagens"]["itens"][1]["n"] == 1 and r["bots"]["cardapios"]["itens"][1]["n"] == 1 and r["bots"]["cardapios"]["itens"][2]["n"] == 0
    loc = {i["id"]: i for i in r["bots"]["location_check"]["itens"]}
    assert loc["coord_precisa"]["n"] == 3                                                  # 1 dos 4 tem coordenada aproximada


def test_base_e_media_so_com_itens_coletados(tmp_path):
    r = itens.calcular(str(montar(tmp_path)))
    base = {b["chave"]: b for b in r["base"]["itens"]}
    assert base["instagram"]["pct"] == 50.0 and base["telefone"]["n"] == 1 and base["telefone"]["total"] == 4
    assert 0 <= r["base"]["pct_medio"] <= 100
    assert r["itens_total"] == sum(len(b["itens"]) for b in r["bots"].values()) and r["itens_coletados"] < r["itens_total"]
    assert r["bots"]["instagram"]["pct_medio"] == 50.0                                      # a média do bot ignora as redes não coletadas


def test_pasta_vazia_nao_quebra(tmp_path):
    d = tmp_path / "vazio"; d.mkdir()
    r = itens.calcular(str(d))
    assert r["total_lugares"] == 0 and r["base"]["pct_medio"] == 0


def test_todo_bot_do_registro_com_dado_tem_itens():
    from bots import registry
    esperados = {b["id"] for b in registry.BOTS} - {"mapeamento"}
    assert esperados <= set(itens.itens_por_bot()), esperados - set(itens.itens_por_bot())
