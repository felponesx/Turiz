#!/usr/bin/env python3
"""Push (OneSignal) dos eventos que entraram no Turiz desde N minutos atrás, um aviso por categoria,
só para quem segue a categoria no app (tag categoria_<slug>=1).

  python scripts/alertar_eventos.py [--desde-minutos 90] [--url-app https://...] [--simular]
Precisa de ONESIGNAL_APP_ID e ONESIGNAL_API_KEY. Sem elas, avisa e sai com código 0."""
import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy import select  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.migrar import upgrade_head  # noqa: E402
from app.models import Evento  # noqa: E402
from app.eventos import consulta  # noqa: E402
from app.integracoes import base, notificacoes  # noqa: E402

MAX_AVISOS = 6          # nunca mais que isso por rodada (evita enxurrada de push)


def eventos_novos(db, desde: datetime, agora: datetime) -> list[dict]:
    st = select(Evento).where(Evento.coletado_em >= desde, Evento.status == "agendado", Evento.inicio >= agora).order_by(Evento.inicio)
    return consulta.serializar(db, list(db.scalars(st)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde-minutos", type=int, default=90)
    ap.add_argument("--url-app", default=os.getenv("TURIZ_URL_APP", ""))
    ap.add_argument("--simular", action="store_true", help="só mostra o que seria enviado")
    a = ap.parse_args(argv)
    if not a.simular and not notificacoes.configurado():
        print("ONESIGNAL_APP_ID/ONESIGNAL_API_KEY ausentes: alertas pulados.")
        return 0
    upgrade_head()
    agora = datetime.now(timezone.utc)
    with SessionLocal() as db:
        evs = eventos_novos(db, agora - timedelta(minutes=a.desde_minutos), agora)
    print(f"{len(evs)} eventos novos")
    if a.simular or not evs:
        return 0
    por_cat = {}
    for e in evs:
        cats = [c for c in e.get("categorias") or [] if isinstance(c, dict)]
        principal = next((c for c in cats if c.get("primaria")), cats[0] if cats else None)      # um aviso por evento, não um por categoria
        if principal and principal.get("slug"):
            por_cat.setdefault(principal["slug"], []).append(e)
    escolhidas = sorted(por_cat, key=lambda s: -len(por_cat[s]))[:MAX_AVISOS]
    try:
        res = notificacoes.alertar_eventos_novos([{**e, "categorias": [s]} for s in escolhidas for e in por_cat[s]], a.url_app)
    except base.Indisponivel as exc:
        print(f"OneSignal indisponível: {exc}")
        return 1
    for r in res:
        print(f"categoria {r['categoria']}: {r['eventos']} eventos, enviado={r['enviado']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
