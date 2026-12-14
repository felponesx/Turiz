"""Mapas e rotas: geocodificação (Geoapify, LocationIQ, OpenCage, Nominatim), rotas (TomTom, OpenRouteService),
isócronas (OpenRouteService) e "perto de mim" (banco do próprio Turiz, sem API externa)."""
import math
from .base import Indisponivel, chave, em_cadeia, provedor, requisitar

GEOAPIFY = provedor(id="geoapify", nome="Geoapify", categoria="mapas", faz="Geocodificação e autocompletar endereço enquanto digita",
                    variaveis=("GEOAPIFY_API_KEY",), obter_em="https://myprojects.geoapify.com/")
LOCATIONIQ = provedor(id="locationiq", nome="LocationIQ", categoria="mapas", faz="Geocodificação direta e reversa",
                      variaveis=("LOCATIONIQ_API_KEY",), obter_em="https://my.locationiq.com/register")
OPENCAGE = provedor(id="opencage", nome="OpenCage", categoria="mapas", faz="Geocodificação com dados abertos",
                    variaveis=("OPENCAGE_API_KEY",), obter_em="https://opencagedata.com/users/sign_up")
NOMINATIM = provedor(id="nominatim", nome="Nominatim (OpenStreetMap)", categoria="mapas", faz="Geocodificação gratuita (reserva)",
                     obter_em="https://operations.osmfoundation.org/policies/nominatim/",
                     observacao="Máx. 1 requisição/s e proibido usar para autocompletar. Para muito volume, use um provedor pago ou servidor próprio.")
TOMTOM = provedor(id="tomtom", nome="TomTom Routing", categoria="rotas", faz="Rota de carro, a pé ou bicicleta com trânsito em tempo real",
                  variaveis=("TOMTOM_API_KEY",), obter_em="https://developer.tomtom.com/user/register")
ORS = provedor(id="openrouteservice", nome="OpenRouteService", categoria="rotas", faz="Rotas e isócronas (até onde dá para ir em X minutos)",
               variaveis=("ORS_API_KEY",), obter_em="https://openrouteservice.org/dev/#/signup")

CENTRO_SP = (-23.5505, -46.6333)
MODOS_ORS = {"a_pe": "foot-walking", "carro": "driving-car", "bicicleta": "cycling-regular"}
MODOS_TOMTOM = {"a_pe": "pedestrian", "carro": "car", "bicicleta": "bicycle"}


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _res(lat, lon, texto, bairro="", cidade="", cep=""):
    return {"lat": _f(lat), "lon": _f(lon), "endereco": texto or "", "bairro": bairro or "", "cidade": cidade or "", "cep": cep or ""}


# ------------------------------------------------------------------ geocodificação
def _geoapify(q, limite, rota="search"):
    k = chave(GEOAPIFY)
    d = requisitar(GEOAPIFY, "GET", f"https://api.geoapify.com/v1/geocode/{rota}",
                   params={"text": q, "filter": "countrycode:br", "bias": f"proximity:{CENTRO_SP[1]},{CENTRO_SP[0]}", "lang": "pt",
                           "limit": limite, "format": "json", "apiKey": k}, ttl=86400, segredos=(k,))
    return [_res(r.get("lat"), r.get("lon"), r.get("formatted"), r.get("suburb") or r.get("district"), r.get("city"), r.get("postcode"))
            for r in d.get("results") or []]


def _locationiq(q, limite):
    k = chave(LOCATIONIQ)
    d = requisitar(LOCATIONIQ, "GET", "https://us1.locationiq.com/v1/search",
                   params={"key": k, "q": q, "format": "json", "countrycodes": "br", "limit": limite, "addressdetails": 1, "accept-language": "pt-BR"},
                   ttl=86400, segredos=(k,), aceitar_404=True)
    return [_res(r.get("lat"), r.get("lon"), r.get("display_name"), (r.get("address") or {}).get("suburb"),
                 (r.get("address") or {}).get("city"), (r.get("address") or {}).get("postcode")) for r in d or []]


def _opencage(q, limite):
    k = chave(OPENCAGE)
    d = requisitar(OPENCAGE, "GET", "https://api.opencagedata.com/geocode/v1/json",
                   params={"q": q, "key": k, "countrycode": "br", "language": "pt", "limit": limite, "no_annotations": 1}, ttl=86400, segredos=(k,))
    return [_res((r.get("geometry") or {}).get("lat"), (r.get("geometry") or {}).get("lng"), r.get("formatted"),
                 (r.get("components") or {}).get("suburb"), (r.get("components") or {}).get("city"), (r.get("components") or {}).get("postcode"))
            for r in d.get("results") or []]


