"""Lê pratos e preços do cardápio que o PRÓPRIO estabelecimento publica no site (página HTML ou PDF com texto).

Sem rede: recebe o conteúdo já baixado pelo bot de cardápios (que respeita robots.txt).
Cada prato vira {secao, nome, descricao, preco}; preco é float em reais ou None.

Cuidados para não inventar:
  - só aceita a página como cardápio quando acha pelo menos MIN_ITENS pratos COM preço;
  - nada é deduzido: o nome, a descrição e o preço são o texto da página, só limpos de espaços e pontilhados;
  - linhas que não são prato (taxa de serviço, entrega, telefone, CNPJ, horário...) são ignoradas;
  - PDF escaneado (só imagem) não tem texto: fica só o link, sem itens.
"""
import io
import re
import unicodedata
from collections import Counter

from bs4 import BeautifulSoup

MIN_ITENS = 4
MAX_ITENS = 400
MAX_PDF_BYTES = 8_000_000
MAX_PDF_PAGINAS = 24

_NUM = r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d{1,4}(?:[.,]\d{2})|\d{1,4}"
# preço no fim da linha: "R$ 42,50", "42,50", "R$42", "... 42.50" (sem R$ só com centavos, para não pegar "500 g" ou "2 pessoas")
_FIM = re.compile(r"^(?P<txt>.*?)[\s.·•…_\-–—:|]*(?:(?:R\$|RS|r\$)\s*(?P<v1>" + _NUM + r")|(?P<v2>\d{1,4}(?:\.\d{3})?,\d{2}|\d{1,4}\.\d{2}))\s*$")
_SO_PRECO = re.compile(r"^(?:a partir de\s*)?(?:(?:R\$|RS)\s*(?P<v1>" + _NUM + r")|(?P<v2>\d{1,4}(?:\.\d{3})?,\d{2}|\d{1,4}\.\d{2}))\s*$", re.I)
_RUIDO = re.compile(r"(taxa|servi[çc]o|couvert art|entrega|frete|delivery|pedido m[ií]nimo|cnpj|cpf|telefone|whats|tel\.?:|e-?mail|@|https?:|www\.|"
                    r"hor[áa]rio|segunda|ter[çc]a|quarta|quinta|sexta|s[áa]bado|domingo|copyright|©|todos os direitos|cookies?|"
                    r"parcel|cart[ãa]o|pix|desconto|cupom|frete|total|subtotal|carrinho|adicionar|comprar|login|senha)", re.I)
_HORA = re.compile(r"\b\d{1,2}\s?h\s?\d{0,2}\b|\b\d{1,2}:\d{2}\b", re.I)
# "nome" que na verdade é tamanho/porção: sinal de que o layout da página foi lido fora de ordem
_PORCAO = re.compile(r"^(individual|inteir[oa]|meia|metade|serve\s*\d|por pessoa|pequen[oa]|m[eé]di[oa]|grande|broto|fam[ií]lia|"
                     r"copo|ta[çc]a|garrafa|dose|lata|long neck|\d+\s*(unid\w*|pe[çc]as?|g|gr|gramas|ml|l|litros?|kg)\b)", re.I)
_TEM_PRECO = re.compile(r"R\$|\$\s*\d|\d,\d{2}\b")
_PRECO_SOLTO = re.compile(r"R\$\s*\d|(?<![\d.,])\d{1,4},\d{2}(?![\d,])")
# descrição: começa com minúscula/símbolo (sem re.I, senão qualquer letra casa) ou com palavras típicas de descrição
_DESC_INICIO = re.compile(r"^[a-zà-ú(\-–•·+]|^(?i:com|acompanha|servid[oa]s?|feit[oa]s?|molho|op[çc][ãa]o)\b")


