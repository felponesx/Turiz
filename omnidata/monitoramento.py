"""Alertas operacionais com recorrência: bot parado, falhas seguidas, queda brusca de resultados, fonte com problema.
Um alerta tem id estável (tipo+alvo); se a condição some, ele fica "resolvido" (com data), e volta a "ativo" se reaparecer."""
import hashlib
from datetime import datetime, timezone
from statistics import median

NIVEL = {"bot_parado": "alto", "falhas_seguidas": "alto", "queda_resultado": "medio", "fonte_com_falha": "alto", "fonte_sem_resultados": "medio",
         "fonte_atrasada": "medio", "credencial_faltando": "info", "conflitos_dados": "info", "revisao_pendente": "info"}


def _parse(iso):
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _id(tipo, alvo):
    return hashlib.sha1(f"{tipo}|{alvo}".encode(), usedforsecurity=False).hexdigest()[:10]


def condicoes(status_bots: dict, fontes_painel: list, cfg: dict, agora: datetime, entidades_resumo=None, prov_resumo=None) -> list[dict]:
    out = []
    intervalos = cfg.get("intervalo_horas", {})
    for b, st in sorted(status_bots.items()):
        # bots/status.py publica o histórico do MAIS NOVO para o mais antigo: ordena sempre por início (mais antigo → mais novo)
        hist = sorted((h for h in st.get("historico") or [] if _parse(h.get("inicio"))), key=lambda h: _parse(h["inicio"]))
        datas = [_parse(x) for x in (st.get("finalizado_em"), st.get("iniciado_em"), st.get("atualizado_em"))]
        datas += [_parse(h.get("fim") or h.get("inicio")) for h in hist[-1:]]
        ult = max((x for x in datas if x), default=None)
        lim = intervalos.get(b)
        if lim and ult and (agora - ult).total_seconds() > 1.5 * lim * 3600 and st.get("estado") != "pausado":
            out.append({"tipo": "bot_parado", "alvo": b, "texto": f"{b}: sem rodar há {int((agora - ult).total_seconds() // 3600)} h (esperado a cada {lim} h)"})
        seg = 0
        for h in reversed(hist):
            if h.get("estado") == "erro":
                seg += 1
            else:
                break
        if seg >= cfg.get("falhas_seguidas_alerta", 3):
            out.append({"tipo": "falhas_seguidas", "alvo": b, "texto": f"{b}: {seg} execuções seguidas com erro"})
        cont = [((h.get("contagem") or {}).get("captados") or (h.get("contagem") or {}).get("novos") or 0) for h in hist if h.get("estado") in ("concluido", "avisos")]
        if len(cont) >= 4:
            ref = median(cont[-6:-1])
            if ref >= 10 and cont[-1] < (1 - cfg.get("queda_resultado", 0.3)) * ref:
                out.append({"tipo": "queda_resultado", "alvo": b, "texto": f"{b}: última execução achou {cont[-1]} (mediana anterior {ref:g})"})
    for f in fontes_painel:
        m = {"com_falha": "fonte_com_falha", "sem_resultados": "fonte_sem_resultados", "atrasada": "fonte_atrasada", "aguardando_credencial": "credencial_faltando"}.get(f["status"])
        if m:
            out.append({"tipo": m, "alvo": f["id"], "texto": f"{f['nome']}: {f['status_rotulo'].lower()}" + (f" — {f['motivo']}" if f.get("motivo") else "")})
    if entidades_resumo and entidades_resumo.get("pendentes_revisao"):
        out.append({"tipo": "revisao_pendente", "alvo": "entidades", "texto": f"{entidades_resumo['pendentes_revisao']} possíveis duplicados aguardando decisão"})
    if prov_resumo and prov_resumo.get("conflitos_para_revisao"):
        out.append({"tipo": "conflitos_dados", "alvo": "proveniencia", "texto": f"{prov_resumo['conflitos_para_revisao']} campos com fontes discordando"})
    return out


def atualizar(anteriores: dict, atuais: list[dict], agora: datetime) -> dict:
    """anteriores: {id: alerta}. Mantém primeiro_em, conta ocorrências, resolve o que sumiu."""
    iso = agora.isoformat()
    novos = {}
    vistos = set()
    for c in atuais:
        i = _id(c["tipo"], c["alvo"])
        vistos.add(i)
        a = dict(anteriores.get(i) or {})
        reabriu = a.get("estado") == "resolvido"
        a.update({"id": i, "tipo": c["tipo"], "alvo": c["alvo"], "nivel": NIVEL.get(c["tipo"], "medio"), "texto": c["texto"], "estado": "ativo", "ultimo_em": iso})
        a.setdefault("primeiro_em", iso)
        a["ocorrencias"] = int(a.get("ocorrencias", 0)) + 1
        if reabriu:
            a["reaberto_em"] = iso
            a.pop("resolvido_em", None)
        novos[i] = a
    for i, a in (anteriores or {}).items():
        if i not in vistos:
            a = dict(a)
            if a.get("estado") == "ativo":
                a["estado"], a["resolvido_em"] = "resolvido", iso
            novos[i] = a
    # resolvidos antigos (mais de 30 dias) saem da lista
    return {i: a for i, a in novos.items() if not (a["estado"] == "resolvido" and _parse(a.get("resolvido_em")) and (agora - _parse(a["resolvido_em"])).days > 30)}
