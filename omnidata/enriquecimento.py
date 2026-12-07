#!/usr/bin/env python3
"""Enriquecimento por site oficial: visita (respeitando robots.txt) o site que o próprio estabelecimento publicou no OSM/cadastro,
confere se o site é OFICIAL (o nome do lugar aparece no JSON-LD, no título ou no og:site_name), extrai dados estruturados
(schema.org/JSON-LD) e detecta mudanças entre visitas. Agregadores (iFood, redes sociais, encurtadores) não contam como oficiais.

  python -m omnidata.enriquecimento [--max 60]"""
import argparse
import hashlib
import html as html_lib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

import httpx

from app.sources.sites import itens_jsonld, extrair
from revisao.texto import dominio, nome_chave, normalizar_nome

from . import arquivos, config, fontes, log
from .rede import Bloqueado, cliente_padrao

AGREGADORES = ("ifood.com.br", "rappi.com.br", "ubereats.com", "facebook.com", "instagram.com", "linktr.ee", "linktree.com", "goomer.app", "tripadvisor.com",
               "tripadvisor.com.br", "google.com", "goo.gl", "bit.ly", "wa.me", "whatsapp.com", "anota.ai", "menudino.com", "aiqfome.com", "tiktok.com", "youtube.com")
REDES = [("instagram", re.compile(r"https?://(?:www\.)?instagram\.com/([A-Za-z0-9_.]{2,30})/?(?=[\"'?#\s<])")),
         ("facebook", re.compile(r"https?://(?:www\.|pt-br\.|m\.)?facebook\.com/([A-Za-z0-9_.\-]{2,60})/?(?=[\"'?#\s<])")),
         ("tiktok", re.compile(r"https?://(?:www\.)?tiktok\.com/@([A-Za-z0-9_.]{2,30})/?(?=[\"'?#\s<])")),
         ("youtube", re.compile(r"https?://(?:www\.)?youtube\.com/(@[A-Za-z0-9_.\-]{2,40}|channel/[A-Za-z0-9_\-]{10,40})/?(?=[\"'?#\s<])"))]
# vídeo do YouTube embutido ou linkado na página (watch, embed, shorts, live, youtu.be); o ID tem sempre 11 caracteres
VIDEO = re.compile(r"(?:youtube(?:-nocookie)?\.com/(?:watch\?(?:[^\"'<>\s]*?&(?:amp;)?)?v=|embed/|shorts/|live/|v/)|youtu\.be/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])")
NAO_PERFIL = {"sharer", "share", "intent", "plugins", "tr", "dialog", "p", "reel", "explore", "watch", "embed", "home", "policy", "privacy", "help", "legal", "about"}


def agregador(url) -> bool:
    d = dominio(url)
    return any(d == a or d.endswith("." + a) for a in AGREGADORES)


def _meta(html, prop):
    m = re.search(rf'<meta[^>]+(?:property|name)=["\']{prop}["\'][^>]+content=["\']([^"\']{{1,200}})', html, re.I) or \
        re.search(rf'<meta[^>]+content=["\']([^"\']{{1,200}})["\'][^>]+(?:property|name)=["\']{prop}["\']', html, re.I)
    return html_lib.unescape(m.group(1)).strip() if m else ""


def _titulo(html):
    m = re.search(r"<title[^>]*>([^<]{1,200})</title>", html, re.I)
    return html_lib.unescape(m.group(1)).strip() if m else ""


def verificar_oficial(nome_lugar: str, html: str, lugares_jsonld: list) -> tuple[str, str]:
    """('oficial'|'nao_confirmado', evidência). Não adivinha: precisa do nome do lugar na própria página."""
    alvo = nome_chave(nome_lugar)
    if not alvo:
        return "nao_confirmado", "nome do lugar vazio"
    for l in lugares_jsonld:
        k = nome_chave(l.get("nome"))
        if k and (k == alvo or SequenceMatcher(None, k, alvo).ratio() >= 0.85):
            return "oficial", f"JSON-LD com o nome '{l.get('nome')}'"
    for rotulo, txt in (("og:site_name", _meta(html, "og:site_name")), ("título da página", _titulo(html))):
        t = f" {normalizar_nome(txt)} "
        if txt and all(f" {p} " in t for p in alvo.split()):
            return "oficial", f"nome no {rotulo}: '{txt[:80]}'"
    return "nao_confirmado", "o nome do lugar não aparece no JSON-LD, título nem og:site_name"


