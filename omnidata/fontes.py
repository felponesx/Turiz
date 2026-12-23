"""Source Registry: registro central das fontes, com estado calculado a partir das execuções REAIS.

Status possíveis: desativada (desligada no painel ou no arquivo), opcional (depende de chave/autorização que não está configurada, mas o
resultado vem de fontes próprias sem chave — `substituida_por`), aguardando_autorizacao, aguardando_credencial, aguardando_hospedagem,
nunca_executada, com_falha (falhas seguidas), sem_resultados (execuções recentes sem achar nada), atrasada (passou de 2× a frequência
sem rodar), ok. Nenhuma fonte é mostrada como "ok" sem execução registrada."""
import os
import re
from datetime import datetime, timedelta, timezone

import httpx
import yaml

_RAIZ = os.path.dirname(__file__)
MAX_HISTORICO = 30
STATUS_ROTULO = {"ok": "Funcionando", "desativada": "Desativada", "opcional": "Opcional (substituída por fonte própria)", "aguardando_autorizacao": "Aguardando autorização", "aguardando_credencial": "Aguardando credencial",
                 "aguardando_hospedagem": "Aguardando hospedagem da API", "nunca_executada": "Ainda não executada", "com_falha": "Com falhas seguidas",
                 "sem_resultados": "Sem resultados recentes", "atrasada": "Atrasada", "bloqueada": "Bloqueada", "parcial": "Parcial"}
# Os 8 estados da Central de Fontes (TURIZ V2). Cada status detalhado acima cai em exatamente um deles.
ESTADO_CENTRAL = {"ok": "Funcionando", "parcial": "Parcial", "sem_resultados": "Parcial", "atrasada": "Parcial", "nunca_executada": "Parcial",
                  "desativada": "Desativada", "aguardando_credencial": "Aguardando credencial", "aguardando_hospedagem": "Aguardando credencial",
                  "aguardando_autorizacao": "Aguardando autorização", "bloqueada": "Bloqueada", "com_falha": "Com falhas",
                  "opcional": "Substituída por fonte alternativa"}


def carregar_registro(caminho: str | None = None, feeds: str | None = None) -> list[dict]:
    with open(caminho or os.path.join(_RAIZ, "fontes.yml"), encoding="utf-8") as f:
        fontes = yaml.safe_load(f)["fontes"]
    p = feeds or os.path.join(_RAIZ, "feeds_verificados.yml")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            verificados = yaml.safe_load(f) or {}
        for fo in fontes:
            if fo["id"] in verificados:
                fo["feeds"] = verificados[fo["id"]] or []
    ids = [f["id"] for f in fontes]
    if len(ids) != len(set(ids)):
        raise ValueError("ids de fonte repetidos em fontes.yml")
    return fontes


def _parse(iso):
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def registrar_execucao(estado: dict, fonte_id: str, inicio: str, fim: str | None, status: str, encontrados=0, novos=0, atualizados=0,
                       rejeitados=0, erros=0, mensagem="", origem="omnidata", sem_contagem=False) -> dict:
    """Idempotente: a mesma (fonte, início) substitui a anterior. status: ok | parcial | falha | aguardando | pausada.
    `sem_contagem`: o bot não publicou contagem nessa execução (não conta como "não encontrou nada")."""
    st = estado.setdefault(fonte_id, {"execucoes": []})
    reg = {"inicio": inicio, "fim": fim, "status": status, "encontrados": int(encontrados or 0), "novos": int(novos or 0), "atualizados": int(atualizados or 0),
           "rejeitados": int(rejeitados or 0), "erros": int(erros or 0), "mensagem": str(mensagem or "")[:200], "origem": origem}
    if sem_contagem:
        reg["sem_contagem"] = True
    st["execucoes"] = sorted([e for e in st["execucoes"] if e["inicio"] != inicio] + [reg], key=lambda e: e["inicio"])[-MAX_HISTORICO:]
    return reg


ESTADO_BOT = {"concluido": "ok", "avisos": "parcial", "erro": "falha", "aguardando_credencial": "aguardando", "aguardando_config": "aguardando", "pausado": "pausada"}


def execucoes_de_bot(status_bot: dict) -> list[dict]:
    """Converte o histórico publicado por um bot (bots/status.py) em execuções de fonte. Usa só o que o bot registrou."""
    out = []
    for h in (status_bot or {}).get("historico") or []:
        c = h.get("contagem") or {}
        if not h.get("inicio"):
            continue
        # volume da execução: cada bot usa um nome ("captados", "consultados", "distritos"...); sem número nenhum = sem contagem
        nums = [v for k, v in c.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in ("falhas", "duplicados", "pendentes")]
        vol = next((c[k] for k in ("captados", "encontrados", "consultados", "completados", "analisados") if isinstance(c.get(k), (int, float))), max(nums, default=0))
        out.append({"inicio": h["inicio"], "fim": h.get("fim"), "status": ESTADO_BOT.get(h.get("estado"), "falha" if h.get("estado") == "erro" else "parcial"),
                    "encontrados": vol or 0, "novos": c.get("novos", 0) or 0, "atualizados": c.get("atualizados", 0) or 0,
                    "rejeitados": c.get("duplicados", 0) or 0, "erros": c.get("falhas", 0) or 0, "mensagem": h.get("mensagem", ""), "sem_contagem": not nums})
    return out


