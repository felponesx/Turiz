#!/usr/bin/env python3
"""Inteligência editorial e notícias a partir de feeds RSS/Atom PÚBLICOS.

Guardamos só: veículo, título, link, data e um trecho curto (até 200 caracteres) com atribuição. Nunca o artigo, nunca fotos.
Não inventamos notas: os indicadores são contagens (quantas menções, de quantos veículos, quão recentes, quantos prêmios).

  python -m omnidata.editorial --sondar         # confere os feeds candidatos e grava omnidata/feeds_verificados.yml
  python -m omnidata.editorial --coletar        # lê os feeds verificados (editorial + notícias)"""
import argparse
import hashlib
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx
import yaml

from revisao.dedup import franquias
from revisao.texto import PALAVRAS_GENERICAS, nome_chave, normalizar_nome

from . import arquivos, config, feeds, fontes, log
from .ia import escolher
from .ia.regras import PALAVRAS_GASTRO
from .rede import Bloqueado, cliente_padrao

_RAIZ = os.path.dirname(__file__)
CANDIDATOS = os.path.join(_RAIZ, "feeds_candidatos.yml")
VERIFICADOS = os.path.join(_RAIZ, "feeds_verificados.yml")
MAX_MENCOES = 6000
MAX_NOTICIAS = 1500
# palavras que viram nome de lugar com frequência mas são comuns demais em texto corrido
COMUNS = {"sao paulo", "brasil", "centro", "paulista", "jardins", "pinheiros", "liberdade", "vila madalena", "mercado", "cozinha", "casa", "bistro", "boteco",
          "cantina", "emporio", "padaria", "lanches", "pastel", "sushi", "pizza", "burger", "churrascaria", "feijoada", "brunch"}


def _dominio(url):
    """Domínio-base do feed (ex.: feeds.folha.uol.com.br -> uol.com.br não; fica folha.uol.com.br). Redirecionamentos só dentro dele."""
    h = (urlparse(url).hostname or "").lower()
    partes = h.split(".")
    n = 3 if h.endswith((".com.br", ".gov.br", ".org.br", ".net.br")) else 2
    if h.endswith(".uol.com.br"):
        n = 4
    return ".".join(partes[-n:])


def sondar(cliente=None, candidatos=CANDIDATOS, saida=VERIFICADOS, agora=None) -> dict:
    """Testa cada feed candidato: robots.txt, HTTP 200, XML válido, ao menos 1 item. Só os aprovados são gravados."""
    cli = cliente or cliente_padrao()
    agora = agora or datetime.now(timezone.utc)
    cand = yaml.safe_load(open(candidatos, encoding="utf-8"))
    relatorio, ok = [], {"editorial": [], "noticias": []}
    for tipo in ("editorial", "noticias"):
        for c in cand.get(tipo) or []:
            st = {"tipo": tipo, "veiculo": c["veiculo"], "url": c["url"]}
            try:
                r = cli.get(c["url"], dominios=[_dominio(c["url"])])
                if r.status_code != 200:
                    st["resultado"] = f"http_{r.status_code}"
                else:
                    itens = feeds.ler(r.content)
                    st["itens"] = len(itens)
                    st["resultado"] = "ok" if itens else "sem_itens"
                    if itens:
                        ok[tipo].append({"veiculo": c["veiculo"], "url": c["url"], "filtrar": bool(c.get("filtrar")), "verificado_em": agora.date().isoformat(), "itens_na_sondagem": len(itens)})
            except Bloqueado as exc:
                st["resultado"] = "bloqueado: " + str(exc)[:80]
            except (httpx.HTTPError, OSError) as exc:
                st["resultado"] = "erro_rede: " + type(exc).__name__
            except Exception as exc:  # noqa: BLE001 - XML inválido etc.
                st["resultado"] = "formato_invalido: " + type(exc).__name__
            relatorio.append(st)
            log.registrar("editorial", "sondagem", veiculo=c["veiculo"], resultado=st["resultado"])
    recusados = [{"tipo": x["tipo"], "veiculo": x["veiculo"], "url": x["url"], "motivo": x["resultado"]} for x in relatorio if x["resultado"] != "ok"]
    with open(saida, "w", encoding="utf-8") as f:
        f.write("# Gerado por `python -m omnidata.editorial --sondar`. Só feeds que responderam com itens válidos e permitidos pelo robots.txt.\n"
                "# `recusados` fica só para consulta (com o motivo); a coleta usa apenas as listas editorial e noticias.\n")
        yaml.safe_dump(ok | {"recusados": recusados}, f, allow_unicode=True, sort_keys=False)
    return {"verificado_em": agora.isoformat(timespec="seconds"), "aprovados": {k: len(v) for k, v in ok.items()}, "candidatos": relatorio}


