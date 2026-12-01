import os
import re

from bots import registry

RAIZ = os.path.join(os.path.dirname(__file__), "..", "..", "painel")


def test_todo_bot_tem_icone_svg_proprio():
    js = open(os.path.join(RAIZ, "app.js"), encoding="utf-8").read()
    chaves = set(re.findall(r"^  ([a-z_]+): '<", js[js.index("const SVG_BOT"):], re.M))
    faltam = {b["id"] for b in registry.BOTS} - chaves
    assert not faltam, f"bots sem ícone SVG: {faltam}"
    desenhos = re.findall(r"^  [a-z_]+: ('<.*>'),$", js[js.index("const SVG_BOT"):js.index("function iconeBot")], re.M)
    assert len(set(desenhos)) == len(desenhos), "dois bots com o mesmo desenho"


def test_logo_do_app_gerada_e_usada_no_topo():
    css = open(os.path.join(RAIZ, "logo.css"), encoding="utf-8").read()
    assert "--logo-mask:url(data:image/png;base64," in css and "--logo-ar" in css
    html = open(os.path.join(RAIZ, "index.html"), encoding="utf-8").read()
    assert 'class="logo-mark"' in html and "logo.css" in html
    assert os.path.exists(os.path.join(RAIZ, "icone-192.png")) and os.path.exists(os.path.join(RAIZ, "icone-512.png"))
