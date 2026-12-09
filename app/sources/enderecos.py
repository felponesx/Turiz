"""Completa endereço de lugares já coletados via geocodificação reversa (Nominatim/OSM).

Regras (para não inventar dado):
  - só preenche campos VAZIOS; nunca sobrescreve o que veio do OSM;
  - bairro e CEP: preenche (dado de área, confiável);
  - rua: só se faltar, sem número (a construção mais próxima pode não ser o lugar);
  - número da casa: nunca é preenchido.
Política da Nominatim: no máximo 1 requisição/segundo, User-Agent identificado.
"""
import time
import httpx

from . import geocoder_rapido

URL = "https://nominatim.openstreetmap.org/reverse"
UA_NOMINATIM = "TurizEnderecosBot/1.0 (https://github.com/felponesx/Turiz; address enrichment)"
PAUSA = 1.1


def extrair(resp: dict) -> dict:
    a = resp.get("address", {}) or {}
    bairro = a.get("suburb") or a.get("neighbourhood") or a.get("quarter") or a.get("city_district") or ""
    return {"bairro": bairro, "cep": a.get("postcode", ""), "rua": a.get("road", "")}


def reverso(lat, lon, client, tentativas=2):
    for t in range(tentativas):
        r = client.get(URL, params={"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 18, "addressdetails": 1, "accept-language": "pt-BR"})
        if r.status_code == 429 and t + 1 < tentativas:
            time.sleep(60)
            continue
        r.raise_for_status()
        return extrair(r.json())


def aplicar(lugar, dados: dict) -> bool:
    """Preenche só o que falta. Retorna True se mudou algo."""
    mudou = False
    if not lugar.bairro and dados["bairro"]:
        lugar.bairro, mudou = dados["bairro"], True
    if not lugar.cep and dados["cep"]:
        lugar.cep, mudou = dados["cep"], True
    if not lugar.endereco and dados["rua"]:
        lugar.endereco, mudou = dados["rua"], True
        lugar.extra = {**(lugar.extra or {}), "endereco_aproximado": True}
    return mudou


def completar_local(lugar, geo) -> dict:
    """Passe local, SEM rede, antes da Nominatim (que só aceita 1 consulta/s): usa a tabela de CEPs (`geocoder_rapido`).
    - lugar sem coordenada mas com CEP: ponto do CEP exato (nunca do prefixo), marcado `coordenada_aproximada` + `geocodificacao: cep_local`;
    - bairro vazio com CEP: bairro do CEP exato.
    Só preenche o que está vazio. Retorna {"coordenada": 0|1, "bairro": 0|1}."""
    feito = {"coordenada": 0, "bairro": 0}
    cep = (getattr(lugar, "cep", "") or "").strip()
    if not cep:
        return feito
    if lugar.lat is None or lugar.lon is None:
        r = geo.resolver_detalhado(cep, geocoder_rapido.numero_do_endereco(lugar.endereco), permitir_prefixo=False)
        if r:
            lugar.lat, lugar.lon = r["lat"], r["lng"]
            lugar.extra = {**(lugar.extra or {}), "coordenada_aproximada": True, "geocodificacao": "cep_local"}
            feito["coordenada"] = 1
    if not lugar.bairro:
        b = geo.bairro_do_cep(cep)
        if b:
            lugar.bairro = b
            feito["bairro"] = 1
    return feito


def passe_local(lugares, geo) -> dict:
    """`completar_local` em todos os lugares. Sem a tabela de CEPs (`geo.disponivel` falso) não faz nada."""
    total = {"coordenada": 0, "bairro": 0}
    if not geo.disponivel:
        return total
    for l in lugares:
        if l.lat is None or l.lon is None or not l.bairro:
            for k, v in completar_local(l, geo).items():
                total[k] += v
    return total


def novo_cliente():
    return httpx.Client(timeout=30, headers={"User-Agent": UA_NOMINATIM})
