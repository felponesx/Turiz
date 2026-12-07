#!/usr/bin/env python3
"""Inteligência social SÓ por canais oficiais e públicos. Nada de raspagem de redes, login falso, contorno de bloqueio ou de limite.

- links_publicados (funciona sem chave): perfis que o PRÓPRIO estabelecimento publicou no site oficial ou no OSM.
- youtube_data (precisa de YOUTUBE_API_KEY): vídeos públicos recentes sobre gastronomia em SP; liga o vídeo ao lugar citado no título.
- instagram_graph (precisa de INSTAGRAM_GRAPH_TOKEN + INSTAGRAM_IG_USER_ID, de app aprovado pela Meta): business_discovery de contas
  profissionais já ligadas a um lugar (seguidores, nº de publicações, data da última publicação).
- facebook_pages, tiktok_research, provedor licenciado: dependem de aprovação/contrato; ficam "aguardando autorização".

  python -m omnidata.social"""
import argparse
import os
import sys
from datetime import datetime, timedelta, timezone

import httpx

from . import arquivos, config, fontes, log
from .rede import Bloqueado, cliente_padrao

GRAPH = "https://graph.facebook.com/v27.0"
YT = "https://www.googleapis.com/youtube/v3/search"


def links_publicados(dados, lugares, fusoes) -> list[dict]:
    refs = {}
    for r in arquivos.ler_dados(dados, "redes_sociais", []) or []:
        if r.get("status") == "rejeitado":
            continue
        ref = f"{r['lugar_fonte']}:{r['lugar_fonte_id']}"
        refs[(fusoes.get(ref, ref), r["rede"], (r.get("usuario") or "").lower())] = {"ref": fusoes.get(ref, ref), "rede": r["rede"], "usuario": r.get("usuario", ""),
                                                                                   "url": r["url"], "origem": "site_oficial" if r.get("origem") == "site" else r.get("origem", ""),
                                                                                   "status": r.get("status", "provavel")}
    for l in lugares:
        ex = l.get("extra") or {}
        ref = f"{l['fonte']}:{l['fonte_id']}"
        for chave, rede in (("contact:instagram", "instagram"), ("contact:facebook", "facebook"), ("contact:tiktok", "tiktok"), ("contact:youtube", "youtube")):
            v = str(ex.get(chave) or "").strip()
            if not v:
                continue
            u = v.rstrip("/").rsplit("/", 1)[-1].lstrip("@") if "/" in v else v.lstrip("@")
            url = v if v.startswith("http") else {"instagram": f"https://www.instagram.com/{u}/", "facebook": f"https://www.facebook.com/{u}",
                                                  "tiktok": f"https://www.tiktok.com/@{u}", "youtube": f"https://www.youtube.com/@{u}"}[rede]
            refs.setdefault((fusoes.get(ref, ref), rede, u.lower()), {"ref": fusoes.get(ref, ref), "rede": rede, "usuario": u, "url": url, "origem": "osm", "status": "provavel"})
    for ref, s in ((arquivos.ler(dados, "enriquecimento.json", {}) or {}).get("sites") or {}).items():
        if s.get("status") != "oficial":
            continue
        for r in s.get("redes") or []:
            k = (fusoes.get(ref, ref), r["rede"], r["usuario"].lower())
            refs[k] = {"ref": k[0], "rede": r["rede"], "usuario": r["usuario"], "url": r["url"], "origem": "site_oficial", "status": "confirmado"}
    for ref, s in ((arquivos.ler(dados, "sites_descobertos.json", {}) or {}).get("lugares") or {}).items():
        if s.get("status") not in ("oficial", "rede"):
            continue
        for r in s.get("redes") or []:                     # site achado pela busca própria: da unidade (oficial) ou da rede
            k = (fusoes.get(ref, ref), r["rede"], r["usuario"].lower())
            refs.setdefault(k, {"ref": k[0], "rede": r["rede"], "usuario": r["usuario"], "url": r["url"], "origem": "site_descoberto" if s["status"] == "oficial" else "site_da_rede",
                                "status": "confirmado" if s["status"] == "oficial" else "provavel"})
    wd = arquivos.ler(dados, "wikidata.json", {}) or {}
    itens = {i["qid"]: i for i in wd.get("itens") or []}
    for qid, ref in (wd.get("casados") or {}).items():
        for rede, r in ((itens.get(qid) or {}).get("redes") or {}).items():
            k = (fusoes.get(ref, ref), rede, r["usuario"].lower())
            refs.setdefault(k, {"ref": k[0], "rede": rede, "usuario": r["usuario"], "url": r["url"], "origem": "wikidata", "status": "provavel"})
    return sorted(refs.values(), key=lambda x: (x["ref"], x["rede"], x["usuario"].lower()))


