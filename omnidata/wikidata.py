#!/usr/bin/env python3
"""Wikidata como base aberta (CC0, sem chave): bares, restaurantes, cafés, padarias, cervejarias e casas noturnas de São Paulo com site
oficial, telefone, perfis (Instagram, Facebook, TikTok, YouTube), data de abertura/fechamento e prêmios.

Cada item só é ligado a um lugar da base com nome compatível E coordenada a até 250 m (ou, sem coordenada, nome idêntico e único
na base). Item que não casa com nada vira CANDIDATO (lugar talvez ainda não cadastrado), nunca entra sozinho na base.

  python -m omnidata.wikidata"""
import argparse
import sys
import time
from datetime import datetime, timezone
from difflib import SequenceMatcher

import httpx

from revisao.texto import distancia_m, nome_chave

from . import arquivos, config, fontes, log
from .rede import Bloqueado

FONTE = "wikidata"
ENDPOINT = "https://query.wikidata.org/sparql"
CLASSES = {"Q11707": "restaurante", "Q187456": "bar", "Q30022": "cafe", "Q274393": "padaria", "Q131734": "cervejaria", "Q622425": "casa_noturna",
           "Q212198": "bar", "Q1501876": "cafe"}
MODELO = """SELECT ?item ?nome ?coord ?site ?tel ?insta ?fb ?tiktok ?yt ?inicio ?fim ?end ?cep ?classe
       (GROUP_CONCAT(DISTINCT ?premioNome; separator="|") AS ?premios) WHERE {
  VALUES ?classe { %s }
  %s
  ?item rdfs:label ?nome . FILTER(LANG(?nome) IN ("pt-br", "pt", "en", "mul"))
  OPTIONAL { ?item wdt:P625 ?coord }
  OPTIONAL { ?item wdt:P856 ?site }
  OPTIONAL { ?item wdt:P1329 ?tel }
  OPTIONAL { ?item wdt:P2003 ?insta }
  OPTIONAL { ?item wdt:P2013 ?fb }
  OPTIONAL { ?item wdt:P7085 ?tiktok }
  OPTIONAL { ?item wdt:P2397 ?yt }
  OPTIONAL { ?item wdt:P571 ?inicio }
  OPTIONAL { ?item wdt:P576 ?fim }
  OPTIONAL { ?item wdt:P6375 ?end }
  OPTIONAL { ?item wdt:P281 ?cep }
  OPTIONAL { ?item wdt:P166 ?premio . ?premio rdfs:label ?premioNome . FILTER(LANG(?premioNome) IN ("pt-br", "pt", "en")) }
} GROUP BY ?item ?nome ?coord ?site ?tel ?insta ?fb ?tiktok ?yt ?inicio ?fim ?end ?cep ?classe"""
_VALORES = " ".join(f"wd:{q}" for q in CLASSES)
CONSULTAS = {   # duas consultas simples em vez de uma pesada: se uma estourar o tempo do serviço, a outra ainda vale
    # por município: classe direta (P31), porque subir a árvore de classes E a de localização juntas estoura o tempo do serviço
    # 07/12: com o otimizador livre ela começava pelo caminho de localização (milhares de itens em SP) e estourava o tempo de leitura;
    # agora a ordem é fixa: classe primeiro (índice direto), depois a checagem de localização item a item
    "municipio": MODELO % (_VALORES, 'hint:Query hint:optimizer "None" . ?item wdt:P31 ?classe . ?item wdt:P131/wdt:P131? wd:Q174 .'),
    # por raio: o serviço geográfico já reduz o conjunto, então dá para aceitar subclasses (pizzaria, churrascaria...)
    "raio_35km": MODELO % (_VALORES, 'SERVICE wikibase:around { ?item wdt:P625 ?c0 . bd:serviceParam wikibase:center "Point(-46.6333 -23.5505)"^^geo:wktLiteral . '
                                     'bd:serviceParam wikibase:radius "35" . } ?item wdt:P31/wdt:P279* ?classe .'),
}


def _ponto(wkt: str):
    try:
        lon, lat = wkt.removeprefix("Point(").rstrip(")").split()
        return float(lat), float(lon)
    except (AttributeError, ValueError):
        return None, None