def _limpa(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "").replace("\xa0", " ")
    t = re.sub(r"[\u200b-\u200f\ufeff]", "", t)
    t = re.sub(r"</?(u|em|i|b|strong|sup|sub|small|span|mark)\b[^>]{0,40}>", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip()
    return t.strip(" .·•…_-–—:|*")


def valor(txt: str) -> float | None:
    """'1.234,50' -> 1234.5 | '42,5' -> 42.5 | '42.50' -> 42.5 | '42' -> 42.0. None se não for um preço plausível (0,50 a 3.000)."""
    t = (txt or "").strip()
    if not t:
        return None
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", t):
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", ".")
    try:
        v = round(float(t), 2)
    except ValueError:
        return None
    return v if 0.5 <= v <= 3000 else None


def _nome_limpo(n: str) -> str:
    """Tira código interno do prato ("160 COSTELA", "90 - Pão", "Bauru (76)") e marcação que sobrou."""
    n = re.sub(r"<[^>]{1,20}>", "", n)
    n = re.sub(r"^\d{3,5}\s+(?=\S)|^\d{1,5}\s*[-–]\s+", "", n)
    n = re.sub(r"\s*\(\d{1,5}\)\s*$", "", n)
    return _limpa(re.sub(r"\s*(R\$|\$)\s*$", "", n))


def _secao_limpa(t: str) -> str:
    """Tira do começo do título ícones de fonte e marcadores ("Œ •¥ PARA DESPERTAR", "\\- Águas")."""
    p = [x for x in _limpa(t).split(" ") if x]
    out, i = [], 0                                         # letras espaçadas: "C H I L E" e "ESPUMANT E S"
    while i < len(p):
        j = i
        while j < len(p) and len(p[j]) == 1 and p[j].isupper():
            j += 1
        if j - i >= 2:
            run = "".join(p[i:j])
            if out and out[-1].isupper() and out[-1].isalpha():
                out[-1] += run
            else:
                out.append(run)
            i = j
        else:
            out.append(p[i])
            i += 1
    while out and sum(c.isalpha() for c in out[0]) < 2:   # ícone de fonte ou marcador no começo
        out.pop(0)
    return " ".join(out)


def _nome_ok(n: str) -> bool:
    if not (2 <= len(n) <= 90) or not re.search(r"[A-Za-zÀ-ú]{2}", n):
        return False
    if _TEM_PRECO.search(n) or _HORA.search(n) or _PORCAO.match(n):    # duas colunas juntas, horário ou tamanho no lugar do nome
        return False
    if _RUIDO.search(n) or re.search(r"\d{2}[\s.-]?\d{4,5}-?\d{4}", n):   # telefone
        return False
    letras = sum(c.isalpha() for c in n)
    return letras >= len(n) * 0.45


def _eh_secao(l: str) -> bool:
    """Título de seção: curto, sem preço, quase só letras e em CAIXA ALTA (ou marcado como título no HTML)."""
    if not (3 <= len(l) <= 40) or _RUIDO.search(l):
        return False
    letras = [c for c in l if c.isalpha()]
    return len(letras) >= 3 and all(c.isupper() for c in letras) and not re.search(r"\d", l)


def _parece_desc(l: str) -> bool:
    return bool(_DESC_INICIO.match(l)) or ("," in l and len(l) > 20) or len(l) > 70


def _parece_nome(l: str) -> bool:
    return len(l) <= 50 and "," not in l and not _DESC_INICIO.match(l)


def itens_de_linhas(linhas) -> list[dict]:
    """Pratos a partir de linhas de texto (página ou PDF). Linhas que começam com '§§' são títulos de seção vindos do HTML.
    Formatos aceitos: 'Nome ..... 42,50' / 'Nome R$ 42' (preço na mesma linha), 'Nome' + 'descrição' + 'R$ 42,50' e
    'Nome' + 'R$ 42,50' + 'descrição' (preço sozinho, antes ou depois da descrição)."""
    itens, secao, buf = [], "", []
    caps = None                                            # (seção anterior, linha) quando uma linha em CAIXA ALTA virou seção
    com_preco = duas_colunas = 0                           # linhas com preço / com dois ou mais preços (layout em colunas)
    descartados = [0]                                      # linhas com preço cujo "nome" não parece prato

    def add(nome, desc, preco):
        nome = _nome_limpo(nome)
        if _nome_ok(nome) and preco is not None:
            itens.append({"secao": _secao_limpa(secao)[:60], "nome": nome[:90], "descricao": _limpa(desc)[:220], "preco": preco})
            return True
        if preco is not None and not _RUIDO.search(nome):
            descartados[0] += 1
        return False

    def desc_do_anterior():
        """Linhas soltas logo depois de um prato, antes do próximo prato ou seção, são a descrição dele."""
        if buf and itens and not itens[-1]["descricao"] and _parece_desc(buf[0]):
            itens[-1]["descricao"] = _limpa(" ".join(buf))[:220]

    for bruto in linhas:
        l = _limpa(bruto) if not str(bruto).startswith("§§") else "§§" + _limpa(str(bruto)[2:])
        if not l:
            continue
        n_precos = len(_PRECO_SOLTO.findall(l))
        com_preco += n_precos > 0
        duas_colunas += n_precos > 1
        if l.startswith("§§"):
            t = l[2:]
            if t and not _FIM.match(t) and not _RUIDO.search(t) and len(t) <= 60:
                desc_do_anterior()
                secao, buf = t, []
            caps = None
            continue
        m = _SO_PRECO.match(l)
        if m:                                              # preço sozinho na linha: o nome (e a descrição) vieram antes
            preco = valor(m.group("v1") or m.group("v2"))
            if buf and len(buf) >= 2 and _parece_desc(buf[0]) and _parece_nome(buf[-1]) and itens:
                if not itens[-1]["descricao"]:                  # layout "Nome / preço / descrição"
                    itens[-1]["descricao"] = _limpa(" ".join(buf[:-1]))[:220]
                add(buf[-1], "", preco)
            elif buf:
                add(buf[0], " ".join(buf[1:3]), preco)
            elif caps:                                     # o "título" em CAIXA ALTA era o nome do prato, com o preço embaixo
                secao = caps[0]
                add(caps[1], "", preco)
            buf, caps = [], None
            continue
        m = _FIM.match(l)
        if m and m.group("txt").strip():
            desc_do_anterior()
            add(m.group("txt"), "", valor(m.group("v1") or m.group("v2")))
            buf, caps = [], None
            continue
        if _eh_secao(l):
            desc_do_anterior()
            caps = (secao, l) if not buf else None
            secao, buf = l.title() if l.isupper() else l, []
            continue
        caps = None
        if _RUIDO.search(l) and len(l) < 60:
            buf = []
            continue
        buf = (buf + [l])[-3:]
        if len(itens) >= MAX_ITENS:
            break
    desc_do_anterior()
    vistos, saida = set(), []
    for i in itens:                                        # o mesmo prato listado duas vezes (menu fixo + página) entra uma vez
        k = (i["secao"].lower(), i["nome"].lower(), i["preco"])
        if k not in vistos:
            vistos.add(k)
            saida.append(i)
    if duas_colunas > 0.1 * max(com_preco, 1):            # PDF em colunas: o texto sai misturado e os pratos trocariam de preço
        return []
    if len(saida) < MIN_ITENS or not layout_ok(saida, descartados[0]):
        return []
    return saida[:MAX_ITENS]


def layout_ok(itens: list[dict], descartados: int = 0) -> bool:
    """O cardápio foi lido na ordem certa? Recusa (fica só o link) quando:
    - muitas linhas com preço foram descartadas (tamanho/porção/horário no lugar do nome, colunas misturadas);
    - quase cada prato virou uma seção (o nome do prato foi lido como título);
    - muitos "nomes" são longos demais (a descrição foi lida como nome);
    - muitos pratos ficaram sem seção entre várias seções, ou o mesmo "nome" se repete (etiqueta lida como nome)."""
    n = len(itens)
    if not n:
        return False
    if descartados > 0.25 * (n + descartados):
        return False
    if n >= 8 and len({i["secao"] for i in itens}) > 0.5 * n:
        return False
    if sum(len(i["nome"]) > 60 for i in itens) > 0.3 * n:
        return False
    secoes = {i["secao"] for i in itens}
    if len(secoes) >= 3 and sum(not i["secao"] for i in itens) > 0.25 * n:
        return False                                       # muitos pratos sem seção no meio de seções: texto em colunas misturado
    nomes = Counter(i["nome"].lower() for i in itens)       # o mesmo "nome" em muitos pratos: era uma etiqueta ("Sem glúten", "Vegano")
    if nomes and nomes.most_common(1)[0][1] > max(2, 0.2 * n):
        return False
    return True


_BLOCOS = ("p", "li", "tr", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "dt", "dd", "td", "th", "br", "span")


def linhas_html(html: str) -> list[str]:
    """Texto da página em linhas, sem menus de navegação, rodapé, scripts e formulários. Títulos (h1-h4) viram '§§Título'."""
    soup = BeautifulSoup(html or "", "html.parser")
    for t in soup(["script", "style", "noscript", "svg", "nav", "header", "footer", "form", "iframe", "button", "select", "template"]):
        t.decompose()
    for h in soup.find_all(["h1", "h2", "h3", "h4"]):
        texto = h.get_text(" ", strip=True)
        h.clear()
        h.append("\n§§" + texto + "\n")
    for t in soup.find_all(["p", "li", "tr", "dt", "dd", "h5", "h6"]):
        t.insert_before("\n")
        t.insert_after("\n")
    for t in soup.find_all(["td", "th"]):
        t.insert_after(" ")
    for t in soup.find_all("br"):
        t.replace_with("\n")
    for t in soup.find_all(["div", "section", "article"]):
        t.insert_before("\n")
        t.insert_after("\n")
    texto = soup.get_text("")
    return [x for x in (y.strip() for y in texto.split("\n")) if x]


def itens_html(html: str) -> list[dict]:
    return itens_de_linhas(linhas_html(html))


def linhas_pdf(dados: bytes) -> list[str]:
    """Texto de um PDF (até MAX_PDF_PAGINAS páginas). Lista vazia se for escaneado, protegido ou inválido."""
    if not dados or len(dados) > MAX_PDF_BYTES or not dados[:1024].lstrip().startswith(b"%PDF"):
        return []
    try:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(dados))
        if r.is_encrypted:
            return []
        linhas = []
        for pg in r.pages[:MAX_PDF_PAGINAS]:
            linhas.extend((pg.extract_text() or "").splitlines())
        return linhas
    except Exception:   # PDF malformado não pode derrubar o bot
        return []


def itens_pdf(dados: bytes) -> list[dict]:
    return itens_de_linhas(linhas_pdf(dados))