def youtube(cli, chave, termos, max_buscas, agora, indice) -> tuple[list[dict], int]:
    depois = (agora - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    videos, erros = [], 0
    for q in termos[:max_buscas]:
        try:
            r = cli.get_api(YT, params={"part": "snippet", "q": q, "type": "video", "regionCode": "BR", "relevanceLanguage": "pt", "publishedAfter": depois,
                                        "maxResults": 25, "key": chave}, dominios=["googleapis.com"])
        except (httpx.HTTPError, Bloqueado) as exc:
            erros += 1
            log.registrar("social", "youtube falhou", "aviso", erro=type(exc).__name__)
            continue
        if r.status_code != 200:
            erros += 1
            log.registrar("social", "youtube recusou", "aviso", http=r.status_code)
            if r.status_code in (400, 403):
                break
            continue
        for it in r.json().get("items") or []:
            sn, vid = it.get("snippet") or {}, (it.get("id") or {}).get("videoId")
            if not vid or any(v["id"] == vid for v in videos):      # o mesmo vídeo achado em duas buscas conta uma vez
                continue
            achados = [a for a in indice.achar(f"{sn.get('title', '')}. {sn.get('description', '')}") if not a["ambiguo"]]
            videos.append({"id": vid, "titulo": sn.get("title", "")[:200], "canal": sn.get("channelTitle", "")[:100], "data": sn.get("publishedAt"), "busca": q,
                           "link": f"https://www.youtube.com/watch?v={vid}", "lugares": [{"ref": a["refs"][0], "nome": indice.nome.get(a["refs"][0], "")} for a in achados][:5]})
    return videos, erros


def instagram(cli, token, ig_id, perfis, maximo) -> tuple[dict, int, str]:
    out, erros, aviso = {}, 0, ""
    for p in perfis[:maximo]:
        campos = f"business_discovery.username({p['usuario']}){{followers_count,media_count,media.limit(1){{timestamp}}}}"
        try:
            r = cli.get_api(f"{GRAPH}/{ig_id}", params={"fields": campos, "access_token": token}, dominios=["graph.facebook.com"])
        except (httpx.HTTPError, Bloqueado) as exc:
            erros += 1
            log.registrar("social", "instagram falhou", "aviso", erro=type(exc).__name__)
            continue
        if r.status_code != 200:
            erros += 1
            cod = ((r.json() if r.headers.get("content-type", "").startswith("application/json") else {}).get("error") or {}).get("code")
            if cod in (10, 190, 200):          # permissão/token: para tudo e avisa (não insiste)
                aviso = "a Meta recusou o token/permissão (código %s)" % cod
                break
            continue
        bd = r.json().get("business_discovery") or {}
        ult = (((bd.get("media") or {}).get("data") or [{}])[0]).get("timestamp")
        out[p["ref"]] = {"usuario": p["usuario"], "seguidores": bd.get("followers_count"), "publicacoes": bd.get("media_count"), "ultima_publicacao": ult}
    return out, erros, aviso


def executar(dados="data", cliente=None, agora=None, env=os.environ, desligadas: set | None = None) -> dict:
    """`desligadas`: fontes desligadas no painel (links_publicados, youtube_data, instagram_graph) não são consultadas."""
    desligadas = desligadas or set()
    cfg = config.carregar()
    sc = cfg["social"]
    agora = agora or datetime.now(timezone.utc)
    iso = agora.isoformat(timespec="seconds")
    lugares = arquivos.ler_dados(dados, "lugares", [])
    fusoes = (arquivos.ler(dados, "fusoes.json", {}) or {}).get("fusoes", {})
    estado = arquivos.ler(dados, "fontes_estado.json", {})
    ant = arquivos.ler(dados, "social.json", {}) or {}
    if "links_publicados" in desligadas:
        refs = ant.get("referencias") or []        # mantém o que já existia, sem atualizar
    else:
        refs = links_publicados(dados, lugares, fusoes)
        fontes.registrar_execucao(estado, "links_publicados", iso, iso, "ok", len(refs), max(0, len(refs) - len(ant.get("referencias") or [])), 0, 0, 0, "perfis publicados pelos próprios lugares")
    res = {"links_publicados": len(refs)}
    videos = ant.get("videos") or []
    ig = ant.get("instagram") or {}
    cli = None
    if "youtube_data" in desligadas:
        res["youtube"] = "desligada no painel"
    elif str(env.get("YOUTUBE_API_KEY", "")).strip():
        from .editorial import Indice
        cli = cliente or cliente_padrao()
        novos, erros = youtube(cli, env["YOUTUBE_API_KEY"], sc.get("termos_youtube") or [], sc["max_buscas_youtube"], agora, Indice(lugares, fusoes))
        vistos = {v["id"] for v in videos}
        add = [v for v in novos if v["id"] not in vistos]
        videos = (videos + add)[-2000:]
        fontes.registrar_execucao(estado, "youtube_data", iso, datetime.now(timezone.utc).isoformat(timespec="seconds"), "falha" if erros and not novos else "parcial" if erros else "ok",
                                  len(novos), len(add), 0, 0, erros, f"{min(len(sc.get('termos_youtube') or []), sc['max_buscas_youtube'])} buscas (≈{100 * sc['max_buscas_youtube']} unidades de cota)")
        res["youtube_videos_novos"] = len(add)
    else:
        res["youtube"] = "aguardando YOUTUBE_API_KEY"
    if "instagram_graph" in desligadas:
        res["instagram"] = "desligada no painel"
    elif str(env.get("INSTAGRAM_GRAPH_TOKEN", "")).strip() and str(env.get("INSTAGRAM_IG_USER_ID", "")).strip():
        cli = cli or cliente or cliente_padrao()
        perfis = sorted([r for r in refs if r["rede"] == "instagram"], key=lambda r: (r["ref"] in ig, (ig.get(r["ref"]) or {}).get("verificado_em", "")))
        novos, erros, aviso = instagram(cli, env["INSTAGRAM_GRAPH_TOKEN"], env["INSTAGRAM_IG_USER_ID"], perfis, sc.get("max_perfis_instagram", 25))
        for k, v in novos.items():
            ig[k] = v | {"verificado_em": iso}
        st = "aguardando" if aviso else "falha" if erros and not novos else "parcial" if erros else "ok"
        fontes.registrar_execucao(estado, "instagram_graph", iso, datetime.now(timezone.utc).isoformat(timespec="seconds"), st, len(novos), len(novos), 0, 0, erros, aviso)
        res["instagram_perfis"] = len(novos)
    else:
        res["instagram"] = "aguardando autorização da Meta (token e ID da conta)"
    por_rede = {}
    for r in refs:
        por_rede[r["rede"]] = por_rede.get(r["rede"], 0) + 1
    arquivos.gravar(dados, "social.json", {"gerado_em": iso, "resumo": {"referencias": len(refs), "por_rede": por_rede, "videos": len(videos), "instagram_perfis": len(ig)},
                                           "referencias": refs, "videos": videos, "instagram": ig})
    arquivos.gravar(dados, "fontes_estado.json", estado)
    log.registrar("social", "execução", **{k: v for k, v in res.items() if isinstance(v, int)})
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default="data")
    a = ap.parse_args(argv)
    from bots.status import bot
    with bot("social") as rep:
        rep.progresso(0, 1, atual="Perfis publicados + APIs oficiais configuradas")
        r = executar(a.dados, desligadas=fontes.desligadas())
        rep.contar(captados=r["links_publicados"], novos=r.get("youtube_videos_novos", 0) + r.get("instagram_perfis", 0))
        for k in ("youtube", "instagram"):
            if k in r:
                rep.aviso(r[k])
        print(r)
    log.gravar(a.dados)
    return 0


if __name__ == "__main__":
    sys.exit(main())
