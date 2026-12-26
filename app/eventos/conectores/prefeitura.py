"""Conector das páginas de cultura da Prefeitura de São Paulo (prefeitura.sp.gov.br).

Só lê o que a página publica: a ficha "Serviço" de uma notícia (Quando / Local / Entrada) ou a programação presencial de uma
biblioteca (atividade, data e endereço). Sem data escrita, o item é ignorado; sem horário, a data fica marcada como incerta;
sem a palavra "gratuito", o preço fica como não informado. Respeita robots.txt e faz pausa entre as páginas.
O portal Sampa+Cultura não é lido: o robots.txt dele não permite robôs.
"""
import re
import time
import unicodedata
from datetime import datetime, timedelta
from urllib.parse import unquote, urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ...sources import sites
from ..bruto import EventoBruto, LocalBruto
from .base import Conector, Contexto, ErroFonte, FonteBloqueada, registrar

BASE = "https://prefeitura.sp.gov.br"
NOMINATIM = "https://nominatim.openstreetmap.org/search"   # política: no máximo 1 pedido por segundo, cliente identificado
FUSO = ZoneInfo("America/Sao_Paulo")
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
_MES = "|".join(MESES)
DATA_EXTENSO = re.compile(rf"\b(\d{{1,2}})\s+de\s+({_MES})(?:\s+de\s+(20\d\d))?", re.IGNORECASE)
DATA_NUM = re.compile(r"\b((?:\d{1,2}\s*(?:,|;|e)\s*)*\d{1,2})/(\d{1,2})/(20\d\d|\d\d)\b")
HORAS = re.compile(r"(?:\bdas|\bàs|\ba partir das)\s+(\d{1,2})(?:[h:](\d\d)?)(?:\s*(?:às|até|-|–)\s*(\d{1,2})[h:](\d\d)?)?", re.IGNORECASE)
RECORRENTE = re.compile(r"\b(toda|todo|todas|todos|segundas|terças|quartas|quintas|sextas|sábados|domingos)\b", re.IGNORECASE)


def _txt(el) -> str:
    for br in el.find_all("br"):
        br.replace_with("\n")
    for bloco in el.find_all(["p", "div", "li", "h1", "h2", "h3"]):
        bloco.append("\n")
    return "\n".join(x for x in (re.sub(r"\s+", " ", ln.replace("\xa0", " ")).strip() for ln in el.get_text().split("\n")) if x)


def _slug(u: str) -> str:
    return unicodedata.normalize("NFKD", unquote(u).rsplit("/", 1)[-1]).encode("ascii", "ignore").decode().lower()


def _data(ano, mes, dia, hora=0, minuto=0):
    try:
        return datetime(ano, mes, dia, hora, minuto, tzinfo=FUSO)
    except ValueError:
        return None


def datas(texto: str, publicado: datetime | None) -> list[tuple[int, int, int]]:
    """Datas escritas no texto. Sem ano, vale a próxima ocorrência depois da publicação; sem publicação, é ignorada."""
    out = []
    for m in DATA_NUM.finditer(texto):
        ano = int(m[3]) + (2000 if len(m[3]) == 2 else 0)
        out += [(ano, int(m[2]), int(d)) for d in re.findall(r"\d{1,2}", m[1])]
    for m in DATA_EXTENSO.finditer(texto):
        mes = MESES.index(m[2].lower()) + 1
        if m[3]:
            out.append((int(m[3]), mes, int(m[1])))
        elif publicado:
            out.append((publicado.year + (mes < publicado.month), mes, int(m[1])))
    return [d for d in dict.fromkeys(out) if _data(*d)]


def _horario(texto: str):
    """-> (hora, min, hora_fim, min_fim) ou None."""
    m = HORAS.search(texto)
    if not m or int(m[1]) > 23 or (m[3] and int(m[3]) > 23):
        return None
    return int(m[1]), int(m[2] or 0), int(m[3]) if m[3] else None, int(m[4] or 0)


def pagina(html: str) -> tuple[str, str, datetime | None]:
    """-> (título, texto do artigo, data de publicação)."""
    doc = BeautifulSoup(html, "html.parser")
    corpo, titulo = doc.select_one(".psp-news-text"), doc.select_one(".psp-news-title")
    if corpo is None or titulo is None:
        return "", "", None
    meta = re.search(rf"(\d{{1,2}}) de ({_MES}) de (20\d\d)\s*\|\s*Horário", doc.get_text(" "), re.IGNORECASE)
    publicado = _data(int(meta[3]), MESES.index(meta[2].lower()) + 1, int(meta[1])) if meta else None
    return re.sub(r"\s+", " ", titulo.get_text()).strip(), _txt(corpo), publicado


