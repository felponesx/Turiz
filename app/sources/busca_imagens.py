"""Robô de pesquisa de imagens: procura na internet fotos de lugares e eventos que ainda não têm foto própria.

Por que existe: o app só publica lugar ou evento com foto própria (politicas.yml, publicacao.so_com_foto_propria).
O bot de imagens já pega as fotos marcadas no OpenStreetMap e a imagem de capa do site oficial; este robô pesquisa onde
aquele não alcança. Guarda só a REFERÊNCIA (link, autor, licença): o bot de fotos baixa e adapta ao bloco do app.

Fontes, da mais segura para a menos:
  commons   - Wikimedia Commons, fotos tiradas a até 150 m do lugar cujo título ou descrição traz o nome dele.
              Lugar confirmado pela posição E pelo nome, licença livre vinda da API -> "aprovada".
  openverse - Openverse (busca do WordPress em Flickr, Commons e outros acervos de licença aberta), só fotografias de
              tamanho médio ou grande com licença que permite uso comercial. Sem posição na foto, a identidade vem só do
              texto: nome do lugar + "São Paulo" ou o bairro no título/etiquetas -> "aprovada"; só o nome -> "pendente"
              (fica para revisão e não conta para publicar).
  eventos   - evento futuro sem imagem: a imagem de capa (og:image) da página oficial do próprio evento, com robots.txt
              respeitado. Segue a decisão do dono do projeto sobre imagem do próprio estabelecimento/organizador.

Nunca usa busca de imagens do Google/Bing (termos de uso e direitos desconhecidos) nem raspa redes sociais.
"""
import re
import time
import unicodedata
from datetime import datetime, timezone
import httpx
from .imagens import COMMONS_API, LIVRES, UA_WIKI, _limpa, _status_site, og_image
from .sites import cliente_http, permitido

OPENVERSE_API = "https://api.openverse.org/v1/images/"
RAIO_M = 150
POR_LUGAR = 3
GENERICAS = {"restaurante", "restaurant", "bar", "lanchonete", "lanches", "cafe", "cafeteria", "padaria", "pizzaria", "casa", "comida",
             "ltda", "eireli", "the", "and", "dos", "das", "del", "los", "las", "com", "sao", "paulo", "sp", "loja", "unidade", "filial",
             "food", "grill", "point", "espaco", "club", "clube"}


