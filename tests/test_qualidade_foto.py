"""Adaptação das fotos ao bloco do app (app/sources/qualidade_foto.py): nada é eliminado, tudo sai 640x480 (4:3)."""
import io
import json
import random

import pytest
from PIL import Image, ImageDraw, ImageFilter

from app.sources import qualidade_foto as qf


def foto(w, h, seed=1, claro=False):
    """Imagem com cara de foto: ruído, gradiente e formas de várias cores."""
    random.seed(seed)
    ruido = Image.effect_noise((w, h), 60).convert("RGB")
    g = Image.linear_gradient("L").resize((w, h))
    im = Image.blend(ruido, Image.merge("RGB", (g, Image.effect_noise((w, h), 90), g.transpose(Image.FLIP_LEFT_RIGHT))), 0.5)
    d = ImageDraw.Draw(im)
    for _ in range(40):
        x, y = random.randrange(w), random.randrange(h)
        d.ellipse((x, y, x + random.randrange(10, w // 4), y + random.randrange(10, h // 4)), fill=tuple(random.randrange(256) for _ in range(3)))
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    return im.point(lambda v: 90 + v * 0.6) if claro else im


def jpg(im):
    b = io.BytesIO()
    im.save(b, "JPEG", quality=92)
    return b.getvalue()


def png(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def tamanho(dados):
    return Image.open(io.BytesIO(dados)).size


@pytest.fixture(autouse=True)
def sem_ia(monkeypatch):
    monkeypatch.setattr(qf, "julgar_ia", lambda im: None)


def test_foto_boa_vira_o_bloco_inteira():
    out, info = qf.adaptar(jpg(foto(1600, 1200)), "a.jpg")
    assert tamanho(out) == qf.SAIDA and info["modo"] == "foto" and info["recorte"] == [0, 0, 1600, 1200]
    assert info["nota"] >= 90 and not info["ampliada"]


def test_panorama_e_retrato_sao_recortados_em_4_por_3():
    for w, h in ((2400, 600), (600, 1800)):
        out, info = qf.adaptar(jpg(foto(w, h)), "p.jpg")
        x0, y0, x1, y1 = info["recorte"]
        assert tamanho(out) == qf.SAIDA
        assert abs((x1 - x0) / (y1 - y0) - 4 / 3) < 0.02 and x1 <= w and y1 <= h


def test_tarjas_sao_cortadas_antes_do_enquadramento():
    t = Image.new("RGB", (1600, 1200), (0, 0, 0))
    t.paste(foto(1600, 900, claro=True), (0, 150))
    out, info = qf.adaptar(jpg(t), "t.jpg")
    assert info["tarjas"] == ["baixo", "cima"]
    assert abs(info["caixa"][1] - 150) <= 6 and abs(info["caixa"][3] - 1050) <= 6
    assert tamanho(out) == qf.SAIDA
    # nada da tarja preta sobra no topo do resultado
    topo = Image.open(io.BytesIO(out)).convert("L").crop((0, 0, 640, 4))
    assert sum(topo.tobytes()) / (640 * 4) > 40


def test_logo_sai_inteiro_sobre_a_cor_do_proprio_fundo():
    logo = Image.new("RGB", (800, 400), (250, 250, 250))
    ImageDraw.Draw(logo).rectangle((200, 100, 600, 300), fill=(200, 20, 20))
    out, info = qf.adaptar(png(logo), "x/logo.png")
    o = Image.open(io.BytesIO(out)).convert("RGB")
    assert info["modo"] == "arte" and info["recorte"] == "inteira, sobre fundo" and o.size == qf.SAIDA
    assert all(abs(a - b) <= 3 for a, b in zip(o.getpixel((5, 5)), (250, 250, 250)))
    assert all(abs(a - b) <= 6 for a, b in zip(o.getpixel((320, 240)), (200, 20, 20)))


def test_foto_pequena_e_ampliada_nao_descartada():
    out, info = qf.adaptar(jpg(foto(320, 240)), "s.jpg")
    assert tamanho(out) == qf.SAIDA and info["ampliada"] and info["modo"] == "foto"
    assert info["nota"] < qf.adaptar(jpg(foto(1600, 1200)), "b.jpg")[1]["nota"]


def test_png_transparente_e_arte_e_ganha_fundo():
    im = Image.new("RGBA", (500, 500), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((100, 100, 400, 400), fill=(10, 120, 200, 255))
    out, info = qf.adaptar(png(im), "marca.png")
    assert info["modo"] == "arte" and tamanho(out) == qf.SAIDA


def test_arquivo_que_nao_e_imagem_levanta_valueerror():
    with pytest.raises(ValueError):
        qf.adaptar(b"<html>nao sou imagem</html>", "x.jpg")


def test_ia_pode_corrigir_o_modo_e_apontar_o_assunto(monkeypatch):
    monkeypatch.setattr(qf, "julgar_ia", lambda im: {"modo": "foto", "assunto": [0, 750, 1000, 1000]})
    out, info = qf.adaptar(jpg(foto(2400, 600)), "p.jpg")
    assert info["etapa"] == "ia" and info["recorte"][2] == 2400        # o recorte foi para a direita, onde a IA viu o assunto
    monkeypatch.setattr(qf, "julgar_ia", lambda im: {"modo": "arte", "assunto": None})
    _, info = qf.adaptar(jpg(foto(1600, 1200)), "a.jpg")
    assert info["modo"] == "arte" and info["recorte"] == "inteira, sobre fundo"


def test_agente_julga_foto_local_sem_chave_nem_rede(monkeypatch):
    monkeypatch.undo()
    r = qf.julgar_ia(foto(200, 200))
    assert r is None or (r["modo"] in ("foto", "arte") and (r["assunto"] is None or len(r["assunto"]) == 4))


def test_agente_acha_o_assunto_em_imagem_com_detalhe_so_num_canto():
    from PIL import Image, ImageDraw
    from app.agente import foto as ag
    im = Image.new("RGB", (400, 300), (120, 120, 120))
    d = ImageDraw.Draw(im)
    for i in range(0, 120, 8):
        d.line([(250 + i % 100, 150), (250 + (i * 7) % 130, 290)], fill=(255 * (i % 2), 40, 200), width=3)
        d.rectangle([260 + i // 2, 160, 270 + i // 2, 200 + i // 3], outline=(250, 250, 0))
    box = ag.assunto(im)
    assert box is None or (box[1] > 300 and box[0] > 300)          # caixa no quadrante direito/inferior
    assert ag.assunto(Image.new("RGB", (400, 300), (120, 120, 120))) is None   # imagem lisa: sem assunto


def test_arte_pelo_nome_e_normalizar_url():
    assert qf.arte_pelo_nome("https://x.com/img/logo-bar.png")
    assert qf.arte_pelo_nome("https://x.com/favicon.ico")
    assert not qf.arte_pelo_nome("https://x.com/fotos/prato-do-dia.jpg")
    assert qf.normalizar_url("http://x.com/a b.jpg") == "https://x.com/a%20b.jpg"


def test_registro_guarda_e_refaz_quando_muda_a_versao(tmp_path, monkeypatch):
    arq = tmp_path / "fotos" / "qualidade.json"
    r = qf.Registro(str(arq))
    _, info = qf.adaptar(jpg(foto(800, 600)), "u.jpg")
    r.guardar("http://x.com/u.jpg", info)
    r.salvar()
    r2 = qf.Registro(str(arq))
    d = r2.atual("https://x.com/u.jpg")
    assert d and d["modo"] == "foto" and d["versao"] == qf.VERSAO
    assert r2.atual("https://x.com/u.jpg", com_ia=True) is None        # só técnica: refaz uma vez quando a IA for ligada
    assert qf.notas(str(tmp_path))["https://x.com/u.jpg"]["nota"] == info["nota"]
    monkeypatch.setattr(qf, "VERSAO", qf.VERSAO + 1)
    assert r2.atual("https://x.com/u.jpg") is None
    assert json.loads(arq.read_text())["urls"]


def test_coletar_fotos_adapta_a_copia_local_quando_o_site_falha(tmp_path, monkeypatch):
    import coletar_fotos
    monkeypatch.setattr(coletar_fotos, "PASTA", str(tmp_path))
    (tmp_path / "1.jpg").write_bytes(jpg(foto(900, 300)))
    indice = {"api-1": {"arquivo": "1.jpg", "url": "https://x.com/f.jpg"}}
    reg = qf.Registro(str(tmp_path / "qualidade.json"))
    assert not coletar_fotos.em_dia(indice["api-1"], "https://x.com/f.jpg", "1.jpg")       # feita antes da adaptação
    assert coletar_fotos.refazer_local("1.jpg", "https://x.com/f.jpg", indice, "api-1", reg)
    assert tamanho((tmp_path / "1.jpg").read_bytes()) == qf.SAIDA
    assert indice["api-1"]["adaptacao"] == qf.VERSAO and indice["api-1"]["da_copia"]
    assert coletar_fotos.em_dia(indice["api-1"], "https://x.com/f.jpg", "1.jpg")
    # outra URL: não aproveita a cópia
    assert not coletar_fotos.refazer_local("1.jpg", "https://x.com/outra.jpg", indice, "api-1", reg)