def _nominatim(q, limite):
    d = requisitar(NOMINATIM, "GET", "https://nominatim.openstreetmap.org/search",
                   params={"q": q, "format": "jsonv2", "countrycodes": "br", "limit": limite, "addressdetails": 1, "accept-language": "pt-BR"},
                   ttl=86400)
    return [_res(r.get("lat"), r.get("lon"), r.get("display_name"), (r.get("address") or {}).get("suburb"),
                 (r.get("address") or {}).get("city"), (r.get("address") or {}).get("postcode")) for r in d or []]


def _cadeia(funcs, *args):
    """Provedores pagos configurados primeiro; o Nominatim (gratuito, limitado) por último."""
    tent = [(nome, (lambda f=f: f(*args))) for nome, prov, f in funcs if prov.configurado()]
    return em_cadeia(tent)


def buscar(q: str, limite: int = 5) -> dict:
    fonte, itens = _cadeia([("geoapify", GEOAPIFY, _geoapify), ("locationiq", LOCATIONIQ, _locationiq), ("opencage", OPENCAGE, _opencage),
                            ("nominatim", NOMINATIM, _nominatim)], q, limite)
    return {"fonte": fonte, "itens": [i for i in itens if i["lat"] is not None]}


def autocompletar(q: str, limite: int = 5) -> dict:
    """Só Geoapify: a política do Nominatim proíbe autocompletar."""
    itens = _geoapify(q, limite, "autocomplete")
    return {"fonte": "geoapify", "itens": [i for i in itens if i["lat"] is not None]}


def reverso(lat: float, lon: float) -> dict:
    def geoapify():
        k = chave(GEOAPIFY)
        d = requisitar(GEOAPIFY, "GET", "https://api.geoapify.com/v1/geocode/reverse",
                       params={"lat": lat, "lon": lon, "lang": "pt", "format": "json", "apiKey": k}, ttl=86400, segredos=(k,))
        r = (d.get("results") or [None])[0]
        if not r:
            raise Indisponivel("Geoapify: sem resultado")
        return _res(r.get("lat"), r.get("lon"), r.get("formatted"), r.get("suburb") or r.get("district"), r.get("city"), r.get("postcode"))

    def locationiq():
        k = chave(LOCATIONIQ)
        r = requisitar(LOCATIONIQ, "GET", "https://us1.locationiq.com/v1/reverse",
                       params={"key": k, "lat": lat, "lon": lon, "format": "json", "accept-language": "pt-BR"}, ttl=86400, segredos=(k,))
        a = r.get("address") or {}
        return _res(r.get("lat"), r.get("lon"), r.get("display_name"), a.get("suburb"), a.get("city"), a.get("postcode"))

    def opencage():
        k = chave(OPENCAGE)
        d = requisitar(OPENCAGE, "GET", "https://api.opencagedata.com/geocode/v1/json",
                       params={"q": f"{lat}+{lon}", "key": k, "language": "pt", "no_annotations": 1}, ttl=86400, segredos=(k,))
        r = (d.get("results") or [None])[0]
        if not r:
            raise Indisponivel("OpenCage: sem resultado")
        c = r.get("components") or {}
        return _res((r.get("geometry") or {}).get("lat"), (r.get("geometry") or {}).get("lng"), r.get("formatted"), c.get("suburb"), c.get("city"), c.get("postcode"))

    def nominatim():
        r = requisitar(NOMINATIM, "GET", "https://nominatim.openstreetmap.org/reverse",
                       params={"lat": lat, "lon": lon, "format": "jsonv2", "accept-language": "pt-BR"}, ttl=86400)
        if r.get("error"):
            raise Indisponivel("Nominatim: sem resultado")
        a = r.get("address") or {}
        return _res(r.get("lat"), r.get("lon"), r.get("display_name"), a.get("suburb"), a.get("city"), a.get("postcode"))

    fonte, item = _cadeia([("geoapify", GEOAPIFY, geoapify), ("locationiq", LOCATIONIQ, locationiq), ("opencage", OPENCAGE, opencage),
                           ("nominatim", NOMINATIM, nominatim)])
    return {"fonte": fonte, **item}


# ------------------------------------------------------------------ rotas
def _simplificar(pontos, maximo=400):
    if len(pontos) <= maximo:
        return pontos
    passo = math.ceil(len(pontos) / maximo)
    return pontos[::passo] + [pontos[-1]]


