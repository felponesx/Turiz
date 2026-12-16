"""Adapta cada foto ao bloco do app, sem eliminar nenhuma.

Decisão do dono do projeto (2026-12-16): foto fora de enquadro ou pequena não é descartada; é ajustada para caber no bloco.
O resultado é sempre um JPEG no formato do bloco (4:3, 640x480). Os blocos mais altos ou mais largos do app cortam pelo centro,
e o centro é onde o assunto foi posto.

Passos, para cada foto:
  1. tarjas      - faixas lisas com corte reto nas bordas (foto encaixotada) são cortadas fora;
  2. tipo        - foto de verdade ou arte gráfica (logotipo, cartaz, anúncio): pelo nome do arquivo e pelos pixels
                   (áreas chapadas, poucas cores, fundo transparente). Com GEMINI_API_KEY, a IA confirma o tipo;
  3. assunto     - onde está o assunto principal: pela IA (caixa do assunto) ou, sem ela, pelo centro de massa dos detalhes;
  4. foto        - recorte 4:3 o maior possível, com o assunto no centro (panorâmica e retrato estreito ficam enquadrados);
     arte        - entra inteira, sem corte, sobre um fundo feito da própria imagem (a cor da borda, ou ela mesma desfocada);
  5. tamanho     - reduz para 640x480; foto menor que isso é ampliada com suavização e um leve realce de nitidez.
Também dá uma nota de 0 a 100 (resolução, foto x arte, nitidez) para a melhor foto de cada lugar ir para a capa.

Os limites ficam em politicas.yml (imagens.qualidade) e podem ser ajustados sem mexer no código. As análises ficam em
data/fotos/qualidade.json, por URL, para não refazer o trabalho (nem pagar a IA duas vezes pela mesma foto).
"""
import base64
import io
import json
import logging
import os
import re
import warnings
from datetime import datetime, timezone
import yaml
from PIL import Image, ImageFilter, ImageOps, ImageStat

log = logging.getLogger(__name__)
VERSAO = 1           # suba quando mudar o critério: as miniaturas são refeitas
ARQUIVO = "data/fotos/qualidade.json"
SAIDA = (640, 480)   # o bloco do app (4:3)

PADRAO = {
    "contraste_min": 12,         # desvio-padrão do cinza (0-255): abaixo disso a imagem é quase lisa (arte)
    "cores_min": 40,             # cores distintas (redução 48x48): imagem COLORIDA com menos que isso é logotipo (foto P&B não entra)
    "liso_max": 0.70,            # fração de pixels chapados: fotos reais ficam abaixo de 0,65; logotipos e anúncios acima de 0,74
    "liso_poucas_cores": 0.45,   # com menos de 80 cores, já a partir daqui é arte gráfica (banner, cartaz)
    "borda_max": 0.03,           # tarja menor que isso (fração do lado) é ignorada
    "nitidez_boa": 400,          # variância do laplaciano na região mais nítida: daqui para cima a nota de nitidez é cheia
    "lado_bom": 900,             # lado menor do original: daqui para cima a nota de resolução é cheia
}
NOMES_ARTE = re.compile(r"/(?:[^/]*[_.\-])?(logo|logotipo|logomarca|icon|icone|favicon|avatar|sprite|placeholder|marca)s?(?:[_.\-][^/]*)?$", re.I)
MAX_BYTES = 15_000_000
MAX_PIXELS = 80_000_000


def limites() -> dict:
    """Limites atuais: o padrão, com o que estiver em politicas.yml (imagens.qualidade) por cima."""
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        cfg = yaml.safe_load(open(os.path.join(raiz, "politicas.yml"), encoding="utf-8")) or {}
    except OSError:
        cfg = {}
    extra = ((cfg.get("imagens") or {}).get("qualidade") or {})
    return {k: type(v)(extra.get(k, v)) for k, v in PADRAO.items()}


def normalizar_url(url: str) -> str:
    """A mesma forma que o montador do app usa (https, sem espaço): a análise é achada pela URL."""
    return re.sub(r"^http://", "https://", (url or "").strip()).replace(" ", "%20")


