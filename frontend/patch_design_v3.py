#!/usr/bin/env python3
"""Camada visual "v3": tokens e acabamento dark minimalista (estilo guias como o Airbnb) por cima da página. SÓ CSS: não toca em dados,
lógica, SVGs, imagens embutidas nem nos arquivos mais/*.

  python frontend/patch_design_v3.py <pagina_atual.html> <pagina_nova.html>

Saída: 0 = aplicada, 3 = já aplicada, 2 = </style> não achado."""
import sys

MARCA = "/* ===== DESIGN V3"

CSS = r'''
/* ===== DESIGN V3: tokens e acabamento (só CSS) ===== */
:root{--s1:4px;--s2:8px;--s3:12px;--s4:16px;--s5:20px;--s6:24px;--s8:32px;--s10:40px;--pad:20px;--r:16px;--r-lg:20px;
  --font-display:'Inter',-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;--font-body:'Inter',-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
/* tema claro: off-white quente, grafite no texto, dourado fosco nos destaques */
:root[data-theme="light"]{--bg:#FAF8F5;--surface:#FFFFFF;--surface-2:#F3EFE8;--line:rgba(26,27,28,.09);--ink:#1A1B1C;--ink-2:#6B7075;
  --brand:#1F4D3E;--brand-ink:#FFFFFF;--brand-soft:#F3EDE4;--gold:#9A7B3F;--gold-soft:#F3EDE4;--grad:#1F4D3E;--gold-grad:#9A7B3F;--dark-grad:#1F4D3E;
  --ok:#2E6B4E;--ok-soft:#E3EFE8;--shadow:none;--shadow-sm:none;--glow:none}
:root:not([data-theme="light"]),:root[data-theme="dark"]{
  --bg:#0E0F10;--surface:#16181A;--surface-2:#1E2124;--line:rgba(255,255,255,.08);
  --ink:#F5F4F0;--ink-2:#9EA3A8;
  --brand:#C9A86A;--gold:#C9A86A;--gold-grad:#C9A86A;--grad:#C9A86A;--brand-ink:#0E0F10;--brand-soft:rgba(201,168,106,.12);--gold-soft:rgba(201,168,106,.12);
  --dark-grad:#1F4D3E;--ok:#6FBF9E;--ok-soft:rgba(31,77,62,.55);--warn:#D9B96F;--warn-soft:rgba(201,168,106,.14);
  --scrim:rgba(0,0,0,.66);--shadow:none;--shadow-sm:none;--glow:none;
  --map-land:#121415;--map-block:#181B1C;--map-park:#16241E;--map-water:#14212A;
  --r:16px;--r-lg:20px;
  --font-display:'Inter',-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  --font-body:'Inter',-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  --bar-sombra:0 10px 30px rgba(0,0,0,.45);color-scheme:dark}
:root[data-theme="light"]{--font-display:'Inter',-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;--font-body:'Inter',-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;--r:16px;--r-lg:20px;--pad:20px}
body{font-family:var(--font-body);font-size:15px;line-height:1.5;color:var(--ink)}
::selection{background:#C9A86A;color:#0E0F10}
/* tipografia: contraste de pesos, títulos com tracking fechado, números tabulares */
h1,h2,h3{font-family:var(--font-display);font-weight:700;letter-spacing:-.02em;line-height:1.2}
h4{font-weight:600;letter-spacing:-.01em}
.m-sh h3,.sec>header h2{font-size:1.2rem;font-weight:700}
.sub,.m-meta,.note,.meta{font-weight:400;color:var(--ink-2)}
.m-nota,.m-meta,.v2-l3,.kv b,.stat b,.xpnum,.m-price,.dist,.kpi-line{font-variant-numeric:tabular-nums;font-feature-settings:"tnum"}
.m-nota{font-weight:500;color:var(--ink)}.m-nota>span:first-child{color:var(--gold)}
.eyebrow,.tag{color:var(--gold);font-weight:500}
/* respiro: margem lateral de 20 px (24 em tablet, 40 em desktop) e seções espaçadas */
.main{padding-inline:var(--pad);padding-top:var(--s5,20px)}
.hscroll{margin-inline:calc(var(--pad)*-1);padding-inline:var(--pad);scroll-padding-inline:var(--pad);gap:var(--s3,12px)}
.v2-car{gap:var(--s3,12px)}
.v2-car>.m-tcard{width:calc((100% - var(--s3,12px))/2.15);min-width:148px;max-width:260px}
.m-chips{margin-inline:calc(var(--pad)*-1);padding-inline:var(--pad)}
.v2-cats{margin-inline:calc(var(--pad)*-1);padding-inline:var(--pad)}
.m-sec,.sec{margin-top:var(--s8,32px)}
.m-sec+.m-sec{margin-top:var(--s8,32px)}
.m-metrics{margin-bottom:var(--s2)}
.m-metrics+.m-sec,.statrow+.m-sec,.m-metrics+section{margin-top:var(--s8,32px)}
.v2-top .m-ib{width:48px;height:48px;border-radius:50%;padding:0;flex:none}
.v2-l1{gap:var(--s2,8px)}
.m-sh{margin-bottom:var(--s4,16px)}
@media (min-width:720px){:root:not([data-theme="light"]),:root[data-theme="dark"],:root[data-theme="light"]{--pad:24px}.main{padding-top:var(--s6)}}
@media (min-width:1100px){:root:not([data-theme="light"]),:root[data-theme="dark"],:root[data-theme="light"]{--pad:40px}.main{padding-top:var(--s8)}}
/* superfícies sem borda pesada: fundo grafite, linha só como divisória */
.card,.pcard,.hrow,.feat,.stat,.m-row,.m-ev,.li,.list.card{border-color:transparent}
.card,.pcard,.hrow,.stat,.list.card{background:var(--surface);border-radius:var(--r-lg)}
.m-row,.m-ev{border-top:1px solid var(--line)}
.li{border-bottom:1px solid var(--line)}
.field input,.field textarea,.search{background:var(--surface-2);border:1px solid transparent;border-radius:14px}
.field input:focus,.field textarea:focus,.search:focus-within{border-color:var(--gold);box-shadow:0 0 0 3px rgba(201,168,106,.18)!important}
.v2-search{background:var(--surface-2);border-color:var(--line);box-shadow:0 6px 20px rgba(0,0,0,.35)!important}
/* fotografia como protagonista: cantos de 16–20 px, sem véu */
.ph,.m-ph,.m-thumb,.v2-card .ph{border-radius:var(--r)}
.hero{border-radius:0 0 var(--r-lg) var(--r-lg)}
.ph::after{display:none}
.m-tcard h4,.v2-l1 b{color:var(--ink)}
.m-tag,.rbadge{background:rgba(245,244,240,.92)!important;color:#0E0F10!important;border:0!important;border-radius:999px;font-weight:600;font-size:.72rem}
.heart{background:rgba(0,0,0,.32)!important;color:#fff!important;border:0!important;-webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px)}
.heart[aria-pressed="true"]{background:var(--gold)!important;color:#0E0F10!important}
/* botões e chips */
.btn{border-radius:12px;font-weight:600;min-height:48px;background:var(--gold);color:#0E0F10;box-shadow:none}
.btn.ghost{background:transparent;color:var(--ink);box-shadow:inset 0 0 0 1px var(--line)!important}
.btn.soft{background:var(--surface-2);color:var(--ink)}
.chip,.v2-cat{background:var(--surface);border:1px solid var(--line);color:var(--ink);border-radius:999px;font-weight:500}
.chip[aria-pressed="true"],.v2-cat[aria-pressed="true"]{background:var(--ink);color:#0E0F10;border-color:var(--ink)}
.tabs{background:var(--surface);border:0;border-radius:999px}
.tabs button[aria-selected="true"]{background:var(--surface-2);color:var(--ink)}
.tabs.seg>.ind{background:var(--surface-2)!important}
.tabs.seg>button[aria-selected="true"]{color:var(--ink)}
.ico,.ico.soft,.cat .c,.v2-cat .c,.avatar{background:var(--brand-soft);color:var(--gold)}
.v2-arrow{background:var(--surface-2);color:var(--ink)}
.pill.ok{background:var(--ok-soft);color:var(--ok)}
/* navegação: barra flutuante em cápsula, vidro, item ativo dourado */
.tabbar{background:color-mix(in srgb,var(--surface) 82%,transparent)!important;border:1px solid var(--line);border-radius:999px;box-shadow:var(--bar-sombra)!important;-webkit-backdrop-filter:blur(14px)!important;backdrop-filter:blur(14px)!important}
.tabbar button{font-size:10px!important;font-weight:500;color:var(--ink-2);border-radius:999px}
.tabbar button[aria-current="page"]{color:var(--gold);font-weight:600}
.ind{background:rgba(201,168,106,.14)!important;border-radius:999px}
@media (min-width:1100px){.side{background:var(--bg);border-right:1px solid var(--line)}.side .ind{background:var(--surface)!important}.side nav button[aria-current="page"]{color:var(--gold)}}
/* painéis e avisos */
#sheet .panel{background:var(--surface);border:0;border-radius:var(--r-lg) var(--r-lg) 0 0}
@media (min-width:720px){#sheet .panel{border-radius:var(--r-lg)}}
#toast{background:var(--surface-2);color:var(--ink);border:1px solid var(--line)}
/* micro-interações: toque com resposta suave, foco visível */
.m-tcard,.m-row,.m-ev,.pcard,.hrow,.btn,.chip,.v2-cat,.v2-arrow,.heart,.tabbar button{transition:transform .16s cubic-bezier(.2,.8,.2,1),background-color .2s,color .2s,opacity .2s}
.m-tcard:active,.m-row:active,.m-ev:active,.pcard:active,.hrow:active{transform:scale(.98)}
.btn:active,.chip:active,.v2-cat:active,.v2-arrow:active,.heart:active,.tabbar button:active{transform:scale(.94)}
.heart[aria-pressed="true"] .i{animation:v3pop .28s cubic-bezier(.2,.8,.2,1)}
@keyframes v3pop{0%{transform:scale(.7)}60%{transform:scale(1.25)}100%{transform:scale(1)}}
:focus-visible{outline:2px solid var(--gold);outline-offset:3px;border-radius:8px}
@media (hover:hover){.m-tcard:hover .ph img,.pcard:hover .ph img{transform:scale(1.03)}.ph img{transition:transform .5s cubic-bezier(.2,.8,.2,1)}}
@media (prefers-reduced-motion:reduce){.heart .i{animation:none!important}}
'''


def aplicar(html):
    if MARCA in html:
        return html, "ja"
    k = html.rfind("</style>")
    if k < 0:
        return html, "falta:style"
    return html[:k] + CSS + html[k:], "ok"


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    novo, st = aplicar(open(argv[1], encoding="utf-8").read())
    if st.startswith("falta"):
        print("ERRO:", st)
        return 2
    open(argv[2], "w", encoding="utf-8").write(novo)
    print("já aplicada" if st == "ja" else "design v3 aplicado")
    return 3 if st == "ja" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
