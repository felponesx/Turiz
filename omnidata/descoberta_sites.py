#!/usr/bin/env python3
"""Descoberta própria de sites oficiais, sem chave de API (substitui o Google Places para site, telefone, horário e redes).

Para cada estabelecimento SEM site conhecido:
  1. gera domínios candidatos a partir do nome ("Feijão de Corda" -> feijaodecorda.com.br, feijaodecordasp.com.br, ...);
  2. consulta o DNS (barato) e só visita os que existem, respeitando robots.txt, com o cliente seguro do OMNIDATA;
  3. só aceita o site como OFICIAL com prova dupla: o NOME do lugar na página E uma prova de LOCAL (CEP, telefone, rua + número
     ou coordenada do JSON-LD a até 300 m). Sem a prova de local, o site não é usado (no máximo fica "provável", para conferência);
  4. extrai do site oficial: telefone (JSON-LD, links tel: e WhatsApp publicados pelo próprio lugar), horário, endereço, culinária,
     perfis de redes sociais e eventos (JSON-LD), sempre com proveniência.
Redes/franquias (mesmo nome em 4+ pontos): o site da rede vale para as unidades se o nome da rede estiver na página.

  python -m omnidata.descoberta_sites [--max 1500]"""
import argparse
import html as html_lib
import re
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse

import httpx

from app.sources.sites import extrair
from revisao.dedup import franquias
from revisao.texto import (
    distancia_m,
    nome_chave,
    normalizar_nome,
    numero_do_endereco,
    rua_do_endereco,
    sem_acento,
    so_digitos,
)

from . import arquivos, config, fontes, log
from .editorial import LIGACAO, TIPOS
from .enriquecimento import _meta, _titulo, agregador, horario_jsonld, redes_na_pagina, videos_na_pagina
from .rede import Bloqueado, ClienteSeguro, validar_url

FONTE = "descoberta_sites"
LOCAIS_FIXOS = {"centro", "jardins", "sp", "sao paulo", "shopping", "unidade", "filial", "loja", "matriz", "express", "delivery"}
VIAS = {"rua", "r", "avenida", "av", "alameda", "al", "travessa", "tv", "praca", "pca", "estrada", "estr", "rodovia", "largo", "viela", "via", "passagem",
        "doutor", "dr", "professor", "prof", "general", "gen", "brigadeiro", "brig", "coronel", "cel", "senador", "sen", "padre", "pe", "presidente", "pres",
        "engenheiro", "eng", "marechal", "mal", "dom", "santo", "santa", "sao", "nossa", "senhora"}
PAGINAS_EXTRAS = re.compile(r"contato|contact|localiza|endere|onde|unidade|lojas|sobre|about|fale|reserv|visite|como-chegar", re.IGNORECASE)


# ---------------- candidatos ----------------

def candidatos(nome: str, tipo: str = "", locais: set | None = None, maximo: int = 24) -> list[str]:
    """Domínios prováveis para o nome (calibrado nos 463 sites já conhecidos da base: reproduz 63% deles)."""
    locais = LOCAIS_FIXOS | (locais or set())
    toks = [t for t in normalizar_nome(nome).split() if t]
    if not toks:
        return []
    base = toks
    for k in (3, 2, 1):                                   # tira o sufixo de bairro/unidade: "Tutti Pizza Bom Retiro" -> "tutti pizza"
        if len(toks) > k + 1 and " ".join(toks[-k:]) in locais:
            base = toks[:-k]
            break
    sl = [t for t in base if t not in LIGACAO]
    dist = [t for t in sl if t not in TIPOS and not t.isdigit()]
    if not dist or max(len(t) for t in dist) < 4:
        return []                                          # só palavras genéricas ("Bar do Zé"): domínio adivinhado seria de outro
    tipos = [t for t in sl if t in TIPOS]
    bases: list[str] = []

    def add(*xs):
        for x in xs:
            x = re.sub(r"[^a-z0-9-]", "", x).strip("-")
            if 4 <= len(x.replace("-", "")) <= 30 and x not in bases:
                bases.append(x)
    add("".join(t for t in base if t not in TIPOS or t in LIGACAO), "".join(dist), "".join(base), "".join(sl))
    if base != toks:
        add("".join(toks), "".join(t for t in toks if t not in LIGACAO))
    if len(sl) > 1:
        add("-".join(sl))
    if len(dist) >= 2:
        add("".join(dist[:2]))
    sufixos = {"bar": ["bar"], "restaurante": ["restaurante"]}.get(tipo, ["bar", "restaurante"])
    for t in tipos[:1] + [x for x in sufixos if x not in tipos]:
        add(t + "".join(dist), "".join(dist) + t)
    for b in list(bases[:3]):
        add(b + "sp", b + "-sp")
    return [b + tld for b in bases for tld in (".com.br", ".com")][:maximo]


