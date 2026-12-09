#!/usr/bin/env python3
"""Bot de imagens. Ex.: python coletar_imagens.py commons wikidata site commons_geo [--limite-sites 200] [--limite-celulas 50]
Guarda referências em data/imagens.json (versionado). Fontes em app/sources/imagens.py; o bot de fotos (coletar_fotos.py) baixa as
aprovadas e descarta logotipos, banners e fotos de marca."""
import argparse
import json
from datetime import datetime
from sqlalchemy import select
from app.db import Base, SessionLocal, engine
from app.ingest import upsert
from app.models import Imagem, Lugar
from app.restaurar import restaurar
from app.sources import imagens
from bots.status import bot


def exportar(db):
    def d(o):
        return {c.name: (v.isoformat() if isinstance(v := getattr(o, c.name), datetime) else v) for c in o.__table__.columns}
    with open("data/imagens.json", "w", encoding="utf-8") as f:
        json.dump([d(o) for o in db.scalars(select(Imagem).order_by(Imagem.lugar_fonte_id, Imagem.url))], f, ensure_ascii=False, indent=1)


FONTES = ["commons", "wikidata", "site", "commons_geo"]
PESO = {"commons": 10, "wikidata": 5, "site": 60, "commons_geo": 25}   # fatia da barra de progresso de cada fonte


def faixas(fontes: list[str]) -> dict[str, tuple[int, int]]:
    total, ini, saida = sum(PESO[f] for f in fontes), 0, {}
    for f in fontes:
        fim = ini + PESO[f] * 100 / total
        saida[f] = (round(ini), round(fim))
        ini = fim
    return saida


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fontes", nargs="+", choices=FONTES)
    ap.add_argument("--limite-sites", type=int, default=None, help="máximo de sites a visitar (teste)")
    ap.add_argument("--limite-celulas", type=int, default=None, help="máximo de células da grade no Commons por proximidade (teste)")
    a = ap.parse_args()
    a.fontes = [f for f in FONTES if f in a.fontes]
    with bot("imagens") as rep:
        _executar(a, rep)


def _executar(a, rep):
    rep.progresso(0, 0, atual="Carregando os dados")
    __import__("app.migrar", fromlist=["x"]).upgrade_head()
    restaurar()  # garante lugares e imagens atuais no banco
    falhas = []
    fx = faixas(a.fontes)
    with SessionLocal() as db:
        for f in a.fontes:
            try:
                with rep.faixa(*fx[f]):
                    if f == "commons":
                        rep.progresso(0, 1, atual="Wikimedia Commons", etapa="Fotos livres do Commons")
                        r = upsert(db, Imagem, imagens.coletar_commons())
                        print("commons", r)
                        rep.progresso(1, 1, atual="Wikimedia Commons")
                    elif f == "wikidata":
                        rep.progresso(0, 1, atual="Wikidata (itens casados pelo OMNIDATA)", etapa="Fotos da Wikidata")
                        r = upsert(db, Imagem, imagens.coletar_wikidata())
                        print("wikidata", r)
                        rep.progresso(1, 1, atual="Wikidata")
                    elif f == "site":
                        ls = [{"fonte": l.fonte, "fonte_id": l.fonte_id, "nome": l.nome, "lat": l.lat, "lon": l.lon, "site": l.site or ""}
                              for l in db.scalars(select(Lugar))]
                        alvos, origem = imagens.alvos_sites(ls, com_imagem=_com_foto(db))
                        print("alvos de site:", len(alvos), origem)
                        rep.definir(sites_para_visitar=len(alvos[:a.limite_sites]))
                        rep.progresso(0, 1, atual="Sites dos estabelecimentos", etapa="Capa dos sites")
                        regs, stats = imagens.coletar_sites(alvos, limite=a.limite_sites, progresso=rep.callback())
                        r = upsert(db, Imagem, regs)
                        print("site", r, stats)
                    else:
                        com = _com_foto(db)
                        ls = [{"fonte": l.fonte, "fonte_id": l.fonte_id, "nome": l.nome, "lat": l.lat, "lon": l.lon}
                              for l in db.scalars(select(Lugar)) if (l.fonte, l.fonte_id) not in com]
                        rep.progresso(0, 1, atual="Commons por proximidade", etapa="Fotos do Commons perto do lugar")
                        r = upsert(db, Imagem, imagens.coletar_commons_geo(ls, max_celulas=a.limite_celulas, progresso=rep.callback()))
                        print("commons_geo", r)
                    rep.contar(novos=r["novos"], atualizados=r["atualizados"])
            except Exception as exc:  # cada fonte é independente
                db.rollback()
                falhas.append(f)
                rep.aviso(f"fonte {f} falhou: {type(exc).__name__}")
                print(f"::warning::fonte {f} falhou: {type(exc).__name__}: {exc}")
        exportar(db)
        tot = {s: db.query(Imagem).filter(Imagem.status == s).count() for s in ("aprovada", "pendente")}
        rep.total_no_sistema(imagens=sum(tot.values()), lugares_com_imagem=db.query(Imagem.lugar_fonte_id).distinct().count())
        print("imagens:", tot, "| falhas:", falhas or "nenhuma")


def _com_foto(db) -> set:
    """Lugares que já têm imagem aprovada: ficam para o fim da fila (ou de fora, no Commons por proximidade)."""
    return {(f, i) for f, i in db.execute(select(Imagem.lugar_fonte, Imagem.lugar_fonte_id).where(Imagem.status == "aprovada")).all()}


if __name__ == "__main__":
    main()
