#!/usr/bin/env python3
"""Motor do OMNIDATA: roda as etapas de inteligência sobre os dados REAIS do repositório e grava em data/omnidata/.

  python -m omnidata.motor [--dados data] [--sem-rede]

Etapas (cada uma isolada: se uma falha, as outras seguem e o erro fica no log):
fontes -> entidades -> proveniencia -> qualidade -> mudancas -> monitoramento -> insights -> resumo"""
import argparse
import os
import sys
import time
import traceback
from datetime import datetime, timezone

import httpx

from . import arquivos, base, config, entidades, fontes, insights, log, monitoramento, mudancas, proveniencia, qualidade

VERSAO = "omnidata-1.0"


def ler_decisoes(repo=None, cliente=None, local=None) -> list[dict]:
    """Decisões do revisor (aprovar/rejeitar/desfazer fusão, corrigir campo), gravadas pelo Core no branch bot-control."""
    if local and os.path.exists(local):
        import json
        return json.load(open(local, encoding="utf-8")).get("decisoes", [])
    repo = repo or os.getenv("GITHUB_REPOSITORY") or "felponesx/Turiz"
    try:
        r = (cliente or httpx).get(f"https://raw.githubusercontent.com/{repo}/bot-control/control/decisoes.json", timeout=10)
        return (r.json().get("decisoes") or []) if r.status_code == 200 else []
    except (httpx.HTTPError, ValueError):
        return []