def resolve(dominio: str, resolver=socket.getaddrinfo) -> bool:
    try:
        validar_url(f"https://{dominio}/", resolver=resolver)
        return True
    except Bloqueado:
        return False


# ---------------- provas ----------------

def texto_visivel(html: str) -> str:
    t = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html[:600_000])
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html_lib.unescape(t))


def _tem_nome(alvo_toks: list[str], texto: str) -> bool:
    t = f" {normalizar_nome(texto)} "
    return bool(alvo_toks) and all(f" {p} " in t for p in alvo_toks)


def prova_nome(lugar: dict, html: str, lugs_jsonld: list) -> str:
    """'forte' (nome no JSON-LD, título, og:site_name ou h1), 'fraca' (nome só no texto) ou ''."""
    alvo = nome_chave(lugar["nome"]).split()
    if not alvo:
        return ""
    fortes = [l.get("nome") or "" for l in lugs_jsonld] + [_meta(html, "og:site_name"), _titulo(html)]
    fortes += re.findall(r"(?is)<h1[^>]*>(.{1,200}?)</h1>", html[:300_000])
    fortes += [a or b for a, b in re.findall(r'(?i)<img[^>]+alt=["\']([^"\']{2,120})["\'][^>]*logo|logo[^>]+alt=["\']([^"\']{2,120})["\']', html[:300_000])]
    if any(_tem_nome(alvo, re.sub(r"<[^>]+>", " ", f or "")) for f in fortes):
        return "forte"
    return "fraca" if _tem_nome(alvo, texto_visivel(html)[:200_000]) else ""


def _tokens_rua(endereco: str) -> list[str]:
    return [t for t in rua_do_endereco(endereco).split() if len(t) >= 4 and t not in VIAS and t not in LIGACAO]


def prova_local(lugar: dict, html: str, lugs_jsonld: list) -> str:
    """Qual prova de LOCAL a página traz: 'cep', 'telefone', 'endereco', 'coordenada' ou ''."""
    texto = sem_acento(texto_visivel(html)).lower()
    cep = so_digitos(lugar.get("cep"))
    if len(cep) == 8 and re.search(rf"(?<!\d){cep[:2]}\.?{cep[2:5]}\s*-?\s*{cep[5:]}(?!\d)", texto):
        return "cep"
    tel = so_digitos(lugar.get("telefone"))
    if len(tel) >= 8:
        for m in re.finditer(r"(?<!\d)[\d(][\d\s().-]{7,18}\d(?!\d)", texto + " " + html[:600_000]):
            if so_digitos(m.group(0)).endswith(tel[-8:]):
                return "telefone"
    num = numero_do_endereco(lugar.get("endereco") or "")
    toks = _tokens_rua(lugar.get("endereco") or "")
    if num and toks:
        alvo = max(toks, key=len)
        for m in re.finditer(rf"\b{re.escape(alvo)}\b", texto):
            if re.search(rf"\b{num}\b", texto[m.end():m.end() + 80]):
                return "endereco"
    lat, lon = lugar.get("lat"), lugar.get("lon")
    if lat is not None and lon is not None:
        for j in lugs_jsonld:
            if j.get("lat") is not None and j.get("lon") is not None and distancia_m(lat, lon, j["lat"], j["lon"]) <= 300:
                return "coordenada"
    return ""


