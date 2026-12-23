"""Bot "Verificação de imagens" (bots/catalogo.yml): confere, sem rede e sem IA, se cada foto pode aparecer como foto DO LUGAR.

Verificações (todas registradas, nenhuma silenciosa):
  aprovada      status da imagem no banco
  licenca       licença conhecida (Commons/CC/domínio público) ou "direitos do estabelecimento" com a política do projeto ligada
  credito       link de origem para o crédito
  arquivo       miniatura baixada que corresponde à mesma URL e não foi descartada pelo filtro de qualidade (logo, banner, foto de rede)
  url           endereço sem cara de logotipo/ícone (app/sources/qualidade_imagem.motivo_url)
  origem        foto do site do PRÓPRIO lugar (mesmo domínio do site cadastrado) ou do Commons/OSM ligada ao item
Estados: verificada | com_ressalva (falta autorização formal do estabelecimento) | rejeitada | pendente."""
from __future__ import annotations

import re
from urllib.parse import urlparse

LIVRES = re.compile(r"^(cc[ -]?by|cc0|public domain|dom[ií]nio p[uú]blico)", re.I)


def _dominio(u: str) -> str:
    h = (urlparse(u or "").hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def _url(u: str) -> str:
    return re.sub(r"^http://", "https://", (u or "").strip()).replace(" ", "%20")


def verificar(im: dict, lugar: dict | None, indice: dict, descartadas: dict, politica_direitos: bool) -> dict:
    from app.sources.qualidade_imagem import motivo_url
    checks, motivos = {}, []
    checks["aprovada"] = im.get("status") == "aprovada"
    lic = (im.get("licenca") or "").strip()
    livre = bool(LIVRES.match(lic))
    direitos = lic.lower().startswith("direitos do estabelecimento")
    checks["licenca"] = livre or (direitos and politica_direitos)
    checks["credito"] = bool((im.get("creditos_url") or "").startswith("http"))
    th = indice.get(str(im.get("id"))) if isinstance(indice, dict) else None
    descartada = descartadas.get(_url(im.get("url"))) if isinstance(descartadas, dict) else None
    checks["arquivo"] = bool(th and th.get("arquivo") and _url(th.get("url")) == _url(im.get("url")) and not descartada)
    mu = motivo_url(im.get("url") or "")
    checks["url"] = mu is None
    if im.get("fonte") == "site":
        site = (lugar or {}).get("site") or ""
        checks["origem"] = bool(site) and _dominio(site) == _dominio(im.get("creditos_url") or im.get("url"))
    else:
        checks["origem"] = im.get("fonte") in ("commons", "osm_image", "wikidata")
    if not checks["aprovada"]:
        motivos.append(f"status no banco: {im.get('status')}")
    if not checks["licenca"]:
        motivos.append("licença desconhecida" if not lic else f"licença '{lic}' sem autorização na política")
    if not checks["credito"]:
        motivos.append("sem link de crédito")
    if descartada:
        motivos.append(f"descartada pelo filtro de qualidade: {descartada.get('motivo')}")
    elif not checks["arquivo"]:
        motivos.append("miniatura não baixada ou de outra URL")
    if mu:
        motivos.append(f"endereço com cara de arte: {mu}")
    if not checks["origem"]:
        motivos.append("foto não vem do site cadastrado do lugar")
    if not all((checks["aprovada"], checks["licenca"], checks["arquivo"], checks["url"])):
        estado = "rejeitada" if (descartada or mu or not checks["aprovada"]) else "pendente"
    elif not checks["origem"] or not checks["credito"]:
        estado = "pendente"
    elif direitos:
        estado = "com_ressalva"
        motivos.append("foto do site oficial; autorização formal do estabelecimento ainda não registrada (pode pedir remoção)")
    else:
        estado = "verificada"
    return {"id": im.get("id"), "estado": estado, "checks": checks, "motivos": motivos}


def verificar_todas(imagens: list[dict], lugares_por_chave: dict, indice: dict, descartadas: dict, politica_direitos: bool) -> list[dict]:
    out = []
    for im in imagens:
        chave = f"{im.get('lugar_fonte')}:{im.get('lugar_fonte_id')}"
        r = verificar(im, lugares_por_chave.get(chave), indice, descartadas, politica_direitos)
        r["chave"] = chave
        out.append(r)
    return out
