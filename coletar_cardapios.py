#!/usr/bin/env python3
"""Bot de cardápios. Ex.: python coletar_cardapios.py [--limite-sites 200]
Procura o cardápio oficial no site de cada lugar e guarda em data/cardapios.json (versionado): o link e, quando o site publica,
os pratos e preços lidos da página de cardápio ou do PDF do próprio estabelecimento (para o app mostrar sem sair dele).
Sites: o do cadastro (OSM) e, para quem não tem, o site OFICIAL achado pela busca própria do OMNIDATA (prova de nome + local)."""
import argparse
import json
from datetime import datetime
from sqlalchemy import select
from app.db import Base, SessionLocal, engine
from app.ingest import upsert
from app.models import Cardapio, Lugar
from app.restaurar import restaurar
from app.sources import cardapios
from app.sources.sites import sites_descobertos
from bots.status import bot


def exportar(db):
    def d(o):
        return {c.name: (v.isoformat() if isinstance(v := getattr(o, c.name), datetime) else v) for c in o.__table__.columns}
    with open("data/cardapios.json", "w", encoding="utf-8") as f:
        json.dump([d(o) for o in db.scalars(select(Cardapio).order_by(Cardapio.lugar_fonte_id, Cardapio.url))], f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limite-sites", type=int, default=None, help="máximo de sites a visitar (teste)")
    ap.add_argument("--dry-run", action="store_true", help="só mede quantos lugares têm cardápio; não grava nada")
    a = ap.parse_args()
    with bot("cardapios") as rep:
        _executar(a, rep)


def _executar(a, rep):
    rep.progresso(0, 0, atual="Carregando os dados")
    __import__("app.migrar", fromlist=["x"]).upgrade_head()
    restaurar()  # garante lugares e cardápios atuais no banco
    with SessionLocal() as db:
        ls, extra = [], sites_descobertos()
        for l in db.scalars(select(Lugar)):
            menu = (l.extra or {}).get("website:menu") or (l.extra or {}).get("menu:url") or ""
            site = l.site or extra.get((l.fonte, l.fonte_id), "")
            if site or menu:
                ls.append({"fonte": l.fonte, "fonte_id": l.fonte_id, "site": site, "menu_osm": menu, "nome": l.nome or ""})
        print(f"lugares com site ou cardápio no OSM: {len(ls)} (sites do OMNIDATA: {sum(1 for x in ls if x['site'] and (x['fonte'], x['fonte_id']) in extra)})")
        rep.definir(lugares_para_visitar=len(ls[:a.limite_sites]))
        regs, stats = cardapios.coletar(ls, limite=a.limite_sites, progresso=rep.callback())
        if a.dry_run:
            print("DRY-RUN", {**stats, "motivos_sem_resposta": dict(stats["motivos_sem_resposta"])}, "| plataformas:", {p: sum(1 for r in regs if r["plataforma"] == p) for p in sorted({r["plataforma"] for r in regs})},
                  "| com pratos lidos:", sum(1 for r in regs if r["itens"]), "| origens:", {o: sum(1 for r in regs if r["origem"] == o) for o in sorted({r["origem"] for r in regs})})
            return
        r = upsert(db, Cardapio, regs)
        print("cardapios", r, {**stats, "motivos_sem_resposta": dict(stats["motivos_sem_resposta"])})
        rep.contar(novos=r["novos"], atualizados=r["atualizados"])
        exportar(db)
        tot = {s: db.query(Cardapio).filter(Cardapio.status == s).count() for s in ("confirmado", "provavel")}
        rep.total_no_sistema(cardapios=sum(tot.values()), confirmados=tot["confirmado"])
        print("cardapios no banco:", tot)


if __name__ == "__main__":
    main()