ESTACIONADO_HOSTS = ("expireddomains.com", "sedo.com", "dan.com", "afternic.com", "hugedomains.com", "bodis.com", "parkingcrew.net", "domainmarket.com",
                     "undeveloped.com", "sav.com", "porkbun.com", "namecheap.com", "godaddy.com", "registro.br")
ESTACIONADO_TEXTO = re.compile(r"(this domain (is|may be) for sale|buy this domain|domain (is )?parked|dom[ií]nio (est[aá] )?[aà] venda|este dom[ií]nio pode estar [aà] venda|"
                               r"compre este dom[ií]nio|dom[ií]nio expirado|domain has expired|parked free)", re.I)


def estacionado(url_final: str, html: str) -> bool:
    """Domínio à venda/expirado/estacionado: não é site de ninguém."""
    h = (urlparse(url_final).hostname or "").lower()
    if any(h == d or h.endswith("." + d) for d in ESTACIONADO_HOSTS):
        return True
    return bool(ESTACIONADO_TEXTO.search(texto_visivel(html[:200_000])[:20_000]))


DDD = re.compile(r"(?<!\d)\(?\s*(?:\+?55\s*)?\(?([1-9]\d)\)?\s*9?\d{4}[\s.-]?\d{4}(?!\d)")
CEP_TXT = re.compile(r"(?<!\d)(\d{2})\.?(\d{3})-(\d{3})(?!\d)")


def presenca_sp(url_final: str, html: str) -> tuple[bool, bool, bool]:
    """-> (brasileiro, em_sao_paulo, so_fora). Para o site de REDE: sem sinal de São Paulo não liga às unidades daqui;
    se só aparecem DDD/CEP de outro lugar, é outro negócio com o mesmo nome."""
    texto = sem_acento(texto_visivel(html)).lower()[:300_000]
    ddds = {m.group(1) for m in DDD.finditer(texto)} | {t[1:3] for t in telefones_publicados(html)}
    ceps = {int(m.group(1)) for m in CEP_TXT.finditer(texto)}
    sp = "sao paulo" in texto or "11" in ddds or any(1 <= c <= 9 for c in ceps)
    fora = bool(ddds or ceps) and not ("11" in ddds or any(1 <= c <= 9 for c in ceps))
    br = (urlparse(url_final).hostname or "").endswith(".br") or "brasil" in texto or bool(ddds or ceps)
    return br, sp, fora


def links_internos(html: str, url: str, maximo=2) -> list[str]:
    host = urlparse(url).hostname
    out = []
    for m in re.finditer(r'(?is)<a[^>]+href=["\']([^"\'#]{1,300})["\'][^>]*>(.{0,120}?)</a>', html[:400_000]):
        href, rotulo = m.group(1), re.sub(r"<[^>]+>", " ", m.group(2))
        u = urljoin(url, href)
        if urlparse(u).hostname == host and u.rstrip("/") != url.rstrip("/") and (PAGINAS_EXTRAS.search(href) or PAGINAS_EXTRAS.search(rotulo)) and u not in out:
            out.append(u)
        if len(out) >= maximo:
            break
    return out


# ---------------- extração ----------------

def telefone_br(bruto: str) -> str:
    d = so_digitos(bruto)
    if str(bruto).strip().startswith("+") and not d.startswith("55"):
        return ""                                          # número de outro país
    if d.startswith("55") and len(d) in (12, 13):
        d = d[2:]
    if d.startswith("0") and len(d) in (11, 12):
        d = d[1:]
    if len(d) not in (10, 11) or not (11 <= int(d[:2]) <= 99) or (len(d) == 11 and d[2] != "9") or (len(d) == 10 and d[2] not in "2345"):
        return ""                                          # celular tem 9 dígitos começando por 9; fixo começa por 2 a 5
    return f"({d[:2]}) {d[2:-4]}-{d[-4:]}"