BOTS_OMNIDATA = {"omnidata", "editorial", "enriquecimento", "social"}   # registram a execução por fonte diretamente (mais detalhada)


def atualizar_de_bots(estado: dict, fontes: list[dict], status_bots: dict) -> int:
    """Importa as execuções dos bots ligados a cada fonte. Devolve quantas execuções foram registradas."""
    n = 0
    for f in fontes:
        for b in [f.get("bot")] + list(f.get("bots_extras") or []):
            if b in BOTS_OMNIDATA:
                continue
            for e in execucoes_de_bot(status_bots.get(b)):
                registrar_execucao(estado, f["id"], e["inicio"], e["fim"], e["status"], e["encontrados"], e["novos"], e["atualizados"], e["rejeitados"], e["erros"],
                                   e["mensagem"], origem=f"bot:{b}", sem_contagem=e["sem_contagem"])
                n += 1
    return n


def execucao_do_resumo_receita(caminho: str) -> dict | None:
    """O bot da Receita roda 1×/mês e a última execução pode ser anterior ao painel de status. O resumo que ele grava
    (data/receita_resumo.md: "Gerado em AAAA-MM-DD HH:MM (UTC)" e "Registros gravados: N") é evidência real da execução."""
    try:
        txt = open(caminho, encoding="utf-8").read()
    except OSError:
        return None
    m = re.search(r"Gerado em (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) \(UTC\)", txt)
    n = re.search(r"Registros gravados:\s*(\d+)", txt)
    if not m:
        return None
    return {"inicio": f"{m.group(1)}T{m.group(2)}:00+00:00", "fim": f"{m.group(1)}T{m.group(2)}:00+00:00", "status": "ok",
            "encontrados": int(n.group(1)) if n else 0, "mensagem": "pelo resumo gravado pelo bot (data/receita_resumo.md)", "sem_contagem": not n}


def ler_status_bots(ids, repo=None, cliente=None, timeout=15) -> dict:
    """Status publicados pelos bots no branch bot-status (público). Falha de rede = dicionário vazio (não inventa nada)."""
    repo = repo or os.getenv("GITHUB_REPOSITORY") or "felponesx/Turiz"
    cli = cliente or httpx.Client(timeout=timeout)
    out = {}
    for b in sorted(set(i for i in ids if i)):
        try:
            r = cli.get(f"https://raw.githubusercontent.com/{repo}/bot-status/status/{b}.json")
            if r.status_code == 200:
                out[b] = r.json()
        except (httpx.HTTPError, ValueError):
            continue
    return out


def ler_overrides(repo=None, cliente=None) -> dict:
    """Fontes ligadas/desligadas no painel (control/config.json do Core, campo `fontes`). Sem rede = sem overrides."""
    repo = repo or os.getenv("GITHUB_REPOSITORY") or "felponesx/Turiz"
    try:
        r = (cliente or httpx).get(f"https://raw.githubusercontent.com/{repo}/bot-control/control/config.json", timeout=10)
        return (r.json().get("fontes") or {}) if r.status_code == 200 else {}
    except (httpx.HTTPError, ValueError):
        return {}


def desligadas(overrides: dict | None = None, registro: list[dict] | None = None) -> set[str]:
    """Fontes que os coletores devem pular: desligadas no painel (overrides) ou com `ativo: false` no registro."""
    ov = ler_overrides() if overrides is None else overrides
    reg = carregar_registro() if registro is None else registro
    return {k for k, v in ov.items() if isinstance(v, dict) and v.get("ativo") is False} | {f["id"] for f in reg if f.get("ativo") is False}


def credenciais_ok(f: dict, env=os.environ) -> tuple[bool, list[str]]:
    faltam = [c for c in f.get("credenciais") or [] if not str(env.get(c, "")).strip()]
    return not faltam, faltam