def arte_pelo_nome(url: str) -> bool:
    caminho = re.sub(r"[?#].*$", "", str(url or "")).lower()
    return bool(NOMES_ARTE.search("/" + "/".join(caminho.split("/")[-2:])))


def abrir(dados: bytes) -> Image.Image:
    """Abre com proteção contra arquivo gigante e gira pelo EXIF (foto deitada volta a ficar em pé)."""
    if not dados or len(dados) > MAX_BYTES:
        raise ValueError("arquivo vazio ou grande demais")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        im = Image.open(io.BytesIO(dados))
        if im.size[0] * im.size[1] > MAX_PIXELS:
            raise ValueError("arquivo grande demais")
        im = ImageOps.exif_transpose(im)
        im.load()
    return im


def _pixels(im: Image.Image):
    """Pixels em sequência (get_flattened_data no Pillow novo; getdata sai no Pillow 14)."""
    f = getattr(im, "get_flattened_data", None)
    return f() if f else im.getdata()


def _transparente(im: Image.Image) -> bool:
    if im.mode not in ("RGBA", "LA") and not (im.mode == "P" and "transparency" in im.info):
        return False
    alfa = im.convert("RGBA").split()[-1]
    return alfa.getextrema()[0] < 250 and sum(1 for v in _pixels(alfa.resize((64, 64))) if v < 250) > 64 * 64 * 0.02