def _rota_tomtom(o, d, modo):
    k = chave(TOMTOM)
    params = {"key": k, "travelMode": MODOS_TOMTOM[modo], "routeType": "fastest", "language": "pt-BR"}
    if modo == "carro":
        params["traffic"] = "true"
    r = requisitar(TOMTOM, "GET", f"https://api.tomtom.com/routing/1/calculateRoute/{o[0]},{o[1]}:{d[0]},{d[1]}/json",
                   params=params, ttl=300, segredos=(k,))
    rota = (r.get("routes") or [None])[0]
    if not rota:
        raise Indisponivel("TomTom: sem rota")
    s = rota.get("summary") or {}
    pts = [[p["latitude"], p["longitude"]] for leg in rota.get("legs") or [] for p in leg.get("points") or []]
    return {"distancia_m": s.get("lengthInMeters"), "duracao_s": s.get("travelTimeInSeconds"), "atraso_transito_s": s.get("trafficDelayInSeconds"),
            "pontos": _simplificar(pts)}


def _rota_ors(o, d, modo):
    k = chave(ORS)
    r = requisitar(ORS, "GET", f"https://api.openrouteservice.org/v2/directions/{MODOS_ORS[modo]}",
                   params={"api_key": k, "start": f"{o[1]},{o[0]}", "end": f"{d[1]},{d[0]}"}, ttl=3600, segredos=(k,))
    f = (r.get("features") or [None])[0]
    if not f:
        raise Indisponivel("OpenRouteService: sem rota")
    s = (f.get("properties") or {}).get("summary") or {}
    pts = [[c[1], c[0]] for c in (f.get("geometry") or {}).get("coordinates") or []]
    return {"distancia_m": s.get("distance"), "duracao_s": s.get("duration"), "atraso_transito_s": None, "pontos": _simplificar(pts)}


def rota(origem: tuple, destino: tuple, modo: str = "a_pe") -> dict:
    """Carro: TomTom primeiro (tem trânsito ao vivo). A pé/bicicleta: OpenRouteService primeiro."""
    if modo not in MODOS_ORS:
        raise ValueError("modo inválido")
    ordem = [("tomtom", TOMTOM, _rota_tomtom), ("openrouteservice", ORS, _rota_ors)]
    if modo != "carro":
        ordem.reverse()
    tent = [(n, (lambda f=f: f(origem, destino, modo))) for n, p, f in ordem]
    fonte, r = em_cadeia(tent)
    links = {"google_maps": f"https://www.google.com/maps/dir/?api=1&origin={origem[0]},{origem[1]}&destination={destino[0]},{destino[1]}"
                            f"&travelmode={'walking' if modo == 'a_pe' else ('bicycling' if modo == 'bicicleta' else 'driving')}",
             "waze": f"https://waze.com/ul?ll={destino[0]},{destino[1]}&navigate=yes"}
    return {"fonte": fonte, "modo": modo, **r, "abrir_em": links}


def isocrona(lat: float, lon: float, minutos: int = 15, modo: str = "a_pe") -> dict:
    if modo not in MODOS_ORS:
        raise ValueError("modo inválido")
    k = chave(ORS)
    r = requisitar(ORS, "POST", f"https://api.openrouteservice.org/v2/isochrones/{MODOS_ORS[modo]}",
                   headers={"Authorization": k, "Content-Type": "application/json"},
                   json_corpo={"locations": [[lon, lat]], "range": [int(minutos) * 60], "range_type": "time"}, ttl=3600, segredos=(k,))
    f = (r.get("features") or [None])[0]
    if not f:
        raise Indisponivel("OpenRouteService: sem isócrona")
    return {"fonte": "openrouteservice", "modo": modo, "minutos": minutos, "geometria": f.get("geometry")}


def ponto_no_poligono(lat: float, lon: float, geometria: dict) -> bool:
    """Ray casting em Polygon/MultiPolygon GeoJSON (coordenadas [lon, lat]). Considera buracos."""
    def dentro_anel(anel):
        d = False
        j = len(anel) - 1
        for i in range(len(anel)):
            xi, yi = anel[i][0], anel[i][1]
            xj, yj = anel[j][0], anel[j][1]
            if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
                d = not d
            j = i
        return d

    def dentro_poligono(pol):
        return bool(pol) and dentro_anel(pol[0]) and not any(dentro_anel(b) for b in pol[1:])

    t, c = (geometria or {}).get("type"), (geometria or {}).get("coordinates") or []
    if t == "Polygon":
        return dentro_poligono(c)
    if t == "MultiPolygon":
        return any(dentro_poligono(p) for p in c)
    return False


def caixa(geometria: dict):
    pts = []
    c = geometria.get("coordinates") or []
    for pol in (c if geometria.get("type") == "MultiPolygon" else [c]):
        for anel in pol:
            pts.extend(anel)
    if not pts:
        return None
    return min(p[1] for p in pts), min(p[0] for p in pts), max(p[1] for p in pts), max(p[0] for p in pts)


def distancia_m(lat1, lon1, lat2, lon2) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
