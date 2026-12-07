#!/usr/bin/env python3
"""Inteligência social SÓ por canais oficiais e públicos. Nada de raspagem de redes, login falso, contorno de bloqueio ou de limite.

- links_publicados (funciona sem chave): perfis que o PRÓPRIO estabelecimento publicou no site oficial ou no OSM.
- youtube_oembed (SEM chave): vídeos do YouTube que o próprio lugar publicou no site oficial ou que a imprensa embutiu numa matéria sobre
  o lugar; título, canal e miniatura vêm do oEmbed público do YouTube (permitido pelo robots.txt). Não busca nem varre o YouTube.
- youtube_data (opcional, precisa de YOUTUBE_API_KEY): busca de vídeos recentes; liga o vídeo ao lugar citado no título.
- instagram_graph (precisa de INSTAGRAM_GRAPH_TOKEN + INSTAGRAM_IG_USER_ID, de app aprovado pela Meta): business_discovery de contas
  profissionais já ligadas a um lugar (seguidores, nº de publicações, data da última publicação).
- facebook_pages, tiktok_research, provedor licenciado: dependem de aprovação/contrato; ficam "aguardando autorização".

  python -m omnidata.social"""
import argparse
import os
import sys
from datetime import datetime, timedelta, timezone

import httpx

from revisao.texto import PALAVRAS_GENERICAS, nome_chave

from . import arquivos, config, fontes, log
from .rede import Bloqueado, cliente_padrao

GRAPH = "https://graph.facebook.com/v27.0"
YT = "https://www.googleapis.com/youtube/v3/search"
OEMBED = "https://www.youtube.com/oembed"
ORIGENS_SITE = ("site_oficial", "site_descoberto", "site_da_rede")   # matéria com 1 lugar já entra só como "provável"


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


def videos_publicados(dados, fusoes) -> dict[str, dict]:
    """{id_do_vídeo: {"lugares": {ref: {...}}, "fontes": [...], "data": ...}} — só vídeos que alguém PUBLICOU ligado ao lugar:
    o site oficial do lugar (confirmado), o site da rede (provável) ou uma matéria que cita UM único lugar da base (provável)."""
    out: dict[str, dict] = {}

    def add(vid, ref, origem, status, fonte_url, data=None):
        v = out.setdefault(vid, {"lugares": {}, "fontes": [], "data": None})
        if ref:
            ref = fusoes.get(ref, ref)
            atual = v["lugares"].get(ref)
            if not atual or (atual["status"] != "confirmado" and status == "confirmado"):
                v["lugares"][ref] = {"ref": ref, "origem": origem, "status": status, "fonte_url": fonte_url}
        if fonte_url not in v["fontes"]:
            v["fontes"].append(fonte_url)
        if data and (not v["data"] or data < v["data"]):
            v["data"] = data

    for ref, s in ((arquivos.ler(dados, "enriquecimento.json", {}) or {}).get("sites") or {}).items():
        if s.get("status") == "oficial":
            for vid in s.get("videos") or []:
                add(vid, ref, "site_oficial", "confirmado", s.get("url") or "")
    for ref, s in ((arquivos.ler(dados, "sites_descobertos.json", {}) or {}).get("lugares") or {}).items():
        if s.get("status") in ("oficial", "rede"):
            for vid in s.get("videos") or []:
                add(vid, ref, "site_descoberto" if s["status"] == "oficial" else "site_da_rede", "confirmado" if s["status"] == "oficial" else "provavel", s.get("url") or "")
    por_link: dict[str, list[dict]] = {}
    for m in arquivos.ler(dados, "mencoes.json.gz", []) or []:
        if m.get("videos"):
            por_link.setdefault(m["link"], []).append(m)
    for link, ms in por_link.items():
        refs = {m["ref"] for m in ms}
        for vid in ms[0]["videos"]:
            # matéria que cita vários lugares: não dá para saber de qual é o vídeo -> guarda o vídeo sem ligar a lugar (o título ainda pode ligar)
            add(vid, ms[0]["ref"] if len(refs) == 1 else None, f"imprensa:{ms[0].get('fonte', '')}", "provavel", link, (ms[0].get("data") or "")[:10] or None)
    for n in (arquivos.ler(dados, "noticias.json", {}) or {}).get("itens") or []:
        for vid in n.get("videos") or []:
            lugs = n.get("lugares") or []
            add(vid, lugs[0]["ref"] if len(lugs) == 1 else None, f"imprensa:{n.get('veiculo', '')}", "provavel", n["link"], (n.get("data") or "")[:10] or None)
    return out


