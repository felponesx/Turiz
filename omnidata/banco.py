"""Carrega os arquivos do OMNIDATA (data/omnidata/*) nas tabelas da migração 0004. Idempotente: cada carga substitui o conteúdo
das tabelas derivadas (fontes, observações, relações...), que são recalculadas pelos bots. `sugestoes_usuarios` NÃO é tocada
(é dado de entrada do usuário, não derivado)."""
from datetime import datetime

from sqlalchemy import delete

from . import arquivos, fontes
from .modelos import (Alerta, ExecucaoBot, Fonte, FonteExecucao, HistoricoMudanca, Insight, MencaoEditorial, Noticia, Observacao, Prato,
                      QualidadeLugar, ReferenciaSocial, RelacaoEntidade, Verificacao)


def _dt(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def carregar(db, dados="data") -> dict:
    n = {}
    reg = fontes.carregar_registro()
    painel = {f["id"]: f for f in (arquivos.ler(dados, "fontes.json", {}) or {}).get("fontes", [])}
    estado = arquivos.ler(dados, "fontes_estado.json", {}) or {}
    for m in (FonteExecucao, Fonte, Observacao, MencaoEditorial, Noticia, ReferenciaSocial, RelacaoEntidade, HistoricoMudanca, Verificacao,
              ExecucaoBot, Insight, Prato, QualidadeLugar, Alerta):
        db.execute(delete(m))
    db.add_all([Fonte(id=f["id"], nome=f["nome"], categoria=f["categoria"], tipo=f["tipo"], url=f.get("url", ""), metodo=f.get("metodo", "")[:300],
                      frequencia_horas=f.get("frequencia_horas"), autorizacao=f.get("autorizacao", ""), ativo=f.get("ativo", True) is not False,
                      confiabilidade=(painel.get(f["id"]) or {}).get("confiabilidade", f.get("confiabilidade", 0.5)),
                      status=(painel.get(f["id"]) or {}).get("status", "nunca_executada"), motivo=((painel.get(f["id"]) or {}).get("motivo") or "")[:300]) for f in reg])
    db.flush()
    ids = {f["id"] for f in reg}
    db.add_all([FonteExecucao(fonte_id=fid, inicio=_dt(e["inicio"]), fim=_dt(e.get("fim")), status=e["status"], encontrados=e["encontrados"], novos=e["novos"],
                              atualizados=e["atualizados"], rejeitados=e["rejeitados"], erros=e["erros"], mensagem=e.get("mensagem", "")[:200], origem=e.get("origem", "")[:60])
                for fid, st in estado.items() if fid in ids for e in st.get("execucoes", []) if _dt(e["inicio"])])
    n["fontes"] = len(reg)
    obs = arquivos.ler(dados, "observacoes.json.gz", []) or []
    db.add_all([Observacao(lugar_ref=o["ref"], campo=o["campo"], valor_original=o.get("valor_original"), valor_normalizado=str(o.get("valor_normalizado") or "")[:500],
                           fonte=o["fonte"], url_fonte=o.get("url_fonte", "")[:500], metodo=o.get("metodo", "")[:60], confianca=o.get("confianca", 0.5),
                           status=o.get("status", "observado"), coletado_em=_dt(o.get("coletado_em"))) for o in obs])
    n["observacoes_extras"] = len(obs)
    men = arquivos.ler(dados, "mencoes.json.gz", []) or []
    db.add_all([MencaoEditorial(id=m["id"], lugar_ref=m["ref"], veiculo=m["fonte"][:120], titulo=m["titulo"][:260], link=m["link"][:600], data=_dt(m.get("data")),
                                trecho=m.get("trecho", "")[:220], tipo=m.get("tipo", "outro"), metodo=m.get("metodo", "")[:60], coletado_em=_dt(m.get("coletado_em"))) for m in men])
    n["mencoes"] = len(men)
    nots = (arquivos.ler(dados, "noticias.json", {}) or {}).get("itens", [])
    db.add_all([Noticia(id=x["id"], veiculo=x["veiculo"][:120], titulo=x["titulo"][:260], link=x["link"][:600], data=_dt(x.get("data")), trecho=x.get("trecho", "")[:220],
                        tipo=x["tipo"], confianca=x.get("confianca", 0.5), classificado_por=x.get("classificado_por", "")[:80], lugares=x.get("lugares", []),
                        coletado_em=_dt(x.get("coletado_em"))) for x in nots])
    n["noticias"] = len(nots)
    soc = arquivos.ler(dados, "social.json", {}) or {}
    ig = soc.get("instagram") or {}
    vistos = set()
    for r in soc.get("referencias", []):
        k = (r["ref"], r["rede"], r["usuario"].lower())
        if k in vistos:
            continue
        vistos.add(k)
        db.add(ReferenciaSocial(lugar_ref=r["ref"], rede=r["rede"], usuario=r["usuario"][:80], url=r["url"][:400], origem=r.get("origem", "")[:30], status=r.get("status", "provavel"),
                                metricas=ig.get(r["ref"], {}) if r["rede"] == "instagram" else {}))
    n["referencias_sociais"] = len(vistos)
    ent = arquivos.ler(dados, "entidades.json.gz", {}) or {}
    db.add_all([RelacaoEntidade(ref_a=r["a"], ref_b=r["b"], nivel=r["nivel"], score=r.get("score"), estado=r["estado"], origem=r.get("origem", ""), canonico=r.get("canonico", ""),
                                duplicado=r.get("duplicado", ""), motivo=(r.get("motivo") or "")[:200], sinais=r.get("sinais") or {}, decisao=r.get("decisao"),
                                atualizado_em=_dt(ent.get("gerado_em"))) for r in (ent.get("relacoes") or {}).values()])
    n["relacoes_entidades"] = len(ent.get("relacoes") or {})
    mud = (arquivos.ler(dados, "mudancas.json.gz", {}) or {}).get("eventos", [])
    db.add_all([HistoricoMudanca(quando=_dt(e["quando"]), lugar_ref=e["ref"], tipo=e["tipo"], origem="lugares", campos=e.get("campos") or {}) for e in mud if _dt(e.get("quando"))])
    enr = arquivos.ler(dados, "enriquecimento.json", {}) or {}
    db.add_all([HistoricoMudanca(quando=_dt(e["quando"]), lugar_ref=e["ref"], tipo="site_alterado", origem="site_oficial", campos=e.get("campos") or {})
                for e in enr.get("mudancas", []) if _dt(e.get("quando"))])
    n["historico_mudancas"] = len(mud) + len(enr.get("mudancas", []))
    db.add_all([Verificacao(lugar_ref=ref, tipo="site_oficial", resultado=s.get("status", ""), evidencia=(s.get("evidencia") or "")[:300], url=s.get("url", "")[:500],
                            verificado_em=_dt(s.get("verificado_em"))) for ref, s in (enr.get("sites") or {}).items()])
    n["verificacoes"] = len(enr.get("sites") or {})
    ins = (arquivos.ler(dados, "insights.json", {}) or {}).get("insights", [])
    db.add_all([Insight(id=i["id"], tipo=i["tipo"], titulo=i["titulo"], texto=i["texto"], evidencias=i["evidencias"], prioridade=i.get("prioridade", "normal"),
                        gerado_em=_dt(i.get("gerado_em"))) for i in ins])
    n["insights"] = len(ins)
    q = arquivos.ler(dados, "qualidade.json.gz", {}) or {}
    dims = q.get("dimensoes") or []
    quando = _dt((arquivos.ler(dados, "resumo.json", {}) or {}).get("gerado_em"))
    db.add_all([QualidadeLugar(lugar_ref=ref, score=v[0], dimensoes=dict(zip(dims, v[1:])), calculado_em=quando) for ref, v in (q.get("lugares") or {}).items()])
    n["qualidade_lugares"] = len(q.get("lugares") or {})
    al = (arquivos.ler(dados, "alertas.json", {}) or {}).get("alertas", {})
    db.add_all([Alerta(id=a["id"], tipo=a["tipo"], alvo=a["alvo"][:80], nivel=a["nivel"], texto=a["texto"][:300], estado=a["estado"], ocorrencias=a.get("ocorrencias", 1),
                       primeiro_em=_dt(a.get("primeiro_em")), ultimo_em=_dt(a.get("ultimo_em")), resolvido_em=_dt(a.get("resolvido_em"))) for a in al.values()])
    n["alertas"] = len(al)
    import json
    import os
    pc = os.path.join(dados, "cardapios.json")
    pratos = 0
    if os.path.exists(pc):
        for c in json.load(open(pc, encoding="utf-8")):
            for i in c.get("itens") or []:
                if i.get("nome"):
                    db.add(Prato(lugar_ref=f"{c['lugar_fonte']}:{c['lugar_fonte_id']}", nome=str(i["nome"])[:200], descricao=str(i.get("descricao") or "")[:500],
                                 secao=str(i.get("secao") or "")[:120], preco=i.get("preco") if isinstance(i.get("preco"), (int, float)) else None, fonte=c.get("plataforma", "")[:60],
                                 url_fonte=c.get("url", "")[:500]))
                    pratos += 1
    n["pratos"] = pratos
    db.commit()
    return n