def itens_da_resposta(js: dict) -> list[dict]:
    """Junta as linhas do SPARQL por item (um item pode vir em várias linhas: um rótulo por idioma, vários sites)."""
    por = {}
    for b in (js.get("results") or {}).get("bindings") or []:
        v = {k: x.get("value") for k, x in b.items()}
        qid = (v.get("item") or "").rsplit("/", 1)[-1]
        if not qid.startswith("Q"):
            continue
        it = por.setdefault(qid, {"qid": qid, "nomes": [], "lat": None, "lon": None, "site": "", "telefone": "", "redes": {}, "inicio": "", "fim": "",
                                  "endereco": "", "cep": "", "tipo": CLASSES.get((v.get("classe") or "").rsplit("/", 1)[-1], ""), "premios": []})
        if v.get("nome") and v["nome"] not in it["nomes"]:
            it["nomes"].append(v["nome"])
        if v.get("coord") and it["lat"] is None:
            it["lat"], it["lon"] = _ponto(v["coord"])
        for campo, chave in (("site", "site"), ("telefone", "tel"), ("inicio", "inicio"), ("fim", "fim"), ("endereco", "end"), ("cep", "cep")):
            if v.get(chave) and not it[campo]:
                it[campo] = v[chave][:10] if campo in ("inicio", "fim") else v[chave]
        for rede, chave, modelo in (("instagram", "insta", "https://www.instagram.com/{}/"), ("facebook", "fb", "https://www.facebook.com/{}"),
                                    ("tiktok", "tiktok", "https://www.tiktok.com/@{}"), ("youtube", "yt", "https://www.youtube.com/channel/{}")):
            if v.get(chave):
                it["redes"][rede] = {"usuario": v[chave], "url": modelo.format(v[chave])}
        for p in (v.get("premios") or "").split("|"):
            if p and p not in it["premios"]:
                it["premios"].append(p)
    return list(por.values())


def casar(itens: list[dict], lugares: list[dict], max_dist=250) -> tuple[dict, list[dict]]:
    """-> ({qid: ref}, itens sem par). Nome compatível + distância; sem coordenada, só nome idêntico e único."""
    por_chave = {}
    for l in lugares:
        por_chave.setdefault(nome_chave(l["nome"]), []).append(l)
    casados, sobra = {}, []
    for it in itens:
        chaves = {nome_chave(n) for n in it["nomes"]} - {""}
        melhor, melhor_d = None, None
        if it["lat"] is not None:
            for l in lugares:
                if l.get("lat") is None or abs(l["lat"] - it["lat"]) > 0.003 or abs(l["lon"] - it["lon"]) > 0.003:
                    continue
                k = nome_chave(l["nome"])
                if not k or not any(k == c or SequenceMatcher(None, k, c).ratio() >= 0.85 or (len(c) >= 6 and (c in k or k in c)) for c in chaves):
                    continue
                d = distancia_m(l["lat"], l["lon"], it["lat"], it["lon"])
                if d <= max_dist and (melhor_d is None or d < melhor_d):
                    melhor, melhor_d = l, d
        else:
            unicos = [por_chave[c][0] for c in chaves if len(por_chave.get(c, [])) == 1]
            melhor = unicos[0] if len(unicos) == 1 else None
        if melhor:
            casados[it["qid"]] = f"{melhor['fonte']}:{melhor['fonte_id']}"
        else:
            sobra.append(it)
    return casados, sobra


