#!/usr/bin/env python3
"""Confere no Google Safe Browsing os sites dos lugares e os links de eventos/ingressos (golpe, malware, phishing).

  python scripts/verificar_links.py [--saida data/links_suspeitos.json]
Precisa de GOOGLE_SAFE_BROWSING_KEY. Sem ela, avisa e sai com código 0 (não quebra o pipeline).
Só grava URLs marcadas como perigosas (endereços públicos de sites), nunca dados de pessoas."""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy import select  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.migrar import upgrade_head  # noqa: E402
from app.models import Evento, Lugar  # noqa: E402
from app.integracoes import base, qualidade  # noqa: E402


def coletar_urls(db) -> dict[str, list]:
    usos: dict[str, list] = {}
    for i, site in db.execute(select(Lugar.id, Lugar.site).where(Lugar.site != "")):
        usos.setdefault(site, []).append(f"lugar:{i}")
    for i, url, ingresso in db.execute(select(Evento.id, Evento.url, Evento.ingresso_url)):
        for u in {url, ingresso} - {""}:
            usos.setdefault(u, []).append(f"evento:{i}")
    return usos


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default="data/links_suspeitos.json")
    a = ap.parse_args(argv)
    if not qualidade.SAFE_BROWSING.configurado():
        print("GOOGLE_SAFE_BROWSING_KEY ausente: verificação pulada.")
        return 0
    upgrade_head()
    with SessionLocal() as db:
        usos = coletar_urls(db)
    try:
        achados = qualidade.verificar_links(list(usos))
    except base.Indisponivel as exc:
        print(f"Safe Browsing indisponível: {exc}")
        return 1
    rel = {"verificado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "urls_verificadas": len(usos),
           "suspeitas": [{"url": u, "ameaca": t, "usado_em": usos.get(u, [])} for u, t in sorted(achados.items())]}
    os.makedirs(os.path.dirname(a.saida) or ".", exist_ok=True)
    with open(a.saida, "w", encoding="utf-8") as f:
        json.dump(rel, f, ensure_ascii=False, indent=1)
    print(f"{len(usos)} URLs verificadas, {len(achados)} suspeitas -> {a.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
