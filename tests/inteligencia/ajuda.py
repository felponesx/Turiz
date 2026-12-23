"""Base mínima e fictícia (nomes inventados, sem CNPJ) para os testes do V2. Coordenadas dentro de distritos reais do GeoSampa."""
import gzip
import json
import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
AT = "2026-12-01T10:00:00"


def L(i, nome, fonte="osm", tipo="restaurante", cul="", lat=-23.5616, lon=-46.6560, **extra):
    return {"id": i, "fonte": fonte, "fonte_id": f"node/{i}" if fonte == "osm" else f"r{i:06d}", "tipo": tipo, "nome": nome, "culinaria": cul, "lat": lat, "lon": lon,
            "endereco": f"Rua Teste, {i}", "bairro": "Bela Vista", "cep": "01310-100", "telefone": "", "site": extra.pop("site", ""), "horario": extra.pop("horario", ""),
            "nota": None, "extra": extra, "atualizado_em": AT}


LUGARES = [
    L(1, "Casa do Lamen", cul="ramen"),
    L(2, "Sabor de Seul", cul="korean", lat=-23.5620, lon=-46.6565, outdoor_seating="yes", **{"diet:vegetarian": "yes"}),
    L(3, "Cantina Nonna", cul="italian;pizza", lat=-23.5625, lon=-46.6555, live_music="yes", wheelchair="yes", horario="Mo-Su 00:00-24:00"),
    L(4, "Bar do Zé", tipo="bar", lat=-23.5612, lon=-46.6570),
    L(5, "Zeus Lanches", fonte="receita", cul="Lanchonete", lat=-23.5630, lon=-46.6550, inicio_atividade="2026", cnae="5611203"),
    L(6, "Padaria Aurora", fonte="receita", cul="Padaria", lat=-23.5618, lon=-46.6548, cnae="4721102"),
    L(7, "Sushi Mar", cul="sushi;japanese", lat=-23.5608, lon=-46.6562),
    L(8, "Recenseado", fonte="ibge", cul="Pizzaria", categoria="ibge_censo_2022", nome_generico=True),
    L(9, "Sem Nome", fonte="receita", cul="Lanchonete", sem_nome_comercial=True),
    L(10, "Casa do Lamen", lat=-23.5616, lon=-46.6560, cul="ramen"),     # duplicado do 1
    L(11, "Taverna Medieval Tematica", lat=-23.5622, lon=-46.6572),
]


def REV(i, s=66, p=True, **kw):
    return {"id": i, "s": s, "faixa": "necessita_revisao" if s < 75 else "confiavel", "c": 60, "f": kw.pop("f", ["sem_cep"]), "fam": kw.pop("fam", ["osm"]), "p": p, **kw}


def montar(tmp: Path, distrito="7") -> Path:
    dados = tmp / "data"
    (dados / "geo").mkdir(parents=True)
    (dados / "omnidata").mkdir()
    (dados / "fotos").mkdir()
    shutil.copyfile(RAIZ / "data" / "geo" / "distritos_sp.json.gz", dados / "geo" / "distritos_sp.json.gz")
    (dados / "lugares.json").write_text(json.dumps(LUGARES), encoding="utf-8")
    revs = [REV(l["id"]) for l in LUGARES if l["id"] not in (8, 9, 10)] + [REV(10, dup_de=1, p=False)]
    with gzip.open(dados / "revisao.json.gz", "wt") as f:
        json.dump({"lugares": revs}, f)
    with gzip.open(dados / "coverage_places.json.gz", "wt") as f:
        json.dump({"lugares": [{"id": l["id"], "d": distrito, "s": "confirmed", "p": "precisa", "o": "poligono"} for l in LUGARES]}, f)
    (dados / "cardapios.json").write_text(json.dumps([{"lugar_fonte": "osm", "lugar_fonte_id": "node/3", "url": "https://cantina.exemplo/cardapio", "plataforma": "site",
                                                      "status": "confirmado", "atualizado_em": AT,
                                                      "itens": [{"nome": "Pizza margherita", "preco": 60}, {"nome": "Lasanha", "preco": 72}, {"nome": "Risoto", "preco": 80}]}]),
                                          encoding="utf-8")
    (dados / "redes_sociais.json").write_text("[]", encoding="utf-8")
    (dados / "imagens.json").write_text(json.dumps([
        {"id": 1, "lugar_fonte": "osm", "lugar_fonte_id": "node/7", "fonte": "commons", "url": "https://upload.wikimedia.org/a/salao.jpg", "licenca": "CC BY-SA 4.0",
         "autor": "Fulano", "creditos_url": "https://commons.wikimedia.org/wiki/File:Salao.jpg", "status": "aprovada"},
        {"id": 2, "lugar_fonte": "osm", "lugar_fonte_id": "node/2", "fonte": "site", "url": "https://seul.exemplo/logo.png", "licenca": "direitos do estabelecimento",
         "autor": "", "creditos_url": "https://seul.exemplo/", "status": "aprovada"}]), encoding="utf-8")
    (dados / "fotos" / "indice.json").write_text(json.dumps({"1": {"arquivo": "1.jpg", "url": "https://upload.wikimedia.org/a/salao.jpg"}}), encoding="utf-8")
    (dados / "fotos" / "1.jpg").write_bytes(b"\xff\xd8\xff" + b"0" * 64)
    (dados / "eventos.json").write_text(json.dumps([
        {"id": 1, "titulo": "Show futuro", "inicio": "2027-01-10T20:00:00", "local_nome": "Casa X", "url": "https://bilheteria.exemplo/1", "status": "agendado"},
        {"id": 2, "titulo": "Show passado", "inicio": "2026-11-10T20:00:00", "local_nome": "Casa X", "url": "https://bilheteria.exemplo/2", "status": "agendado"},
        {"id": 3, "titulo": "Sem local", "inicio": "2027-02-10T20:00:00", "status": "agendado"},
        {"id": 4, "titulo": "Cancelado", "inicio": "2027-02-10T20:00:00", "local_nome": "Casa X", "status": "cancelado"},
        {"id": 5, "titulo": "Data a confirmar", "inicio": "2027-03-01T00:00:00", "local_nome": "Casa X", "data_incerta": True, "status": "agendado"}]), encoding="utf-8")
    return dados