def oembed(cli, vid) -> tuple[str, dict]:
    """-> (situação, dados). Situação: ok | indisponivel (removido/privado/não incorporável) | erro (rede; tenta de novo depois)."""
    try:
        r = cli.get(f"{OEMBED}?format=json&url=https://www.youtube.com/watch?v={vid}", dominios=["youtube.com"])
    except Bloqueado as exc:
        return "erro", {"motivo": str(exc)[:80]}
    except (httpx.HTTPError, OSError, ValueError) as exc:
        return "erro", {"motivo": type(exc).__name__}
    if r.status_code in (400, 401, 403, 404):
        return "indisponivel", {"motivo": f"HTTP {r.status_code}"}
    if r.status_code != 200:
        return "erro", {"motivo": f"HTTP {r.status_code}"}
    try:
        j = r.json()
    except ValueError:
        return "erro", {"motivo": "resposta não é JSON"}
    # conteúdo externo: só texto curto, nunca interpretado como instrução
    return "ok", {"titulo": str(j.get("title") or "")[:200], "canal": str(j.get("author_name") or "")[:100],
                  "canal_url": str(j.get("author_url") or "")[:200] if str(j.get("author_url") or "").startswith("https://www.youtube.com/") else "",
                  "miniatura": str(j.get("thumbnail_url") or "")[:200] if str(j.get("thumbnail_url") or "").startswith("https://i.ytimg.com/") else ""}