def _rgb(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA", "P"):
        fundo = Image.new("RGB", im.size, (255, 255, 255))
        rgba = im.convert("RGBA")
        fundo.paste(rgba, mask=rgba.split()[-1])
        return fundo
    return im.convert("RGB")


def _faixa(cinza: Image.Image, lado: str) -> float:
    """Fração do lado tomada por uma tarja: linhas lisas iguais que terminam num corte reto em quase toda a largura.
    Fundo liso que vai virando o assunto aos poucos (céu, parede, prato no fundo branco) não conta."""
    w, h = cinza.size
    n = h if lado in ("cima", "baixo") else w
    px = cinza.load()

    def linha(i):
        idx = i if lado in ("cima", "esq") else n - 1 - i
        return ([px[x, idx] for x in range(0, w, max(1, w // 64))] if lado in ("cima", "baixo")
                else [px[idx, y] for y in range(0, h, max(1, h // 64))])

    ref = None
    for i in range(int(n * 0.45)):
        lin = linha(i)
        media = sum(lin) / len(lin)
        if ref is None:
            ref = media
        if max(lin) - min(lin) > 24 or abs(media - ref) > 10:
            # a redução da imagem suaviza o corte em 1-2 linhas: procura o corte reto logo adiante
            for j in range(i, min(i + 3, n)):
                if sum(1 for v in linha(j) if abs(v - ref) > 30) / len(lin) >= 0.6:
                    return i / n
            return 0.0
    return 0.0


def _liso(cinza: Image.Image) -> float:
    """Fração de pixels exatamente iguais aos vizinhos. Foto tem ruído até no escuro; logotipo, cartaz e anúncio têm áreas chapadas."""
    c = cinza.copy()
    c.thumbnail((320, 320))
    w, h = c.size
    p = c.load()
    iguais = total = 0
    for y in range(h - 1):
        for x in range(w - 1):
            total += 1
            v = p[x, y]
            iguais += abs(v - p[x + 1, y]) <= 1 and abs(v - p[x, y + 1]) <= 1
    return iguais / max(1, total)


def _nitidez(cinza: Image.Image) -> float:
    """Variância do laplaciano na região mais nítida (4x4): fundo desfocado de propósito não puxa a nota para baixo."""
    lap = cinza.filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128))
    w, h = lap.size
    return max(ImageStat.Stat(lap.crop((i * w // 4, j * h // 4, (i + 1) * w // 4, (j + 1) * h // 4))).var[0]
               for i in range(4) for j in range(4))


def _centro_detalhes(cinza: Image.Image) -> tuple[float, float]:
    """Centro (0-1) da massa de detalhes (bordas), puxado de leve para o meio: onde o assunto costuma estar."""
    c = cinza.copy()
    c.thumbnail((96, 96))
    ed = c.filter(ImageFilter.FIND_EDGES)
    w, h = ed.size
    px = ed.load()
    soma = sx = sy = 0.0
    for y in range(1, h - 1):           # a moldura de 1 px do filtro não conta
        for x in range(1, w - 1):
            v = px[x, y] ** 2
            soma += v
            sx += v * x
            sy += v * y
    if not soma:
        return 0.5, 0.5
    cx, cy = sx / soma / max(1, w - 1), sy / soma / max(1, h - 1)
    return 0.5 + (cx - 0.5) * 0.8, 0.5 + (cy - 0.5) * 0.8


def _nota(lado: int, arte: bool, nitidez: float, tarjas: bool, lim: dict) -> int:
    return round(45 * min(1.0, lado / lim["lado_bom"]) + (0 if arte else 30) + 20 * min(1.0, nitidez / lim["nitidez_boa"]) + (0 if tarjas else 5))


def _analisar_imagem(im: Image.Image, url: str, lim: dict):
    w, h = im.size
    transp = _transparente(im)
    rgb = _rgb(im)
    peq = rgb.copy()
    peq.thumbnail((800, 800))
    cinza = peq.convert("L")
    esc = w / peq.width
    tarjas = {lado: _faixa(cinza, lado) for lado in ("cima", "baixo", "esq", "dir")}
    tarjas = {k: v for k, v in tarjas.items() if v >= lim["borda_max"]}
    caixa = [int(tarjas.get("esq", 0) * w), int(tarjas.get("cima", 0) * h), w - int(tarjas.get("dir", 0) * w), h - int(tarjas.get("baixo", 0) * h)]
    if caixa[2] - caixa[0] < w * 0.3 or caixa[3] - caixa[1] < h * 0.3:      # "tarja" grande demais: é o desenho, não moldura
        caixa, tarjas = [0, 0, w, h], {}
    util = cinza.crop(tuple(round(v / esc) for v in caixa)) if tarjas else cinza
    contraste = ImageStat.Stat(util).stddev[0]
    cores = len(set(_pixels(peq.resize((48, 48)).quantize(colors=256, method=Image.Quantize.FASTOCTREE).convert("RGB").point(lambda v: v // 4 * 4))))
    colorida = ImageStat.Stat(peq.convert("HSV").split()[1]).mean[0] > 20
    liso = _liso(util)
    arte = (transp or arte_pelo_nome(url) or contraste < lim["contraste_min"] or (colorida and cores < lim["cores_min"])
            or liso >= lim["liso_max"] or (liso >= lim["liso_poucas_cores"] and cores < 80))
    nit = _nitidez(util)
    lado = min(caixa[2] - caixa[0], caixa[3] - caixa[1])
    info = {"valida": True, "largura": w, "altura": h, "modo": "arte" if arte else "foto", "tarjas": sorted(tarjas),
            "caixa": caixa, "nitidez": round(nit, 1), "liso": round(liso, 2), "cores": cores, "lado_util": lado,
            "nota": _nota(lado, arte, nit, bool(tarjas), lim)}
    return info, rgb


def analisar(dados: bytes, url: str = "", lim: dict | None = None) -> dict:
    """Mede a foto sem alterar nada. {'valida', 'largura', 'altura', 'modo', 'tarjas', 'nitidez', 'nota', ...}."""
    lim = lim or limites()
    try:
        im = abrir(dados)
    except Exception:
        return {"valida": False, "modo": "invalida", "nota": 0}
    return _analisar_imagem(im, url, lim)[0]


def _recorte(w: int, h: int, cx: float, cy: float, assunto=None) -> tuple[int, int, int, int]:
    """Maior retângulo 4:3 dentro de (w, h), com (cx, cy) no centro o quanto der. Com a caixa do assunto, tenta não cortá-la."""
    alvo = SAIDA[0] / SAIDA[1]
    if w / h > alvo:
        rw, rh = round(h * alvo), h
    else:
        rw, rh = w, round(w / alvo)
    x0 = min(max(0, round(cx * w - rw / 2)), w - rw)
    y0 = min(max(0, round(cy * h - rh / 2)), h - rh)
    if assunto:                                        # empurra o recorte para conter o assunto inteiro, se couber
        ax0, ay0, ax1, ay1 = assunto
        if ax1 - ax0 <= rw:
            x0 = min(max(x0, ax1 - rw), ax0)
        if ay1 - ay0 <= rh:
            y0 = min(max(y0, ay1 - rh), ay0)
        x0, y0 = min(max(0, x0), w - rw), min(max(0, y0), h - rh)
    return x0, y0, x0 + rw, y0 + rh


def _fundo_da_borda(im: Image.Image):
    """Cor da borda da arte, se a borda for lisa (o fundo do próprio logotipo se estende); senão None."""
    w, h = im.size
    px = im.load()
    borda = ([px[x, y] for x in range(0, w, max(1, w // 40)) for y in (0, h - 1)]
             + [px[x, y] for y in range(0, h, max(1, h // 40)) for x in (0, w - 1)])
    mediana = tuple(sorted(c)[len(c) // 2] for c in zip(*borda))
    perto = sum(1 for p in borda if max(abs(a - b) for a, b in zip(p, mediana)) <= 36)
    return mediana if perto >= 0.8 * len(borda) else None      # 80% da borda na mesma cor: é o fundo do próprio desenho


def adaptar(dados: bytes, url: str = "", usar_ia: bool = True, lim: dict | None = None) -> tuple[bytes, dict]:
    """Devolve (JPEG 640x480 pronto para o bloco, informações). Lança ValueError se o arquivo não for imagem."""
    lim = lim or limites()
    try:
        im = abrir(dados)
    except Exception as exc:
        raise ValueError("não é uma imagem válida") from exc
    info, rgb = _analisar_imagem(im, url, lim)
    info["etapa"] = "tecnica"
    if info["tarjas"]:
        rgb = rgb.crop(tuple(info["caixa"]))
    ia = julgar_ia(rgb) if usar_ia else None
    assunto = None
    if ia:
        if ia["modo"] != info["modo"]:
            info["nota"] = _nota(info["lado_util"], ia["modo"] == "arte", info["nitidez"], bool(info["tarjas"]), lim)
        info.update(modo=ia["modo"], etapa="ia")
        if ia.get("assunto"):
            ay0, ax0, ay1, ax1 = ia["assunto"]
            assunto = (ax0 * rgb.width // 1000, ay0 * rgb.height // 1000, ax1 * rgb.width // 1000, ay1 * rgb.height // 1000)
    w, h = rgb.size
    if info["modo"] == "arte":
        cor = _fundo_da_borda(rgb)
        if cor:
            tela = Image.new("RGB", SAIDA, cor)
        else:
            tela = ImageOps.fit(rgb, SAIDA, Image.LANCZOS).filter(ImageFilter.GaussianBlur(28))
            tela = Image.blend(tela, Image.new("RGB", SAIDA, (0, 0, 0)), 0.25)
        escala = min(SAIDA[0] * 0.9 / w, SAIDA[1] * 0.9 / h)
        peca = rgb.resize((max(1, round(w * escala)), max(1, round(h * escala))), Image.LANCZOS)
        tela.paste(peca, ((SAIDA[0] - peca.width) // 2, (SAIDA[1] - peca.height) // 2))
        info["recorte"] = "inteira, sobre fundo"
        final = tela
    else:
        if assunto:
            cx, cy = (assunto[0] + assunto[2]) / 2 / w, (assunto[1] + assunto[3]) / 2 / h
        else:
            cx, cy = _centro_detalhes(rgb.convert("L"))
        r = _recorte(w, h, cx, cy, assunto)
        final = rgb.crop(r).resize(SAIDA, Image.LANCZOS)
        if r[2] - r[0] < SAIDA[0]:
            final = final.filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
        info["recorte"] = list(r)
    info["ampliada"] = min(w, h) < SAIDA[1]
    out = io.BytesIO()
    final.save(out, "JPEG", quality=78, optimize=True, progressive=True)
    return out.getvalue(), info


# ------------------------------------------------------------------ IA (Gemini)
PERGUNTA = """Você prepara fotos para um guia de bares, restaurantes e eventos de São Paulo. Olhe a imagem e responda SÓ com JSON:
{"tipo": "foto" se é uma fotografia (prato, bebida, ambiente, fachada, palco, público) ou "arte" se é logotipo, cartaz,
anúncio com texto grande, cardápio, print de tela, desenho ou montagem,
 "assunto": [ymin, xmin, ymax, xmax] a caixa do assunto principal, em escala 0-1000}"""


def _jpeg_pequeno(im: Image.Image, lado: int = 768) -> bytes:
    c = im.copy()
    c.thumbnail((lado, lado))
    out = io.BytesIO()
    c.convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue()


def julgar_ia(im: Image.Image) -> dict | None:
    """{'modo': 'foto'|'arte', 'assunto': [ymin, xmin, ymax, xmax] 0-1000 ou None}, ou None sem chave/sem resposta válida
    (aí vale só a análise técnica). Só a imagem reduzida vai para o Google; nenhum dado do lugar, de conta ou de localização."""
    from ..integracoes.base import Indisponivel, chave, requisitar
    from ..integracoes.ia import GEMINI
    if not GEMINI.configurado():
        return None
    k = chave(GEMINI)
    modelo = os.getenv("GEMINI_MODELO", "gemini-2.5-flash")
    config = {"temperature": 0, "responseMimeType": "application/json", "maxOutputTokens": 200}
    if "2.5-flash" in modelo:
        config["thinkingConfig"] = {"thinkingBudget": 0}
    try:
        img = base64.b64encode(_jpeg_pequeno(im)).decode()
        r = requisitar(GEMINI, "POST", f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
                       headers={"x-goog-api-key": k, "Content-Type": "application/json"},
                       json_corpo={"contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": "image/jpeg", "data": img}},
                                                                           {"text": PERGUNTA}]}],
                                   "generationConfig": config},
                       segredos=(k,), timeout=30)
        d = json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
    except Indisponivel as exc:
        log.warning("qualidade: IA indisponível (%s)", exc)
        return None
    except Exception as exc:  # resposta fora do formato: não decide nada
        log.warning("qualidade: resposta da IA fora do formato (%s)", type(exc).__name__)
        return None
    if not isinstance(d, dict) or d.get("tipo") not in ("foto", "arte"):
        return None
    a = d.get("assunto")
    ok = (isinstance(a, list) and len(a) == 4 and all(isinstance(v, (int, float)) and 0 <= v <= 1000 for v in a)
          and a[0] < a[2] and a[1] < a[3])
    return {"modo": d["tipo"], "assunto": [int(v) for v in a] if ok else None}


# ------------------------------------------------------------------ registro
class Registro:
    """data/fotos/qualidade.json: {"versao", "urls": {url: {"modo", "nota", "etapa", "largura", "altura", "ampliada", "versao", "em"}}}."""

    def __init__(self, caminho: str = ARQUIVO):
        self.caminho = caminho
        try:
            d = json.load(open(caminho, encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        self.urls = d.get("urls") or {}
        self.mudou = False

    def atual(self, url: str, com_ia: bool = False) -> dict | None:
        """Análise válida já feita (mesma versão; com a IA ligada, análise só técnica é refeita uma vez)."""
        d = self.urls.get(normalizar_url(url))
        if not d or d.get("versao") != VERSAO:
            return None
        if com_ia and d.get("etapa") == "tecnica" and d.get("modo") != "invalida":
            return None
        return d

    def guardar(self, url: str, info: dict):
        self.urls[normalizar_url(url)] = {k: info.get(k) for k in ("modo", "nota", "etapa", "largura", "altura", "ampliada")} | {
            "versao": VERSAO, "em": datetime.now(timezone.utc).date().isoformat()}
        self.mudou = True

    def salvar(self):
        if not self.mudou:
            return
        os.makedirs(os.path.dirname(self.caminho) or ".", exist_ok=True)
        tmp = self.caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"versao": VERSAO, "urls": dict(sorted(self.urls.items()))}, f, ensure_ascii=False, indent=0)
        os.replace(tmp, self.caminho)
        self.mudou = False


def notas(pasta: str = "data") -> dict[str, dict]:
    """{url normalizada: análise} para o montador do app ordenar as fotos (a melhor vai para a capa)."""
    try:
        d = json.load(open(os.path.join(pasta, "fotos", "qualidade.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {u: v for u, v in (d.get("urls") or {}).items() if isinstance(v, dict)}