def telefones_publicados(html: str) -> list[str]:
    """Telefones que o PRÓPRIO site publica como contato (links tel: e wa.me/api.whatsapp)."""
    vistos = []
    for m in re.finditer(r'(?i)href=["\'](?:tel:|https?://(?:wa\.me/|api\.whatsapp\.com/send\?phone=))([+\d\s().-]{8,20})', html[:600_000]):
        t = telefone_br(m.group(1))
        if t and t not in vistos:
            vistos.append(t)
    return vistos[:3]


def extrair_dados(lugar: dict, html: str, url: str) -> dict:
    lugs, eventos = extrair(html, url, "restaurante")
    alvo = nome_chave(lugar["nome"])
    j = next((x for x in lugs if nome_chave(x.get("nome")) == alvo), None) or (lugs[0] if len(lugs) == 1 else {})
    campos = {}
    tel = telefone_br(str(j.get("telefone") or "")) or next(iter(telefones_publicados(html)), "")
    if tel:
        campos["telefone"] = tel
    for c in ("endereco", "culinaria"):
        v = str(j.get(c) or "").strip()
        if v:
            campos[c] = v[:200]
    h = horario_jsonld(html)
    if h:
        campos["horario"] = h[:300]
    return {"campos": campos, "redes": redes_na_pagina(html), "videos": videos_na_pagina(html), "eventos": [e for e in eventos if e.get("titulo")][:20]}


# ---------------- visita ----------------

def avaliar(lugar: dict, url: str, cliente, rede: bool = False) -> dict:
    """Visita a home (e até 2 páginas de contato) e decide: oficial | rede | provavel | nao_e. Nunca lança exceção de rede."""
    try:
        r = cliente.get(url)
    except Bloqueado as exc:
        return {"status": "bloqueado", "evidencia": str(exc)[:100]}
    except (httpx.HTTPError, OSError, UnicodeError, ValueError) as exc:     # um site malformado nunca derruba a execução inteira
        return {"status": "erro", "evidencia": type(exc).__name__}
    final = str(r.request.url) if r.request else url
    if r.status_code != 200 or "html" not in r.headers.get("content-type", "html"):
        return {"status": "erro", "evidencia": f"HTTP {r.status_code}"}
    if agregador(final):
        return {"status": "nao_e", "evidencia": f"redireciona para {urlparse(final).hostname}"}
    html = r.text
    if estacionado(final, html):
        return {"status": "nao_e", "evidencia": "domínio estacionado, expirado ou à venda"}
    dono = (urlparse(url).hostname or "").removeprefix("www.")
    h_final = (urlparse(final).hostname or "").removeprefix("www.")
    destino = final if not (h_final == dono or h_final.endswith("." + dono)) else ""
    # o endereço que o lugar controla é o domínio dele; para onde ele aponta (cardápio, construtor de site) fica registrado à parte
    url_site = f"https://{urlparse(url).hostname}/" if destino else final
    lugs, _ = extrair(html, final, "restaurante")
    nome = prova_nome(lugar, html, lugs)
    if not nome:
        return {"status": "nao_e", "evidencia": "o nome do lugar não aparece no site"}
    local = prova_local(lugar, html, lugs)
    pagina_prova = final
    if not local:
        for extra in links_internos(html, final):
            try:
                r2 = cliente.get(extra)
            except (Bloqueado, httpx.HTTPError, OSError, UnicodeError, ValueError):
                continue
            if r2.status_code == 200:
                local = prova_local(lugar, r2.text, extrair(r2.text, extra, "restaurante")[0])
                if local:
                    pagina_prova = extra
                    break
    base = {"url": url_site, "prova_nome": nome, "prova_local": local, "pagina_prova": pagina_prova} | ({"destino": destino} if destino else {})
    if local:
        return base | {"status": "oficial", "evidencia": f"nome ({nome}) + {local} na página"} | extrair_dados(lugar, html, final)
    br, sp, fora = presenca_sp(final, html)
    if fora and not sp:
        return {"status": "nao_e", "evidencia": "mesmo nome, mas o site só traz DDD/CEP de outra região"}
    if rede and nome == "forte":
        if br and sp:
            return base | {"status": "rede", "evidencia": "site da rede: nome no título/JSON-LD e presença em São Paulo"} | extrair_dados(lugar, html, final)
        return base | {"status": "provavel", "evidencia": "site com o nome da rede, mas sem sinal de São Paulo/Brasil"}
    if nome == "forte":
        return base | {"status": "provavel", "evidencia": "nome no título, mas sem CEP, telefone ou endereço que confirme a unidade"}
    return {"status": "nao_e", "evidencia": "nome só no texto, sem prova de local"}


