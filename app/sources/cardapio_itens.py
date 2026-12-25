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

_NUM = r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d{1,4}(?:[.,]\d{1,2})|\d{1,4}"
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
# linha que continua a anterior (quebra de linha no meio do prato): começa com minúscula
_CONTINUA = re.compile(r"^[a-zà-ú]")
_INICIO_NOME = re.compile(r"^[A-ZÀ-Ú]")
_LIGA_FIM = re.compile(r"(\b(de|da|do|das|dos|com|e|ou|em|a|ao|para|sem)|,)$", re.I)  # nome partido: "Rolinho primavera de"
_LIGA_INICIO = re.compile(r"^(e|ou)\s")          # continuação do nome: "e cebolinha" ("com ..." costuma ser descrição)
BUF = 6                                                    # linhas guardadas antes do preço (nome + descrição de várias linhas)
_UM_PRECO = r"(?:(?:R\$|RS)\s*(?:" + _NUM + r")|\d{1,4}(?:\.\d{3})?,\d{2})"
_PRECO_TOKEN = re.compile(r"(?:R\$|RS)\s*(" + _NUM + r")|(\d{1,4}(?:\.\d{3})?,\d{2})", re.I)
# linha só com dois ou mais preços ("R$ 13,00 R$ 14,00 R$ 21,00"): os nomes vieram antes, em lista
_SO_PRECOS = re.compile(r"^" + _UM_PRECO + r"(?:[\s|/·•]+" + _UM_PRECO + r")+\s*$", re.I)
# o que não é descrição de prato: aviso de cookies, rodapé, endereço, preço de outro item
_DESC_RUIDO = re.compile(r"cookies?|pol[ií]tica de privacidade|termos de uso|bottom of page|todos os direitos|"
                         r"^(rua|r\.|av\.?|avenida|alameda|al\.|rod\.|estrada)\s|R\$\s*\d", re.I)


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


def _desc(partes) -> str:
    d = _limpa(" ".join(p for p in partes if p and not _DESC_RUIDO.search(p)))[:220]
    return d if len(d) >= 5 else ""                      # "Top", "Novo": etiqueta, não descrição


def _modo_titulos(linhas: list[str]) -> bool:
    """Títulos pequenos (h5/h6, marcados com '¶') são o NOME do prato quando quase todos têm o preço logo abaixo
    (ex.: '##### Preciosa' / 'R$48' / 'Limão taiti...'). Senão são tratados como linhas comuns."""
    tot = ok = 0
    for n, l in enumerate(linhas):
        if not l.startswith("¶"):
            continue
        tot += 1
        for x in linhas[n + 1:n + 4]:
            if x.startswith(("¶", "§§")):
                break
            if _SO_PRECO.match(x) or _FIM.match(x):
                ok += 1
                break
    return tot >= MIN_ITENS and ok >= 0.6 * tot


