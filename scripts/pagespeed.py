#!/usr/bin/env python3
"""Nota do Google PageSpeed Insights (Lighthouse) para uma página publicada.

  python scripts/pagespeed.py https://exemplo.com/turiz.html [--estrategia mobile|desktop] [--minimo 50]
PAGESPEED_API_KEY é opcional (só aumenta a cota). Sai com código 1 se alguma nota ficar abaixo de --minimo."""
import argparse
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.integracoes import base, qualidade  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--estrategia", default="mobile", choices=["mobile", "desktop"])
    ap.add_argument("--minimo", type=int, default=0)
    a = ap.parse_args(argv)
    if not a.url.startswith("https://"):
        print("a URL precisa ser https")
        return 2
    try:
        notas = qualidade.pagespeed(a.url, a.estrategia)
    except base.Indisponivel as exc:
        print(f"PageSpeed indisponível: {exc}")
        return 1
    for c, n in sorted(notas.items()):
        print(f"{c:16} {n:3d}")
    baixas = [c for c, n in notas.items() if n < a.minimo]
    if baixas:
        print(f"abaixo de {a.minimo}: {', '.join(baixas)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