def _evento(url, titulo, quando, hora, local, endereco, cep, gratuito, descricao, categorias):
    ano, mes, dia = quando
    inicio = _data(ano, mes, dia, *(hora[:2] if hora else (0, 0)))
    fim = None
    if hora and hora[2] is not None:
        fim = _data(ano, mes, dia, hora[2], hora[3])
        if fim and fim <= inicio:
            fim += timedelta(days=1)
    return EventoBruto(fonte="prefeitura-sp", fonte_id=f"{_slug(url)[:120]}:{_slug(titulo)[:50]}:{ano}{mes:02d}{dia:02d}", titulo=titulo, url=url,
                       descricao=descricao, inicio=inicio, fim=fim, data_incerta=hora is None, fuso="America/Sao_Paulo", gratuito=gratuito,
                       categorias=categorias, local=LocalBruto(nome=local, endereco=endereco, cep=cep, cidade="São Paulo", estado="SP", pais="BR"))


def _categorias(texto: str) -> list[str]:
    t = texto.lower()
    return [nome for chave, nome in (("teatr", "Teatro"), ("espetáculo musical", "Shows"), ("show", "Shows"), ("réveillon", "Festas"),
                                     ("oficina", "Oficina"), ("exposi", "Exposição"), ("contação", "Infantil")) if chave in t][:3]


def extrair(url: str, html: str) -> list[EventoBruto]:
    titulo, texto, publicado = pagina(html)
    if not texto:
        return []
    linhas = texto.split("\n")
    corte = next((i for i, ln in enumerate(linhas) if ln.lower().startswith("serviço")), None)
    if corte is None:
        return []
    ficha = "\n".join(linhas[corte:])
    quando = re.search(r"^Quando:\s*(.+)$", ficha, re.IGNORECASE | re.MULTILINE)
    onde = re.search(r"^Local:\s*(.+)$", ficha, re.IGNORECASE | re.MULTILINE)
    if quando and onde:                                                        # notícia de um evento
        d = datas(quando[1], publicado)
        if len(d) != 1:                                                        # período ou várias datas: não adivinha
            return []
        nome = linhas[corte].split("–", 1)[-1].strip() if "–" in linhas[corte] else titulo
        prog = re.search(r"^Programação:?\s*\n(\d{1,2})h(\d\d)?\s*[–-]", ficha, re.IGNORECASE | re.MULTILINE)
        hora = _horario(quando[1]) or ((int(prog[1]), int(prog[2] or 0), None, 0) if prog else None)
        entrada = re.search(r"^Entrada:\s*(.+)$", ficha, re.IGNORECASE | re.MULTILINE)
        gratis = True if entrada and re.search(r"gratuit|grátis", entrada[1], re.IGNORECASE) else None
        local, _, resto = onde[1].partition(",")
        return [_evento(url, nome, d[0], hora, local.strip(), resto.strip(), "", gratis, ficha[:1500], _categorias(titulo + " " + nome))]
    # programação de um espaço: "Serviço:" traz o nome e o endereço; as atividades vêm antes
    local = linhas[corte + 1] if corte + 1 < len(linhas) else ""
    end = re.search(r"^Endereço:\s*(.+)$", ficha, re.IGNORECASE | re.MULTILINE)
    cep = re.search(r"CEP\s*-?\s*(\d{5}-\d{3})", ficha)
    if not (local.lower().startswith("biblioteca") and end):
        return []
    antes = BeautifulSoup(html, "html.parser").select_one(".psp-news-text")
    nomes = [n for n in (re.sub(r"\s+", " ", s.get_text().replace("\xa0", " ")).strip(" -–:\\") for s in antes.find_all(["strong", "b"]))
             if len(n) > 3 and not n.lower().startswith(("serviço", "atenção")) and not n.endswith(("UNIDADE", "PINHEIRO"))]
    blocos, atual = [], None
    for ln in linhas[:corte]:
        achado = next((n for n in nomes if ln.startswith(n)), None)
        if achado:
            atual = [achado, ln]
            blocos.append(atual)
        elif atual:
            atual.append(ln)
    out = []
    for nome, *corpo in blocos:
        t = "\n".join(corpo)
        quandos = datas(t, publicado)
        if not quandos or len(quandos) > 8:
            continue
        cabeca = "\n".join(ln for ln in corpo if len(ln) < 120)
        hora = None if RECORRENTE.search(cabeca) and len(quandos) == 1 else _horario(cabeca)
        gratis = True if re.search(r"gratuit|grátis", t, re.IGNORECASE) else None
        out += [_evento(url, nome, q, hora, local, end[1].strip(), cep[1] if cep else "", gratis, t[:1500], _categorias(t)) for q in quandos]
    return out