def horario_jsonld(html) -> str:
    for x in itens_jsonld(html):
        oh = x.get("openingHours")
        if oh:
            return "; ".join(oh) if isinstance(oh, list) else str(oh)
        spec = x.get("openingHoursSpecification")
        if isinstance(spec, list) and spec:
            partes = []
            for s in spec[:14]:
                if isinstance(s, dict):
                    dias = s.get("dayOfWeek")
                    dias = ",".join(str(d).rsplit("/", 1)[-1][:2] for d in (dias if isinstance(dias, list) else [dias]) if d)
                    partes.append(f"{dias} {s.get('opens', '')}-{s.get('closes', '')}".strip())
            return "; ".join(partes)
    return ""


def redes_na_pagina(html) -> list[dict]:
    out, vistos = [], set()
    for rede, rx in REDES:
        for m in rx.finditer(html):
            u = m.group(1).strip("/")
            if u.lower() in NAO_PERFIL or (rede, u.lower()) in vistos:
                continue
            vistos.add((rede, u.lower()))
            out.append({"rede": rede, "usuario": u.lstrip("@"), "url": m.group(0).rstrip("/\"' <")})
    return out[:8]


def videos_na_pagina(html, maximo=10) -> list[str]:
    """IDs de vídeos do YouTube publicados na página (o próprio lugar ou o veículo escolheu mostrar o vídeo)."""
    return list(dict.fromkeys(VIDEO.findall(html or "")))[:maximo]


def analisar(lugar: dict, url_final: str, html: str) -> dict:
    lugs, _ = extrair(html, url_final, "restaurante")
    status, evid = verificar_oficial(lugar["nome"], html, lugs)
    campos = {}
    if status == "oficial":
        j = next((l for l in lugs if nome_chave(l.get("nome")) and SequenceMatcher(None, nome_chave(l["nome"]), nome_chave(lugar["nome"])).ratio() >= 0.85), None) or {}
        for c in ("telefone", "endereco", "culinaria"):
            v = str(j.get(c) or "").strip()
            if v:
                campos[c] = v[:200]
        h = horario_jsonld(html)
        if h:
            campos["horario"] = h[:300]
    return {"status": status, "evidencia": evid, "campos": campos, "redes": redes_na_pagina(html) if status == "oficial" else [],
            "videos": videos_na_pagina(html) if status == "oficial" else [],
            "titulo": _titulo(html)[:150], "assinatura": hashlib.sha1(json.dumps(campos, sort_keys=True, ensure_ascii=False).encode(), usedforsecurity=False).hexdigest()[:16]}


def escolher_alvos(lugares, estado_sites: dict, agora, intervalo_dias, maximo) -> list[dict]:
    lim = agora - timedelta(days=intervalo_dias)
    cand = []
    for l in lugares:
        site = (l.get("site") or "").strip()
        if not site or not re.match(r"^https?://", site):
            continue
        ref = f"{l['fonte']}:{l['fonte_id']}"
        ult = (estado_sites.get(ref) or {}).get("verificado_em")
        try:
            velho = not ult or datetime.fromisoformat(ult) < lim
        except ValueError:
            velho = True
        if velho:
            cand.append((ult or "", ref, l))
    cand.sort(key=lambda x: (x[0], x[1]))
    return [l for _, _, l in cand[:maximo]]


