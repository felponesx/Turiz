"""Pacote do app: roda as integrações JUNTAS, no servidor (onde ficam as chaves), e devolve um JSON pronto para o Turiz visual.

O visual publicado não tem servidor nem chaves: ele recebe este pacote embutido (bloco <!--API-CONTEXTO--> da página, gerado por
scripts/gerar_pacote_app.py e embutido por frontend/build_api_all.py). Servido pela própria API, o visual também pode buscar o pacote
ao vivo em GET /integracoes/pacote. Nada aqui depende de quem está usando: não entra localização de pessoa, só a da cidade e a dos lugares.

Conteúdo:
  dias        previsão de São Paulo para até 16 dias (clima, chance de chuva, sugestão, nascer e pôr do sol, hora dourada, feriado)
  feriados    próximos feriados (nacionais + estadual e municipal de SP), de hoje até 12 meses
  wikipedia   resumo da Wikipedia dos lugares que têm item no Wikidata, pela id do lugar no app ("api-<id>")
  links_suspeitos  URLs marcadas pelo Google Safe Browsing (o app não mostra esses links)
  recursos    quais recursos ao vivo existem neste servidor (o mesmo de /integracoes/disponiveis)
  fontes, avisos   de onde veio cada parte e o que ficou de fora (sem nomes de variáveis nem valores de chaves)
Cada parte falha sozinha: sem clima, por exemplo, o pacote sai com feriados e Wikipedia e um aviso."""
import json
import logging
import os
from datetime import date, datetime, timedelta, timezone
from .base import Indisponivel
from . import contexto, conteudo

log = logging.getLogger(__name__)
SP = (-23.5505, -46.6333)
VERSAO = 1
MAX_RESUMO = 700


def _aviso(avisos: list, parte: str, exc: Exception):
    """O pacote é público: o aviso diz só o que ficou de fora; o motivo (que pode citar o nome de uma variável) vai para o log."""
    log.warning("pacote do app: %s indisponível: %s", parte, exc)
    avisos.append(f"{parte} indisponível agora")


def _hora_menos_1h(hhmm: str) -> str:
    try:
        h, m = (int(x) for x in hhmm.split(":"))
    except (AttributeError, ValueError):
        return ""
    return f"{(h - 1) % 24:02d}:{m:02d}"


def _dias(hoje: date, n: int, avisos: list, fontes: dict) -> dict:
    dias: dict[str, dict] = {}
    try:
        c = contexto.clima(SP[0], SP[1], n)
        fontes["clima"] = c["fonte"]
        for d in c.get("dias") or []:
            dias[d["data"]] = {"clima": {k: d.get(k) for k in ("codigo", "descricao", "min", "max", "chuva_prob", "sugestao")},
                               "sol": {"nascer": d.get("nascer_sol") or "", "por": d.get("por_sol") or "",
                                       "hora_dourada": _hora_menos_1h(d.get("por_sol") or "")}}
        if c.get("agora") and hoje.isoformat() in dias:
            dias[hoje.isoformat()]["agora"] = {"temperatura": c["agora"].get("temperatura"), "descricao": c["agora"].get("descricao", "")}
    except Indisponivel as exc:
        _aviso(avisos, "clima", exc)
    if not any(d.get("sol", {}).get("por") for d in dias.values()):
        try:                                                   # sem o horário do sol pela previsão, pega o de hoje no Sunrise-Sunset
            s = contexto.sol(SP[0], SP[1], hoje)
            dias.setdefault(hoje.isoformat(), {})["sol"] = {"nascer": s["nascer"], "por": s["por"], "hora_dourada": s["hora_dourada_inicio"]}
            fontes["sol"] = "sunrise-sunset"
        except Indisponivel as exc:
            _aviso(avisos, "sol", exc)
    elif dias:
        fontes["sol"] = fontes.get("clima", "")
    return dias


