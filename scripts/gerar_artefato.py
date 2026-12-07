#!/usr/bin/env python3
"""Gera a versão "artefato" do painel (visualização somente leitura com um retrato dos dados reais).
O artefato do claude.ai não pode buscar dados no GitHub (CSP), então o retrato vai junto como arquivos JSON.
Saída: PASTA/index.html + PASTA/d/*.json (status e dados) + PASTA/c/*.json (Core). Uso: python scripts/gerar_artefato.py PASTA"""
import gzip
import json
import os
import re
import sys
from datetime import datetime, timezone

import httpx

REPO = "felponesx/Turiz"
OMNI_PAINEL = ("resumo.json", "fontes.json", "alertas.json", "insights.json", "revisao_entidades.json", "entidades.json.gz", "editorial.json", "noticias.json",
               "social.json", "proveniencia.json.gz", "mudancas.json.gz", "entidades_historico.json.gz", "enriquecimento.json", "log.jsonl")
RAW = f"https://raw.githubusercontent.com/{REPO}"


def baixar(branch, caminho):
    try:
        r = httpx.get(f"{RAW}/{branch}/{caminho}", headers={"User-Agent": "turiz-artefato"}, timeout=60)     # URL fixa https do GitHub
        return r.content if r.status_code == 200 else None
    except httpx.HTTPError:
        return None