def executar(dados="data", cliente=None, agora=None, maximo=None, desligadas: set | None = None) -> dict:
    if "sites_oficiais" in (desligadas or set()):
        log.registrar("enriquecimento", "fonte sites_oficiais desligada no painel: nada visitado")
        return {"pausada": True, "visitados": 0}
    cfg = config.carregar()
    en = cfg["enriquecimento"]
    agora = agora or datetime.now(timezone.utc)
    iso = agora.isoformat(timespec="seconds")
    lugares = arquivos.ler_dados(dados, "lugares", [])
    est = arquivos.ler(dados, "enriquecimento.json", {}) or {}
    sites = est.get("sites", {})
    for v in sites.values():
        if v.get("status") == "bloqueado" and "não resolveu o host" in str(v.get("evidencia")):
            v.update(status="dominio_inexistente", evidencia="o domínio não resolve (DNS) — site provavelmente desativado")
    alvos = escolher_alvos(lugares, sites, agora, en["intervalo_dias"], maximo or en["max_sites_por_execucao"])
    cli = cliente or cliente_padrao()
    obs = {(o["ref"], o["campo"], o["fonte"]): o for o in arquivos.ler(dados, "observacoes.json.gz", [])}
    mud = est.get("mudancas", [])
    c = {"visitados": 0, "oficiais": 0, "nao_confirmados": 0, "agregadores": 0, "bloqueados_robots": 0, "erros": 0, "campos_extraidos": 0, "mudancas": 0}
    for l in alvos:
        ref = f"{l['fonte']}:{l['fonte_id']}"
        url = l["site"].strip()
        ant = sites.get(ref) or {}
        reg = {"url": url, "verificado_em": iso, "nome": l["nome"]}
        if agregador(url):
            reg.update(status="agregador", evidencia=f"{dominio(url)} não é site próprio")
            c["agregadores"] += 1
            sites[ref] = reg
            continue
        try:
            r = cli.get(url)
            c["visitados"] += 1
            if r.status_code != 200 or "html" not in r.headers.get("content-type", "html"):
                reg.update(status="indisponivel", evidencia=f"HTTP {r.status_code}")
                c["erros"] += 1
            else:
                a = analisar(l, str(r.request.url) if r.request else url, r.text)
                reg.update(status=a["status"], evidencia=a["evidencia"], campos=a["campos"], redes=a["redes"], videos=a["videos"], titulo=a["titulo"], assinatura=a["assinatura"])
                if a["status"] == "oficial":
                    c["oficiais"] += 1
                    c["campos_extraidos"] += len(a["campos"])
                    for campo, v in a["campos"].items():
                        obs[(ref, campo, "sites")] = {"ref": ref, "campo": campo, "valor_original": v, "fonte": "sites", "url_fonte": url, "coletado_em": iso,
                                                      "metodo": "jsonld_site_oficial", "confianca": 0.9, "status": "verificado"}
                    if ant.get("assinatura") and ant["assinatura"] != a["assinatura"]:
                        c["mudancas"] += 1
                        antes = ant.get("campos") or {}
                        mud.append({"quando": iso, "ref": ref, "nome": l["nome"], "url": url,
                                    "campos": {k: {"antes": antes.get(k), "depois": a["campos"].get(k)} for k in sorted(set(antes) | set(a["campos"])) if antes.get(k) != a["campos"].get(k)}})
                else:
                    c["nao_confirmados"] += 1
        except Bloqueado as exc:
            if "não resolveu o host" in str(exc):           # domínio não existe mais: sinal útil de que o site saiu do ar
                reg.update(status="dominio_inexistente", evidencia="o domínio não resolve (DNS) — site provavelmente desativado")
                c["dominios_inexistentes"] = c.get("dominios_inexistentes", 0) + 1
            else:
                reg.update(status="bloqueado", evidencia=str(exc)[:120])
                c["bloqueados_robots"] += "robots" in str(exc)
                c["erros"] += "robots" not in str(exc)
        except (httpx.HTTPError, OSError, UnicodeDecodeError) as exc:
            reg.update(status="erro", evidencia=type(exc).__name__)
            c["erros"] += 1
        sites[ref] = reg
    if alvos:
        arquivos.gravar(dados, "observacoes.json.gz", sorted(obs.values(), key=lambda o: (o["ref"], o["campo"], o["fonte"])), gz=True)
    tot = {"sites_conhecidos": sum(1 for l in lugares if (l.get("site") or "").strip()), "verificados": len(sites),
           "oficiais": sum(1 for s in sites.values() if s.get("status") == "oficial"), "nao_confirmados": sum(1 for s in sites.values() if s.get("status") == "nao_confirmado"),
           "agregadores": sum(1 for s in sites.values() if s.get("status") == "agregador"),
           "dominios_inexistentes": sum(1 for s in sites.values() if s.get("status") == "dominio_inexistente")}
    arquivos.gravar(dados, "enriquecimento.json", {"gerado_em": iso, "resumo": tot | {"ultima_execucao": c}, "sites": sites, "mudancas": mud[-1000:]})
    estado = arquivos.ler(dados, "fontes_estado.json", {})
    st = "ok" if c["erros"] <= max(1, len(alvos) // 3) else "parcial" if c["oficiais"] else "falha"
    fontes.registrar_execucao(estado, "sites_oficiais", iso, datetime.now(timezone.utc).isoformat(timespec="seconds"), st if alvos else "ok",
                              len(alvos), c["oficiais"], c["campos_extraidos"], c["nao_confirmados"] + c["agregadores"], c["erros"], f"{len(alvos)} sites na fila desta execução")
    arquivos.gravar(dados, "fontes_estado.json", estado)
    log.registrar("enriquecimento", "execução", **c)
    return {"alvos": len(alvos), **c, "total": tot}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default="data")
    ap.add_argument("--max", type=int)
    a = ap.parse_args(argv)
    from bots.status import bot
    with bot("enriquecimento") as rep:
        rep.progresso(0, 1, atual="Visitando sites oficiais (robots.txt respeitado)")
        r = executar(a.dados, maximo=a.max, desligadas=fontes.desligadas())
        rep.contar(captados=r["visitados"], novos=r["oficiais"], falhas=r["erros"])
        rep.total_no_sistema(sites_oficiais=r["total"]["oficiais"], sites_verificados=r["total"]["verificados"])
        print(r)
    log.gravar(a.dados)
    return 0


if __name__ == "__main__":
    sys.exit(main())
