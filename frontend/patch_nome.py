#!/usr/bin/env python3
"""Troca o nome do app para "Turiz 3": título da página, marca (wordmark) das telas, boas-vindas e rótulo do logotipo.
O logotipo (desenho) não muda, e os textos legais ficam como estão (citam o TURIZ como marca/empresa).

  python frontend/patch_nome.py <pagina_atual.html> <pagina_nova.html>

Idempotente. Saída: 0 remendada, 3 já estava, 2 nenhum trecho esperado achado."""
import re
import sys

NOME = "Turiz 3"
TROCAS = [
    (r"<title>[^<]*</title>", f"<title>{NOME}</title>"),
    (r'(<h1 class="wordmark sp-word">)TURIZ(<)', rf"\g<1>{NOME}\g<2>"),
    (r'(<h1 class="wordmark" style="font-size:1\.6rem">)TURIZ(<)', rf"\g<1>{NOME}\g<2>"),
    (r'(<span class="wordmark">)TURIZ(<)', rf"\g<1>{NOME}\g<2>"),
    (r'aria-label="Logo TURIZ"', f'aria-label="Logo {NOME}"'),
    (r"Bem-vindo\(a\) ao TURIZ", f"Bem-vindo(a) ao {NOME}"),
]


def remendar(html):
    novo, n = html, 0
    for pad, rep in TROCAS:
        novo, k = re.subn(pad, rep, novo)
        n += k
    if novo == html:
        return html, ("ja" if f"<title>{NOME}</title>" in html else "falta:nenhum trecho")
    return novo, "ok"


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    novo, st = remendar(open(argv[1], encoding="utf-8").read())
    if st.startswith("falta"):
        print("ERRO:", st)
        return 2
    open(argv[2], "w", encoding="utf-8").write(novo)
    print("já remendada" if st == "ja" else f"nome trocado para {NOME}")
    return 3 if st == "ja" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