class Indice:
    """Índice de nomes de estabelecimentos para achar menções em títulos/resumos. Só nomes distintivos:
    mínimo de letras, sem palavras genéricas sozinhas, e nomes de rede/franquia ficam marcados como ambíguos."""

    def __init__(self, lugares, fusoes: dict, min_letras=8, lugares_geograficos=()):
        rede = franquias(lugares)
        geo = {normalizar_nome(g) for g in lugares_geograficos if g}
        geo_palavras = {p for g in geo for p in g.split() if len(p) > 3}
        self.por_chave = defaultdict(set)
        self.nome = {}
        for l in lugares:
            k = nome_chave(l.get("nome"))
            if (len(k.replace(" ", "")) < min_letras or k in COMUNS or k in geo or (" " not in k and k in geo_palavras)
                    or all(p in PALAVRAS_GENERICAS for p in k.split())):
                continue
            ref = f"{l['fonte']}:{l['fonte_id']}"
            ref = fusoes.get(ref, ref)
            self.por_chave[k].add(ref)
            self.nome.setdefault(ref, l["nome"])
        self.rede = rede
        self.max_n = max((len(k.split()) for k in self.por_chave), default=1)

    def achar(self, texto: str) -> list[dict]:
        t = normalizar_nome(texto).split()
        achados, usados = [], set()
        for n in range(min(self.max_n, 6), 0, -1):
            for i in range(len(t) - n + 1):
                if any(j in usados for j in range(i, i + n)):
                    continue
                k = " ".join(t[i:i + n])
                refs = self.por_chave.get(k)
                if not refs:
                    continue
                usados.update(range(i, i + n))
                ambiguo = len(refs) > 1 or k in self.rede
                achados.append({"chave": k, "refs": sorted(refs)[:5], "ambiguo": ambiguo})
        return achados


def _trecho(item, limite):
    return feeds.texto_limpo(item.get("resumo") or "", limite)


def _id(*partes):
    return hashlib.sha1("|".join(partes).encode(), usedforsecurity=False).hexdigest()[:14]


