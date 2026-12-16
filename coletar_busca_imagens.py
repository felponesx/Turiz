#!/usr/bin/env python3
"""Robô de pesquisa de imagens (veja app/sources/busca_imagens.py).

  python coletar_busca_imagens.py [commons openverse eventos] [--limite 400] [--pausa 1.0]

Pesquisa fotos para os lugares SEM foto própria aprovada (os mais completos primeiro) e a capa dos eventos futuros sem imagem.
Grava referências em data/imagens.json e a capa dos eventos no snapshot de eventos. Lugar pesquisado sem sucesso só volta à
fila depois de DIAS_ESPERA dias (data/busca_imagens.json). O bot de fotos baixa e adapta ao bloco do app depois."""
import argparse
import json
import os
import sys
from datetime import date, timedelta
from sqlalchemy import select
from app.db import SessionLocal
from app.ingest import upsert
from app.models import Evento, Imagem, Lugar
from app.restaurar import restaurar
from app.sources import busca_imagens as B
from bots.status import bot

FILA = "data/busca_imagens.json"
DIAS_ESPERA = 30


def ler_fila(hoje: date) -> dict:
    try:
        d = json.load(open(FILA, encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    corte = (hoje - timedelta(days=DIAS_ESPERA)).isoformat()
    return {k: v for k, v in (d.get("pesquisados") or {}).items() if isinstance(v, dict) and v.get("em", "") >= corte}


def gravar_fila(pesq: dict):
    with open(FILA + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"dias_espera": DIAS_ESPERA, "pesquisados": dict(sorted(pesq.items()))}, f, ensure_ascii=False, indent=0)
    os.replace(FILA + ".tmp", FILA)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("fontes", nargs="*", default=["commons", "openverse", "eventos"], choices=["commons", "openverse", "eventos"])
    ap.add_argument("--limite", type=int, default=400, help="máximo de lugares pesquisados nesta rodada")
    ap.add_argument("--pausa", type=float, default=1.0)
    a = ap.parse_args(argv)
    with bot("busca_imagens") as rep:
        return _executar(a, rep)


def _executar(a, rep):
    rep.progresso(0, 0, atual="Carregando os dados")
    __import__("app.migrar", fromlist=["x"]).upgrade_head()
    restaurar()
    hoje = date.today()
    pesq = ler_fila(hoje)
    with SessionLocal() as db:
        fontes_l = [f for f in a.fontes if f in ("commons", "openverse")]
        if fontes_l:
            com_foto = {(i.lugar_fonte, i.lugar_fonte_id) for i in db.scalars(select(Imagem).where(Imagem.status == "aprovada"))}
            lugares = [{"fonte": l.fonte, "fonte_id": l.fonte_id, "nome": l.nome, "lat": l.lat, "lon": l.lon, "bairro": l.bairro,
                        "site": l.site, "telefone": l.telefone, "horario": l.horario, "endereco": l.endereco, "extra": l.extra or {}}
                       for l in db.scalars(select(Lugar))]
            recentes = {tuple(k.split(":", 1)) for k in pesq}
            alvo = B.fila(lugares, com_foto, recentes)
            rep.definir(lugares_sem_foto=len(alvo), lugares_nesta_rodada=min(a.limite, len(alvo)))
            with rep.faixa(0, 85 if "eventos" in a.fontes else 100):
                regs, st, feitos = B.pesquisar_lugares(alvo, fontes=fontes_l, limite=a.limite, pausa=a.pausa, progresso=rep.callback())
            r = upsert(db, Imagem, regs)
            achou = {}
            for g in regs:
                achou[(g["lugar_fonte"], g["lugar_fonte_id"])] = achou.get((g["lugar_fonte"], g["lugar_fonte_id"]), 0) + 1
            for k in feitos:
                pesq[f"{k[0]}:{k[1]}"] = {"em": hoje.isoformat(), "fotos": achou.get(k, 0)}
            gravar_fila(pesq)
            print("lugares:", st, "| tabela:", r)
            rep.contar(novos=r["novos"], atualizados=r["atualizados"], lugares_com_foto_nova=st["com_foto_nova"])
            if st["openverse_parou"]:
                rep.aviso("Openverse pediu para esperar (limite de pedidos): o resto da rodada seguiu só com o Commons")
            __import__("coletar_imagens").exportar(db)
        if "eventos" in a.fontes:
            with rep.faixa(85 if fontes_l else 0, 100):
                evs = list(db.scalars(select(Evento).where(Evento.imagem_url == "")))
                st_e = B.capa_de_eventos(evs, progresso=rep.callback())
            db.commit()
            print("eventos:", st_e)
            rep.contar(eventos_com_capa_nova=st_e["achadas"])
            if st_e["achadas"]:
                __import__("coletar").exportar(db)
        tot_l = len({(i.lugar_fonte, i.lugar_fonte_id) for i in db.scalars(select(Imagem).where(Imagem.status == "aprovada"))})
        rep.total_no_sistema(lugares_com_foto_aprovada=tot_l)
        print(f"lugares com foto aprovada no total: {tot_l}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