def main(saida):
    os.makedirs(f"{saida}/d", exist_ok=True)
    os.makedirs(f"{saida}/c", exist_ok=True)
    reg = json.load(open("painel/bots.json", encoding="utf-8"))
    n = 0
    for b in reg["bots"]:
        raw = baixar("bot-status", f"status/{b['id']}.json")
        if raw:
            open(f"{saida}/d/{b['id']}.json", "wb").write(raw); n += 1
    for nome in ("bots", "fila", "resumo", "config", "decisoes"):
        raw = baixar("bot-control", f"control/{nome}.json")
        if raw:
            open(f"{saida}/c/{nome}.json", "wb").write(raw)
    for nome in ("coverage_summary.json", "revisao_resumo.json", "app_atualizacoes.json", "mapeamento.json"):
        open(f"{saida}/d/{nome}", "wb").write(open(f"data/{nome}", "rb").read())
    open(f"{saida}/d/eventos_lista.json", "wb").write(open("data/eventos.json", "rb").read())
    for nome in ("coverage_neighborhoods", "coverage_metrics", "coverage_categories", "coverage_priorities", "coverage_history", "descobertas"):
        p = f"data/{nome}.json.gz"
        if os.path.exists(p):
            open(f"{saida}/d/{nome}.json", "wb").write(gzip.open(p, "rb").read())
    for nome in OMNI_PAINEL:                     # OMNIDATA: só os arquivos que o painel lê (prefixo evita colidir com status de bot de mesmo nome)
        p = f"data/omnidata/{nome}"
        if os.path.exists(p):
            raw = gzip.open(p, "rb").read() if nome.endswith(".gz") else open(p, "rb").read()
            open(f"{saida}/d/omnidata_{nome.removesuffix('.gz')}", "wb").write(raw)
    js = open("painel/app.js", encoding="utf-8").read()
    js = js.replace('const PARAMS = new URLSearchParams(location.search);', 'const PARAMS = new URLSearchParams("base=d/&ctl=c/");\nconst SOMENTE_LEITURA = true;\nlet HASH_ATUAL = "#/";\nconst navegar = (h) => { HASH_ATUAL = h; window.scrollTo(0, 0); desenhar(); };', 1)
    js = re.sub(r'location\.hash = ([^;]+?);', r'navegar(\1);', js)
    js = js.replace('location.hash.replace(', 'HASH_ATUAL.replace(')
    js = js.replace('window.addEventListener("hashchange", () => { window.scrollTo(0, 0); desenhar(); if (!["ajustes"].includes(rota().tela)) atualizar(); });',
                    'document.addEventListener("click", (e) => { const a = e.target.closest && e.target.closest(\'a[href^="#/"]\'); if (a) { e.preventDefault(); navegar(a.getAttribute("href")); } });')
    js = js.replace('async function comando(obj, opts = {}) {', 'async function comando(obj, opts = {}) {\n  if (SOMENTE_LEITURA) { aviso("Esta é a versão para visualizar. Para comandar os bots, use o painel instalado no celular."); return false; }', 1)
    js = js.replace('  if (base) url = base + caminho.split("/").pop();\n  else if (cfg.token) { url = `https://api.github.com/repos/${cfg.repo}/contents/${caminho}?ref=${cfg.dados}`; init.headers = { Authorization: `Bearer ${cfg.token}`, Accept: "application/vnd.github.raw+json" }; }\n  else url = `https://raw.githubusercontent.com/${cfg.repo}/${cfg.dados}/${caminho}?t=${Date.now()}`;\n  const r = await fetch(url, init);\n  if (r.status === 404) return null;\n  if (!r.ok) throw new Error("HTTP " + r.status);\n  if (typeof DecompressionStream',
                    '  if (base) { const r0 = await fetch(base + caminho.split("/").pop().replace(/\\.gz$/, ""), init); if (r0.status === 404) return null; if (!r0.ok) throw new Error("HTTP " + r0.status); return r0.json(); }\n  if (cfg.token) { url = `https://api.github.com/repos/${cfg.repo}/contents/${caminho}?ref=${cfg.dados}`; init.headers = { Authorization: `Bearer ${cfg.token}`, Accept: "application/vnd.github.raw+json" }; }\n  else url = `https://raw.githubusercontent.com/${cfg.repo}/${cfg.dados}/${caminho}?t=${Date.now()}`;\n  const r = await fetch(url, init);\n  if (r.status === 404) return null;\n  if (!r.ok) throw new Error("HTTP " + r.status);\n  if (typeof DecompressionStream', 1)
    js = re.sub(r'if \("serviceWorker" in navigator[^\n]*\n', '', js)
    js = js.replace("</script", "<\\/script")
    catalogo = open("painel/catalogo.js", encoding="utf-8").read() + "\n" + open("painel/calendario.js", encoding="utf-8").read()
    bots = "window.BOTS_REGISTRY = " + json.dumps(reg, ensure_ascii=False) + ";"
    css = open("painel/estilo.css", encoding="utf-8").read() + "\n" + open("painel/logo.css", encoding="utf-8").read()
    idx = open("painel/index.html", encoding="utf-8").read()
    corpo = re.search(r"<body>(.*)</body>", idx, re.S).group(1)
    corpo = re.sub(r'<script src="[^"]+"></script>', "", corpo)
    corpo = corpo.replace('href="#/"', 'href="#/"')
    snap = json.load(open(f"{saida}/d/geo_scanner.json")) if os.path.exists(f"{saida}/d/geo_scanner.json") else {}
    gerado = datetime.now(timezone.utc).isoformat(timespec="seconds")      # hora do retrato, não a hora em que a página é aberta
    pagina = f'''<title>Turiz Inteligência</title>
<meta name="description" content="Painel dos bots do TURIZ (retrato dos dados reais)">
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap">
<style>
{css}
html,body{{background:var(--bg);color:var(--ink);margin:0}}
body{{font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;font-variant-numeric:tabular-nums}}
.faixa-retrato{{color:var(--mut);font-size:.72rem;padding:5px 20px;text-align:center;border-bottom:1px solid var(--line);background:var(--card2)}}
</style>
<div class="faixa-retrato">Retrato dos dados em <span id="retrato-quando"></span> · só visualização</div>
{corpo}
<script>window.TEMA_PADRAO = "claro";</script>
<script>{bots}</script>
<script>{catalogo}</script>
<script>document.getElementById("retrato-quando").textContent = new Date("{gerado}").toLocaleString("pt-BR", {{timeZone: "America/Sao_Paulo", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit"}});</script>
<script>
{js}
</script>
'''
    open(f"{saida}/index.html", "w", encoding="utf-8").write(pagina)
    print(f"{n} status, página de {len(pagina)//1024} KB")


if __name__ == "__main__":
    main(sys.argv[1])
