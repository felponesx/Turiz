#!/usr/bin/env python3
"""Interação TURIZ <-> Muse (protótipo, por arquivos). O Muse acha o perfil exato de cada restaurante e os posts sobre eventos e cardápios.

Não existe API do Muse acessível a este sistema: a integração é MANUAL e honesta, em dois passos que a pessoa faz no Muse:
  1) `python -m omnidata.muse pedido`   -> gera data/muse/pedido.json e data/muse/pedido.md (texto para colar no Muse);
  2) cola a resposta do Muse (JSON) em um arquivo e roda `python -m omnidata.muse importar resposta.json`.

Regras (as mesmas do resto do projeto):
  - a resposta do Muse é DADO NÃO CONFIÁVEL: só os campos do esquema entram; qualquer texto com instruções é ignorado;
  - nada é publicado direto: tudo entra como "pendente" em data/muse_redes.json e data/muse_sinais.json (arquivos próprios);
  - perfil só sobe de nível com prova independente: mesmo perfil já ligado pelo OSM ou pelo site oficial -> "confirmado";
    nome do perfil parecido com o do lugar + link de evidência -> "provavel"; o resto fica "pendente";
  - se já existe um perfil confirmado diferente, o do Muse vira "conflito" para revisão; nunca substitui o confirmado;
  - só links https de instagram.com, tiktok.com e facebook.com; nada de dado pessoal; nada de CNPJ/CPF/e-mail.
O app NÃO raspa redes sociais; quem consulta a rede é o Muse, sob o uso dele e dos termos dele."""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from urllib.parse import urlparse

from app.sources.instagram import normalizar_usuario, similaridade

PASTA = "data/muse"
SAIDA_REDES = "data/muse_redes.json"
SAIDA_SINAIS = "data/muse_sinais.json"
REDES = {"instagram": "instagram.com", "tiktok": "tiktok.com", "facebook": "facebook.com"}
TIPOS_SINAL = {"evento", "cardapio", "promocao", "novidade"}
USUARIO = re.compile(r"^[A-Za-z0-9._]{1,30}$")
PROIBIDO = re.compile(r"\d{14}|\d{3}\.?\d{3}\.?\d{3}-?\d{2}|[\w.+-]+@[\w-]+\.[\w.]+")      # CNPJ, CPF, e-mail


def chave(l: dict) -> str:
    return f"{l.get('fonte')}:{l.get('fonte_id')}"


