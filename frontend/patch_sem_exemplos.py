#!/usr/bin/env python3
"""Tira do protótipo TODO conteúdo de exemplo e deixa só os lugares existentes.

O protótipo ligava, por padrão, uma camada "DEMO" por cima dos lugares reais: notas, avaliações, preços, cardápio, descrições, horários
inventados, eventos de mentira (`demo-ev…`), histórico/extrato/favoritos de um usuário fictício, fotos "ilustrativas" de banco de imagens
e, no painel do empreendedor, um servidor simulado com a "Casa Exemplo". Este patch REMOVE esse código e esses dados (não só desliga):

  * declarações de nível superior apontadas por nome (via acorn, sem regex sobre JavaScript) — dados e funções da camada demo;
  * os pontos de uso (selos "Exemplo", textos de fonte, interruptor "Mostrar dados de exemplo", fotos ilustrativas, bloco EMP-DEMO);
  * o bloco JSON `api-fotos-ex` (as fotos ilustrativas embutidas).

Os dados reais (lugares, fotos aprovadas dos próprios estabelecimentos, redes, cardápios coletados, eventos reais) não são tocados.
Idempotente: rodar de novo sobre um arquivo já limpo não muda nada. Falha (sem escrever) se uma âncora esperada sumiu.

Uso:  NODE_PATH=/opt/node-tools/node_modules python3 patch_sem_exemplos.py ENTRADA.html SAIDA.html
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent

# declarações de nível superior que existiam só para a camada de exemplo (nome -> removida por inteiro)
REMOVER = {
    "DEMO_KEY", "DEMO", "demoPref", "MENUS", "DESC_REST", "DESC_BAR", "HRS_REST", "HRS_BAR", "NOCOZ", "demoFor", "demoEvents",
    "REV_NAMES", "REV_TXT", "REST_EV", "BAR_EV", "dateOff", "evMediaEx", "FEX", "TEMA_COZ", "TEMA_NOME", "temaLugar", "temaEvento",
    "fotoEx", "ilusTag", "exm",
}
# declarações trocadas por uma versão sem exemplo (nome -> código novo)
SUBSTITUIR = {
    "plFoto": "function plFoto(p){return plImg(p)}",
    # só dados reais: eventos coletados (loadReal). Não há mais avaliações nem notas de exemplo; as reais virão do servidor.
    "applyDemo": ("function carregarReais(){\n"
                  "  P.forEach(p=>{p.rating=null;p.n=0;p.price=null;p.desc=\"\";p.dishes=[]});\n"
                  "  E.length=0;Object.keys(EM).forEach(k=>delete EM[k]);\n"
                  "  loadReal();\n"
                  "  E.sort((a,b)=>(a.real===b.real?0:a.real?-1:1)||((a.ini||0)-(b.ini||0)))}"),
    "reviewsOf": "const reviewsOf=()=>[];",
    "placeEvents": "function placeEvents(p){return E.filter(e=>e.placeId===p.id)}",
}
COMO_CHEGAR = r"""V.directions=()=>{const id=S.route.id,e=EM[id],p=e?evLoc(e):PM[id],mode=S.tab.mode||"walk",
 m={walk:{l:"A pé",g:"walking",a:"w"},car:{l:"Carro",g:"driving",a:"d"},bus:{l:"Transporte",g:"transit",a:"r"}},d=p.dist,geo=p.lat!=null;
const q=geo?p.lat+","+p.lon:encodeURIComponent(p.name+", "+p.hood);
const lk=[[`https://www.google.com/maps/dir/?api=1&destination=${q}&travelmode=${m[mode].g}`,"Google Maps","Rota "+m[mode].l.toLowerCase()+", no app ou no navegador"]];
if(geo&&mode==="car")lk.push([`https://waze.com/ul?ll=${q}&navigate=yes`,"Waze","Rota de carro com trânsito ao vivo"]);
lk.push([geo?`https://maps.apple.com/?daddr=${q}&dirflg=${m[mode].a}`:`https://maps.apple.com/?q=${q}`,"Apple Maps","iPhone e Mac"]);
return topbar("Como chegar")+`<div style="display:grid;gap:12px;max-width:620px"><div class="card pad"><h2 style="font-size:1.1rem">${esc(p.name)}</h2><p class="sub">${esc(p.addr||p.hood||"")}</p>${Number.isFinite(d)?`<p class="meta" style="margin-top:8px"><span>${ic("route")} ${d<0.1?"a menos de 100 m":d.toFixed(1).replace(".",",")+" km"} em linha reta da Praça da Sé</span></p>`:""}</div>
<div class="tabs" role="tablist" aria-label="Como você vai">${Object.entries(m).map(([k,v])=>`<button role="tab" aria-selected="${mode===k}" data-act="mode:${k}">${v.l}</button>`).join("")}</div>
<div class="list card">${lk.map(([h,t,x])=>`<a class="li" href="${esc(h)}" target="_blank" rel="noopener noreferrer"><span class="grow"><b>${t}</b><div class="sub">${x}</div></span>${ic("next")}</a>`).join("")}</div>
<p class="note">O TURIZ não desenha trajeto nem estima tempo de viagem: a rota, o trânsito e a navegação passo a passo vêm do app de mapas que você escolher. A distância é em linha reta a partir da Praça da Sé (ponto de referência); o TURIZ não usa a localização do seu aparelho.</p></div>`};"""

# (rótulo, regex, substituição, nº exato esperado de ocorrências; 0 = só se existir)
CSS_SEM_FOTO = ("/* sem foto real: nas miniaturas pequenas da lista (64 px) o bloco neutro mostra só a categoria, sem a frase que seria cortada */\n"
                ".m-ev-th .evtile{min-height:0;padding:4px;font-size:.74rem;line-height:1.15}.m-ev-th .evtile small{display:none}\n"
                "/* ===== EVENTOS REAIS (css) ===== */")

EDICOES = [
    ("bloco sem foto legível na miniatura da lista", r"/\* ===== EVENTOS REAIS \(css\) ===== \*/", CSS_SEM_FOTO, 1),
    ("selo Exemplo (função)", r"\$\{exm\(\)\}", "", None),
    ("selo Exemplo nos eventos", r"\$\{e\.demo\?`[^`]*`:\"\"\}", "", None),
    ("selo Exemplo no horário", r"\+\(p\.hoursDemo\?`[^`]*`:\"\"\)", "", 1),
    ("selo Exemplo na avaliação", r"<span class=\"exm\" style=\"margin:6px 0 0\">Avaliação de exemplo</span>", "", 1),
    ("selo de foto ilustrativa nas linhas de evento", r"\.replace\(ilusTag,`[^`]*`\)", "", None),
    ("texto de fonte com exemplo", r"const srcNote=\(\)=>DEMO\.on\?\"[^\"]*\":SRC;", "const srcNote=()=>SRC;", 1),
    ("legenda de exemplo no início", r"\$\{DEMO\.on\?\" · <span class=\\\"exm\\\">Exemplo</span> notas e preços\":\"\"\}", "", 1),
    ("legenda de exemplo no mapa", r"\$\{DEMO\.on\?\" Notas e preços são de exemplo\.\":\"\"\}", "", 1),
    ("subtítulo de Festas", r"\$\{reais\.length\?\"Eventos reais\"\+\(DEMO\.on\?\" \+ exemplos\":\"\"\):\"Dados de exemplo\"\}",
     "${reais.length?\"Eventos reais\":\"Sem eventos no momento\"}", 1),
    ("interruptor de dados de exemplo",
     r"<h2 style=\"font-size:1rem;margin:20px 0 8px\">Dados de exemplo</h2><div class=\"card pad\"><div class=\"li\" style=\"padding:0;border:0\">"
     r"<span class=\"grow\"><b>Mostrar dados de exemplo</b>.*?data-act=\"demo\"></button></div></div>\s*", "", 1),
    ("interruptor de dados de exemplo (tela nova)",
     r"\+\s*sec\(\"Dados de exemplo\"\)\+`<div class=\"card pad\">.*?data-act=\"demo\"></button></div></div>`", "", 1),
    ("ação demo", r"case\"demo\":\{if\(!PROTO\)break;const on=!DEMO\.on;PV\.guardar\(DEMO_KEY,on\?\"1\":\"0\"\);applyDemo\(on\);render\(\);break\}\s*", "", 1),
    ("chamada inicial", r"applyDemo\(PROTO\?demoPref\(\):false\);", "carregarReais();", 1),
    # painel do empreendedor: sem servidor (prévia) a tela diz isso e não mostra dado nenhum; o servidor simulado e seus ganchos saem
    ("botão de demonstração do painel", r"\$\{prev\?`<button class=\"emp-btn pri\" data-act=\"emp:demo\">Ver com dados de exemplo</button>`:(`<button class=\"emp-btn pri\" data-act=\"emp:retry:boot\">Tentar de novo</button>`)\}",
     lambda m: "${prev?\"\":" + m.group(1) + "}", 1),
    ("nota da demonstração do painel", r"\s*\$\{prev\?`<p class=\"emp-note\">Os dados de exemplo são inventados[^`]*</p>`:\"\"\}", "", 1),
    ("servidor simulado (GET/POST)", r"if\(st\.demo\)return PNL\._mock\(path,opt\);\s*", "", 1),
    ("servidor simulado (bytes)", r"if\(st\.demo\)return PNL\._mock\(path,\{method:\"POST\",bytes:blob\}\);\s*", "", 1),
    ("imagem de prévia", r"h\.imgUrl=m=>m\?\(st\.prev\[m\.id\]&&st\.demo\?st\.prev\[m\.id\]:m\.url\):\"\";", "h.imgUrl=m=>m?m.url:\"\";", 1),
    ("reautenticação simulada", r"st\.demo\?\{ok:true\}:await api\(", "await api(", 1),
    ("medição só com consentimento", r"if\(PROTO\|\|st\.demo\|\|!\(window\.PV", "if(PROTO||!(window.PV", 1),
    ("faixa Dados de exemplo do painel", r"h\.demoBanner=\(\)=>st\.demo\?`[^`]*`:\"\";\s*", "", 1),
    ("uso da faixa", r"\$\{h\.demoBanner\(\)\}", "", 1),
    ("estado demo", r"sujo:false,demo:false,", "sujo:false,", 1),
    ("gancho _mock", r"\bhold:\{\},_mock:null,", "hold:{},", 1),
    ("comentário do painel", r"Os dados de exemplo da prévia \(emp-demo\.js\) são opcionais, marcados na tela e removidos do build de produção\.",
     "Sem servidor (prévia), a tela diz isso e não mostra dado nenhum.", 1),
    ("nota de preços de exemplo", r"<p class=\"note\" style=\"margin-top:8px\">Preços de exemplo\. No produto, vêm do cadastro do estabelecimento\.</p>", "", 1),
    ("texto legal sobre foto ilustrativa", r" Quando uma foto é apenas ilustrativa, ela vem marcada como “foto ilustrativa”\.", "", 1),
    ("inventário de armazenamento (demo)", r"\[\"turiz-demo\",\"Armazenamento local\",\"preferencias\",\"Só na prévia: mostrar dados de exemplo\.\",\"Até você mudar\"\],", "", (0, 1)),
    ("chaves de preferências (demo)", r"\"turiz-motion\",\"turiz-demo\",\"turiz-imgpend\"", "\"turiz-motion\",\"turiz-imgpend\"", (0, 1)),
    ("comentário do histórico", r"na prévia, o histórico local \(o de exemplo aparece marcado como exemplo\)", "na prévia, o histórico local", 1),
    ("comentário de modos", r"PROTO=true: protótipo \(conta de teste, dados de exemplo, simulações\)", "PROTO=true: protótipo (conta de teste e simulações; os lugares são sempre os reais)", 1),
    # camada de polimento: o selo "foto ilustrativa" das miniaturas deixa de existir junto com as fotos ilustrativas
    ("selos do polimento", r"/\* 5\. selo de foto ilustrativa nas miniaturas \*/\s*function selos\(\)\{.*?s\.replaceWith\(n\)\}\)\}\s*", "", 1),
    ("chamada dos selos", r"abas\(\);selos\(\);", "abas();", 1),
    # "Como chegar": sem trajeto desenhado de mentira (era "ilustrativo") e sem tempo estimado; só os links reais para os apps de mapas
    ("tela Como chegar", r"V\.directions=\(\)=>\{const id=S\.route\.id.*?A rota desenhada é ilustrativa\. A navegação passo a passo abre no app de mapas do seu aparelho\.</p></div></div>`\};",
     lambda m: COMO_CHEGAR, 1),
    ("comentário do polimento", r"\s*5\. Miniaturas com foto ilustrativa usam o mesmo selo das listas de eventos\.", "", 1),
    ("foto ilustrativa no cartão", r"\$\{i\[4\]===\"ilustrativa\"&&!cred\?ilusTag:\"\"\}", "", 1),
    ("crédito de foto ilustrativa", r"\$\{i\[4\]===\"ilustrativa\"\?\"Foto ilustrativa \(exemplo\) · \":\"\"\}", "", 1),
    ("mídia de evento sem foto ilustrativa", r"const evMedia=e=>\(!\(e\.real&&e\.img\)&&evMediaEx\(e\)\)\|\|\(", "const evMedia=e=>(", 1),
    ("comentário da camada de fotos", r"/\* ===== FOTOS ILUSTRATIVAS ===== \*/\s*/\*.*?\*/\s*", "", 1),
    ("comentário dados de exemplo", r"/\* ---------- DADOS DE EXEMPLO.*?\*/\s*", "", 1),
    ("comentário avaliações de exemplo", r"/\* ---------- avaliacoes e eventos de exemplo dentro de cada lugar ---------- \*/\s*", "", 1),
    ("fotos ilustrativas embutidas", r"<script type=\"application/json\" id=\"api-fotos-ex\">.*?</script>\s*", "", 1),
]


def blocos_script(h):
    """(início, fim) do corpo de cada <script> executável inline."""
    for m in re.finditer(r"<script(?P<a>[^>]*)>(?P<c>.*?)</script>", h, flags=re.S):
        if "src=" in m.group("a") or "application/json" in m.group("a"):
            continue
        yield m.start("c"), m.end("c")


def instrucoes(js):
    env = dict(os.environ)
    env.setdefault("NODE_PATH", "/opt/node-tools/node_modules")
    r = subprocess.run(["node", str(AQUI / "js_toplevel.js")], input=js, capture_output=True, text=True, env=env, timeout=120)
    if r.returncode:
        sys.exit("acorn não conseguiu ler o script:\n" + r.stderr[-800:])
    return json.loads(r.stdout)


def limpar_codigo(js, achados):
    """Remove/troca as declarações pelo nome; acumula em `achados` o que foi mexido."""
    cortes = []
    for ins in instrucoes(js):
        nomes = set(ins["nomes"])
        alvo = nomes & (REMOVER | set(SUBSTITUIR))
        if not alvo:
            continue
        if ins["tipo"] == "var" and len(nomes) != ins["total"]:
            sys.exit(f"declaração {sorted(nomes)} mistura nomes da camada de exemplo com outros: ajuste o patch com cuidado")
        if ins["tipo"] == "var" and nomes - (REMOVER | set(SUBSTITUIR)):
            sys.exit(f"declaração {sorted(nomes)} mistura nomes da camada de exemplo com outros: ajuste o patch com cuidado")
        troca = next((SUBSTITUIR[n] for n in nomes if n in SUBSTITUIR), "")
        cortes.append((ins["start"], ins["end"], troca))
        achados.update(alvo)
    for ini, fim, troca in sorted(cortes, reverse=True):
        js = js[:ini] + troca + js[fim:]
    return js



def _partes_seletor(sel):
    """Separa a lista de seletores por vírgula, ignorando as vírgulas dentro de parênteses (:is(a,b))."""
    partes, prof, atual = [], 0, ""
    for ch in sel:
        if ch == "(":
            prof += 1
        elif ch == ")":
            prof -= 1
        if ch == "," and prof == 0:
            partes.append(atual.strip()); atual = ""
        else:
            atual += ch
    partes.append(atual.strip())
    return [x for x in partes if x]


_REGRA_CSS = re.compile(r"(?P<pre>\s*(?:/\*(?:(?!\*/).)*\*/\s*)*)(?P<sel>[^{}]+?)\{(?P<corpo>[^{}]*)\}", re.S)
_DA_CAMADA = re.compile(r"\.ilus(?:-ic)?\b|\.emp-banner\.demo\b")


def limpar_css(h, removidas):
    """Tira as regras de CSS feitas só para a camada de exemplo (selo "ilustrativa", faixa "Dados de exemplo" do painel). Uma regra só sai se
    TODOS os seletores dela são da camada; uma lista mista é erro (não dá para remover sem quebrar o resto)."""
    def bloco(m):
        def regra(r):
            sel = re.sub(r"/\*.*?\*/", "", r.group("sel"), flags=re.S).strip()
            partes = _partes_seletor(sel)
            da = [bool(_DA_CAMADA.search(x)) for x in partes]
            if not any(da):
                return r.group(0)
            if not all(da):
                raise SystemExit(f"regra de CSS mistura seletor da camada de exemplo com outros: {sel[:120]}")
            removidas.append(sel[:60])
            return ""
        return m.group(1) + _REGRA_CSS.sub(regra, m.group(2)) + m.group(3)
    return re.sub(r"(<style[^>]*>)(.*?)(</style>)", bloco, h, flags=re.S)


def transformar(h):
    """Aplica todas as remoções em memória. Devolve (html, declarações mexidas, erros)."""
    achados, erros = set(), []

    # 1) bloco do painel do empreendedor com servidor simulado ("Casa Exemplo")
    h, n = re.subn(r"/\*EMP-DEMO-INI\*/.*?/\*EMP-DEMO-FIM\*/", "", h, flags=re.S)
    if n > 1:
        erros.append(f"bloco EMP-DEMO apareceu {n} vezes")

    # 2) declarações por nome (acorn), do fim para o começo para não deslocar posições
    for ini, fim in reversed(list(blocos_script(h))):
        corpo = h[ini:fim]
        novo = limpar_codigo(corpo, achados) if re.search(r"\b(applyDemo|DEMO_KEY|fotoEx|demoFor)\b", corpo) else corpo
        h = h[:ini] + novo + h[fim:]

    # 2b) CSS da camada de exemplo
    css_removido = []
    h = limpar_css(h, css_removido)

    # 3) pontos de uso
    for rotulo, rx, sub, esperado in EDICOES:
        h, n = re.subn(rx, lambda m, s=sub: s(m) if callable(s) else s, h, flags=re.S)
        mn, mx = esperado if isinstance(esperado, tuple) else (esperado, esperado)
        if esperado is not None and not (mn <= n <= mx) and not (n == 0 and not achados):     # n == 0 sem nada achado = arquivo já limpo
            erros.append(f"{rotulo}: esperava {esperado} ocorrência(s), achei {n}")

    # 4) o que sobrou de exemplo no código (fora dos blocos de dados) é erro
    sem_dados = re.sub(r'<script type="application/json"[^>]*>.*?</script>', "", h, flags=re.S)
    for rotulo, rx in (("DEMO", r"\bDEMO\b|applyDemo|demoFor|demoEvents|demoPref"), ("selo Exemplo", r'class=\\?"exm\\?"[^>]*>[^<]*[Ee]xemplo'),
                       ("foto ilustrativa", r"(?i)ilustrativ|ilusTag|fotoEx\(|\.ilus\b|ilus-ic"), ("Casa Exemplo", r"Casa Exemplo|PNL\._mock\s*=|EMP-DEMO"),
                       ("evento de mentira", r"demo-ev|demo-pe|demo:true"), ("dados de exemplo", r"Mostrar dados de exemplo|dados de exemplo ligados|emp:demo|Preços de exemplo|turiz-demo|apenas ilustrativa"),
                       ("servidor simulado", r"st\.demo|_mock\(|demoBanner")):
        restos = re.findall(rx, sem_dados)
        if restos:
            erros.append(f"ainda há {len(restos)} ocorrência(s) de {rotulo}: {sorted(set(restos))[:4]}")
    achados.update("css:" + s for s in css_removido[:0])
    transformar.css_removido = len(css_removido)
    return h, achados, erros


def main(entrada, saida):
    h, achados, erros = transformar(Path(entrada).read_text(encoding="utf-8"))
    if erros:
        sys.exit("PATCH FALHOU (nada foi escrito):\n - " + "\n - ".join(erros))
    Path(saida).write_text(h, encoding="utf-8")
    print(f"ok: {saida} — removidas/trocadas {len(achados)} declarações: {', '.join(sorted(achados)) or '(nenhuma: já estava limpo)'}; {transformar.css_removido} regras de CSS")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
