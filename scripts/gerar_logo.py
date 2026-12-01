#!/usr/bin/env python3
"""Converte a logo do app Turiz (painel/logo-original.jpg, fundo de papel claro) em uma máscara com transparência, no mesmo método do app:
pixels escuros viram opacos, o papel vira transparente. Assim a logo assume qualquer cor do tema. Gera painel/logo.css (variável --logo-mask)
e os ícones do aplicativo instalado (icone-192.png e icone-512.png). Uso: python scripts/gerar_logo.py"""
import base64
import io

from PIL import Image, ImageDraw


def mascara(caminho="painel/logo-original.jpg"):
    im = Image.open(caminho).convert("RGB")
    w, h = im.size
    px = im.load()
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    po = out.load()
    x0, y0, x1, y1 = w, h, 0, 0
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            al = max(0.0, min(1.0, (175 - lum) / 50))
            if al > 0:
                po[x, y] = (0, 0, 0, round(al * 255))
                if al > 0.5:
                    x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
    return out.crop((x0, y0, x1 + 1, y1 + 1))


def main():
    m = mascara()
    ar = m.width / m.height
    pequena = m.resize((round(160 * ar), 160), Image.LANCZOS)
    buf = io.BytesIO()
    pequena.save(buf, "PNG", optimize=True)
    uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    open("painel/logo.css", "w", encoding="utf-8").write(
        f":root{{--logo-mask:url({uri});--logo-ar:{ar:.3f}}}\n.logo-mark{{display:inline-block;height:26px;aspect-ratio:var(--logo-ar);background:var(--logo-cor,currentColor);"
        "-webkit-mask:var(--logo-mask) center/contain no-repeat;mask:var(--logo-mask) center/contain no-repeat;flex:none}\n")
    for tam in (192, 512):
        fundo = Image.new("RGBA", (tam, tam), "#ffffff")
        alt = int(tam * 0.62)
        logo = m.resize((round(alt * ar), alt), Image.LANCZOS)
        cor = Image.new("RGBA", logo.size, "#1E5A5C")
        cor.putalpha(logo.getchannel("A"))
        fundo.alpha_composite(cor, ((tam - logo.width) // 2, (tam - logo.height) // 2))
        fundo.convert("RGB").save(f"painel/icone-{tam}.png", optimize=True)
    print(f"logo: {m.size}, razão {ar:.3f}, máscara {len(uri)//1024} KB")


if __name__ == "__main__":
    main()