# ---------------- execução ----------------

def _prioridade(l: dict, osm_primeiro=True) -> tuple:
    peso_tipo = {"restaurante": 0, "bar": 1}.get(l.get("tipo"), 2)
    dist = [t for t in nome_chave(l["nome"]).split() if t not in TIPOS]
    return (0 if (osm_primeiro and l.get("fonte") == "osm") else 1, peso_tipo, -len(" ".join(dist)), l["fonte_id"])


REGRAS_VERSAO = 2   # 2 (07/12/2026): rede exige presença em SP; homônimo de outra região e domínio estacionado são recusados


def escolher_alvos(lugares, estado: dict, fusoes: dict, agora, retentar_dias: int, reverificar_dias: int, maximo: int) -> list[dict]:
    com_site = set()
    for l in lugares:
        if (l.get("site") or "").strip() and not agregador(l["site"] if l["site"].startswith("http") else "http://" + l["site"]):
            ref = f"{l['fonte']}:{l['fonte_id']}"
            com_site.add(fusoes.get(ref, ref))
    lim_tentar, lim_rever = agora - timedelta(days=retentar_dias), agora - timedelta(days=reverificar_dias)
    alvos, ents = [], set()
    for l in sorted(lugares, key=_prioridade):
        ref = f"{l['fonte']}:{l['fonte_id']}"
        ent = fusoes.get(ref, ref)
        if ent in com_site or ent in ents:
            continue
        ant = estado.get(ref) or {}
        try:
            quando = datetime.fromisoformat(ant["verificado_em"]) if ant.get("verificado_em") else None
        except ValueError:
            quando = None
        oficial = ant.get("status") in ("oficial", "rede")
        dns_incerto = ant.get("status") in ("sem_dominio", "nao_encontrado") and ant.get("dns_completo") is not True
        regra_velha = ant.get("status") in ("oficial", "rede", "provavel") and int(ant.get("regras") or 1) < REGRAS_VERSAO   # decidido por regra antiga: refaz
        if quando and quando > (lim_rever if oficial else lim_tentar) and not dns_incerto and not regra_velha:
            continue
        if not oficial and not candidatos(l["nome"], l.get("tipo", "")):
            continue
        ents.add(ent)
        alvos.append(l)
        if len(alvos) >= maximo:
            break
    return alvos