def executar(dados="data", cliente=None, agora=None, desligadas: set | None = None, espera=20) -> dict:
    if FONTE in (desligadas or set()):
        log.registrar(FONTE, "fonte desligada no painel")
        return {"pausada": True}
    agora = agora or datetime.now(timezone.utc)
    iso = agora.isoformat(timespec="seconds")
    estado = arquivos.ler(dados, "fontes_estado.json", {})
    if cliente is None:
        from .rede import ClienteSeguro
        rc = config.carregar()["rede"]
        cliente = ClienteSeguro(rc["user_agent"], 75, 40_000_000, rc["max_redirecionamentos"], 5)   # o serviço SPARQL pode levar até 60 s
    cli = cliente
    linhas, erros = [], []
    for nome, q in CONSULTAS.items():
        try:
            for tentativa in range(2):      # o serviço público às vezes estoura o tempo (504) ou pede calma (429): uma nova tentativa
                r = cli.get_api(ENDPOINT, params={"query": q, "format": "json"}, dominios=["query.wikidata.org"])
                if r.status_code not in (429, 500, 502, 503, 504) or tentativa:
                    break
                time.sleep(espera)
            if r.status_code != 200:
                raise httpx.HTTPError(f"HTTP {r.status_code}")
            linhas += (r.json().get("results") or {}).get("bindings") or []
        except (httpx.HTTPError, Bloqueado, ValueError) as exc:
            erros.append(f"{nome}: {str(exc)[:100]}")
            log.registrar(FONTE, "consulta falhou", "aviso", consulta=nome, erro=str(exc)[:100])
    if len(erros) == len(CONSULTAS):
        fontes.registrar_execucao(estado, FONTE, iso, datetime.now(timezone.utc).isoformat(timespec="seconds"), "falha", 0, 0, 0, 0, len(erros), "; ".join(erros)[:200])
        arquivos.gravar(dados, "fontes_estado.json", estado)
        return {"erro": "; ".join(erros)[:200]}
    itens = itens_da_resposta({"results": {"bindings": linhas}})
    lugares = arquivos.ler_dados(dados, "lugares", [])
    casados, sobra = casar(itens, lugares)
    por_qid = {it["qid"]: it for it in itens}
    obs = {(o["ref"], o["campo"], o["fonte"]): o for o in arquivos.ler(dados, "observacoes.json.gz", []) if o["fonte"] != FONTE}
    campos = 0
    for qid, ref in casados.items():
        it = por_qid[qid]
        for campo, v in (("site", it["site"]), ("telefone", it["telefone"]), ("endereco", it["endereco"]), ("cep", it["cep"])):
            if v:
                obs[(ref, campo, FONTE)] = {"ref": ref, "campo": campo, "valor_original": v, "fonte": FONTE, "url_fonte": f"https://www.wikidata.org/wiki/{qid}",
                                            "coletado_em": iso, "metodo": "sparql_wikidata", "confianca": 0.75, "status": "observado"}
                campos += 1
    arquivos.gravar(dados, "observacoes.json.gz", sorted(obs.values(), key=lambda o: (o["ref"], o["campo"], o["fonte"])), gz=True)
    ant = arquivos.ler(dados, "wikidata.json", {}) or {}
    novos = len(set(casados) - set(ant.get("casados") or {}))
    res = {"itens": len(itens), "casados": len(casados), "candidatos": len(sobra), "com_site": sum(1 for it in itens if it["site"]),
           "com_redes": sum(1 for it in itens if it["redes"]), "premiados": sum(1 for it in itens if it["premios"]), "fechados": sum(1 for it in itens if it["fim"]),
           "campos": campos, "consultas_ok": len(CONSULTAS) - len(erros), "consultas_com_falha": erros}
    arquivos.gravar(dados, "wikidata.json", {"gerado_em": iso, "resumo": res, "casados": casados, "itens": sorted(itens, key=lambda i: i["qid"]),
                                             "licenca": "CC0 (Wikidata)"})
    fontes.registrar_execucao(estado, FONTE, iso, datetime.now(timezone.utc).isoformat(timespec="seconds"), "parcial" if erros else "ok", len(itens), novos, campos,
                              len(sobra), len(erros), f"{len(casados)} itens ligados a lugares da base; {len(sobra)} candidatos" + (f"; falhou: {'; '.join(erros)}" if erros else ""))
    arquivos.gravar(dados, "fontes_estado.json", estado)
    log.registrar(FONTE, "execução", **res)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default="data")
    a = ap.parse_args(argv)
    from bots.status import bot
    with bot("wikidata") as rep:
        rep.progresso(0, 1, atual="Consultando o Wikidata (dados abertos CC0)")
        r = executar(a.dados, desligadas=fontes.desligadas())
        rep.contar(captados=r.get("itens", 0), novos=r.get("casados", 0))
        if r.get("erro"):
            rep.aviso(f"Consulta ao Wikidata falhou: {r['erro']}")
        for e in r.get("consultas_com_falha") or []:
            rep.aviso(f"Wikidata, consulta parcial: {e}")
        print(r)
    log.gravar(a.dados)
    return 0


if __name__ == "__main__":
    sys.exit(main())
