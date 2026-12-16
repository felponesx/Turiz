"""SeatGeek Platform API v2 (https://platform.seatgeek.com/).

Autenticação: `client_id` (variável SEATGEEK_CLIENT_ID; nunca no código, no front, na resposta ou nos logs).
Consulta padrão: eventos num raio da cidade de São Paulo a partir de agora. A cobertura no Brasil é desconhecida até
a primeira consulta real; sem eventos, a fonte só fica vazia (nada é inventado)."""
import os
from datetime import datetime, timezone
from typing import Iterator
from zoneinfo import ZoneInfo
from ..bruto import EventoBruto, ImagemBruta, LocalBruto, Pessoa
from .base import Conector, Contexto, SemCredencial, registrar

ENDPOINT = "https://api.seatgeek.com/2/events"
VARIAVEL_PADRAO = "SEATGEEK_CLIENT_ID"
SP = (-23.5505, -46.6333)
CONSULTAS_PADRAO = [{"nome": "sao-paulo-regiao", "lat": SP[0], "lon": SP[1], "range": "80km"}]
PARAMS_ACEITOS = {"lat", "lon", "range", "q", "venue.city", "venue.state", "venue.country", "taxonomies.name", "performers.slug", "geoip"}


def chave_de(config: dict) -> str:
    return (os.getenv(config.get("chave_env") or VARIAVEL_PADRAO) or "").strip()


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _data(ev):
    utc = ev.get("datetime_utc")
    if not utc:
        return None, True
    try:
        d = datetime.fromisoformat(utc.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d, bool(ev.get("date_tbd") or ev.get("datetime_tbd"))
    except ValueError:
        return None, True


def normalizar_evento(ev: dict, fonte: str = "seatgeek") -> EventoBruto | None:
    if not ev.get("id") or not (ev.get("title") or ev.get("short_title")):
        return None
    v = ev.get("venue") or {}
    loc = v.get("location") or {}
    local = LocalBruto(nome=v.get("name", ""), endereco=", ".join(x for x in (v.get("address"), v.get("extended_address")) if x),
                       cidade=v.get("city", ""), estado=v.get("state", "") or "", pais=v.get("country", "") or "", cep=v.get("postal_code", "") or "",
                       lat=_f(loc.get("lat")), lon=_f(loc.get("lon")), fonte_id=str(v.get("id", ""))) if v else None
    inicio, incerta = _data(ev)
    fuso = v.get("timezone") or ""
    if inicio and fuso:
        try:
            inicio = inicio.astimezone(ZoneInfo(fuso))
        except Exception:
            pass
    termos = [t.get("name") for t in ev.get("taxonomies") or [] if t.get("name")]
    if ev.get("type"):
        termos.insert(0, ev["type"])
    artistas, imagens = [], []
    for p in ev.get("performers") or []:
        if p.get("name"):
            artistas.append(Pessoa(nome=p["name"], fonte_id=str(p.get("id", "")), url=p.get("url", ""), imagem_url=p.get("image") or ""))
            for g in p.get("genres") or []:
                if g.get("name") and g["name"] not in termos:
                    termos.append(g["name"])
        if p.get("image") and not imagens:
            imagens.append(ImagemBruta(url=p["image"], tipo="artista"))
    st = ev.get("stats") or {}
    pmin, pmax = _f(st.get("lowest_price")), _f(st.get("highest_price"))
    url = ev.get("url", "")
    return EventoBruto(fonte=fonte, fonte_id=str(ev["id"]), titulo=ev.get("title") or ev.get("short_title"), plataforma="seatgeek",
                       descricao=ev.get("description") or "", inicio=inicio, fuso=fuso, data_incerta=incerta, local=local, categorias=termos,
                       artistas=artistas, imagens=imagens, preco_min=pmin, preco_max=pmax, moeda="USD" if pmin is not None else "",
                       status_raw=ev.get("status", "") or "", url=url, ingresso_url=url,
                       extra={k: x for k, x in {"popularidade": ev.get("popularity"), "score": ev.get("score")}.items() if x is not None})


@registrar
class SeatGeek(Conector):
    tipo = "seatgeek"
    descricao = "SeatGeek Platform API v2 (eventos, locais e artistas)"
    requer_credencial = True

    def credencial_ok(self, config: dict) -> bool:
        return bool(chave_de(config))

    def coletar(self, ctx: Contexto) -> Iterator[EventoBruto]:
        cid = chave_de(ctx.config)
        if not cid:
            raise SemCredencial(f"defina a variável de ambiente {ctx.config.get('chave_env') or VARIAVEL_PADRAO}")
        req = ctx.requisitor
        req.segredos = tuple(req.segredos) + (cid,)
        por_pagina = min(int(ctx.config.get("tamanho_pagina", 100)), 100)
        max_paginas = int(ctx.config.get("max_paginas", 20))
        vistos, n = set(), 0
        for q in ctx.config.get("consultas") or CONSULTAS_PADRAO:
            params = {k: v for k, v in q.items() if k in PARAMS_ACEITOS}
            params.update({"client_id": cid, "per_page": por_pagina, "sort": "datetime_utc.asc",
                           "datetime_utc.gte": ctx.agora.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")})
            for pagina in range(1, max_paginas + 1):
                params["page"] = pagina
                d = req.get_json(ENDPOINT, params=params)
                ctx.stats.paginas += 1
                evs = d.get("events") or []
                for ev in evs:
                    b = normalizar_evento(ev, ctx.slug)
                    if b and b.fonte_id not in vistos:
                        vistos.add(b.fonte_id)
                        yield b
                        n += 1
                        if ctx.limite and n >= ctx.limite:
                            return
                meta = d.get("meta") or {}
                total = int(meta.get("total") or 0)
                if not evs or pagina * por_pagina >= total:
                    break