def executar(dados="data", agora=None, maximo=None, desligadas: set | None = None, fabrica_cliente=None, resolver=socket.getaddrinfo, relogio=time.monotonic) -> dict:
    if FONTE in (desligadas or set()):
        log.registrar(FONTE, "fonte desligada no painel: nada visitado")
        return {"pausada": True, "alvos": 0}
    cfg = config.carregar()
    dc = cfg.get("descoberta_sites", {})
    agora = agora or datetime.now(timezone.utc)
    iso = agora.isoformat(timespec="seconds")
    lugares = arquivos.ler_dados(dados, "lugares", [])
    fusoes = (arquivos.ler(dados, "fusoes.json", {}) or {}).get("fusoes", {})
    est = arquivos.ler(dados, "sites_descobertos.json", {}) or {}
    estado = est.get("lugares", {})
    locais = {normalizar_nome(l.get("bairro") or "") for l in lugares if l.get("bairro")} - {""}
    redes = franquias(lugares)
    alvos = escolher_alvos(lugares, estado, fusoes, agora, dc.get("retentar_dias", 120), dc.get("reverificar_dias", 30), maximo or dc.get("max_lugares_por_execucao", 1500))
    # 1) DNS: só visita domínio que existe. Redes: uma busca por nome de rede, aplicada a todas as unidades depois.
    cands = {}
    for l in alvos:
        ref = f"{l['fonte']}:{l['fonte_id']}"
        ant = estado.get(ref) or {}
        cands[ref] = [urlparse(ant["url"]).hostname] if ant.get("status") in ("oficial", "rede") and ant.get("url") else \
            candidatos(l["nome"], l.get("tipo", ""), locais, dc.get("max_dominios_por_lugar", 24))
    todos = sorted({d for ds in cands.values() for d in ds if d})
    inicio = relogio()
    prazo = inicio + 60 * dc.get("max_minutos", 15)          # orçamento de tempo: a execução SEMPRE termina e grava o que achou
    existe = {}
    ex = ThreadPoolExecutor(max_workers=dc.get("trabalhadores_dns", 48))
    futuros = {ex.submit(resolve, d, resolver): d for d in todos}
    feitos, _ = wait(futuros, timeout=max(1, 60 * dc.get("max_minutos_dns", 4)))
    for f in feitos:
        existe[futuros[f]] = f.result()
    ex.shutdown(wait=False, cancel_futures=True)              # consulta DNS que travou não segura a execução
    # 2) visitas: no máximo `max_visitas_por_lugar` por lugar e `max_paginas` no total
    orcamento = {"paginas": dc.get("max_paginas", 1200)}
    fabrica = fabrica_cliente or (lambda: ClienteSeguro(cfg["rede"]["user_agent"], dc.get("timeout_s", 8), 1_500_000, cfg["rede"]["max_redirecionamentos"],
                                                       cfg["rede"]["intervalo_por_host_s"]))
    vistos_rede: dict[str, dict] = {}

    def processar(lote):
        cli = fabrica()
        saida = []
        for l in lote:
            ref = f"{l['fonte']}:{l['fonte_id']}"
            chave = nome_chave(l["nome"])
            e_rede = chave in redes
            if e_rede and chave in vistos_rede:
                saida.append((ref, dict(vistos_rede[chave], verificado_em=iso, nome=l["nome"])))
                continue
            vivos = [d for d in cands.get(ref, []) if existe.get(d)]
            dns_completo = all(d in existe for d in cands.get(ref, []))
            reg = {"status": "sem_dominio", "evidencia": f"{len(cands.get(ref, []))} domínios candidatos, {len(vivos)} existem", "verificado_em": iso, "nome": l["nome"],
                   "dns_completo": dns_completo}
            tentativas = []
            for d in vivos[:dc.get("max_visitas_por_lugar", 3)]:
                if orcamento["paginas"] <= 0 or relogio() > prazo:
                    reg = {"status": "adiado", "evidencia": "orçamento de páginas ou de tempo desta execução acabou", "nome": l["nome"]}
                    break
                orcamento["paginas"] -= 1
                try:
                    a = avaliar(l, f"https://{d}/", cli, rede=e_rede)
                except Exception as exc:  # noqa: BLE001 — página estranha vira "erro" deste domínio, não derruba os outros 1500 lugares
                    a = {"status": "erro", "evidencia": f"{type(exc).__name__}: {str(exc)[:80]}"}
                tentativas.append({"dominio": d, "status": a["status"]})
                if a["status"] in ("oficial", "rede", "provavel"):
                    reg = a | {"dominio": d, "verificado_em": iso, "nome": l["nome"]}
                    if a["status"] != "provavel":
                        break
                elif reg["status"] == "sem_dominio":
                    reg = {"status": "nao_encontrado", "evidencia": a["evidencia"], "verificado_em": iso, "nome": l["nome"]}
            if not dns_completo and reg["status"] in ("sem_dominio", "nao_encontrado"):
                reg = {"status": "adiado", "evidencia": "parte dos domínios não respondeu ao DNS a tempo; tenta de novo na próxima", "nome": l["nome"]}
            reg["tentativas"] = tentativas
            reg["dns_completo"] = dns_completo
            reg["regras"] = REGRAS_VERSAO
            if e_rede and reg.get("status") == "rede":
                vistos_rede[chave] = reg
            saida.append((ref, reg))
        try:
            cli.fechar()
        except Exception:  # noqa: BLE001
            pass
        return saida

    n = max(1, dc.get("trabalhadores", 12))
    lotes = [alvos[i::n] for i in range(n)]
    with ThreadPoolExecutor(max_workers=n) as ex:
        resultados = [x for parte in ex.map(processar, lotes) for x in parte]
    c = {"alvos": len(alvos), "dominios_testados": len(todos), "dns_sem_resposta": len(todos) - len(existe), "dominios_existentes": sum(existe.values()),
         "minutos": round((relogio() - inicio) / 60, 1), "adiados": sum(1 for _, reg in resultados if reg.get("status") == "adiado"), "paginas_visitadas": dc.get("max_paginas", 1200) - orcamento["paginas"],
         "oficiais": 0, "redes": 0, "provaveis": 0, "campos_extraidos": 0, "eventos": 0, "redes_sociais": 0}
    obs = {(o["ref"], o["campo"], o["fonte"]): o for o in arquivos.ler(dados, "observacoes.json.gz", [])}
    c["observacoes_retiradas"] = 0
    for ref, reg in resultados:
        if reg.get("status") == "adiado":
            continue
        ant = estado.get(ref) or {}
        velhas = [k for k, o in obs.items() if k[0] == ref and o["fonte"] == "sites" and str(o.get("metodo", "")).startswith("descoberta_")]
        for k in velhas:                     # o que a descoberta afirmou antes sai e só volta se a nova visita confirmar de novo
            del obs[k]
        if velhas and reg["status"] not in ("oficial", "rede"):
            c["observacoes_retiradas"] += len(velhas)
            log.registrar(FONTE, "observação retirada", "aviso", ref=ref, antes=ant.get("status"), agora=reg["status"], motivo=reg.get("evidencia", "")[:100])
        estado[ref] = reg
        if reg["status"] in ("oficial", "rede"):
            c["oficiais" if reg["status"] == "oficial" else "redes"] += 1
            conf = 0.85 if reg["status"] == "oficial" else 0.7
            valores = {"site": reg["url"], **({k: v for k, v in (reg.get("campos") or {}).items()} if reg["status"] == "oficial" else {})}
            for campo, v in valores.items():
                obs[(ref, campo, "sites")] = {"ref": ref, "campo": campo, "valor_original": v, "fonte": "sites", "url_fonte": reg.get("pagina_prova") or reg["url"],
                                              "coletado_em": iso, "metodo": f"descoberta_{reg['status']}", "confianca": conf,
                                              "status": "verificado" if reg["status"] == "oficial" else "observado"}   # site da rede: não conferido unidade a unidade
            c["campos_extraidos"] += len(valores)
            c["eventos"] += len(reg.get("eventos") or [])
            c["redes_sociais"] += len(reg.get("redes") or [])
        elif reg["status"] == "provavel":
            c["provaveis"] += 1
    # site da rede gravado antes da regra atual (07/12) saía como "verificado": rebaixa para "observado", que é o que ele é
    c["observacoes_rebaixadas"] = 0
    for o in obs.values():
        if o["fonte"] == "sites" and o.get("metodo") == "descoberta_rede" and o.get("status") != "observado":
            o["status"], o["confianca"] = "observado", min(o.get("confianca", 0.7), 0.7)
            c["observacoes_rebaixadas"] += 1
    arquivos.gravar(dados, "observacoes.json.gz", sorted(obs.values(), key=lambda o: (o["ref"], o["campo"], o["fonte"])), gz=True)
    tot = {"tentados": len(estado), "oficiais": sum(1 for s in estado.values() if s.get("status") == "oficial"),
           "redes": sum(1 for s in estado.values() if s.get("status") == "rede"), "provaveis": sum(1 for s in estado.values() if s.get("status") == "provavel"),
           "com_telefone": sum(1 for s in estado.values() if (s.get("campos") or {}).get("telefone")),
           "com_horario": sum(1 for s in estado.values() if (s.get("campos") or {}).get("horario")),
           "com_redes_sociais": sum(1 for s in estado.values() if s.get("redes")),
           "eventos": sum(len(s.get("eventos") or []) for s in estado.values())}
    arquivos.gravar(dados, "sites_descobertos.json", {"gerado_em": iso, "resumo": tot | {"ultima_execucao": c}, "lugares": estado})
    c |= exportar_eventos(dados, estado, lugares, agora)
    st = "ok" if c["paginas_visitadas"] or not alvos else "falha"
    est_f = arquivos.ler(dados, "fontes_estado.json", {})
    fontes.registrar_execucao(est_f, FONTE, iso, datetime.now(timezone.utc).isoformat(timespec="seconds"), st, len(alvos), c["oficiais"] + c["redes"], c["campos_extraidos"],
                              c["provaveis"], 0, f"{c['dominios_existentes']} de {c['dominios_testados']} domínios candidatos existem; {c['paginas_visitadas']} páginas visitadas")
    arquivos.gravar(dados, "fontes_estado.json", est_f)
    log.registrar(FONTE, "execução", **c)
    return c | {"total": tot}


