"""Dados abertos do Brasil: CEP (ViaCEP, BrasilAPI) e localidades/malhas do IBGE."""
import re
from .base import Indisponivel, NaoEncontrado, em_cadeia, provedor, requisitar

VIACEP = provedor(id="viacep", nome="ViaCEP", categoria="enderecos", faz="Rua, bairro, cidade e código IBGE de um CEP",
                  obter_em="https://viacep.com.br/")
BRASILAPI_CEP = provedor(id="brasilapi_cep", nome="BrasilAPI (CEP v2)", categoria="enderecos",
                         faz="CEP com coordenadas quando disponíveis (reserva do ViaCEP)", obter_em="https://brasilapi.com.br/docs")
IBGE = provedor(id="ibge", nome="IBGE Localidades e Malhas", categoria="enderecos",
                faz="Municípios, distritos e contornos (GeoJSON) oficiais", obter_em="https://servicodados.ibge.gov.br/api/docs/")

SAO_PAULO_IBGE = 3550308


def normalizar_cep(cep: str) -> str:
    c = re.sub(r"\D", "", cep or "")
    if len(c) != 8:
        raise ValueError("CEP deve ter 8 dígitos")
    return c


def _viacep(c):
    d = requisitar(VIACEP, "GET", f"https://viacep.com.br/ws/{c}/json/", ttl=86400 * 30, aceitar_404=True)
    if d.get("erro"):
        raise NaoEncontrado("ViaCEP: CEP não encontrado")
    return {"cep": c, "rua": d.get("logradouro", ""), "bairro": d.get("bairro", ""), "cidade": d.get("localidade", ""),
            "uf": d.get("uf", ""), "ibge": d.get("ibge", ""), "lat": None, "lon": None}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _brasilapi(c):
    d = requisitar(BRASILAPI_CEP, "GET", f"https://brasilapi.com.br/api/cep/v2/{c}", ttl=86400 * 30, aceitar_404=True)
    coord = ((d.get("location") or {}).get("coordinates") or {})
    return {"cep": c, "rua": d.get("street", ""), "bairro": d.get("neighborhood", ""), "cidade": d.get("city", ""), "uf": d.get("state", ""),
            "ibge": "", "lat": _num(coord.get("latitude")), "lon": _num(coord.get("longitude"))}


def cep(valor: str) -> dict:
    c = normalizar_cep(valor)
    fonte, d = em_cadeia([("viacep", lambda: _viacep(c)), ("brasilapi", lambda: _brasilapi(c))])
    if d["lat"] is None and fonte == "viacep":           # completa a coordenada pela BrasilAPI, se ela tiver
        try:
            b = _brasilapi(c)
            d["lat"], d["lon"] = b["lat"], b["lon"]
        except Indisponivel:
            pass
    return {"fonte": fonte, **d}


def municipios(uf: str) -> list[dict]:
    d = requisitar(IBGE, "GET", f"https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf.upper()}/municipios", ttl=86400 * 30)
    return [{"id": m["id"], "nome": m["nome"]} for m in d]


def distritos(municipio: int = SAO_PAULO_IBGE) -> list[dict]:
    d = requisitar(IBGE, "GET", f"https://servicodados.ibge.gov.br/api/v1/localidades/municipios/{int(municipio)}/distritos", ttl=86400 * 30)
    return [{"id": x["id"], "nome": x["nome"]} for x in d]


def malha(municipio: int = SAO_PAULO_IBGE, por_distrito: bool = True) -> dict:
    """GeoJSON do município (ou dos distritos dele: na capital, os 96 distritos servem de contorno de bairro no mapa)."""
    params = {"formato": "application/vnd.geo+json", "qualidade": "intermediaria"}
    if por_distrito:
        params["intrarregiao"] = "distrito"
    g = requisitar(IBGE, "GET", f"https://servicodados.ibge.gov.br/api/v3/malhas/municipios/{int(municipio)}", params=params, ttl=86400 * 30,
                   timeout=20)
    if por_distrito and isinstance(g, dict):
        try:
            nomes = {str(x["id"]): x["nome"] for x in distritos(municipio)}
        except Indisponivel:
            nomes = {}
        for f in g.get("features") or []:
            p = f.setdefault("properties", {})
            p.setdefault("nome", nomes.get(str(p.get("codarea", "")), ""))
    return g