def _feriados(hoje: date, avisos: list, fontes: dict) -> list:
    lista, usadas = [], set()
    for ano in (hoje.year, hoje.year + 1):
        try:
            f = contexto.feriados(ano, "SP")
            usadas.update(f.get("fontes") or [])
            lista += f.get("feriados") or []
        except Indisponivel as exc:
            _aviso(avisos, f"feriados {ano}", exc)
    fontes["feriados"] = sorted(usadas)
    ate = (hoje + timedelta(days=366)).isoformat()
    vistos, out = set(), []
    for f in sorted(lista, key=lambda x: x["data"]):
        if hoje.isoformat() <= f["data"] <= ate and f["data"] not in vistos:
            vistos.add(f["data"])
            out.append({"data": f["data"], "nome": f.get("nome", ""), "tipo": f.get("tipo", "")})
    return out


def _wikipedia(itens: list[tuple[str, str]], avisos: list, limite: int) -> dict:
    out, falhas = {}, 0
    for app_id, qid in itens[:limite]:
        try:
            w = conteudo.wikipedia_por_wikidata(qid)
        except Indisponivel as exc:                            # NaoEncontrado é Indisponivel: lugar sem artigo, segue
            if getattr(exc, "codigo", 503) != 404:
                falhas += 1
            continue
        resumo = (w.get("resumo") or "").strip()
        if not resumo:
            continue
        if len(resumo) > MAX_RESUMO:
            resumo = resumo[:MAX_RESUMO].rsplit(" ", 1)[0] + "…"
        url = w.get("url") or ""
        out[app_id] = {"titulo": w.get("titulo", ""), "resumo": resumo, "url": url if url.startswith("https://") else "",
                       "idioma": w.get("idioma", ""), "credito": w.get("credito", "Wikipedia"), "licenca": w.get("licenca", "CC BY-SA 4.0")}
    if falhas:
        avisos.append(f"wikipedia: {falhas} consultas falharam")
    return out


def wikidata_dos_lugares(lugares) -> list[tuple[str, str]]:
    """[(id no app, Qxxx)] a partir de registros com `id`, `fonte` e `extra` (dicionário ou JSON). Só OSM: é o que tem Wikidata."""
    out = []
    for l in lugares:
        g = l.get if isinstance(l, dict) else (lambda k, _l=l: getattr(_l, k, None))
        ex = g("extra") or {}
        if isinstance(ex, str):
            try:
                ex = json.loads(ex)
            except ValueError:
                ex = {}
        q = str(ex.get("wikidata") or "").strip()
        if g("fonte") == "osm" and q.startswith("Q") and q[1:].isdigit() and g("lat") is not None:
            out.append((f"api-{g('id')}", q))
    return out


def links_suspeitos(pasta: str = "data") -> list[str]:
    p = os.path.join(pasta, "links_suspeitos.json")
    if not os.path.exists(p):
        return []
    try:
        d = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return sorted({s["url"] for s in d.get("suspeitas", []) if isinstance(s, dict) and str(s.get("url", "")).startswith(("http://", "https://"))})


def montar(wikidata: list[tuple[str, str]] = (), dias: int = 16, pasta_dados: str = "data", recursos: dict | None = None,
           limite_wikipedia: int = 300, agora: datetime | None = None) -> dict:
    agora = agora or datetime.now(timezone.utc)
    hoje = agora.astimezone(contexto.FUSO).date()
    avisos: list[str] = []
    fontes: dict = {}
    d = _dias(hoje, max(1, min(16, dias)), avisos, fontes)
    feriados = _feriados(hoje, avisos, fontes)
    por_data = {f["data"]: f for f in feriados}
    for k in list(d) + [f["data"] for f in feriados if f["data"] <= (hoje + timedelta(days=15)).isoformat()]:
        if k in por_data:
            d.setdefault(k, {})["feriado"] = {"nome": por_data[k]["nome"], "tipo": por_data[k]["tipo"]}
    wiki = _wikipedia(list(wikidata), avisos, limite_wikipedia)
    if wiki:
        fontes["wikipedia"] = "Wikipedia (CC BY-SA 4.0)"
    return {"versao": VERSAO, "gerado": agora.isoformat(timespec="minutes"), "hoje": hoje.isoformat(), "cidade": "São Paulo",
            "dias": dict(sorted(d.items())), "feriados": feriados, "wikipedia": wiki, "links_suspeitos": links_suspeitos(pasta_dados),
            "recursos": recursos or {}, "fontes": fontes, "avisos": avisos}
