"""Montagem do TURIZ V3 (camada visual): não altera o pacote V2, injeta os arquivos certos e barra documento no pacote."""
import os
import re
import shutil
import subprocess

import pytest

from frontend import build_v3

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V3 = os.path.join(RAIZ, "frontend", "v3")

PAGINA = ('<!DOCTYPE html><html><head><title>Turiz V2</title><meta name="claude:search" content="Turiz V2 é um app"></head><body>'
          '<svg><defs><symbol id="i-fork" viewBox="0 0 24 24"><path d="M7 3v7"/></symbol></defs></svg>'
          '<div aria-label="Logo Turiz V2"></div><h1>Turiz V2</h1><h1>Turiz V2</h1><h2>Bem-vindo(a) ao Turiz V2</h2>'
          '<aside><span class="wordmark">Turiz V2</span></aside>'
          '<style id="turiz-v2-css">.a{}</style><script>var app=1</script><script id="turiz-v2">var antigo=1</script></body></html>')


def pacote_v2(tmp_path, extra=None):
    v2 = tmp_path / "v2"
    (v2 / "mais").mkdir(parents=True)
    (v2 / "index.html").write_text(PAGINA, encoding="utf-8")
    (v2 / "mais" / "manifest.json").write_text('{"arquivos":[]}', encoding="utf-8")
    for nome, txt in (extra or {}).items():
        (v2 / nome).write_text(txt, encoding="utf-8")
    return v2


def test_monta_v3_sem_tocar_no_v2(tmp_path):
    v2 = pacote_v2(tmp_path)
    antes = (v2 / "index.html").read_text(encoding="utf-8")
    r = build_v3.montar(str(v2), str(tmp_path / "v3"))
    assert r["problemas_privacidade"] == []
    assert (v2 / "index.html").read_text(encoding="utf-8") == antes          # o V2 continua igual
    html = (tmp_path / "v3" / "index.html").read_text(encoding="utf-8")
    assert "<title>Turiz V3</title>" in html and "Turiz V2" not in html
    assert '<span class="wordmark">Turiz<span class="v3-ver">V3</span></span>' in html
    assert html.count('name="claude:search"') == 1
    # módulo V2 atualizado com o arquivo do repositório e a V3 logo depois dele
    v2js = open(os.path.join(RAIZ, "frontend", "v2", "turiz_v2.js"), encoding="utf-8").read()
    assert "var antigo=1" not in html and v2js in html
    assert html.index('<script id="turiz-v2">') < html.index('<style id="turiz-v3-css">') < html.index('<script id="turiz-v3">')
    # ícones próprios entram no sprite, sem mexer nos que já existiam
    assert 'id="i-v3pizza"' in html and 'id="i-fork"' in html
    assert (tmp_path / "v3" / "mais" / "manifest.json").exists()


def test_v3_exige_saida_diferente_e_v2_montado(tmp_path):
    v2 = pacote_v2(tmp_path)
    with pytest.raises(SystemExit):
        build_v3.montar(str(v2), str(v2))
    with pytest.raises(SystemExit):
        build_v3.montar(str(tmp_path / "nao-existe"), str(tmp_path / "v3"))


def test_checagem_de_privacidade_barra_cnpj(tmp_path):
    # número no formato de CNPJ com dígito verificador inválido (não pertence a ninguém)
    v2 = pacote_v2(tmp_path, {"x.json": '{"doc":"98.765.432/1098-70"}'})
    r = build_v3.montar(str(v2), str(tmp_path / "v3"))
    assert r["problemas_privacidade"]
    assert build_v3.main(["--v2", str(v2), "--saida", str(tmp_path / "v3b")]) == 1


def test_icones_so_tem_simbolos_desenhados():
    s = build_v3.icones()
    assert s.startswith("<symbol") and s.endswith("</symbol>")
    assert not re.search(r"<script|on\w+=|href=|<image", s, re.I)
    ids = re.findall(r'<symbol id="(i-[a-z0-9]+)"', s)
    assert len(ids) == len(set(ids)) and all(i.startswith("i-v3") for i in ids)


def test_ids_de_icone_usados_existem():
    """Todo ic("...") da V3 aponta para um símbolo do app, do V2 ou da V3."""
    js = open(os.path.join(V3, "turiz_v3.js"), encoding="utf-8").read()
    usados = set(re.findall(r'"(v3[a-z]+)"', js))
    definidos = set(re.findall(r'id="i-(v3[a-z]+)"', build_v3.icones()))
    assert usados <= definidos, usados - definidos


def test_regras_de_honestidade_na_camada_visual():
    js = open(os.path.join(V3, "turiz_v3.js"), encoding="utf-8").read()
    assert "</script" not in js.lower()
    # inferido aparece como "provável"; nada de nota, avaliação ou preço fixos no código
    assert re.search(r'inferido\\\)/g," \(provável\)"', js)
    assert not re.search(r"rating\s*[:=]\s*\d", js) and not re.search(r"price\s*[:=]\s*\d", js)
    # cozinha no cartão nunca vem de dado inferido
    assert 'd.esp[s]!=="inferido"' in js


@pytest.mark.skipif(not shutil.which("node"), reason="node não instalado")
def test_js_v3_tem_sintaxe_valida():
    r = subprocess.run(["node", "--check", os.path.join(V3, "turiz_v3.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