def exportar_eventos(dados, estado: dict, lugares: list[dict], agora) -> dict:
    """Eventos (JSON-LD) publicados nos sites OFICIAIS achados -> data/omnidata/eventos_sites.json, lido pelo coletor de eventos
    (fonte `sites-oficiais`, conector feed_json com `arquivo`). Evento sem local declarado herda o lugar dono do site.
    Só eventos de hoje em diante; nada é inventado: sem data de início, o evento fica de fora."""
    por_ref = {f"{l['fonte']}:{l['fonte_id']}": l for l in lugares}
    hoje = agora.date().isoformat()
    out, vistos = [], set()
    for ref, s in sorted(estado.items()):
        if s.get("status") != "oficial":
            continue
        dono = por_ref.get(ref) or {}
        for e in s.get("eventos") or []:
            ini = str(e.get("inicio") or "")
            if not e.get("titulo") or not ini or ini[:10] < hoje or e.get("fonte_id") in vistos:
                continue
            vistos.add(e.get("fonte_id"))
            sem_local = not (e.get("local_nome") or e.get("endereco") or e.get("lat") is not None)
            out.append({"id": e.get("fonte_id"), "titulo": str(e["titulo"])[:300], "descricao": str(e.get("descricao") or "")[:1000], "inicio": ini, "fim": e.get("fim"),
                        "url": e.get("url") or s.get("url"), "imagem": e.get("imagem_url") or "", "categoria": e.get("categoria") or "",
                        "local_nome": dono.get("nome", "") if sem_local else e.get("local_nome", ""), "endereco": dono.get("endereco", "") if sem_local else e.get("endereco", ""),
                        "lat": dono.get("lat") if sem_local else e.get("lat"), "lon": dono.get("lon") if sem_local else e.get("lon"),
                        "preco_min": e.get("preco_min"), "gratuito": e.get("gratuito") if e.get("preco_min") is not None else None, "ingresso_url": e.get("ingresso_url") or "",
                        "organizador": dono.get("nome", ""), "lugar_ref": ref, "site": s.get("url")})
    arquivos.gravar(dados, "eventos_sites.json", {"gerado_em": agora.isoformat(timespec="seconds"), "eventos": out})
    return {"eventos_exportados": len(out)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default="data")
    ap.add_argument("--max", type=int)
    a = ap.parse_args(argv)
    from bots.status import bot
    with bot("descoberta_sites") as rep:
        rep.progresso(0, 1, atual="Procurando sites oficiais pelo nome (DNS + página, robots.txt respeitado)")
        r = executar(a.dados, maximo=a.max, desligadas=fontes.desligadas())
        rep.contar(captados=r.get("paginas_visitadas", 0), novos=r.get("oficiais", 0) + r.get("redes", 0))
        rep.total_no_sistema(sites_descobertos=(r.get("total") or {}).get("oficiais", 0))
        print({k: v for k, v in r.items() if k != "total"}, r.get("total"))
    log.gravar(a.dados)
    return 0


if __name__ == "__main__":
    sys.exit(main())