def coletar(dados="data", cliente=None, agora=None, ia=None, verificados=VERIFICADOS, desligadas: set | None = None) -> dict:
    """`desligadas`: ids de fonte desligados no painel (editorial e/ou noticias são pulados, sem registrar execução)."""
    desligadas = desligadas or set()
    cfg = config.carregar()
    ed = cfg["editorial"]
    agora = agora or datetime.now(timezone.utc)
    iso = agora.isoformat(timespec="seconds")
    ver = yaml.safe_load(open(verificados, encoding="utf-8")) if os.path.exists(verificados) else {}
    ver = ver or {}
    estado = arquivos.ler(dados, "fontes_estado.json", {})
    if not (ver.get("editorial") or ver.get("noticias")):
        for f in ("editorial", "noticias"):
            fontes.registrar_execucao(estado, f, iso, iso, "aguardando", mensagem="nenhum feed verificado ainda (rode a sondagem)")
        arquivos.gravar(dados, "fontes_estado.json", estado)
        return {"editorial": 0, "noticias": 0, "aviso": "sem feeds verificados"}
    cli = cliente or cliente_padrao()
    lugares = arquivos.ler_dados(dados, "lugares", [])
    fusoes = (arquivos.ler(dados, "fusoes.json", {}) or {}).get("fusoes", {})
    distritos = [x.get("name") for x in ((arquivos.ler_dados(dados, "coverage_neighborhoods", {}) or {}).get("distritos") or [])]
    idx = Indice(lugares, fusoes, ed.get("min_letras_nome", 8), distritos)
    prov = ia or escolher(os.getenv("TURIZ_IA_PROVEDOR") or cfg["ia"].get("provedor_padrao"), cfg=cfg["ia"])
    max_ia = int(cfg["ia"].get("max_chamadas_por_execucao", 40))
    chamadas = 0
    mencoes = {m["id"]: m for m in arquivos.ler(dados, "mencoes.json.gz", [])}
    noticias = {n["id"]: n for n in (arquivos.ler(dados, "noticias.json", {}) or {}).get("itens", [])}
    cont = {"editorial": {"feeds_ok": 0, "feeds_falha": 0, "itens": 0, "novos": 0}, "noticias": {"feeds_ok": 0, "feeds_falha": 0, "itens": 0, "novos": 0}}
    for tipo in ("editorial", "noticias"):
        if tipo in desligadas:
            log.registrar("editorial", f"fonte {tipo} desligada no painel: pulada")
            continue
        for fd in ver.get(tipo) or []:
            try:
                r = cli.get(fd["url"], dominios=[_dominio(fd["url"])])
                if r.status_code != 200:
                    raise httpx.HTTPStatusError(f"HTTP {r.status_code}", request=r.request, response=r)
                itens = feeds.ler(r.content)
                cont[tipo]["feeds_ok"] += 1
            except Exception as exc:  # noqa: BLE001 - um feed com problema não derruba os outros
                cont[tipo]["feeds_falha"] += 1
                log.registrar("editorial", "feed falhou", "aviso", veiculo=fd["veiculo"], erro=type(exc).__name__)
                continue
            for it in itens:
                texto = f"{it['titulo']}. {it['resumo']}"
                achados = idx.achar(texto)
                if fd.get("filtrar") and not PALAVRAS_GASTRO.search(normalizar_nome(texto)) and not any(not a["ambiguo"] for a in achados):
                    continue                    # feed geral: só entra o que é de gastronomia ou cita um lugar da base
                cont[tipo]["itens"] += 1
                if tipo == "noticias":
                    nid = _id(it["link"])
                    if nid in noticias:
                        continue
                    if chamadas < max_ia or prov.nome == "regras":
                        res = prov.extrair("classificar_noticia", texto)
                        chamadas += prov.nome != "regras"
                    else:
                        res = escolher("regras").extrair("classificar_noticia", texto)
                    if not res.valido:
                        res = escolher("regras").extrair("classificar_noticia", texto)
                    noticias[nid] = {"id": nid, "veiculo": fd["veiculo"], "titulo": it["titulo"][:250], "link": it["link"], "data": it["data"] or iso,
                                     "trecho": _trecho(it, ed.get("trecho_max", 200)), "tipo": res.dados["tipo"], "confianca": res.dados["confianca"],
                                     "classificado_por": f"{res.provedor}:{res.modelo}", "lugares": [{"ref": a["refs"][0], "nome": idx.nome.get(a["refs"][0], "")}
                                                                                                    for a in achados if not a["ambiguo"]][:5], "coletado_em": iso}
                    cont[tipo]["novos"] += 1
                else:
                    res = escolher("regras").extrair("extrair_mencao", texto)
                    for a in achados:
                        if a["ambiguo"]:
                            continue
                        ref = a["refs"][0]
                        mid = _id(it["link"], ref)
                        if mid in mencoes:
                            continue
                        mencoes[mid] = {"id": mid, "ref": ref, "nome_lugar": idx.nome.get(ref, ""), "fonte": fd["veiculo"], "link": it["link"], "titulo": it["titulo"][:250],
                                        "data": it["data"] or iso, "trecho": _trecho(it, ed.get("trecho_max", 200)), "tipo": res.dados["tipo"] if res.valido else "outro",
                                        "metodo": "nome_no_titulo_ou_resumo", "coletado_em": iso}
                        cont[tipo]["novos"] += 1
    lista_m = sorted(mencoes.values(), key=lambda m: m["data"])[-MAX_MENCOES:]
    lista_n = sorted(noticias.values(), key=lambda n: n["data"])[-MAX_NOTICIAS:]
    arquivos.gravar(dados, "mencoes.json.gz", lista_m, gz=True)
    arquivos.gravar(dados, "noticias.json", {"gerado_em": iso, "itens": lista_n})
    arquivos.gravar(dados, "editorial.json", {"gerado_em": iso, "resumo": cont, "indicadores": indicadores(lista_m, agora, ed.get("janela_recencia_dias", 180))})
    for tipo, fonte_id in (("editorial", "editorial"), ("noticias", "noticias")):
        if tipo in desligadas:
            continue
        c = cont[tipo]
        st = "falha" if c["feeds_ok"] == 0 and c["feeds_falha"] else "parcial" if c["feeds_falha"] else "ok"
        fontes.registrar_execucao(estado, fonte_id, iso, datetime.now(timezone.utc).isoformat(timespec="seconds"), st, c["itens"], c["novos"], 0, 0, c["feeds_falha"],
                                  f"{c['feeds_ok']} feeds ok, {c['feeds_falha']} com falha")
    if cont["noticias"]["novos"]:
        fontes.registrar_execucao(estado, f"ia_{prov.nome if prov.nome in ('claude', 'openai') else 'regras'}", iso, iso, "ok", cont["noticias"]["novos"], cont["noticias"]["novos"],
                                  mensagem=f"classificação de notícias ({chamadas} chamadas pagas)")
    arquivos.gravar(dados, "fontes_estado.json", estado)
    return {"editorial": cont["editorial"], "noticias": cont["noticias"], "mencoes_total": len(lista_m), "noticias_total": len(lista_n), "chamadas_ia": chamadas}