def status(f: dict, estado: dict, env=os.environ, overrides: dict | None = None, agora: datetime | None = None, hospedado: bool = False) -> dict:
    agora = agora or datetime.now(timezone.utc)
    ov = (overrides or {}).get(f["id"]) or {}
    execs = (estado.get(f["id"]) or {}).get("execucoes") or []
    ultima = execs[-1] if execs else None
    freq = timedelta(hours=float(f.get("frequencia_horas") or 24))
    prox = (_parse(ultima["inicio"]) + freq).isoformat() if ultima and _parse(ultima["inicio"]) else None
    ok_cred, faltam = credenciais_ok(f, env)
    base = {"id": f["id"], "ultima_execucao": ultima["inicio"] if ultima else None, "proxima_execucao": prox, "credenciais_faltando": faltam}
    if ov.get("ativo") is False or f.get("ativo") is False:
        return {**base, "status": "desativada", "motivo": "desligada no painel" if ov.get("ativo") is False else "desligada no registro"}
    if f.get("autorizacao") == "bloqueada":
        return {**base, "status": "bloqueada", "motivo": "bloqueada (termos da fonte não permitem coleta automática)"}
    sem_acesso = not ok_cred or (f.get("autorizacao") == "aguardando_autorizacao" and (f.get("implementado") is False or not f.get("credenciais")))
    if f.get("opcional") and sem_acesso:
        por = ", ".join(f.get("substituida_por") or [])
        return {**base, "status": "opcional", "motivo": f"opcional: substituída por {por} (sem chave)" + (f"; com {', '.join(faltam)} ela complementa" if faltam else ""),
                "substituida_por": f.get("substituida_por") or []}
    if f.get("autorizacao") == "aguardando_autorizacao" and (f.get("implementado") is False or not ok_cred or not f.get("credenciais")):
        return {**base, "status": "aguardando_autorizacao", "motivo": "precisa de autorização/aprovação externa" + (f"; faltam {', '.join(faltam)}" if faltam else "")}
    if not ok_cred:
        return {**base, "status": "aguardando_credencial", "motivo": "falta configurar: " + ", ".join(faltam)}
    if f.get("requer_hospedagem") and not hospedado:
        return {**base, "status": "aguardando_hospedagem", "motivo": "a API do Turiz ainda não está hospedada"}
    if not execs:
        return {**base, "status": "nunca_executada", "motivo": "nenhuma execução registrada"}
    seguidas = 0
    for e in reversed(execs):
        if e["status"] == "falha":
            seguidas += 1
        else:
            break
    if seguidas >= 3:
        return {**base, "status": "com_falha", "motivo": f"{seguidas} falhas seguidas", "falhas_seguidas": seguidas}
    if ultima["status"] == "aguardando":
        return {**base, "status": "aguardando_credencial", "motivo": ultima.get("mensagem") or "a fonte recusou a credencial"}
    recentes = [e for e in execs if e["status"] in ("ok", "parcial") and not e.get("sem_contagem")][-3:]
    if len(recentes) >= 3 and all(e["encontrados"] == 0 and e["novos"] == 0 for e in recentes):
        return {**base, "status": "sem_resultados", "motivo": "as 3 últimas execuções não encontraram nada"}
    if _parse(ultima["inicio"]) and agora - _parse(ultima["inicio"]) > 2 * freq:
        return {**base, "status": "atrasada", "motivo": f"última execução há mais de {2 * float(f.get('frequencia_horas') or 24):.0f} h"}
    if ultima["status"] == "parcial" or (ultima["status"] == "falha" and seguidas < 3):
        return {**base, "status": "parcial", "motivo": ultima.get("mensagem") or ("última execução falhou" if ultima["status"] == "falha" else "última execução incompleta")}
    return {**base, "status": "ok", "motivo": ""}


def confiabilidade(f: dict, estado: dict) -> float:
    """Confiabilidade = base declarada × taxa de sucesso recente (mínimo 3 execuções). Não usa popularidade."""
    execs = (estado.get(f["id"]) or {}).get("execucoes") or []
    base = float(f.get("confiabilidade", 0.5))
    if len(execs) < 3:
        return round(base, 2)
    ok = sum(1 for e in execs[-10:] if e["status"] in ("ok", "parcial")) / len(execs[-10:])
    return round(base * (0.5 + 0.5 * ok), 2)


def totais(estado: dict, fonte_id: str) -> dict:
    execs = (estado.get(fonte_id) or {}).get("execucoes") or []
    return {k: sum(e.get(k, 0) for e in execs) for k in ("encontrados", "novos", "atualizados", "rejeitados", "erros")} | {"execucoes": len(execs)}


def painel(fontes: list[dict], estado: dict, env=os.environ, overrides=None, agora=None, hospedado=False) -> list[dict]:
    """Linha por fonte para o painel e para a API (sem segredos: só os NOMES das credenciais que faltam)."""
    out = []
    for f in fontes:
        s = status(f, estado, env, overrides, agora, hospedado)
        execs = (estado.get(f["id"]) or {}).get("execucoes") or []
        out.append({"id": f["id"], "nome": f["nome"], "categoria": f["categoria"], "tipo": f["tipo"], "url": f.get("url", ""), "metodo": f.get("metodo", ""),
                    "termos": f.get("termos", ""), "frequencia_horas": f.get("frequencia_horas"), "autorizacao": f.get("autorizacao"), "bot": f.get("bot"),
                    "status": s["status"], "status_rotulo": STATUS_ROTULO[s["status"]], "estado_central": ESTADO_CENTRAL[s["status"]], "motivo": s["motivo"], "credenciais_faltando": s["credenciais_faltando"],
                    "ultima_execucao": s["ultima_execucao"], "proxima_execucao": s["proxima_execucao"], "confiabilidade": confiabilidade(f, estado),
                    "totais": totais(estado, f["id"]), "historico": execs[-10:], "feeds": len(f.get("feeds") or []) if f.get("tipo") == "rss" else None,
                    "opcional": bool(f.get("opcional")), "substituida_por": f.get("substituida_por") or []})
    return out