def _ler(caminho, padrao):
    try:
        return json.load(open(caminho, encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _gravar(caminho, dado):
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dado, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(caminho + ".tmp", caminho)


PROMPT = """Você vai ajudar o TURIZ a ligar restaurantes e bares às redes sociais oficiais deles.
Para CADA lugar da lista abaixo, procure (1) o SITE OFICIAL próprio do estabelecimento e (2) o perfil OFICIAL do estabelecimento (não de fã-clube, não de outra unidade com nome parecido) e, se achar,
posts RECENTES e PÚBLICOS sobre eventos, novo cardápio ou promoções. Não invente: se não tiver certeza, deixe o campo vazio.
Responda SOMENTE com JSON neste formato (um item por lugar, mesmo "id" do pedido):
{"respostas":[{"id":"...","instagram":"usuario_sem_arroba","tiktok":"","facebook":"","evidencia_url":"link público que prova que o perfil é do lugar",
"site_oficial":"https://site-do-proprio-restaurante (vazio se não tiver; NÃO vale iFood, TripAdvisor, Google, rede social nem agregador)",
"sinais":[{"tipo":"evento|cardapio|promocao|novidade","titulo":"...","data":"AAAA-MM-DD ou vazio","url":"link do post"}]}]}
Não inclua CNPJ, CPF, e-mail nem telefone pessoal."""


def pedido(lugares: list[dict], redes: list[dict], limite: int = 50, pasta: str = PASTA) -> int:
    """Lugares com nome distintivo e ainda sem perfil confirmado, em lotes pequenos para a pessoa colar no Muse. Quem NÃO tem site vem primeiro:
    o site oficial achado alimenta o robô de logos."""
    ja = {(r.get("lugar_fonte"), str(r.get("lugar_fonte_id"))): r for r in redes if r.get("rede") == "instagram"}
    respondidos = _ler(SAIDA_REDES, {}).get("itens", {})
    alvo = []
    for l in lugares:
        k = chave(l)
        if k in respondidos or (ja.get((l.get("fonte"), str(l.get("fonte_id")))) or {}).get("status") == "confirmado":
            continue
        ex = l.get("extra") or {}
        if not l.get("nome") or ex.get("sem_nome_comercial") or ex.get("nome_generico") or l.get("lat") is None:
            continue
        if not any(len(p) >= 4 and not p.isdigit() for p in re.split(r"\W+", l["nome"])):
            continue                      # nome curto/numérico ("12", "2 em 1") não identifica o lugar para o Muse
        alvo.append((1 if l.get("site") else 0, 0 if l.get("fonte") == "osm" else 1, l["nome"], l))
    alvo = [x[-1] for x in sorted(alvo, key=lambda t: t[:3])][:limite]
    itens = [{"id": chave(l), "nome": l["nome"], "bairro": l.get("bairro") or "", "rua": (l.get("endereco") or "")[:70], "cidade": "São Paulo, SP",
              "site": l.get("site") or "", "perfil_conhecido": (ja.get((l.get("fonte"), str(l.get("fonte_id")))) or {}).get("usuario", "")} for l in alvo]
    _gravar(os.path.join(pasta, "pedido.json"), {"gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "itens": itens})
    with open(os.path.join(pasta, "pedido.md"), "w", encoding="utf-8") as f:
        f.write(PROMPT + "\n\nLUGARES:\n" + json.dumps(itens, ensure_ascii=False, indent=1) + "\n")
    return len(itens)


def _url_ok(u: str, rede: str | None = None) -> str:
    try:
        p = urlparse(str(u or "").strip())
    except ValueError:
        return ""
    if p.scheme != "https" or not p.netloc or PROIBIDO.search(u):
        return ""
    host = p.netloc.lower().removeprefix("www.")
    if rede and not (host == REDES[rede] or host.endswith("." + REDES[rede])):
        return ""
    return u.strip()[:300]


NAO_SITE_PROPRIO = ("instagram.com", "facebook.com", "tiktok.com", "twitter.com", "x.com", "youtube.com", "linktr.ee", "ifood.com.br", "tripadvisor.",
                    "google.", "goo.gl", "maps.app", "foursquare.com", "yelp.", "rappi.", "99food", "keeta", "ubereats.", "whatsapp.com", "wa.me",
                    "wixsite.com/", "blogspot.", "reclameaqui", "guiamais", "apontador", "telelistas", "cnpj", "econodata", "casadosdados")


def _site_ok(u) -> str:
    """Site próprio do restaurante: https, sem rede social/marketplace/agregador e sem CNPJ na URL. Só a raiz do site é guardada."""
    u = _url_ok(u)
    if not u:
        return ""
    p = urlparse(u)
    host = p.netloc.lower().removeprefix("www.")
    if any(b in host + p.path.lower() for b in NAO_SITE_PROPRIO):
        return ""
    return f"https://{p.netloc.lower()}/"


def validar_sites(client=None, lugares=None, pausa=1.0) -> dict:
    """Confere cada site sugerido pelo Muse com a NOSSA visita (robots.txt respeitado): o nome do lugar tem de aparecer no título/cabeçalho/
    og:site_name. Passou -> "provavel" (o robô de logos já pode usá-lo); não passou -> continua "pendente". Nunca "confirmado" sozinho."""
    import time
    from bs4 import BeautifulSoup
    from app.sources.busca_imagens import casa_nome
    from app.sources.sites import cliente_http, permitido
    client = client or cliente_http(20)
    nomes = {chave(l): l.get("nome") for l in (lugares or [])}
    banco = _ler(SAIDA_REDES, {"itens": {}})
    est = {"vistos": 0, "provavel": 0, "pendente": 0, "bloqueado": 0}
    for k, reg in banco.get("itens", {}).items():
        sit = reg.get("site")
        if not sit or sit.get("status") != "pendente":
            continue
        est["vistos"] += 1
        try:
            if not permitido(sit["url"], client):
                est["bloqueado"] += 1
                continue
            html = client.get(sit["url"]).text[:400_000]
        except Exception:
            est["pendente"] += 1
            continue
        soup = BeautifulSoup(html, "html.parser")
        og = soup.find("meta", attrs={"property": "og:site_name"})
        texto = " ".join([soup.title.get_text(" ") if soup.title else "", og.get("content", "") if og else ""]
                         + [h.get_text(" ") for h in soup.find_all(["h1", "h2"], limit=4)])
        if casa_nome(nomes.get(k) or reg.get("nome") or "", texto):
            sit.update(status="provavel", motivo="nome do lugar no título/cabeçalho do site")
            est["provavel"] += 1
        else:
            est["pendente"] += 1
        time.sleep(pausa)
    _gravar(SAIDA_REDES, banco)
    return est


def sites_provaveis() -> dict:
    """{chave do lugar: url} dos sites do Muse já conferidos por nós (usado pelo robô de logos)."""
    return {k: r["site"]["url"] for k, r in _ler(SAIDA_REDES, {}).get("itens", {}).items() if (r.get("site") or {}).get("status") == "provavel"}


def avaliar(lugar: dict, rede: str, usuario: str, evidencia: str, conhecidos: list[dict]) -> tuple[str, float, str]:
    """-> (status, confiança, motivo). Nunca rebaixa nem troca um confirmado."""
    mesmos = [r for r in conhecidos if r.get("rede") == rede]
    for r in mesmos:
        if (r.get("usuario") or "").lower() == usuario.lower() and r.get("origem") in ("osm_tag", "site", "api_oficial"):
            return "confirmado", 0.95, f"mesmo perfil já ligado por {r['origem']}"
    if any(r.get("status") == "confirmado" for r in mesmos):
        return "conflito", 0.3, "já existe outro perfil confirmado; revisar"
    sim = similaridade(usuario, lugar.get("nome") or "")
    if evidencia and sim >= 0.6:
        return "provavel", 0.7, f"nome do perfil parecido ({sim:.2f}) e evidência informada"
    return "pendente", 0.5, "só a palavra do Muse; sem prova independente"


def importar(resposta: dict, lugares: list[dict], redes: list[dict], hoje: str | None = None) -> dict:
    hoje = hoje or datetime.now(timezone.utc).date().isoformat()
    por_id = {chave(l): l for l in lugares}
    redes_por_lugar = {}
    for r in redes:
        redes_por_lugar.setdefault(f"{r.get('lugar_fonte')}:{r.get('lugar_fonte_id')}", []).append(r)
    banco = _ler(SAIDA_REDES, {"itens": {}})
    banco.setdefault("itens", {})
    sinais = _ler(SAIDA_SINAIS, {"sinais": []})
    est = {"lugares": 0, "perfis": 0, "confirmado": 0, "provavel": 0, "pendente": 0, "conflito": 0, "ignorados": 0, "sinais": 0, "sites": 0}
    vistos = {(s["id"], s["url"]) for s in sinais["sinais"]}
    itens = resposta.get("respostas") if isinstance(resposta, dict) else None
    for it in itens if isinstance(itens, list) else []:
        l = por_id.get(str(it.get("id") if isinstance(it, dict) else ""))
        if not l:
            est["ignorados"] += 1
            continue
        est["lugares"] += 1
        evid = _url_ok(it.get("evidencia_url"))
        regs = banco["itens"].setdefault(chave(l), {"nome": l.get("nome"), "perfis": {}})
        site = _site_ok(it.get("site_oficial"))
        if site and not l.get("site") and (regs.get("site") or {}).get("status") != "provavel":
            regs["site"] = {"url": site, "status": "pendente", "origem": "muse", "em": hoje}
            est["sites"] += 1
        for rede in REDES:
            bruto = str(it.get(rede) or "").strip()
            u = normalizar_usuario(bruto) if rede == "instagram" else bruto.lstrip("@").strip("/ ")
            if not u or not USUARIO.match(u) or PROIBIDO.search(u):
                continue
            st, conf, motivo = avaliar(l, rede, u, evid, redes_por_lugar.get(chave(l), []))
            atual = regs["perfis"].get(rede)
            if atual and atual.get("status") == "confirmado" and atual.get("usuario", "").lower() != u.lower():
                st, conf, motivo = "conflito", 0.3, "outro perfil já confirmado; revisar"
            elif atual and atual.get("usuario", "").lower() == u.lower() and ("pendente", "provavel", "confirmado").index(atual["status"]) > ("pendente", "provavel", "confirmado").index(st if st in ("pendente", "provavel", "confirmado") else "pendente"):
                continue                  # já estava melhor: não rebaixa
            regs["perfis"][rede] = {"usuario": u, "url": f"https://www.{REDES[rede]}/{u}/", "status": st, "confianca": conf, "motivo": motivo,
                                    "evidencia_url": evid, "origem": "muse", "em": hoje}
            est["perfis"] += 1
            est[st] += 1
        for s in (it.get("sinais") or [])[:10] if isinstance(it.get("sinais"), list) else []:
            if not isinstance(s, dict) or s.get("tipo") not in TIPOS_SINAL:
                continue
            url, titulo = _url_ok(s.get("url")), re.sub(r"\s+", " ", str(s.get("titulo") or ""))[:140].strip()
            if not url or not titulo or PROIBIDO.search(titulo) or (chave(l), url) in vistos:
                continue
            vistos.add((chave(l), url))
            sinais["sinais"].append({"id": chave(l), "lugar": l.get("nome"), "tipo": s["tipo"], "titulo": titulo, "url": url,
                                     "data": str(s.get("data") or "")[:10], "status": "pendente", "origem": "muse", "em": hoje})
            est["sinais"] += 1
    banco["atualizado_em"] = hoje
    _gravar(SAIDA_REDES, banco)
    _gravar(SAIDA_SINAIS, sinais)
    return est


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("pedido")
    a.add_argument("--limite", type=int, default=50)
    b = sp.add_parser("importar")
    b.add_argument("arquivo")
    sp.add_parser("validar-sites")
    x = ap.parse_args(argv)
    lugares = json.load(open("data/lugares.json", encoding="utf-8"))
    redes = _ler("data/redes_sociais.json", [])
    if x.cmd == "pedido":
        print("lugares no pedido:", pedido(lugares, redes, x.limite), "-> data/muse/pedido.md (cole no Muse)")
        return 0
    if x.cmd == "validar-sites":
        print("sites:", validar_sites(lugares=lugares))
        return 0
    try:
        resp = json.loads(open(x.arquivo, encoding="utf-8").read())
    except (OSError, ValueError) as e:
        print("ERRO: resposta ilegível (precisa ser o JSON do Muse):", e)
        return 2
    print("importado:", importar(resp, lugares, redes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