class Motor:
    def __init__(self, dados="data", rede=True, agora=None, rep=None, status_bots=None, overrides=None, decisoes=None, env=os.environ):
        self.dados, self.rede, self.rep, self.env = dados, rede, rep, env
        self.agora = agora or datetime.now(timezone.utc)
        self.iso = self.agora.isoformat(timespec="seconds")
        self.cfg = config.carregar()
        self._status_bots, self._overrides, self._decisoes = status_bots, overrides, decisoes
        self.resultado = {"etapas": {}}
        self.falhas = []

    def etapa(self, nome, fn):
        t = time.monotonic()
        try:
            r = fn()
            self.resultado["etapas"][nome] = {"ok": True, "duracao_s": round(time.monotonic() - t, 2)}
            log.registrar("motor", f"etapa {nome} concluída", duracao_s=round(time.monotonic() - t, 2))
            return r
        except Exception as exc:  # noqa: BLE001 - etapa isolada: registra e segue
            self.falhas.append(nome)
            self.resultado["etapas"][nome] = {"ok": False, "erro": f"{type(exc).__name__}: {str(exc)[:200]}", "duracao_s": round(time.monotonic() - t, 2)}
            log.registrar("motor", f"etapa {nome} falhou", "erro", erro=type(exc).__name__, detalhe=str(exc)[:300], pilha=traceback.format_exc()[-800:])
            return None

    def _prog(self, i, total, texto):
        if self.rep:
            self.rep.progresso(i, total, atual=texto)

    def rodar(self) -> dict:
        d = self.dados
        cfg = self.cfg
        self._prog(0, 8, "Carregando dados")
        lugares = arquivos.ler_dados(d, "lugares", [])
        rev = (arquivos.ler_dados(d, "revisao", {}) or {}).get("lugares", [])
        pares = (arquivos.ler_dados(d, "duplicados", {}) or {}).get("pares", [])
        registro = fontes.carregar_registro()
        decisoes = self._decisoes if self._decisoes is not None else (ler_decisoes() if self.rede else [])

        def _fontes():
            ids = [b for f in registro for b in [f.get("bot")] + list(f.get("bots_extras") or [])]
            sb = self._status_bots if self._status_bots is not None else (fontes.ler_status_bots(ids + list(cfg["monitoramento"]["intervalo_horas"])) if self.rede else {})
            ov = self._overrides if self._overrides is not None else (fontes.ler_overrides() if self.rede else {})
            estado = arquivos.ler(d, "fontes_estado.json", {})
            fontes.atualizar_de_bots(estado, registro, sb)
            if not (sb.get("receita") or {}).get("historico"):          # Receita ainda sem status publicado: usa o resumo que o bot gravou
                e = fontes.execucao_do_resumo_receita(os.path.join(d, "receita_resumo.md"))
                for fid in ("receita_cnpj", "ibge_cnefe", "ibge_censo_estabelecimentos") if e else ():
                    fontes.registrar_execucao(estado, fid, e["inicio"], e["fim"], "ok", e["encontrados"], mensagem=e["mensagem"], origem="arquivo:receita_resumo",
                                              sem_contagem=e["sem_contagem"])
            arquivos.gravar(d, "fontes_estado.json", estado)
            painel = fontes.painel(registro, estado, self.env, ov, self.agora)
            arquivos.gravar(d, "fontes.json", {"gerado_em": self.iso, "fontes": painel})
            return sb, painel
        r = self.etapa("fontes", _fontes)
        status_bots, painel_fontes = r if r else ({}, [])
        self._prog(1, 8, "Resolução de entidades")

        def _entidades():
            ant = (arquivos.ler(d, "entidades.json.gz", {}) or {}).get("relacoes")
            res, ev = entidades.resolver(lugares, pares, [x for x in decisoes if x.get("acao") in entidades.ACOES], ant, cfg["entidades"], self.iso)
            arquivos.gravar(d, "entidades.json.gz", res, gz=True)
            hist = arquivos.ler(d, "entidades_historico.json.gz", [])
            arquivos.gravar(d, "entidades_historico.json.gz", (hist + ev)[-entidades.LIMITE_HISTORICO:], gz=True)
            arquivos.gravar(d, "fusoes.json", {"gerado_em": self.iso, "fusoes": res["fusoes"]})
            arquivos.gravar(d, "revisao_entidades.json", {"gerado_em": self.iso, "pendentes": [
                {k: r[k] for k in ("a", "b", "nivel", "score", "motivo", "sinais", "canonico", "duplicado")} | {"nome_a": _nome(lugares, r["ida"]), "nome_b": _nome(lugares, r["idb"])}
                for r in entidades.fila_revisao(res, 200)]})
            return res
        ent = self.etapa("entidades", _entidades) or {"fusoes": {}, "relacoes": {}, "resumo": {}}
        self._prog(2, 8, "Proveniência por campo")

        def _prov():
            conf = {f["id"]: f["confiabilidade"] for f in painel_fontes} or {f["id"]: f.get("confiabilidade", 0.5) for f in registro}
            extras = arquivos.ler(d, "observacoes.json.gz", [])
            correcoes = [{"ref": x["ref"], "campo": x["campo"], "valor": x["valor"], "coletado_em": x.get("quando"), "url_fonte": ""}
                         for x in decisoes if x.get("acao") == "corrigir_campo" and x.get("ref") and x.get("campo")]
            todos = {}
            p = proveniencia.calcular(lugares, ent["fusoes"], extras, correcoes, conf, todos=todos)
            arquivos.gravar(d, "proveniencia.json.gz", p, gz=True)
            self._escolhidos = todos
            return p
        prov = self.etapa("proveniencia", _prov) or {"conflitos": [], "resumo": {}}
        self._prog(3, 8, "Score de qualidade")

        def _qual():
            q = qualidade.calcular(lugares, rev, ent, prov, cfg["qualidade"], self.agora)
            arquivos.gravar(d, "qualidade.json.gz", q, gz=True)
            return q
        qual = self.etapa("qualidade", _qual) or {}

        def _base():
            b = base.montar(getattr(self, "_escolhidos", {}) or {}, arquivos.ler(d, "social.json", {}) or {}, arquivos.ler(d, "wikidata.json", {}) or {},
                            arquivos.ler(d, "mencoes.json.gz", []) or [], qual, ent.get("fusoes", {}), self.iso)
            arquivos.gravar(d, "base.json.gz", b, gz=True)
            return b["resumo"]
        base_res = self.etapa("base", _base) or {}
        self._prog(4, 8, "Detecção de mudanças")

        def _mud():
            ant = arquivos.ler(d, "retrato_lugares.json.gz", None)
            atual = mudancas.retrato(lugares)
            ev, res = mudancas.comparar(ant, atual, self.iso)
            arquivos.gravar(d, "retrato_lugares.json.gz", atual, gz=True)
            hist = arquivos.ler(d, "mudancas.json.gz", {"eventos": []})
            arquivos.gravar(d, "mudancas.json.gz", {"ultima": res | {"quando": self.iso}, "eventos": mudancas.acumular(hist.get("eventos"), ev)}, gz=True)
            return res
        mud = self.etapa("mudancas", _mud)
        self._prog(5, 8, "Monitoramento e alertas")

        def _mon():
            cond = monitoramento.condicoes(status_bots, painel_fontes, cfg["monitoramento"], self.agora, ent.get("resumo"), prov.get("resumo"))
            al = monitoramento.atualizar(arquivos.ler(d, "alertas.json", {}).get("alertas", {}), cond, self.agora)
            arquivos.gravar(d, "alertas.json", {"gerado_em": self.iso, "alertas": al})
            return al
        alertas = self.etapa("monitoramento", _mon) or {}
        self._prog(6, 8, "Insights")

        def _ins():
            cob_n = arquivos.ler_dados(d, "coverage_neighborhoods", {}) or {}
            dados = {"metricas": (arquivos.ler_dados(d, "coverage_metrics", {}) or {}).get("metricas"), "distritos": cob_n.get("distritos"),
                     "categorias": (arquivos.ler_dados(d, "coverage_categories", {}) or {}).get("categorias"), "qualidade": qual, "entidades": ent,
                     "noticias": (arquivos.ler(d, "noticias.json", {}) or {}).get("itens"), "mencoes": arquivos.ler(d, "mencoes.json.gz", []),
                     "eventos": arquivos.ler_dados(d, "eventos", []), "fontes": painel_fontes, "mudancas": mud,
                     "receita_encerrados": ((arquivos.ler(d, "receita_situacao.json.gz", {}) or {}).get("resumo") or {}).get("encerrados")}
            i = insights.gerar(dados, self.agora)
            arquivos.gravar(d, "insights.json", {"gerado_em": self.iso, "insights": i})
            return i
        ins = self.etapa("insights", _ins) or []
        self._prog(7, 8, "Resumo")
        resumo = {"gerado_em": self.iso, "versao": VERSAO, "lugares_registros": len(lugares), "estabelecimentos": len(lugares) - len(ent.get("fusoes", {})),
                  "fontes": {s: sum(1 for f in painel_fontes if f["status"] == s) for s in fontes.STATUS_ROTULO}, "fontes_total": len(painel_fontes),
                  "entidades": ent.get("resumo", {}), "proveniencia": prov.get("resumo", {}), "qualidade": (qual or {}).get("resumo", {}),
                  "mudancas": mud, "alertas_ativos": sum(1 for a in alertas.values() if a["estado"] == "ativo"), "insights": len(ins),
                  "editorial": _contar(d, "mencoes.json.gz"), "noticias": len((arquivos.ler(d, "noticias.json", {}) or {}).get("itens") or []),
                  "social": _contar(d, "social.json", "referencias"), "enriquecimento": (arquivos.ler(d, "enriquecimento.json", {}) or {}).get("resumo"),
                  "sugestoes": _contar(d, "sugestoes.json", "itens"), "eventos": _eventos(arquivos.ler_dados(d, "eventos", []) or [], arquivos.ler(d, "noticias.json", {})),
                  "config": {k: self.cfg.get(k) for k in ("qualidade", "entidades", "editorial", "enriquecimento", "social", "monitoramento", "ia")},
                  "ia_provedor": self.env.get("TURIZ_IA_PROVEDOR") or self.cfg["ia"].get("provedor_padrao"),
                  "base": base_res, "etapas": self.resultado["etapas"], "falhas": self.falhas}
        arquivos.gravar(d, "resumo.json", resumo)
        log.gravar(d)
        self._prog(8, 8, "Concluído")
        return resumo