def itens_de_linhas(linhas) -> list[dict]:
    """Pratos a partir de linhas de texto (página ou PDF). Linhas que começam com '§§' são títulos de seção vindos do HTML
    (h1-h4) e com '¶' títulos pequenos (h5/h6). Formatos aceitos:
      'Nome ..... 42,50' / 'Nome R$ 42' (preço na mesma linha); 'Nome' + 'descrição' + 'R$ 42,50';
      'Nome' + 'R$ 42,50' + 'descrição'; título pequeno com o nome + preço + descrição;
      nomes em lista seguidos dos preços em lista, na mesma ordem e na mesma quantidade (PDF em tabela).
    Quando a quantidade de nomes e de preços não bate, nada é pareado (os preços trocariam de prato)."""
    L = []
    for bruto in linhas:
        b = str(bruto)
        pre = "§§" if b.startswith("§§") else "¶" if b.startswith("¶") else ""
        t = _limpa(b[len(pre):]) if pre else _limpa(b)
        if t:
            L.append(pre + t)
    titulos = _modo_titulos(L)
    itens, secao, buf, hist = [], "", [], []                 # hist: nomes seguidos, sem preço (lista de uma tabela)
    pend, apos_titulo = None, False                       # nome de título '¶' esperando o preço / último prato veio de título
    caps = None                                            # (seção anterior, linha) quando uma linha em CAIXA ALTA virou seção
    caps_ult = None                                        # o mesmo, enquanto a "seção" ainda não tem prato (pode ser o nome do prato)
    com_preco = duas_colunas = 0                           # linhas com preço / com dois ou mais preços (layout em colunas)
    descartados = [0]                                      # linhas com preço cujo "nome" não parece prato

    def add(nome, desc, preco):
        nome = _nome_limpo(nome)
        if _nome_ok(nome) and preco is not None:
            nonlocal caps_ult
            caps_ult = None
            itens.append({"secao": _secao_limpa(secao)[:60], "nome": nome[:90], "descricao": _limpa(desc)[:220], "preco": preco})
            return True
        if preco is not None and not _RUIDO.search(nome):
            descartados[0] += 1
        return False

    def mesma_secao():
        return itens and itens[-1]["secao"] == _secao_limpa(secao)[:60]

    def desc_do_anterior(linhas_soltas=None):
        """Linhas soltas logo depois de um prato, antes do próximo prato ou seção, são a descrição dele.
        Não atravessa título de seção: o texto de apresentação da seção seguinte não vira descrição do último prato."""
        soltas = buf if linhas_soltas is None else linhas_soltas
        if not (soltas and mesma_secao() and not itens[-1]["descricao"]):
            return
        if len(soltas) == 1 and len(soltas[0]) <= 40 and (_LIGA_FIM.search(itens[-1]["nome"]) or _LIGA_INICIO.match(soltas[0])):
            itens[-1]["nome"] = (itens[-1]["nome"] + " " + soltas[0])[:90]     # "Caldo de soja com tofu" + "e cebolinha"
        elif apos_titulo or _parece_desc(soltas[0]):
            itens[-1]["descricao"] = _desc(soltas)

    n = 0
    while n < len(L):
        l = L[n]
        n += 1
        n_precos = len(_PRECO_SOLTO.findall(l))
        com_preco += n_precos > 0
        if l.startswith("¶"):
            if titulos:
                desc_do_anterior()
                pend, buf, hist, caps, caps_ult, apos_titulo = l[1:], [], [], None, None, False
                continue
            l = l[1:]
        if l.startswith("§§"):
            t = l[2:]
            if t and not _FIM.match(t) and not _RUIDO.search(t) and len(t) <= 60:
                desc_do_anterior()
                secao, buf = t, []
            caps, caps_ult, pend, hist, apos_titulo = None, None, None, [], False
            continue
        if _SO_PRECOS.match(l):                            # vários preços numa linha: só vale se os nomes vieram em lista, mesma quantidade
            vals = [valor(a or b) for a, b in _PRECO_TOKEN.findall(l)]
            if not pend and len(hist) == len(vals) >= 2:
                for h, v in zip(hist, vals, strict=True):
                    add(h, "", v)
            else:
                descartados[0] += len(vals)
                duas_colunas += 1
            buf, hist, caps, pend, apos_titulo = [], [], None, None, False
            continue
        duas_colunas += n_precos > 1
        m = _SO_PRECO.match(l)
        if m:                                              # preço sozinho na linha: o nome (e a descrição) vieram antes
            preco = valor(m.group("v1") or m.group("v2"))
            if pend:                                       # título pequeno = nome; o que veio entre ele e o preço é descrição
                add(pend, _desc(buf[:2]), preco)
                buf, hist, caps, pend, apos_titulo = [], [], None, None, True
                continue
            c = 1                                          # nomes em lista seguidos dos preços em lista
            while n - 1 + c < len(L) and _SO_PRECO.match(L[n - 1 + c]):
                c += 1
            if c >= 2:
                if len(hist) == c:
                    for h, x in zip(hist, L[n - 1:n - 1 + c], strict=True):
                        mm = _SO_PRECO.match(x)
                        add(h, "", valor(mm.group("v1") or mm.group("v2")))
                else:                                      # quantidades diferentes: não dá para saber qual preço é de qual prato
                    descartados[0] += c
                n += c - 1
                buf, hist, caps, apos_titulo = [], [], None, False
                continue
            if buf and len(buf) >= 2 and all(_parece_desc(x) for x in buf[:-1]) and _parece_nome(buf[-1]) and itens:
                if not itens[-1]["descricao"] and mesma_secao():   # layout "Nome / preço / descrição"
                    itens[-1]["descricao"] = _desc(buf[:-1])
                add(buf[-1], "", preco)
            elif (buf and caps_ult and not re.search(r"[>/|]", caps_ult[1])
                  and all((len(x) > 45 or _parece_desc(x)) and not re.match(r"[A-ZÀ-Ú]{2,}\s+[A-ZÀ-Ú]{2,}", x) for x in buf)):
                secao = caps_ult[0]                        # "CAMPARI TONIC" / texto do drink / R$ 35: o título era o nome
                add(caps_ult[1], _desc(buf[:3]), preco)
            elif buf:                                      # texto longo/minúsculo no começo = descrição do anterior ou apresentação
                lead = 0
                while len(buf) >= 2 and lead < len(buf) - 1 and (_CONTINUA.match(buf[lead]) or len(buf[lead]) > 60):
                    lead += 1
                if lead:
                    desc_do_anterior(buf[:lead])
                add(buf[lead], _desc(buf[lead + 1:lead + 4]), preco)
            elif caps:                                     # o "título" em CAIXA ALTA era o nome do prato, com o preço embaixo
                secao = caps[0]
                add(caps[1], "", preco)
            buf, hist, caps, apos_titulo = [], [], None, False
            continue
        m = _FIM.match(l)
        if m and m.group("txt").strip():
            txt, preco = m.group("txt"), valor(m.group("v1") or m.group("v2"))
            if pend:
                add(pend, _desc([txt] + buf[:1]) if buf else _desc([txt]), preco)
            elif _CONTINUA.match(txt) and buf:             # "BIFUM Macarrão de arroz com legumes," / "cogumelos e curry 68,00"
                s = max((k for k, x in enumerate(buf) if _INICIO_NOME.match(x)), default=None)
                if s is None:
                    desc_do_anterior()
                    add(txt, "", preco)
                else:
                    desc_do_anterior(buf[:s])
                    resto = buf[s + 1:] + [txt]
                    if len(resto) == 1 and (_LIGA_FIM.search(buf[s]) or _LIGA_INICIO.match(txt)):
                        add(buf[s] + " " + txt, "", preco)         # o nome só continuou na linha de baixo
                    else:
                        add(buf[s], _desc(resto), preco)
            else:
                desc_do_anterior()
                add(txt, "", preco)
            buf, hist, caps, pend, apos_titulo = [], [], None, None, False
            continue
        if _eh_secao(l) and not pend:
            desc_do_anterior()
            caps = (secao, l) if not buf else None
            caps_ult = (secao, l.title() if l.isupper() else l)
            secao, buf, hist, apos_titulo = (l.title() if l.isupper() else l), [], [], False
            continue
        caps = None
        if _RUIDO.search(l) and len(l) < 60:
            buf, hist = [], []
            continue
        buf = (buf + [l])[-BUF:]
        hist = (hist + [l])[-12:] if _parece_nome(l) and not _parece_desc(l) else []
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
    """Texto da página em linhas, sem menus de navegação, rodapé, scripts e formulários. Títulos (h1-h4) viram '§§Título'
    e títulos pequenos (h5/h6) viram '¶Título'."""
    soup = BeautifulSoup(html or "", "html.parser")
    for t in soup(["script", "style", "noscript", "svg", "nav", "header", "footer", "form", "iframe", "button", "select", "template"]):
        t.decompose()
    for h in soup.find_all(["h1", "h2", "h3", "h4"]):
        texto = h.get_text(" ", strip=True)
        h.clear()
        h.append("\n§§" + texto + "\n")
    for h in soup.find_all(["h5", "h6"]):                 # título pequeno: muitas vezes é o nome do prato (ver _modo_titulos)
        texto = h.get_text(" ", strip=True)
        h.clear()
        h.append("\n¶" + texto + "\n")
    for t in soup.find_all(["p", "li", "tr", "dt", "dd"]):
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