def normalizar(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def palavras(nome: str) -> list[str]:
    """Palavras que identificam o lugar (sem as genéricas: 'Bar do Zé' -> ['ze'] não basta; precisa de 3+ letras)."""
    return [p for p in normalizar(nome).split() if len(p) >= 3 and p not in GENERICAS][:4]


def casa_nome(nome: str, texto: str) -> bool:
    """Todas as palavras que identificam o lugar aparecem no texto, e pelo menos uma tem 4+ letras."""
    ps = palavras(nome)
    if not ps or not any(len(p) >= 4 for p in ps):
        return False
    t = set(normalizar(texto).split())
    return all(p in t for p in ps)


def _licenca_openverse(r: dict) -> str:
    lic, ver = (r.get("license") or "").lower(), (r.get("license_version") or "").strip()
    if lic == "cc0":
        return "CC0"
    if lic == "pdm":
        return "Public domain"
    return f"CC {lic.upper()} {ver}".strip()


def commons_perto(lugar: dict, client: httpx.Client) -> list[dict]:
    """Fotos do Commons a até RAIO_M metros com o nome do lugar no título ou na descrição."""
    r = client.get(COMMONS_API, params={"action": "query", "format": "json", "generator": "geosearch", "ggscoord": f"{lugar['lat']}|{lugar['lon']}",
                                        "ggsradius": RAIO_M, "ggsnamespace": 6, "ggslimit": 30, "prop": "imageinfo",
                                        "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1280})
    r.raise_for_status()
    saida = []
    for pg in (r.json().get("query") or {}).get("pages", {}).values():
        ii = (pg.get("imageinfo") or [None])[0]
        if not ii or not str(ii.get("mime", "image/jpeg")).startswith("image/") or ii.get("mime") == "image/svg+xml":
            continue
        md = ii.get("extmetadata") or {}
        texto = " ".join([pg.get("title", ""), _limpa((md.get("ObjectName") or {}).get("value", "")), _limpa((md.get("ImageDescription") or {}).get("value", ""))])
        if not casa_nome(lugar["nome"], texto):
            continue
        lic = (md.get("LicenseShortName") or {}).get("value", "")
        saida.append({"fonte": "busca_commons", "url": ii["url"], "thumb_url": ii.get("thumburl", ""), "largura": ii.get("width"),
                      "altura": ii.get("height"), "licenca": lic, "autor": _limpa((md.get("Artist") or {}).get("value", ""))[:300],
                      "creditos_url": ii.get("descriptionurl", ""), "status": "aprovada" if LIVRES.match(lic) else "pendente"})
    return saida


class LimiteAtingido(Exception):
    """A fonte pediu para parar (HTTP 429): o resto da rodada segue sem ela."""


def openverse(lugar: dict, client: httpx.Client) -> list[dict]:
    """Fotografias de licença aberta com o nome do lugar; "aprovada" só com São Paulo ou o bairro no texto."""
    q = f"{lugar['nome']} São Paulo"[:200]
    r = client.get(OPENVERSE_API, params={"q": q, "license_type": "commercial", "category": "photograph", "size": "medium,large",
                                          "mature": "false", "page_size": 20})
    if r.status_code == 429:
        raise LimiteAtingido("openverse")
    r.raise_for_status()
    bairro = palavras(lugar.get("bairro") or "")
    saida = []
    for x in r.json().get("results") or []:
        if not str(x.get("url") or "").startswith("https://"):
            continue
        texto = " ".join([x.get("title") or ""] + [t.get("name", "") for t in x.get("tags") or [] if isinstance(t, dict)])
        if not casa_nome(lugar["nome"], texto):
            continue
        t = set(normalizar(texto).split())
        local = ({"sao", "paulo"} <= t) or "sampa" in t or (bool(bairro) and all(b in t for b in bairro))
        saida.append({"fonte": "openverse", "url": x["url"], "thumb_url": x.get("thumbnail") or "", "largura": x.get("width"),
                      "altura": x.get("height"), "licenca": _licenca_openverse(x), "autor": (x.get("creator") or "")[:300],
                      "creditos_url": x.get("foreign_landing_url") or "", "status": "aprovada" if local else "pendente"})
    return saida


def melhores(cands: list[dict], n: int = POR_LUGAR) -> list[dict]:
    """Aprovadas primeiro, depois as maiores; sem repetir URL."""
    vistos, out = set(), []
    for c in sorted(cands, key=lambda c: (c["status"] == "aprovada", min(c.get("largura") or 0, c.get("altura") or 0)), reverse=True):
        if c["url"] not in vistos:
            vistos.add(c["url"])
            out.append(c)
    return out[:n]


def fila(lugares: list[dict], com_foto: set, recentes: set) -> list[dict]:
    """Quem pesquisar primeiro: sem foto aprovada, não pesquisado há pouco, com coordenada e nome que identifica.
    OpenStreetMap antes da Receita; dentro de cada um, os mais completos (site, telefone, horário) primeiro."""
    alvo = []
    for l in lugares:
        k = (l["fonte"], str(l["fonte_id"]))
        if k in com_foto or k in recentes or l.get("lat") is None or not palavras(l.get("nome") or ""):
            continue
        if (l.get("extra") or {}).get("ativo") is False:
            continue
        completo = sum(1 for c in ("site", "telefone", "horario", "endereco") if l.get(c))
        alvo.append((0 if l["fonte"] == "osm" else 1, -completo, l["nome"], l))
    return [x[-1] for x in sorted(alvo, key=lambda t: t[:3])]


def pesquisar_lugares(lugares: list[dict], fontes=("commons", "openverse"), limite: int = 400, pausa: float = 1.0,
                      cliente_wiki=None, cliente_ov=None, progresso=None) -> tuple[list[dict], dict, list]:
    """-> (registros para a tabela imagens, estatísticas, chaves pesquisadas)."""
    wiki = cliente_wiki or httpx.Client(timeout=30, headers={"User-Agent": UA_WIKI})
    ov = cliente_ov or httpx.Client(timeout=30, headers={"User-Agent": UA_WIKI})
    regs, feitos = [], []
    st = {"pesquisados": 0, "com_foto_nova": 0, "aprovadas": 0, "pendentes": 0, "falhas": 0, "openverse_parou": False}
    ativas = set(fontes)
    for n, l in enumerate(lugares[:limite], 1):
        cands = []
        for f in ("commons", "openverse"):
            if f not in ativas:
                continue
            try:
                cands += commons_perto(l, wiki) if f == "commons" else openverse(l, ov)
            except LimiteAtingido:
                ativas.discard("openverse")
                st["openverse_parou"] = True
            except (httpx.HTTPError, ValueError, KeyError):
                st["falhas"] += 1
        st["pesquisados"] += 1
        feitos.append((l["fonte"], str(l["fonte_id"])))
        escolhidas = melhores(cands)
        if any(c["status"] == "aprovada" for c in escolhidas):
            st["com_foto_nova"] += 1
        for c in escolhidas:
            st["aprovadas" if c["status"] == "aprovada" else "pendentes"] += 1
            regs.append({"lugar_fonte": l["fonte"], "lugar_fonte_id": str(l["fonte_id"]), **c})
        if progresso:
            progresso(n, min(limite, len(lugares)), l["nome"], itens=[f"{l['nome']}: {len(escolhidas)} foto(s)"] if escolhidas else (),
                      captados=len(escolhidas))
        time.sleep(pausa)
    return regs, st, feitos


def capa_de_eventos(eventos: list, client=None, pausa: float = 1.0, agora: datetime | None = None, progresso=None) -> dict:
    """Para cada evento FUTURO sem imagem, a imagem de capa da página oficial dele. Altera os objetos Evento recebidos.
    Só roda se a política aprova imagem do próprio estabelecimento/organizador (politicas.yml)."""
    st = {"sem_imagem": 0, "achadas": 0, "bloqueados_robots": 0, "falhas": 0, "politica": _status_site()}
    if st["politica"] != "aprovada":
        return st
    agora = agora or datetime.now(timezone.utc)
    client = client or cliente_http(20)
    alvo = []
    for e in eventos:
        ini = e.inicio if (e.inicio is None or e.inicio.tzinfo) else e.inicio.replace(tzinfo=timezone.utc)
        if not e.imagem_url and ini and ini >= agora and e.status in ("agendado", "adiado", "remarcado"):
            alvo.append(e)
    st["sem_imagem"] = len(alvo)
    for n, e in enumerate(alvo, 1):
        pagina = next((u for u in (e.url_oficial, e.url, e.ingresso_url) if (u or "").startswith("http")), "")
        if not pagina:
            continue
        try:
            if not permitido(pagina, client):
                st["bloqueados_robots"] += 1
                continue
            r = client.get(pagina)
            r.raise_for_status()
            img = og_image(r.text, str(r.url))
        except httpx.HTTPError:
            st["falhas"] += 1
            continue
        if img and img.startswith("https://"):
            e.imagem_url = img[:600]
            e.extra = {**(e.extra or {}), "imagem_origem": {"fonte": "pagina_do_evento", "pagina": pagina[:600],
                                                             "em": agora.date().isoformat()}}
            st["achadas"] += 1
        if progresso:
            progresso(n, len(alvo), e.titulo[:60], captados=1 if img else 0)
        time.sleep(pausa)
    return st
