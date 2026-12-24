"""Monta o pacote estático do TURIZ V3 (camada visual) a partir do pacote do TURIZ V2.

O V3 tem os mesmos dados, a mesma busca e as mesmas regras do V2; muda a estrutura das telas Início, Explorar e Lugar.
Nem o pacote V2 nem o app publicado (Turiz 3) são alterados: este script copia o pacote V2 para --saida e, no index.html da cópia,

  - atualiza o módulo V2 embutido com frontend/v2/turiz_v2.js (a V3 usa funções que ele exporta);
  - acrescenta os ícones de frontend/v3/icones.svg ao sprite do app;
  - acrescenta frontend/v3/turiz_v3.css e frontend/v3/turiz_v3.js depois do módulo V2;
  - troca o nome "Turiz V2" por "Turiz V3" (título, splash, login e menu; o logotipo não muda).

Uso:
  python frontend/build_v2.py --html <index.html do Turiz 3> --extras <pasta mais/> --saida build/turiz-v2-app
  python frontend/build_v3.py --v2 build/turiz-v2-app --saida build/turiz-v3-app

Sem rede e sem dado novo. Falha (código 1) se encontrar algo que pareça CNPJ/CPF no que vai ser publicado.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AQUI = os.path.join(RAIZ, "frontend", "v3")
V2_JS = os.path.join(RAIZ, "frontend", "v2", "turiz_v2.js")
sys.path.insert(0, os.path.join(RAIZ, "frontend"))
from build_v2 import checar_privacidade  # noqa: E402  mesma checagem do V2

META_BUSCA = ('<meta name="claude:search" content="Turiz V3 é um guia para descobrir restaurantes, bares, cafés, festas e eventos em São Paulo. '
              'Busca em linguagem natural (prato, cozinha, bairro, experiência), lugares com foto em destaque, listas por distância, '
              'regiões e roteiros a pé, e a origem de cada informação na página do lugar. Visual claro com detalhes dourados.">')


def ler(p: str) -> str:
    with open(p, encoding="utf-8") as f:
        return f.read()


def trocar(html: str, de: str, para: str, n: int = 1) -> str:
    """Troca exatamente n ocorrências; falha se o app mudou e o trecho não existe mais."""
    if html.count(de) != n:
        raise SystemExit(f"esperava {n} ocorrência(s) de {de[:70]!r}, achei {html.count(de)}")
    return html.replace(de, para)


def icones() -> str:
    s = re.sub(r"<!--.*?-->", "", ler(os.path.join(AQUI, "icones.svg")), flags=re.S).strip()
    simbolos = re.findall(r"<symbol\b.*?</symbol>", s, flags=re.S)
    if not simbolos or "".join(simbolos).replace("\n", "") != s.replace("\n", ""):
        raise SystemExit("icones.svg deve conter só elementos <symbol>")
    if re.search(r"<script|on\w+=|href=", s, re.I):
        raise SystemExit("icones.svg não pode ter script, eventos ou links")
    return "".join(simbolos)


def montar(v2: str, saida: str) -> dict:
    if not os.path.isfile(os.path.join(v2, "index.html")):
        raise SystemExit(f"{v2}/index.html não existe: monte o V2 antes (frontend/build_v2.py)")
    if os.path.abspath(v2) == os.path.abspath(saida):
        raise SystemExit("--saida precisa ser diferente de --v2 (o pacote V2 não é alterado)")
    if os.path.exists(saida):
        shutil.rmtree(saida)
    shutil.copytree(v2, saida)
    html = ler(os.path.join(saida, "index.html"))

    js2, css3, js3 = ler(V2_JS), ler(os.path.join(AQUI, "turiz_v3.css")), ler(os.path.join(AQUI, "turiz_v3.js"))
    for nome, txt in (("turiz_v2.js", js2), ("turiz_v3.js", js3)):
        if "</script" in txt.lower():
            raise SystemExit(f"{nome} não pode conter </script>")
    if "</style" in css3.lower():
        raise SystemExit("turiz_v3.css não pode conter </style>")

    # módulo V2 atualizado (mesmo arquivo do repositório)
    m = re.search(r'<script id="turiz-v2">(.*?)</script>', html, flags=re.S)
    if not m:
        raise SystemExit("módulo V2 não encontrado no pacote")
    html = html[:m.start(1)] + js2 + html[m.end(1):]
    fim = html.index("</script>", html.index('<script id="turiz-v2">')) + len("</script>")
    html = html[:fim] + f'<style id="turiz-v3-css">{css3}</style><script id="turiz-v3">{js3}</script>' + html[fim:]

    # ícones próprios no sprite
    i = html.index("<defs>") + len("<defs>")
    html = html[:i] + icones() + html[i:]

    # nome da versão (o logotipo continua o mesmo)
    html = re.sub(r'<meta name="claude:search" content="[^"]*">', "", html, count=1)
    html = trocar(html, "<title>Turiz V2</title>", "<title>Turiz V3</title>" + META_BUSCA)
    html = trocar(html, '<span class="wordmark">Turiz V2</span>', '<span class="wordmark">Turiz<span class="v3-ver">V3</span></span>')
    html = trocar(html, "Turiz V2", "Turiz V3", 4)

    with open(os.path.join(saida, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)

    problemas = []
    for raiz, _, fs in os.walk(saida):
        for f in fs:
            if f.endswith((".json", ".html")):
                problemas += checar_privacidade(os.path.relpath(os.path.join(raiz, f), saida), ler(os.path.join(raiz, f)))
    tam = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(saida) for f in fs)
    return {"arquivos": sum(len(fs) for _, _, fs in os.walk(saida)), "mb": round(tam / 1048576, 1),
            "html_mb": round(os.path.getsize(os.path.join(saida, "index.html")) / 1048576, 2), "problemas_privacidade": problemas}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--v2", default=os.path.join(RAIZ, "build", "turiz-v2-app"), help="pacote do V2 (saída de frontend/build_v2.py)")
    ap.add_argument("--saida", default=os.path.join(RAIZ, "build", "turiz-v3-app"))
    a = ap.parse_args(argv)
    r = montar(a.v2, a.saida)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 1 if r["problemas_privacidade"] else 0


if __name__ == "__main__":
    sys.exit(main())