def indicadores(mencoes, agora, janela_dias=180) -> dict:
    """Por estabelecimento: total de menções, veículos distintos (diversidade), menções recentes, prêmios, listas/recomendações, última menção.
    São contagens com link para cada fonte — não é nota nem ranking de qualidade."""
    out = {}
    lim = agora - timedelta(days=janela_dias)
    for m in mencoes:
        o = out.setdefault(m["ref"], {"nome": m.get("nome_lugar", ""), "mencoes": 0, "veiculos": set(), "recentes": 0, "premiacoes": 0, "recomendacoes": 0, "ultima": "", "links": []})
        o["mencoes"] += 1
        o["veiculos"].add(m["fonte"])
        try:
            if datetime.fromisoformat(m["data"].replace("Z", "+00:00")) >= lim:
                o["recentes"] += 1
        except (ValueError, AttributeError):
            pass
        o["premiacoes"] += m.get("tipo") == "premiacao"
        o["recomendacoes"] += m.get("tipo") in ("recomendacao", "lista")
        o["ultima"] = max(o["ultima"], m.get("data") or "")
        if len(o["links"]) < 5:
            o["links"].append({"veiculo": m["fonte"], "url": m["link"], "titulo": m["titulo"]})
    for o in out.values():
        o["diversidade"] = len(o["veiculos"])
        o["veiculos"] = sorted(o["veiculos"])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sondar", action="store_true")
    ap.add_argument("--coletar", action="store_true")
    ap.add_argument("--dados", default="data")
    a = ap.parse_args(argv)
    from bots.status import bot
    if a.sondar:
        r = sondar()
        arquivos.gravar(a.dados, "sondagem_feeds.json", r)
        for c in r["candidatos"]:
            print(f"{c['tipo']:9} {c['resultado']:28} {c['veiculo']}")
        print("aprovados:", r["aprovados"])
    if a.coletar:
        with bot("editorial") as rep:
            rep.progresso(0, 1, atual="Lendo feeds verificados")
            r = coletar(a.dados, desligadas=fontes.desligadas())
            rep.contar(captados=(r.get("editorial") or {}).get("itens", 0) if isinstance(r.get("editorial"), dict) else 0,
                       novos=(r.get("editorial") or {}).get("novos", 0) if isinstance(r.get("editorial"), dict) else 0)
            rep.total_no_sistema(mencoes=r.get("mencoes_total", 0), noticias=r.get("noticias_total", 0))
            if r.get("aviso"):
                rep.aviso(r["aviso"])
            print(r)
    log.gravar(a.dados)
    return 0


if __name__ == "__main__":
    sys.exit(main())
