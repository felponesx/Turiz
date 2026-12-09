#!/usr/bin/env python3
"""Completa bairro/CEP/rua dos lugares via Nominatim (1 req/s). Retomável: marca extra.nominatim.
Ex.: python coletar_enderecos.py --max-minutos 150"""
import argparse
import time
import httpx
from sqlalchemy import select
from app import escala
from app.db import Base, SessionLocal, engine
from app.models import Lugar
from app.restaurar import restaurar
from app.sources import enderecos, geocoder_rapido
from coletar import exportar
from bots.status import bot


MAX_MINUTOS = 330   # o workflow dá 350 min ao job (limite do GitHub: 360)


def planejar_lote(pendentes, limite, max_minutos, pausa=enderecos.PAUSA):
    """(alvo, nota). `limite`: teto de lugares por execução (--limite ou `lotes.enderecos_por_execucao` do cobertura_config.yml; None = sem teto).
    A Nominatim aceita no máximo 1 consulta por segundo no total (política de uso): não há paralelismo aqui, então o que cabe numa execução
    é `max_minutos * 60 / pausa`. Se o teto configurado passa disso, o tempo manda, e o resto fica para as próximas execuções (retomável)."""
    alvo = pendentes[:limite] if limite else list(pendentes)
    cabem = int(max_minutos * 60 / pausa)
    nota = None
    if len(alvo) > cabem:
        nota = (f"{len(alvo)} lugares no lote, mas em {max_minutos:g} min cabem ~{cabem} consultas (1 por {pausa:g} s, limite da Nominatim); "
                f"o restante continua nas próximas execuções")
    return alvo, nota


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-minutos", type=float, default=150)
    ap.add_argument("--limite", type=int, default=None, help="máximo de lugares nesta execução (padrão: lotes.enderecos_por_execucao do cobertura_config.yml)")
    a = ap.parse_args()
    a.max_minutos = min(a.max_minutos, MAX_MINUTOS)          # acima disso o job do GitHub (6 h) cortaria antes de gravar os dados
    with bot("enderecos") as rep:
        _executar(a, rep)


def _executar(a, rep):
    rep.progresso(0, 0, atual="Carregando os dados")
    __import__("app.migrar", fromlist=["x"]).upgrade_head()
    restaurar()
    fim = time.time() + a.max_minutos * 60
    cli = enderecos.novo_cliente()
    feitos = alterados = erros = 0
    with SessionLocal() as db:
        # 1) passe local por CEP (data/ceps_sp.csv, se existir): sem rede, então não gasta o limite de 1 consulta/s da Nominatim
        local = enderecos.passe_local(db.scalars(select(Lugar).order_by(Lugar.id)), geocoder_rapido.GeocoderRapido())
        if local["coordenada"] or local["bairro"]:
            db.commit()
            print(f"passe local por CEP: {local['coordenada']} coordenada(s) aproximada(s), {local['bairro']} bairro(s)")
            rep.definir(resolvidos_localmente=local["coordenada"] + local["bairro"])
        # 2) o que continua incompleto vai para a Nominatim
        pendentes = [l for l in db.scalars(select(Lugar).order_by(Lugar.id))
                     if not (l.extra or {}).get("nominatim") and l.lat is not None and (not l.bairro or not l.cep or not l.endereco)]
        alvo, nota = planejar_lote(pendentes, a.limite or escala.carregar().enderecos_por_execucao, a.max_minutos)
        print(f"pendentes: {len(pendentes)} | lote desta execução: {len(alvo)}")
        rep.definir(pendentes=len(pendentes))
        if nota:
            print(f"::notice::{nota}")
            rep.log(nota)
        for l in alvo:
            if time.time() > fim:
                print("tempo máximo atingido; o restante fica para a próxima execução")
                rep.aviso("tempo máximo atingido; o restante continua na próxima execução")
                break
            rep.progresso(feitos, len(alvo), atual=f"{l.nome}")
            try:
                dados = enderecos.reverso(l.lat, l.lon, cli)
            except httpx.HTTPError as exc:
                erros += 1
                rep.contar(falhas=1)
                print(f"::warning::{l.fonte_id}: {exc}")
                if erros >= 20:
                    print("muitos erros seguidos; parando")
                    break
                time.sleep(5)
                continue
            erros = 0
            mudou = enderecos.aplicar(l, dados)
            alterados += mudou
            if mudou:
                rep.contar(completados=1)
                rep.item(f"{l.nome} → {l.bairro or '?'}" + (f", CEP {l.cep}" if l.cep else ""))
            l.extra = {**(l.extra or {}), "nominatim": "ok"}
            feitos += 1
            if feitos % 200 == 0:
                db.commit()
                print(f"  {feitos} consultados, {alterados} completados")
            time.sleep(enderecos.PAUSA)
        db.commit()
        if alvo and feitos == 0:
            rep.aviso("nenhuma consulta à Nominatim funcionou nesta execução")
        exportar(db)
        total = db.query(Lugar).count()
        rep.definir(consultados=feitos)
        rep.total_no_sistema(lugares=total, com_bairro=db.query(Lugar).filter(Lugar.bairro != "").count(),
                             com_cep=db.query(Lugar).filter(Lugar.cep != "").count(), com_rua=db.query(Lugar).filter(Lugar.endereco != "").count())
        print(f"consultados: {feitos} | completados: {alterados}")
        print(f"bairro: {db.query(Lugar).filter(Lugar.bairro != '').count()}/{total} | cep: {db.query(Lugar).filter(Lugar.cep != '').count()}/{total} | rua: {db.query(Lugar).filter(Lugar.endereco != '').count()}/{total}")


if __name__ == "__main__":
    main()