def consulta_endereco(local: LocalBruto) -> str:
    """'Rua Jaricunas, 458 - Vila Romana' -> 'Rua Jaricunas 458, São Paulo'. Na ficha de notícia, a rua vem no nome do local."""
    rua = re.search(r"^([^,]+),\s*(\d+)", local.endereco)
    if rua:
        return f"{rua[1]} {rua[2]}, São Paulo, Brasil"
    numero = re.search(r"número\s+([\d.]+)", local.endereco)
    if numero and local.nome:
        return f"{local.nome} {numero[1].replace('.', '')}, São Paulo, Brasil"
    return ""


def geocodificar(ctx: Contexto, local: LocalBruto, cache: dict) -> None:
    """Completa lat/lon pelo endereço publicado. Falhou ou caiu fora da região: fica sem coordenada."""
    q = consulta_endereco(local)
    if not q:
        return
    if q not in cache:
        cache[q] = None
        time.sleep(float(ctx.config.get("pausa_geo", 1.1)))
        try:
            r = ctx.requisitor.client.get(NOMINATIM, params={"format": "jsonv2", "q": q, "limit": 1, "countrycodes": "br"})
            ctx.stats.requisicoes += 1
            achado = r.json()[0] if r.status_code == 200 else None
            lat, lon = float(achado["lat"]), float(achado["lon"])
            if -24.1 < lat < -23.3 and -47.0 < lon < -46.3:
                cache[q] = (lat, lon)
        except Exception:  # noqa: BLE001 - sem coordenada não se descarta o evento
            ctx.stats.avisos.append("endereço sem coordenada")
    if cache[q]:
        local.lat, local.lon = cache[q]


def links(html: str, padrao: str) -> list[str]:
    achados = (urljoin(BASE, a["href"].split("#")[0].split("?")[0]) for a in BeautifulSoup(html, "html.parser").find_all("a", href=True))
    return list(dict.fromkeys(u for u in achados if u.startswith(BASE + "/web/cultura/w/") and re.search(padrao, _slug(u))))


@registrar
class PrefeituraSP(Conector):
    tipo = "prefeitura_sp"
    descricao = "Páginas de cultura da Prefeitura de São Paulo (ficha de serviço e programação das bibliotecas)"

    def coletar(self, ctx: Contexto):
        c, cli = ctx.config, ctx.requisitor.client
        pausa, maximo = float(c.get("pausa", 3)), int(c.get("max_paginas", 60))
        hoje = ctx.agora.astimezone(FUSO)
        mensais = []
        for k in range(int(c.get("meses", 2))):
            m, a = (hoje.month - 1 + k) % 12, hoje.year + (hoje.month - 1 + k) // 12
            mensais.append(f"{BASE}/web/cultura/w/programa%C3%A7%C3%A3o-regional-do-m%C3%AAs-de-{MESES[m].replace('ç', '%C3%A7')}-{a}")
        fila = [(u, 0) for u in [*mensais, f"{BASE}/web/cultura"]]
        vistos, lidas, n, coordenadas, recusas = set(), 0, 0, {}, []
        while fila and lidas < maximo:
            url, nivel = fila.pop(0)
            if unquote(url) in vistos:
                continue
            vistos.add(unquote(url))
            if not sites.permitido(url, cli):
                ctx.stats.avisos.append("URL ignorada pelo robots.txt")
                continue
            try:
                r = cli.get(url)
            except Exception as exc:  # noqa: BLE001 - uma página fora do ar não derruba a fonte
                ctx.stats.erros += 1
                ctx.stats.avisos.append(f"{type(exc).__name__} em uma página")
                continue
            lidas += 1
            ctx.stats.requisicoes += 1
            ctx.stats.paginas += 1
            if r.status_code in (401, 403, 429):
                # Recusa é respeitada: a página não é pedida de novo. Numa página ligada, segue para a próxima;
                # numa página principal, com 429 ou na terceira recusa, para de vez e guarda o que já foi lido.
                recusas.append(r.status_code)
                motivo = f"acesso negado (HTTP {r.status_code}) em {unquote(url)[len(BASE):]}"
                ctx.stats.avisos.append(motivo)
                print("prefeitura-sp:", motivo)
                if nivel == 0 or r.status_code == 429 or len(recusas) >= 3:
                    if not n:
                        raise FonteBloqueada(motivo)
                    return
                time.sleep(pausa)
                continue
            if r.status_code != 200:
                continue                                                       # mês ainda não publicado
            if nivel == 0:
                fila += [(u, 1) for u in links(r.text, r"^programacao-cultural-da-biblioteca|gratuit|reveillon|aniversario|virada")]
            for ev in extrair(url, r.text):
                if ev.inicio.date() >= hoje.date():
                    if c.get("geocodificar"):
                        geocodificar(ctx, ev.local, coordenadas)
                    yield ev
                    n += 1
                    if ctx.limite and n >= ctx.limite:
                        return
            time.sleep(pausa)
        if not lidas:
            raise ErroFonte("nenhuma página pôde ser lida")
