"""OpenStreetMap (Overpass): restaurantes, bares, cafeterias, padarias e docerias do município de São Paulo."""
import time
import httpx

from ..classificacao import classificar

MIRRORS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]
BBOX_SP = (-24.01, -46.83, -23.35, -46.36)  # sul, oeste, norte, leste
TIPO = {"restaurant": "restaurante", "fast_food": "restaurante", "cafe": "cafeteria",
        "food_court": "restaurante", "bar": "bar", "pub": "bar", "biergarten": "bar", "nightclub": "bar"}
# lojas do OSM que são padaria e doceria (ex.: shop=bakery é padaria; shop=pastry e confectionery são doceria/confeitaria)
SHOP_TIPO = {"bakery": "padaria", "pastry": "doceria", "confectionery": "doceria"}
SHOPS = tuple(SHOP_TIPO)


# Tags do OSM guardadas em `extra` (o que o app pode usar: contato, acessibilidade, pagamento, cardápio...).
# NUNCA coletar e-mail (`email`, `contact:email`): regra de privacidade do projeto (veja scripts/verificar_privacidade.py).
TAGS_EXTRA = ("contact:instagram", "contact:facebook", "contact:whatsapp", "delivery", "takeaway",
              "drive_through", "diet:vegan", "diet:vegetarian", "diet:halal", "diet:kosher", "diet:gluten_free",
              "image", "wikimedia_commons", "wikidata", "outdoor_seating", "wheelchair", "reservation", "internet_access",
              "smoking", "payment:credit_cards", "payment:debit_cards", "payment:pix", "brand", "operator", "description",
              "description:pt", "website:menu", "menu:url", "opening_hours:kitchen", "happy_hours", "capacity", "start_date")


def query(bbox, amenities, shops=()):
    s, w, n, e = bbox
    filtros = []
    if amenities:
        filtros.append(f'nwr["amenity"~"^({"|".join(amenities)})$"](area.sp)({s},{w},{n},{e});')
    if shops:
        filtros.append(f'nwr["shop"~"^({"|".join(shops)})$"](area.sp)({s},{w},{n},{e});')
    corpo = filtros[0] if len(filtros) == 1 else "(\n" + "\n".join(filtros) + "\n);"
    return f"""[out:json][timeout:180];
area["name"="São Paulo"]["boundary"="administrative"]["admin_level"="8"]->.sp;
{corpo}
out center tags;"""


def grade(bbox=BBOX_SP, linhas=4, colunas=4):
    s, w, n, e = bbox
    dl, dc = (n - s) / linhas, (e - w) / colunas
    for i in range(linhas):
        for j in range(colunas):
            yield (s + i * dl, w + j * dc, s + (i + 1) * dl, w + (j + 1) * dc)


def normalizar(el: dict) -> dict | None:
    t = el.get("tags", {})
    if not t.get("name"):
        return None
    c = el if el["type"] == "node" else el.get("center", {})
    rua = " ".join(x for x in (t.get("addr:street"), t.get("addr:housenumber")) if x)
    base = SHOP_TIPO.get(t.get("shop")) or TIPO.get(t.get("amenity"), "restaurante")
    tipo, tematico = classificar(t["name"], t.get("cuisine", ""), base, t.get("description"))
    extra = {k: t[k] for k in TAGS_EXTRA if k in t}
    if tematico:
        extra["tematico"] = True
    return {
        "fonte": "osm", "fonte_id": f'{el["type"]}/{el["id"]}',
        "tipo": tipo,
        "nome": t["name"], "culinaria": t.get("cuisine", ""),
        "lat": c.get("lat"), "lon": c.get("lon"), "endereco": rua,
        "bairro": t.get("addr:suburb") or t.get("addr:neighbourhood", ""),
        "cep": t.get("addr:postcode", ""),
        "telefone": t.get("phone") or t.get("contact:phone", ""),
        "site": t.get("website") or t.get("contact:website", ""),
        "horario": t.get("opening_hours", ""),
        "extra": extra,
    }


def coletar(amenities=("restaurant", "fast_food", "cafe", "bar", "pub", "nightclub"), linhas=4, colunas=4, post=None, progresso=None, falhas=None, shops=SHOPS):
    """Retorna lista de lugares normalizados (sem duplicados): restaurantes, bares, cafeterias, padarias e docerias.
    `progresso(feitos, total, atual, itens, **contagem)` é opcional.
    Uma região sem resposta do Overpass NÃO derruba a coleta: ela é tentada de novo no fim e, se continuar falhando,
    o número da região vai para a lista `falhas` (se fornecida) e o resto é devolvido."""
    post = post or _post
    vistos = {}
    celulas = list(grade(linhas=linhas, colunas=colunas))
    pendentes = list(enumerate(celulas, 1))

    def uma(i, cel):
        novos = []
        for el in post(query(cel, amenities, shops)).get("elements", []):
            r = normalizar(el)
            if r:
                if r["fonte_id"] not in vistos:
                    novos.append(r["nome"])
                vistos[r["fonte_id"]] = r
        return novos

    ruins = []
    for i, cel in pendentes:
        if progresso:
            progresso(i - 1, len(celulas), f"Região {i} de {len(celulas)}")
        try:
            novos = uma(i, cel)
        except RuntimeError:
            ruins.append((i, cel))
            time.sleep(2)
            continue
        if progresso:
            progresso(i, len(celulas), f"Região {i} de {len(celulas)}", itens=novos[:4], captados=len(novos))
        time.sleep(2)
    for i, cel in ruins:                       # segunda chance, com o servidor já "descansado"
        if progresso:
            progresso(len(celulas) - len(ruins), len(celulas), f"Região {i} de {len(celulas)} (nova tentativa)")
        try:
            novos = uma(i, cel)
            if progresso:
                progresso(len(celulas) - len(ruins) + 1, len(celulas), f"Região {i} de {len(celulas)}", itens=novos[:4], captados=len(novos))
        except RuntimeError:
            if falhas is not None:
                falhas.append(i)
            if progresso:
                progresso(len(celulas) - len(ruins), len(celulas), f"Região {i} sem resposta do Overpass", falhas=1)
        time.sleep(5)
    return list(vistos.values())


def _post(q, tentativas=6, timeout=300):
    erro = None
    for i in range(tentativas):
        try:
            r = httpx.post(MIRRORS[i % len(MIRRORS)], data={"data": q}, timeout=timeout,
                           headers={"User-Agent": "guia-sp-api/1.0"})
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as exc:
            erro = exc
            time.sleep(min(60, 5 * (i + 1)))
    raise RuntimeError(f"Overpass indisponível: {erro}")