def youtube_sem_chave(cli, dados, videos_ant: list[dict], lugares, fusoes, agora, maximo=250, reverificar_dias=90) -> tuple[list[dict], dict]:
    """Junta os vídeos publicados (site oficial, site da rede, imprensa), completa título/canal pelo oEmbed e liga também os lugares
    citados no TÍTULO do vídeo. Vídeos removidos ficam marcados (não apagados). Vídeos vindos da busca com chave são preservados."""
    from .editorial import Indice
    iso = agora.isoformat(timespec="seconds")
    pub = videos_publicados(dados, fusoes)
    por_id = {v["id"]: dict(v) for v in videos_ant}
    lim = (agora - timedelta(days=reverificar_dias)).isoformat()
    fila = [vid for vid in pub if vid not in por_id or (por_id[vid].get("metodo") == "oembed" and (por_id[vid].get("verificado_em") or "") < lim)]
    fila.sort(key=lambda vid: (vid in por_id, -sum(1 for x in pub[vid]["lugares"].values() if x["status"] == "confirmado"), vid))
    c = {"publicados": len(pub), "consultados": 0, "novos": 0, "indisponiveis": 0, "erros": 0, "ligados_pelo_titulo": 0}
    idx = Indice(lugares, fusoes)
    for vid in fila[:maximo]:
        sit, d = oembed(cli, vid)
        c["consultados"] += 1
        if sit == "erro":
            c["erros"] += 1
            continue
        reg = por_id.get(vid) or {"id": vid, "link": f"https://www.youtube.com/watch?v={vid}", "metodo": "oembed", "descoberto_em": iso}
        reg["verificado_em"] = iso
        if sit == "indisponivel":
            c["indisponiveis"] += 1
            reg["situacao"] = "indisponivel"
            reg["motivo"] = d["motivo"]
            if vid in por_id:
                por_id[vid] = reg
            continue                                # vídeo que nunca abriu não entra; o que saiu do ar fica marcado
        if vid not in por_id:
            c["novos"] += 1
        reg.update(d, situacao="ok")
        por_id[vid] = reg
    nomes = {f"{l['fonte']}:{l['fonte_id']}": l["nome"] for l in lugares}
    for vid, reg in por_id.items():
        if reg.get("metodo") != "oembed" or reg.get("situacao") != "ok":
            continue
        p = pub.get(vid) or {"lugares": {}, "fontes": reg.get("fontes", []), "data": reg.get("data")}
        lig = dict(p["lugares"])
        for a in idx.achar(reg.get("titulo", "")):
            if not a["ambiguo"] and a["refs"][0] not in lig:
                lig[a["refs"][0]] = {"ref": a["refs"][0], "origem": "titulo_do_video", "status": "provavel", "fonte_url": reg["link"]}
                c["ligados_pelo_titulo"] += 1
        sobre = nome_chave(f"{reg.get('titulo', '')} {reg.get('canal', '')}")
        for ref, x in list(lig.items()):
            # vídeo que o site só EXIBE (playlist, vídeo de terceiros) não é "sobre" o lugar: exige o nome no título ou no canal
            toks = [t for t in nome_chave(nomes.get(ref, idx.nome.get(ref, ""))).split() if len(t) >= 4 and t not in PALAVRAS_GENERICAS]
            if x["origem"] in ORIGENS_SITE and not any(f" {t} " in f" {sobre} " for t in toks):
                lig[ref] = dict(x, status="exibido", relacao="exibido no site; o vídeo não traz o nome do lugar no título nem no canal")
                c["so_exibidos"] = c.get("so_exibidos", 0) + 1
        ordem = {"confirmado": 0, "provavel": 1, "exibido": 2}
        reg["lugares"] = [x | {"nome": nomes.get(x["ref"], idx.nome.get(x["ref"], ""))} for x in sorted(lig.values(), key=lambda x: (ordem.get(x["status"], 3), x["ref"]))][:5]
        reg["fontes"] = p["fontes"][:5]
        reg["data"] = p.get("data") or reg.get("data")
    return sorted(por_id.values(), key=lambda v: (v.get("descoberto_em") or v.get("data") or "", v["id"])), c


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
    if "youtube_oembed" in desligadas:
        res["youtube_sem_chave"] = "desligada no painel"
    else:
        cli = cliente or cliente_padrao()
        t0 = datetime.now(timezone.utc).isoformat(timespec="seconds")
        videos, cy = youtube_sem_chave(cli, dados, videos, lugares, fusoes, agora, sc.get("max_videos_oembed", 250), sc.get("reverificar_videos_dias", 90))
        st = "falha" if cy["erros"] and cy["erros"] == cy["consultados"] else "parcial" if cy["erros"] else "ok"
        fontes.registrar_execucao(estado, "youtube_oembed", t0, datetime.now(timezone.utc).isoformat(timespec="seconds"), st, cy["consultados"], cy["novos"], 0,
                                  cy["indisponiveis"], cy["erros"], f"{cy['publicados']} vídeos publicados por sites e imprensa; {cy['ligados_pelo_titulo']} ligações pelo título")
        res["youtube_sem_chave_novos"] = cy["novos"]
        res["youtube_sem_chave"] = cy
    if "youtube_data" in desligadas:
        res["youtube"] = "desligada no painel"
    elif str(env.get("YOUTUBE_API_KEY", "")).strip():
        from .editorial import Indice
        cli = cli or cliente or cliente_padrao()
        novos, erros = youtube(cli, env["YOUTUBE_API_KEY"], sc.get("termos_youtube") or [], sc["max_buscas_youtube"], agora, Indice(lugares, fusoes))
        vistos = {v["id"] for v in videos}
        add = [v for v in novos if v["id"] not in vistos]
        videos = (videos + add)[-2000:]
        fontes.registrar_execucao(estado, "youtube_data", iso, datetime.now(timezone.utc).isoformat(timespec="seconds"), "falha" if erros and not novos else "parcial" if erros else "ok",
                                  len(novos), len(add), 0, 0, erros, f"{min(len(sc.get('termos_youtube') or []), sc['max_buscas_youtube'])} buscas (≈{100 * sc['max_buscas_youtube']} unidades de cota)")
        res["youtube_videos_novos"] = len(add)
    else:
        res["youtube"] = "busca com chave não configurada (opcional): vídeos vêm da coleta sem chave"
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
    ativos = [v for v in videos if v.get("situacao", "ok") == "ok"]
    arquivos.gravar(dados, "social.json", {"gerado_em": iso, "resumo": {"referencias": len(refs), "por_rede": por_rede, "videos": len(ativos),
                                                                        "videos_com_lugar": sum(1 for v in ativos if any(x.get("status") in ("confirmado", "provavel") for x in v.get("lugares") or [])),
                                                                        "videos_indisponiveis": len(videos) - len(ativos), "instagram_perfis": len(ig)},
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
        rep.progresso(0, 1, atual="Perfis publicados, vídeos publicados por sites e imprensa (oEmbed) e APIs oficiais configuradas")
        r = executar(a.dados, desligadas=fontes.desligadas())
        rep.contar(captados=r["links_publicados"], novos=r.get("youtube_sem_chave_novos", 0) + r.get("youtube_videos_novos", 0) + r.get("instagram_perfis", 0))
        cy = r.get("youtube_sem_chave")
        if isinstance(cy, dict) and cy.get("erros"):
            rep.aviso(f"oEmbed do YouTube: {cy['erros']} de {cy['consultados']} consultas falharam (tenta de novo na próxima)")
        if "instagram" in r:
            rep.aviso(r["instagram"])
        print(r)
    log.gravar(a.dados)
    return 0


if __name__ == "__main__":
    sys.exit(main())
