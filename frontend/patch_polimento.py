#!/usr/bin/env python3
"""TURIZ polimento visual: injeta frontend/polimento/polimento.css e polimento.js no protótipo (turiz.html) como a última camada.

Corrige o que a revisão visual encontrou e padroniza a interface, sem mexer em dados, rotas ou ações:
  - chip escolhido invisível no modo claro (texto branco em fundo branco: "Todos", "Tudo", "Qualquer");
  - ícones vazios na seção "Empreendedor" de Configurações (o desenho só existia dentro do painel);
  - painel da empresa quebrado no computador (conteúdo na coluna estreita, menu na larga);
  - abas: um só estilo (trilho neutro e pílula elevada que desliza), sem quebra de linha nem texto cortado; rolagem com bordas esmaecidas;
  - filtros: chips do mesmo tamanho, visto na escolha, rodapé fixo com "Limpar" e "Ver resultados";
  - ícones em molduras com tamanho exato; selo de "foto ilustrativa" legível; estrelas vazias visíveis; texto dourado legível sobre foto;
  - animações que se perdiam ao redesenhar a tela (chips, interruptores, menu do painel, aviso de cookies), respeitando "Reduzir animações".

Idempotente e substituível: o que estiver entre os marcadores INI/FIM é trocado pela versão atual dos arquivos.
Precisa das camadas anteriores (patch_empreendedor.py e patch_master.py). Uso: python3 patch_polimento.py turiz.html"""
import pathlib
import re
import sys

AQUI = pathlib.Path(__file__).resolve().parent / "polimento"
CSS_INI, CSS_FIM = "/* ===== TURIZ POLIMENTO CSS INI ===== */", "/* ===== TURIZ POLIMENTO CSS FIM ===== */"
JS_INI, JS_FIM = "/* ===== TURIZ POLIMENTO JS INI ===== */", "/* ===== TURIZ POLIMENTO JS FIM ===== */"
ANCORA_JS = "applyDemo(PROTO?demoPref():false);"
PRECISA = ["/* ===== TURIZ PRIVACIDADE ===== */", "/* ===== TURIZ EMPREENDEDOR ===== */", "function placeSegs(", "PNL.settingsHtml"]


def bloco(h: str, ini: str, fim: str, conteudo: str, ancora: str, nome: str) -> str:
    novo = ini + "\n" + conteudo.rstrip() + "\n" + fim + "\n"
    if ini in h:
        if h.count(ini) != 1 or h.count(fim) != 1:
            sys.exit(f"patch_polimento: marcadores de {nome} repetidos ou incompletos")
        return re.sub(re.escape(ini) + r".*?" + re.escape(fim) + r"\n?", lambda _m: novo, h, count=1, flags=re.S)
    n = h.count(ancora)
    if n != 1:
        sys.exit(f"patch_polimento: âncora de {nome} encontrada {n}x (esperado 1). O protótipo mudou: ajuste o patch.")
    return h.replace(ancora, novo + ancora)


def main(caminho: str) -> None:
    p = pathlib.Path(caminho)
    h = p.read_text(encoding="utf-8")
    falta = [m for m in PRECISA if m not in h]
    if falta:
        sys.exit(f"patch_polimento: aplique antes as outras camadas (faltando: {falta})")
    css = (AQUI / "polimento.css").read_text(encoding="utf-8")
    js = (AQUI / "polimento.js").read_text(encoding="utf-8")
    if "</script" in js.lower() or "</style" in css.lower():
        sys.exit("patch_polimento: o código contém '</script' ou '</style'")
    h = bloco(h, JS_INI, JS_FIM, js, ANCORA_JS, "JS")
    # CSS: antes do último </style>, para vir depois de todas as camadas
    if CSS_INI in h:
        h = bloco(h, CSS_INI, CSS_FIM, css, "", "CSS")
    else:
        i = h.rfind("</style>")
        if i < 0:
            sys.exit("patch_polimento: </style> não encontrado")
        h = h[:i] + CSS_INI + "\n" + css.rstrip() + "\n" + CSS_FIM + "\n" + h[i:]
    p.write_text(h, encoding="utf-8")
    print("TURIZ polimento aplicado:", len(js) // 1024, "KB de JS,", len(css) // 1024, "KB de CSS")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
