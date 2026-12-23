"""Monta o pacote estático do TURIZ V2 a partir do app publicado (Turiz 3) e da saída de coletar_inteligencia.py.

O app original não é alterado: este script lê uma cópia do index.html publicado e escreve um pacote novo em --saida:

  index.html              app com o módulo V2 (frontend/v2/turiz_v2.js + .css) e só fotos verificadas
  mais/manifest.json      um arquivo por distrito oficial (96), baixados do mais próximo para o mais distante
  mais/d-<distrito>.json  linhas no formato do carregador MAIS do app + colunas do V2 (distrito, flags, confiança, facetas)
  mais/badalados.json ... arquivos extras do app publicado, copiados como estão (depois da checagem de privacidade)
  v2/vocab.json           vocabulário da busca (o mesmo de inteligencia/vocab.py)
  v2/detalhe/d-*.json     origem de cada informação, confiança explicada, distrito e foto, por distrito
  v2/roteiros.json, v2/territorio.json, v2/fotos/*

Uso:
  python coletar_inteligencia.py
  python frontend/build_v2.py --html <index.html do app publicado> --extras <pasta mais/ do app publicado> --saida <pasta>

Sem rede, sem chave, sem dado inventado. Falha (código 1) se encontrar algo que pareça CNPJ/CPF no que vai ser publicado.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V2_PADRAO = os.path.join(RAIZ, "build", "v2")
AQUI = os.path.join(RAIZ, "frontend", "v2")

USER = (-23.5505, -46.6333)          # mesma posição simulada do app (Praça da Sé)
N_EMBUTIDOS_PERTO = 300              # lugares V2 embutidos na página para a primeira tela não esperar download
TIPOS_NOME = ["restaurante", "bar", "padaria", "doceria", "cafeteria"]   # ordem de TIPOS_NOME do app
PRIORIDADE_TIPO = ["padaria", "cafeteria", "doceria", "sorveteria", "bar"]
TIPO_COMO_COZINHA = ["pizzaria", "hamburgueria", "lanchonete", "sorveteria", "street_food", "mercado"]
F_APROX = 4

ICONES = {
    # desenhos próprios, no mesmo traço do sprite do app (24x24, contorno)
    "v2leaf": '<symbol id="i-v2leaf" viewBox="0 0 24 24"><path d="M5 19c0-8 5-13 14-14-1 9-6 14-14 14z"/><path d="M5 19l7-7"/></symbol>',
    "v2access": '<symbol id="i-v2access" viewBox="0 0 24 24"><circle cx="12" cy="4.5" r="1.7"/><path d="M12 7v6h5l2 5"/><path d="M8.5 10.5a5.5 5.5 0 1 0 6.8 7.6"/></symbol>',
    "v2tower": '<symbol id="i-v2tower" viewBox="0 0 24 24"><path d="M4 21h16"/><path d="M6 21V9h12v12"/><path d="M9 9V5h6v4"/><path d="M9 13h2M13 13h2M9 17h2M13 17h2"/></symbol>',
}

# fora de decimais (coordenadas), nomes de arquivo e base64
META_BUSCA = ('<meta name="claude:search" content="Turiz V2 é um app para descobrir restaurantes, bares, cafés, festas e eventos em São Paulo. '
              'A pessoa busca do jeito que fala (prato, cozinha, bairro, experiência), vê por que cada lugar apareceu e de onde vem cada informação, '
              'explora os 96 distritos e roteiros a pé. Interface clara com detalhes dourados, navegação inferior e mapa; um guia gastronômico e de vida noturna.">')
RE_DOC = re.compile(r"(?<![0-9A-Za-z+/=._-])(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{3}\.\d{3}\.\d{3}-\d{2}|\d{14})(?![0-9A-Za-z+/=_])")
RE_DATA_URI = re.compile(r"data:image/[a-z]+;base64,[A-Za-z0-9+/=]+")


def km(a, b, c, d):
    r = math.pi / 180
    h = math.sin((c - a) * r / 2) ** 2 + math.cos(a * r) * math.cos(c * r) * math.sin((d - b) * r / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def ler(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def gravar(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def bloco(html: str, ident: str) -> tuple[int, int]:
    """(início, fim) do conteúdo de <script type="application/json" id="ident">."""
    m = re.search(r'<script type="application/json" id="%s">' % re.escape(ident), html)
    if not m:
        raise SystemExit(f"bloco {ident} não encontrado no index.html")
    fim = html.index("</script>", m.end())
    return m.end(), fim


def trocar_bloco(html: str, ident: str, obj) -> str:
    a, b = bloco(html, ident)
    txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return html[:a] + txt + html[b:]


def trocar(html: str, de: str, para: str, n: int = 1) -> str:
    achou = html.count(de)
    if achou != n:
        raise SystemExit(f"esperava {n} ocorrência(s) de {de[:70]!r}, achei {achou}: o app publicado mudou; revise o build_v2.py")
    return html.replace(de, para)


# ---------------------------------------------------------------- linhas do carregador MAIS
def decod(codigos, lista):
    return [(lista[c >> 3], c & 7) for c in codigos or []]


def linha_mais(ix, det, voc):
    """índice V2 + detalhe -> linha [id,t,nome,cui,lat,lon,end,bairro,hor,tel,site,src,aprox,tc,tem, distrito,flags,conf,ti,es,pr,ex,inicio]."""
    (id_, nome, ti, es, pr, ex, dist, la, lo, fl, cf, ini, hor, bairro) = ix
    fac = voc["facetas"]
    tipos = [s for s, _ in decod(ti, fac["tipos"])]
    tc = 0
    for t in PRIORIDADE_TIPO:
        if t in tipos:
            tc = TIPOS_NOME.index("doceria") if t == "sorveteria" else TIPOS_NOME.index(t)
            break
    culs = sorted(decod(es, fac["culinarias"]), key=lambda x: x[1])
    if culs:
        cui = voc["rotulos"]["culinarias"][culs[0][0]]
    else:
        cui = next((voc["rotulos"]["tipos"][t] for t in TIPO_COMO_COZINHA if t in tipos), "")
    tem = 1 if any(s == "tematico" for s, _ in decod(ex, fac["experiencias"])) else 0
    pv = det.get("pv") or []
    src = 0 if (pv[:1] or ["osm"])[0] == "osm" else 1
    return [id_, 1 if tc == 1 else 0, nome, cui, round(la / 1e5, 5), round(lo / 1e5, 5), det.get("e", ""), bairro, hor,
            det.get("tel", ""), det.get("site", ""), src, 1 if fl & F_APROX else 0, tc, tem,
            str(dist), fl, cf, ti, es, pr, ex, str(ini) if ini else ""]


def ler_v2(v2):
    voc = ler(os.path.join(v2, "vocab.json"))
    det = {}
    for f in os.listdir(os.path.join(v2, "detalhe")):
        if f.startswith("d-") and f.endswith(".json"):
            det[f[2:-5]] = ler(os.path.join(v2, "detalhe", f))
    linhas = {}
    for f in sorted(os.listdir(os.path.join(v2, "indice"))):
        for ix in ler(os.path.join(v2, "indice", f)):
            d = det.get(str(ix[6]), {}).get(str(ix[0]))
            if d is None:
                continue
            linhas[ix[0]] = (linha_mais(ix, d, voc), d)
    return voc, det, linhas


# ---------------------------------------------------------------- fotos
def imagens(linhas, pasta_fotos):
    """{api-id: [[url, licença, autor, crédito, "aprovada"]]} só com fotos verificadas que existem em v2/fotos."""
    saida, usados = {}, []
    for id_, (_, d) in linhas.items():
        f = d.get("foto")
        if not f or not re.fullmatch(r"\d+\.(jpg|jpeg|png|webp)", f[0] or "") or not os.path.exists(os.path.join(pasta_fotos, f[0])):
            continue
        estado = f[4] if len(f) > 4 else ""
        if estado not in ("verificada", "com_ressalva"):
            continue
        lic = f[1] or "licença não informada"
        if estado == "com_ressalva":
            lic = "foto do site oficial do lugar (autorização formal não registrada)"
        saida[f"api-{id_}"] = [[f"v2/fotos/{f[0]}", lic, f[2] or "", f[3] or "", "aprovada"]]
        usados.append(f[0])
    return saida, usados


# ---------------------------------------------------------------- privacidade
def checar_privacidade(nome, texto):
    """CNPJ/CPF formatados ou 14 dígitos seguidos (fora de imagens embutidas), chaves de documento e o link antigo com CNPJ."""
    limpo = RE_DATA_URI.sub("", texto)
    suspeitos = [m.group(0) for m in RE_DOC.finditer(limpo) if set(re.sub(r"\D", "", m.group(0))) != {"0"}]   # máscara 00.000.000/0000-00
    if re.search(r'"(cnpj|cpf|razao_social)"\s*:', limpo, re.I) or "lojalocal.com" in limpo:
        suspeitos.append("chave cnpj/cpf/razao_social ou link com CNPJ")
    return [f"{nome}: {s}" for s in suspeitos[:5]]


# ---------------------------------------------------------------- montagem
def montar(html_base, extras, v2, saida):
    html = open(html_base, encoding="utf-8").read()
    voc, det, linhas = ler_v2(v2)
    dist = {d["codigo"]: d for d in voc["distritos"]}
    if os.path.isdir(saida):
        shutil.rmtree(saida)
    os.makedirs(os.path.join(saida, "mais"))

    # tiles por distrito
    por_dist = {}
    for id_, (r, _) in linhas.items():
        por_dist.setdefault(r[15], []).append(r)
    arquivos = []
    for cod, rows in sorted(por_dist.items(), key=lambda x: int(x[0])):
        rows.sort(key=lambda r: r[0])
        f = f"d-{cod}.json"
        gravar(os.path.join(saida, "mais", f), rows)
        c = dist[cod]["centro"]
        arquivos.append({"f": f, "lat": c[0], "lon": c[1], "grupo": "v2", "d": cod, "z": dist[cod]["zona"], "n": len(rows),
                         "b": os.path.getsize(os.path.join(saida, "mais", f))})
    # contagens da cidade toda (o app mostra estes números, não só os dos distritos já baixados)
    cont = {"pratos": {}, "experiencias": {}, "zonas": {}}
    for r, _ in linhas.values():
        for c in r[20]:
            k = voc["facetas"]["pratos"][c >> 3]
            cont["pratos"][k] = cont["pratos"].get(k, 0) + 1
        for c in r[21]:
            k = voc["facetas"]["experiencias"][c >> 3]
            cont["experiencias"][k] = cont["experiencias"].get(k, 0) + 1
        z = dist[r[15]]["zona"]
        cont["zonas"][z] = cont["zonas"].get(z, 0) + 1
    gravar(os.path.join(saida, "mais", "manifest.json"), {"formato": "turiz-v2", "total": len(linhas), "contagens": cont, "arquivos": arquivos,
                                                          "colunas_extras": ["distrito", "flags", "confianca", "tipos", "culinarias", "pratos", "experiencias", "inicio_atividade"]})
    for f in ("badalados.json", "franquias.json", "logos.json"):
        if extras and os.path.exists(os.path.join(extras, f)):
            shutil.copy(os.path.join(extras, f), os.path.join(saida, "mais", f))

    # v2/
    os.makedirs(os.path.join(saida, "v2", "detalhe"))
    shutil.copy(os.path.join(v2, "vocab.json"), os.path.join(saida, "v2", "vocab.json"))
    for k, m in det.items():
        gravar(os.path.join(saida, "v2", "detalhe", f"d-{k}.json"), m)
    for f in ("roteiros.json", "territorio.json", "manifest.json"):
        shutil.copy(os.path.join(v2, f), os.path.join(saida, "v2", f))
    imgs, usados = imagens(linhas, os.path.join(v2, "fotos"))
    os.makedirs(os.path.join(saida, "v2", "fotos"))
    for f in usados:
        shutil.copy(os.path.join(v2, "fotos", f), os.path.join(saida, "v2", "fotos", f))

    # lugares embutidos: os do app publicado que o V2 publica (com as colunas novas) + os mais próximos da posição simulada
    a, b = bloco(html, "api-lugares")
    antigos = json.loads(html[a:b])
    emb, fora = [], 0
    for r in antigos:
        novo = linhas.get(r[0])
        if not novo:
            fora += 1
            continue
        n = list(novo[0])
        for i in (3, 6, 7, 8, 9, 10):          # o que o app publicado já tinha e o V2 não trouxe
            if not n[i] and i < len(r) and r[i]:
                n[i] = r[i]
        emb.append(n)
    ja = {r[0] for r in emb}
    perto = sorted((km(USER[0], USER[1], r[4], r[5]), r[0]) for r, _ in linhas.values() if r[0] not in ja)
    emb += [linhas[i][0] for _, i in perto[:N_EMBUTIDOS_PERTO]]
    html = trocar_bloco(html, "api-lugares", emb)
    html = trocar_bloco(html, "api-imagens", imgs)       # só fotos verificadas; sai o link com CNPJ e os logotipos antigos
    html = trocar_bloco(html, "api-fotos-ex", {})        # não era usado (1,9 MB)

    # identidade e dados de demonstração
    html = trocar(html, "<title>Turiz 3</title>", "<title>Turiz V2</title>" + META_BUSCA)
    if html[:15].lower() == "<!doctype html>":
        html = "<!DOCTYPE html>" + html[15:]
    html = trocar(html, "Turiz 3", "Turiz V2", 5)
    html = trocar(html, 'const imgSeg=u=>/^data:image', 'const imgSeg=u=>/^v2\\/fotos\\/\\d+\\.(jpg|jpeg|png|webp)$/.test(u||"")?u:/^data:image')
    html = trocar(html, 'franquias:"explore"}[n]||"profile")', 'franquias:"explore",v2regiao:"explore",v2roteiro:"explore"}[n]||"profile")')
    html = trocar(html, 'const quemSou=()=>PROTO?"Lucas Ferreira":((S.user&&S.user.nome)||(S.user&&S.user.email)||"Você");',
                  'const quemSou=()=>(S.user&&S.user.nome)||(S.user&&S.user.email)||"Você";')
    html = trocar(html, "xp:PROTO?4320:0,", "xp:0,")
    html = trocar(html, '{id:"s2",d:"Celular Android",w:"Último acesso há 2 dias",cur:false},{id:"s3",d:"Notebook",w:"Último acesso há 9 dias",cur:false}', "")
    html = trocar(html, 'const FRIENDS=["Marina Silva","Rafael Costa","Júlia Martins","Pedro Alves"];', "const FRIENDS=[];")
    html = re.sub(r"const REV_POOL=\[.*?\]\];", "const REV_POOL=[];", html, count=1, flags=re.S)
    html = trocar(html, '"Lucas Ferreira"', '"Você"', 4)        # ranking antigo (já substituído pela tela real; some do pacote)
    # nota de exemplo: no V2 não existe nota "validada" de mentira nem XP de demonstração
    html = trocar(html, 'String(12345678000190).padStart(14,"0")', '"0".repeat(14)')
    html = trocar(html, 'if(!PROTO&&S.flow&&S.flow.stage==="scan")h=h.replace(', 'if(S.flow&&S.flow.stage==="scan")h=h.replace(')
    html = trocar(html, "if(!PROTO){V.history=PVN.telaHistorico;S.rewards=[];S.sessions=[]}",
                  "if(!PROTO){V.history=PVN.telaHistorico;S.sessions=[]}S.rewards=[];")

    # ícones, estilo e módulo V2
    i = html.index("<defs>") + len("<defs>")
    html = html[:i] + "".join(ICONES.values()) + html[i:]
    css = open(os.path.join(AQUI, "turiz_v2.css"), encoding="utf-8").read()
    js = open(os.path.join(AQUI, "turiz_v2.js"), encoding="utf-8").read()
    if "</script" in js.lower():
        raise SystemExit("turiz_v2.js não pode conter </script>")
    m = list(re.finditer(r"<script>", html))
    if not m:
        raise SystemExit("script principal não encontrado")
    principal = max(m, key=lambda x: html.find("</script>", x.end()) - x.end())
    fim = html.index("</script>", principal.end()) + len("</script>")
    html = html[:principal.start()] + f'<style id="turiz-v2-css">{css}</style>' + html[principal.start():fim] + f'<script id="turiz-v2">{js}</script>' + html[fim:]
    with open(os.path.join(saida, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)

    # checagem final do que vai ser publicado
    problemas = []
    for raiz, _, fs in os.walk(saida):
        for f in fs:
            if f.endswith((".json", ".html")):
                problemas += checar_privacidade(os.path.relpath(os.path.join(raiz, f), saida), open(os.path.join(raiz, f), encoding="utf-8").read())
    tam = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(saida) for f in fs)
    n_arq = sum(len(fs) for _, _, fs in os.walk(saida))
    resumo = {"lugares": len(linhas), "distritos": len(arquivos), "embutidos": len(emb), "embutidos_fora_do_v2": fora, "fotos": len(usados),
              "arquivos": n_arq, "mb": round(tam / 1048576, 1), "html_mb": round(os.path.getsize(os.path.join(saida, "index.html")) / 1048576, 1),
              "problemas_privacidade": problemas}
    return resumo


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--html", required=True, help="index.html do app publicado (Turiz 3)")
    ap.add_argument("--extras", default="", help="pasta mais/ do app publicado (badalados, franquias, logos)")
    ap.add_argument("--v2", default=V2_PADRAO, help="saída de coletar_inteligencia.py (padrão build/v2)")
    ap.add_argument("--saida", default=os.path.join(RAIZ, "build", "turiz-v2-app"))
    a = ap.parse_args(argv)
    r = montar(a.html, a.extras, a.v2, a.saida)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 1 if r["problemas_privacidade"] else 0


if __name__ == "__main__":
    sys.exit(main())
