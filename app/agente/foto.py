"""Agente de foto: acha a caixa do assunto principal por análise de imagem (bordas/detalhe), sem enviar a imagem a ninguém."""
from PIL import Image, ImageFilter


def assunto(im: Image.Image) -> list[int] | None:
    """[ymin, xmin, ymax, xmax] em 0-1000, ou None se não há assunto claro (então vale o centro de detalhes)."""
    p = im.convert("L")
    p.thumbnail((160, 160))
    w, h = p.size
    if w < 16 or h < 16:
        return None
    borda = p.filter(ImageFilter.FIND_EDGES)
    px = borda.load()
    vals = sorted(px[x, y] for y in range(h) for x in range(w))
    corte = max(24, vals[int(len(vals) * 0.80)])
    xs, ys = [], []
    for y in range(h):
        for x in range(w):
            if px[x, y] >= corte:
                xs.append(x)
                ys.append(y)
    if len(xs) < 20:
        return None
    xs.sort()
    ys.sort()
    lo, hi = int(len(xs) * 0.03), int(len(xs) * 0.97) - 1               # ignora 3% de pontos soltos em cada ponta
    x0, x1, y0, y1 = xs[lo], xs[hi], ys[lo], ys[hi]
    area = (x1 - x0 + 1) * (y1 - y0 + 1) / (w * h)
    if not 0.12 <= area <= 0.92 or x1 <= x0 or y1 <= y0:
        return None
    k = lambda v, n: max(0, min(1000, round(v * 1000 / n)))
    return [k(y0, h), k(x0, w), k(y1 + 1, h), k(x1 + 1, w)]