def _nome(lugares, i):
    if i is None:
        return ""
    if not hasattr(_nome, "_idx") or _nome._n != len(lugares):
        _nome._idx, _nome._n = {l["id"]: l["nome"] for l in lugares}, len(lugares)
    return _nome._idx.get(i, "")


def _eventos(evs, noticias) -> dict:
    """Números reais dos eventos captados (data/eventos.json) e das notícias classificadas como evento."""
    por_fonte, por_status = {}, {}
    for e in evs:
        por_fonte[e.get("fonte") or "?"] = por_fonte.get(e.get("fonte") or "?", 0) + 1
        por_status[e.get("status") or "?"] = por_status.get(e.get("status") or "?", 0) + 1
    itens = (noticias or {}).get("itens") or []
    return {"total": len(evs), "por_fonte": por_fonte, "por_status": por_status, "noticias_de_evento": sum(1 for n in itens if n.get("tipo") == "evento")}


def _contar(d, nome, chave=None):
    x = arquivos.ler(d, nome, None)
    if x is None:
        return 0
    return len(x.get(chave) or []) if chave and isinstance(x, dict) else len(x)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default="data")
    ap.add_argument("--sem-rede", action="store_true")
    a = ap.parse_args(argv)
    from bots.status import bot
    with bot("omnidata") as rep:
        m = Motor(a.dados, rede=not a.sem_rede, rep=rep)
        r = m.rodar()
        rep.contar(captados=r["estabelecimentos"], novos=(r.get("mudancas") or {}).get("novos", 0) or 0, falhas=len(m.falhas))
        rep.total_no_sistema(estabelecimentos=r["estabelecimentos"], fusoes=r["entidades"].get("fusoes_ativas", 0), conflitos=r["proveniencia"].get("conflitos", 0),
                             qualidade_media=r["qualidade"].get("media", 0), alertas=r["alertas_ativos"])
        if m.falhas:
            rep.aviso("etapas com falha: " + ", ".join(m.falhas))
        print({k: r[k] for k in ("estabelecimentos", "fontes", "alertas_ativos", "insights", "falhas")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
