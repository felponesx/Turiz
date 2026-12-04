#!/usr/bin/env python3
"""Turiz Empreendedor: injeta o painel da empresa no protótipo (turiz.html).

Faz seis coisas, sem mexer no resto do app: (1) CSS do painel (escopo .emp); (2) os módulos JS em frontend/empreendedor/*.js; (3) a rota "emp"
como tela cheia (FLOW); (4) a ação data-act="emp:..." no despachante de ações; (5) a seção EMPREENDEDOR em Configurações; (6) o lado de quem descobre
lugares (emp-app.js): o perfil da empresa aprovada na tela do lugar (aba Sobre e Cardápio), resgate de cupom, "Meus cupons" e a medição anônima
(perfil_view, endereco_click, rota_aberta, interesse...), com 3 ganchos pequenos em V.place e go(). O logout também limpa o estado do painel. Os dados de exemplo (emp-demo.js) ficam entre /*EMP-DEMO-INI*/ e /*EMP-DEMO-FIM*/ e são removidos por build_producao.py.
Idempotente. Uso: python3 patch_empreendedor.py turiz.html"""
import pathlib
import re
import sys

AQUI = pathlib.Path(__file__).resolve().parent / "empreendedor"
MARCA = "/* ===== TURIZ EMPREENDEDOR ===== */"
MODULOS = ["emp-core.js", "emp-visao.js", "emp-empresa.js", "emp-conteudo.js", "emp-mkt.js", "emp-mais.js", "emp-app.js", "emp-demo.js"]


def trocar(h: str, antigo: str, novo: str, nome: str, vezes: int = 1) -> str:
    n = h.count(antigo)
    if n != vezes:
        sys.exit(f"patch_empreendedor: âncora '{nome}' encontrada {n}x (esperado {vezes}). O protótipo mudou: ajuste o patch.")
    return h.replace(antigo, novo)


def main(caminho: str) -> None:
    p = pathlib.Path(caminho)
    h = p.read_text(encoding="utf-8")
    if MARCA in h:
        print("já aplicado")
        return
    css = (AQUI / "emp.css").read_text(encoding="utf-8")
    js = "\n".join((AQUI / m).read_text(encoding="utf-8") for m in MODULOS)
    if "</script" in js.lower():
        sys.exit("patch_empreendedor: o JS contém '</script'")
    h = trocar(h, 'const FLOW=["splash","login","prefs"];', 'const FLOW=["splash","login","prefs","emp"];', "FLOW")
    h = trocar(h, '    case"toast":toast(p.slice(1).join(":"));break;', '    case"emp":PNL.act(p,el);break;\n    case"toast":toast(p.slice(1).join(":"));break;', "act")
    h = trocar(h, '    case"logout":if(!PROTO)api("/conta/logout",{method:"POST"});', '    case"logout":PNL.reset();if(!PROTO)api("/conta/logout",{method:"POST"});', "logout")
    h = trocar(h, ':""}<h2 style="font-size:1rem;margin:20px 0 8px">Notificações</h2>', ':""}${PNL.settingsHtml()}<h2 style="font-size:1rem;margin:20px 0 8px">Notificações</h2>', "settings")
    h = trocar(h, "${placePreview(p,evs)}<p class=\"note\" style=\"margin-top:12px\">", "${PNLPUB.secao(p)}${placePreview(p,evs)}<p class=\"note\" style=\"margin-top:12px\">", "lugar-sobre")
    h = trocar(h, 'else if(t==="cardapio")body=cardReal(p)+', 'else if(t==="cardapio")body=PNLPUB.cardapio(p)+cardReal(p)+', "lugar-cardapio")
    h = trocar(h, "  S.route={n,id};render();scrollTop0();\n", "  S.route={n,id};window.PNLPUB&&PNLPUB.rota(n,id);render();scrollTop0();\n", "go")
    h = trocar(h, "applyDemo(PROTO?demoPref():false);", MARCA + "\n" + js + "\napplyDemo(PROTO?demoPref():false);", "init")
    h = trocar(h, "</style>", css + "\n</style>", "style")
    p.write_text(h, encoding="utf-8")
    print("Turiz Empreendedor aplicado:", len(js) // 1024, "KB de JS,", len(css) // 1024, "KB de CSS")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
