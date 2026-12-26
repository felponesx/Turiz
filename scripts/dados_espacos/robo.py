#!/usr/bin/env python3
"""Busca no OpenStreetMap (ODbL) o horário publicado dos espaços de evento e as estações de metrô/trem de São Paulo.
Nominatim: no máximo 1 pedido a cada 2 s. Nada é deduzido: sem opening_hours no mapa, o campo fica vazio."""
import json, os, re, time, unicodedata, urllib.parse, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
UA = "TurizDadosBot/1.0 (+https://github.com/felponesx/turiz)"
GENERICAS = set("teatro hotel centro de do da eventos sao paulo espaco casa bar club clube hall convencoes the music".split())


def get(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    return json.loads(urllib.request.urlopen(req, timeout=90).read())


def palavras(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return {p for p in re.findall(r"[a-z0-9]+", s) if p not in GENERICAS}


def main():
    saida = {"espacos": {}, "estacoes": []}
    for e in json.load(open(os.path.join(AQUI, "espacos.json"), encoding="utf-8")):
        time.sleep(2)
        try:
            res = get("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
                {"q": f"{e['nome']}, São Paulo", "format": "jsonv2", "extratags": 1, "limit": 3, "countrycodes": "br", "namedetails": 1}))
        except Exception as ex:
            print(e["nome"], str(ex)[:80])
            continue
        alvo = palavras(e["nome"])
        for r in res:
            nomes = palavras(" ".join((r.get("namedetails") or {}).values()) or r.get("name"))
            perto = e["lat"] is None or (abs(float(r["lat"]) - e["lat"]) < 0.006 and abs(float(r["lon"]) - e["lon"]) < 0.006)
            if alvo and alvo <= nomes and perto:
                t = r.get("extratags") or {}
                saida["espacos"][e["nome"]] = {"lat": float(r["lat"]), "lon": float(r["lon"]), "horario": t.get("opening_hours", ""),
                                               "osm": f"https://www.openstreetmap.org/{r['osm_type']}/{r['osm_id']}"}
                print(e["nome"], "|", t.get("opening_hours", "-"))
                break
    q = '[out:json][timeout:60];(node["railway"="station"]["station"="subway"](-23.80,-46.85,-23.35,-46.35);node["railway"="station"]["train"="yes"](-23.80,-46.85,-23.35,-46.35););out;'
    for n in get("https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": q}).encode())["elements"]:
        t = n.get("tags", {})
        if t.get("name"):
            saida["estacoes"].append({"n": t["name"], "lat": round(n["lat"], 5), "lon": round(n["lon"], 5),
                                      "t": "metro" if t.get("station") == "subway" else "trem"})
    print(len(saida["espacos"]), "espaços,", len(saida["estacoes"]), "estações")
    json.dump(saida, open(os.path.join(AQUI, "saida.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
