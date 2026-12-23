#!/usr/bin/env python3
"""Teste ponta a ponta do TURIZ EMPREENDEDOR no front de PRODUÇÃO contra a API real (mesma origem, banco temporário, CSP estrita).

Cobre: entrada pelas Configurações, cadastro da empresa, editor do cadastro (com logotipo enviado de verdade), envio para análise, aprovação pela
equipe do Turiz (chave de API com escopo moderacao), painel da empresa aprovada, cardápio, publicação, cupom, resgate por outra pessoa, confirmação
no balcão, isolamento entre empresas e usuários, nenhum CNPJ em nenhuma resposta da API, nenhuma violação de CSP, 360 px sem rolagem lateral.
O CNPJ usado é GERADO em tempo de execução (dígitos verificadores válidos) e nunca vai para o repositório.

Uso: python frontend/teste_empreendedor_real.py dist/turiz.prod.html"""
import base64
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import time
import zlib

import httpx
from playwright.sync_api import sync_playwright

HTML = os.path.abspath(sys.argv[1])
PORTA = int(os.getenv("TURIZ_E2E_PORTA", "8125"))
BASE = f"http://127.0.0.1:{PORTA}"
CHAVE_MOD = "m" * 32
CHAVE_ING = "i" * 32
falhas = 0


def ok(cond, msg):
    global falhas
    print(("OK   " if cond else "FALHA"), msg)
    falhas += 0 if cond else 1


def esperar(pag, expr, timeout=20):
    """Polling com evaluate (wait_for_function usa eval, que a CSP estrita corretamente bloqueia)."""
    fim = time.time() + timeout
    while time.time() < fim:
        try:
            if pag.evaluate(expr):
                return True
        except Exception:
            pass
        time.sleep(0.15)
    raise TimeoutError(expr)


AXE_JS = os.getenv("AXE_JS") or next((c for c in ("/tmp/emp/axe/node_modules/axe-core/axe.min.js", "/opt/node-tools/node_modules/axe-core/axe.min.js") if os.path.exists(c)), "")
FOTOS = os.getenv("TURIZ_FOTOS", "")          # pasta para guardar capturas de tela (opcional)


def axe(pag, nome):
    """Acessibilidade (axe-core) na tela atual, em produção. evaluate de string não passa pela CSP da página (não é eval da página)."""
    if not AXE_JS:
        return
    pag.evaluate(open(AXE_JS, encoding="utf-8").read())
    v = pag.evaluate("axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}}).then(r=>r.violations.map(x=>x.id+': '+x.nodes.slice(0,2).map(n=>n.target.join(' ')).join(' | ')))")
    ok(not v, f"axe: {nome} sem violações {v[:3] if v else ''}")


def foto(pag, nome):
    if FOTOS:
        os.makedirs(FOTOS, exist_ok=True)
        pag.screenshot(path=f"{FOTOS}/{nome}.png")


def cnpj_valido() -> str:
    """CNPJ aleatório com dígitos verificadores corretos (nunca de uma empresa real de propósito: gerado a cada execução)."""
    n = [random.randint(0, 9) for _ in range(8)] + [0, 0, 0, 1]
    for pesos in ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]):
        s = sum(a * b for a, b in zip(n, pesos))
        n.append(0 if s % 11 < 2 else 11 - s % 11)
    return "".join(map(str, n))


def png(l=64, a=64) -> bytes:
    def bloco(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    linhas = b"".join(b"\x00" + b"".join(bytes([(x * 4) % 256, 120, (y * 4) % 256]) for x in range(l)) for y in range(a))
    return b"\x89PNG\r\n\x1a\n" + bloco(b"IHDR", struct.pack(">IIBBBBB", l, a, 8, 2, 0, 0, 0)) + bloco(b"IDAT", zlib.compress(linhas)) + bloco(b"IEND", b"")


def main():
    tmp = tempfile.mkdtemp(prefix="turiz-emp-e2e-")
    env = {**os.environ, "TURIZ_FRONT": HTML, "PYTHONPATH": os.getcwd(), "TURIZ_UPLOADS_DIR": f"{tmp}/up", "TURIZ_DOCS_DIR": f"{tmp}/docs",
           "TURIZ_API_KEYS": f"revisor:moderacao:{CHAVE_MOD},coletor:ingest:{CHAVE_ING}"}
    srv = subprocess.Popen([sys.executable, "scripts/servir_front_teste.py", str(PORTA)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    cnpj = cnpj_valido()
    cnpj_fmt = f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"
    corpos = []        # tudo que a API devolveu sobre o painel (para provar que o CNPJ nunca volta)
    try:
        for _ in range(240):
            try:
                if httpx.get(BASE + "/health", timeout=1).status_code == 200:
                    break
            except Exception:
                time.sleep(0.5)
        r = httpx.post(BASE + "/ingest/lugares", headers={"X-API-Key": CHAVE_ING},
                       json=[{"fonte": "teste", "fonte_id": "e2e-1", "nome": "Bar do Bernadinho", "tipo": "restaurant", "bairro": "Pinheiros", "lat": -23.56, "lon": -46.69}])
        ok(r.status_code == 200, f"lugar de teste criado pela API de ingestão ({r.status_code})")
        with sync_playwright() as pw:
            exe = os.getenv("TURIZ_CHROMIUM") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
            nav = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"]) if exe else pw.chromium.launch()

            def novo(email, nome, largura=390):
                ctx = nav.new_context(viewport={"width": largura, "height": 844}, is_mobile=True, has_touch=True, accept_downloads=True)
                pag = ctx.new_page()
                pag.violacoes, pag.erros = [], []
                pag.on("console", lambda m: pag.violacoes.append(m.text) if ("Content Security Policy" in m.text or "Refused to" in m.text) else None)
                pag.on("pageerror", lambda e: pag.erros.append(str(e)))
                pag.on("dialog", lambda d: d.dismiss())

                def captura(r):
                    if "/empreendedor/" in r.url or "/analitico" in r.url:
                        try:
                            corpos.append(r.text())
                        except Exception:
                            pass
                pag.on("response", captura)
                pag.goto(BASE + "/turiz")
                pag.wait_for_selector("#authform, .splash", timeout=20000)
                pag.wait_for_selector("#pv-banner", timeout=10000); pag.click('#pv-banner [data-act="pv:aceitar"]')      # a pessoa permite a contagem anônima (sem isso, nada é medido: ver teste_e2e_producao.py)
                pag.evaluate("go('login',null,true)")
                pag.wait_for_selector("#authform")
                pag.click('[data-act="authmode:reg"]')
                pag.fill("#f-name", nome); pag.fill("#f-mail", email); pag.fill("#f-pass", "uma frase bem longa 2026")
                pag.evaluate("document.querySelector('#authform').requestSubmit()")
                esperar(pag, "S.route.n==='prefs'||S.route.n==='home'")
                pag.evaluate("S.stack=[];go('settings',null,true)"); pag.wait_for_timeout(400)
                return ctx, pag

            def api(ctx, metodo, caminho, **kw):
                csrf = next((c["value"] for c in ctx.cookies() if c["name"] == "turiz_csrf"), "")
                return getattr(ctx.request, metodo)(BASE + caminho, headers={"X-CSRF-Token": csrf}, **kw)

            # ================= 1. Configurações: entrada para quem não tem empresa
            ctx, pag = novo("dona.e2e@exemplo.com", "Dona Teste")
            ok(not pag.evaluate("PROTO"), "modo produção (PROTO=false)")
            t = pag.inner_text("body")
            ok(re.search(r"EMPREENDEDOR", t, re.I) and "Cadastrar minha empresa" in t, "Configurações: seção EMPREENDEDOR com 'Cadastrar minha empresa'")
            ok("Acessar painel da empresa" not in t, "sem empresa aprovada, não oferece 'Acessar painel'")
            ok("Dados de exemplo" not in t and "Casa Exemplo" not in t, "produção não tem dados de exemplo")
            ok(not pag.evaluate("typeof PNL._mock==='function'"), "servidor simulado do painel não existe no bundle")

            # ================= 2. cadastro da empresa
            pag.click('[data-act="emp:novaentrada"]')
            pag.wait_for_selector('form[data-emp-form="nova"]', timeout=15000)
            pag.fill('[data-f=nome_comercial]', "Bistrô Teste E2E")
            pag.select_option('[data-f=categoria]', index=1)
            pag.fill('[data-f=cnpj]', "11.111.111/1111-11")
            pag.click('form[data-emp-form="nova"] button[type=submit]'); pag.wait_for_timeout(800)
            ok("CNPJ" in pag.inner_text("#nova-err") and pag.is_visible('form[data-emp-form="nova"]'), "CNPJ com dígito verificador errado é recusado com mensagem")
            pag.fill('[data-f=cnpj]', cnpj_fmt)
            pag.click('form[data-emp-form="nova"] button[type=submit]')
            pag.wait_for_selector(".emp-tabs", timeout=15000)
            esperar(pag, "document.querySelectorAll('.emp-tabs button').length===6")
            ok(pag.evaluate("[...document.querySelectorAll('.emp-tabs button')].map(b=>b.innerText.trim()).join('|')") == "Visão geral|Empresa|Publicações|Mercado|Marketing|Mais", "painel abre com as seis abas")
            pag.wait_for_timeout(600)
            t = pag.inner_text("body")
            ok("Bistrô Teste E2E" in t, "painel mostra a empresa criada")
            ok(re.search(r"rascunho|complete|cadastro", t, re.I) is not None, "empresa em rascunho: aviso de cadastro incompleto")
            ok("Dados de exemplo" not in t, "painel real não mostra 'Dados de exemplo'")
            ok(pag.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), "visão geral sem rolagem lateral")
            axe(pag, "painel em rascunho"); foto(pag, "01-rascunho")

            # ================= 3. editor do cadastro, logotipo e envio para análise
            pag.click('[data-act="emp:aba:empresa"]'); pag.wait_for_timeout(500)
            pag.click('[data-act="emp:sub:cad"]'); pag.wait_for_selector("#emp-cad", timeout=10000)
            pag.evaluate("document.querySelectorAll('#emp-cad details').forEach(d=>d.open=true)")
            pag.fill('[data-f=descricao]', "Bistrô de teste com cozinha autoral e ambiente acolhedor para jantares. <img src=x onerror=\"window.__xss=1\">")
            pag.fill('[data-f=endereco]', "Rua de Teste, 123"); pag.fill('[data-f=bairro]', "Pinheiros"); pag.fill('[data-f=cidade]', "São Paulo")
            pag.select_option('[data-f=estado]', "SP")
            pag.fill('[data-f=telefone]', "(11) 3000-0000"); pag.fill('[data-f=instagram]', "bistroteste")
            pag.click('[data-act="emp:hon:seg"]'); pag.wait_for_timeout(200)
            pag.evaluate("document.querySelectorAll('#emp-cad details').forEach(d=>d.open=true)")
            with pag.expect_file_chooser() as fc:
                pag.click('[data-act="emp:pick:logo:logo"]')
            fc.value.set_files({"name": "logo.png", "mimeType": "image/png", "buffer": png()})
            esperar(pag, "!!(PNL.st.F.logo&&PNL.st.F.logo.id)", 20)
            ok(pag.evaluate("PNL.st.F.logo.id>0"), "logotipo enviado de verdade (redimensionado no aparelho, sem metadados)")
            pag.evaluate("document.querySelectorAll('#emp-cad details').forEach(d=>d.open=true)")
            pag.click('#emp-cad button[type=submit].emp-btn.pri >> nth=-1'); pag.wait_for_timeout(1200)
            ok(not pag.evaluate("PNL.st.sujo"), "cadastro salvo (sem alterações pendentes)")
            axe(pag, "editor do cadastro"); foto(pag, "02-cadastro")
            ok(pag.evaluate("PNL.st.e&&PNL.st.e.tem_cnpj===true"), "empresa registra que tem CNPJ validado")
            ok(not any(cnpj in c or cnpj_fmt in c for c in corpos), "API nunca devolveu o CNPJ (nem formatado)")
            # volta e vincula ao lugar do Turiz pela tela (busca de verdade na API)
            if pag.is_visible('[data-act="emp:volta"]'):
                pag.click('[data-act="emp:volta"]'); pag.wait_for_timeout(500)
            pag.click('[data-act="emp:sub:vinculo"]'); pag.wait_for_timeout(500)
            pag.fill('#busca-l', "Bernadinho"); pag.wait_for_timeout(1500)
            esperar(pag, "!!document.querySelector('[data-act^=\"emp:vincular:\"]')", 10)
            pag.click('[data-act^="emp:vincular:"] >> nth=0'); pag.wait_for_timeout(1200)
            ok(pag.evaluate("!!(PNL.st.e&&PNL.st.e.lugar&&PNL.st.e.lugar.nome)") or "Vinculado" in pag.inner_text("body") or "Bernadinho" in pag.inner_text("body"), "empresa vinculada ao lugar do Turiz pela tela")
            if pag.is_visible('[data-act="emp:volta"]'):
                pag.click('[data-act="emp:volta"]'); pag.wait_for_timeout(500)
            esperar(pag, "!!document.querySelector('[data-act=\"emp:enviar\"]')", 10)
            pag.click('[data-act="emp:enviar"]'); pag.wait_for_timeout(1200)
            t = pag.inner_text("body")
            ok(re.search(r"em análise|enviado", t, re.I) is not None, "cadastro enviado: painel mostra 'em análise'")

            # ================= 4. a equipe do Turiz aprova (chave de API com escopo moderacao)
            r = httpx.get(BASE + "/empreendedor/admin/empresas", headers={"X-API-Key": CHAVE_MOD})
            lista = r.json()
            ok(r.status_code == 200 and len(lista) == 1 and lista[0]["status_cadastro"] == "enviado", "fila de análise tem a empresa enviada")
            ok(cnpj not in r.text and cnpj_fmt not in r.text, "fila de análise não traz CNPJ")
            eid = lista[0]["id"]
            ok(httpx.post(BASE + f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "aprovado"}).status_code == 401, "decisão sem chave é negada")
            r = httpx.post(BASE + f"/empreendedor/admin/empresas/{eid}/decisao", json={"cadastro": "aprovado"}, headers={"X-API-Key": CHAVE_MOD})
            ok(r.status_code == 200, "equipe aprova o cadastro")
            # a logo precisa de aprovação de mídia antes de ser pública
            for m in httpx.get(BASE + "/empreendedor/admin/midias", headers={"X-API-Key": CHAVE_MOD}).json():
                httpx.post(BASE + f"/empreendedor/admin/midias/{m['id']}/moderar", json={"status": "aprovada"}, headers={"X-API-Key": CHAVE_MOD})

            # ================= 5. Configurações agora oferece o painel; painel da empresa aprovada
            pag.evaluate("S.stack=[];PNL.reset();go('settings',null,true)"); pag.wait_for_timeout(1200)
            esperar(pag, "/Acessar painel da empresa/.test(document.body.innerText)", 15)
            ok("Cadastrar minha empresa" not in pag.inner_text("body"), "com empresa aprovada, a seção passa a 'Acessar painel da empresa'")
            pag.click('[data-act="emp:entrarpainel"]'); pag.wait_for_selector(".emp-tabs", timeout=20000); pag.wait_for_timeout(900)
            t = pag.inner_text("body")
            ok("Bistrô Teste E2E" in t and not re.search(r"em análise", t, re.I), "painel da empresa aprovada abre na visão geral")
            ok("Ainda não há dados" in t and not pag.evaluate("!!document.querySelector('svg.emp-chart')"), "sem eventos: estado vazio honesto (nenhum gráfico nem número inventado)")

            # ================= 6. cardápio, publicação, cupom
            pag.click('[data-act="emp:aba:empresa"]'); pag.wait_for_timeout(400)
            pag.click('[data-act="emp:sub:itens"]'); pag.wait_for_timeout(900)
            pag.click('[data-act="emp:sub:item_ed"]'); pag.wait_for_selector('form[data-emp-form="item"]')
            pag.fill('[data-f=nome]', "Risoto de cogumelos"); pag.fill('[data-f=preco]', "64,90")
            pag.click('[data-act="emp:setstatus:publicado"]'); pag.wait_for_timeout(200)
            pag.click('form[data-emp-form="item"] button[type=submit]'); pag.wait_for_timeout(1200)
            esperar(pag, "/Risoto de cogumelos/.test(document.body.innerText)", 10)
            ok("R$ 64,90" in pag.inner_text("body"), "item criado aparece no cardápio com o preço")
            axe(pag, "cardápio do painel"); foto(pag, "03-cardapio")
            pag.click('[data-act="emp:volta"]'); pag.wait_for_timeout(300)
            pag.click('[data-act="emp:aba:pub"]'); pag.wait_for_timeout(700)
            pag.click('[data-act="emp:sub:pub_ed"]'); pag.wait_for_selector('form[data-emp-form="pub"]')
            pag.fill('[data-f=titulo]', "Novo prato da casa"); pag.fill('[data-f=texto]', "Risoto de cogumelos frescos, só nesta semana. <script>window.__xss=2</script>")
            pag.click('form[data-emp-form="pub"] button[data-modo="publicar"]'); pag.wait_for_timeout(1200)
            esperar(pag, "/Novo prato da casa/.test(document.body.innerText)", 10)
            pub = api(ctx, "get", f"/empreendedor/empresas/{eid}/publicacoes").json()
            ok(len(pub) == 1 and pub[0]["status"] == "publicada", "publicação está publicada no servidor")

            pag.click('[data-act="emp:aba:mkt"]'); pag.wait_for_timeout(700)
            t = pag.inner_text("body")
            ok(re.search(r"ainda não|indispon|não disponível|sem veiculação", t, re.I) is not None, "marketing: não finge veiculação paga")
            pag.click('[data-act="emp:sub:cupom_ed"]'); pag.wait_for_selector('form[data-emp-form="cupom"]')
            pag.fill('[data-f=nome]', "10% no jantar"); pag.fill('[data-f=valor_percentual]', "10"); pag.fill('[data-f=codigo]', "JANTAR10")
            pag.click('form[data-emp-form="cupom"] button[data-modo="ativar"]'); pag.wait_for_timeout(1500)
            cupons = api(ctx, "get", f"/empreendedor/empresas/{eid}/cupons").json()
            ok(len(cupons) == 1 and cupons[0]["estado"] in ("ativo", "agendado"), f"cupom criado e ativo ({[c.get('estado') for c in cupons]})")
            cid = cupons[0]["id"]

            # ================= 7. quem descobre lugares: vê o perfil da empresa, resgata o cupom; o painel mede e confirma no balcão
            ctx2, pag2 = novo("cliente.e2e@exemplo.com", "Cliente Teste")
            pag2.evaluate("S.stack=[];go('place','api-1')"); pag2.wait_for_timeout(1500)
            esperar(pag2, "/Do estabelecimento/.test(document.body.innerText)", 15)
            t2 = pag2.inner_text("body")
            ok("Bistrô de teste com cozinha autoral" in t2, "tela do lugar mostra a descrição mantida pela empresa aprovada")
            axe(pag2, "tela do lugar com perfil da empresa"); pag2.evaluate("document.querySelector('.sec')&&[...document.querySelectorAll('.sec h2')].find(h=>/Do estabelecimento/.test(h.textContent))?.scrollIntoView()"); pag2.wait_for_timeout(300); foto(pag2, "04-lugar-empresa")
            ok("10% de desconto" in t2 and "Novo prato da casa" in t2 and "Cardápio do estabelecimento" in t2, "tela do lugar mostra cupom, novidade e cardápio da empresa")
            ok("<img src=x" in t2 and "<script>" in t2 and pag2.evaluate("window.__xss===undefined&&!document.querySelector('img[src=\"x\"]')&&!document.querySelector('.emp-pubimg ~ script, #root script')"), "XSS: texto da empresa aparece como texto, nada é executado nem injetado (consumidor)")
            ok("Verificada" not in t2, "sem verificação real, não aparece selo de verificada")
            pag2.click('[data-act="tab:place:cardapio"] >> nth=0'); pag2.wait_for_timeout(500)
            ok("Risoto de cogumelos" in pag2.inner_text("body") and "R$" in pag2.inner_text("body"), "aba Cardápio lista os itens da empresa com preço")
            pag2.click('[data-act^="emp:pitem:"] >> nth=0'); pag2.wait_for_timeout(500)
            ok("Informado pelo próprio estabelecimento" in pag2.inner_text("#panel"), "detalhe do item avisa que a informação vem do estabelecimento")
            pag2.evaluate("closeSheet()"); pag2.wait_for_timeout(300)
            pag2.click('[data-act="tab:place:sobre"] >> nth=0'); pag2.wait_for_timeout(500)
            pag2.click('[data-act="mapa:p:api-1"]'); pag2.wait_for_timeout(500)       # abre a localização (endereço) e depois a rota
            pag2.evaluate("document.querySelectorAll('#panel a[href]').forEach(a=>a.addEventListener('click',e=>e.preventDefault()))")
            pag2.click('#panel a[href*="waze"]'); pag2.wait_for_timeout(500)
            pag2.evaluate("closeSheet()"); pag2.wait_for_timeout(300)
            pag2.click('[data-act="fav:p:api-1"] >> nth=0'); pag2.wait_for_timeout(600)
            pag2.click('[data-act^="emp:resgatar:"] >> nth=0'); pag2.wait_for_timeout(1500)
            ok("Cupom resgatado" in pag2.inner_text("#panel"), "consumidor resgata o cupom pela tela")
            axe(pag2, "cupom resgatado (folha)"); foto(pag2, "05-cupom")
            codigo = re.search(r"Seu código\s*([A-Z0-9]{8})", pag2.inner_text("#panel")).group(1)
            pag2.evaluate("closeSheet()"); pag2.wait_for_timeout(300)
            pag2.click('[data-act^="emp:resgatar:"] >> nth=0'); pag2.wait_for_timeout(1200)
            ok("Meus cupons" in pag2.inner_text("#panel") and codigo in pag2.inner_text("#panel"), "segundo resgate da mesma pessoa leva a 'Meus cupons' com o código")
            pag2.evaluate("closeSheet()")
            ok(api(ctx2, "get", f"/empreendedor/empresas/{eid}").status == 404, "quem não é da equipe recebe 404 no painel da empresa")
            ok(api(ctx2, "get", f"/empreendedor/empresas/{eid}/visao-geral").status == 404, "quem não é da equipe não vê os números")
            ok(api(ctx2, "get", f"/empreendedor/empresas/{eid}/cupons").status == 404, "quem não é da equipe não lista os cupons")
            pag2.evaluate("S.stack=[];go('settings',null,true)"); pag2.wait_for_timeout(1200)
            ok("Meus cupons" in pag2.inner_text("body"), "Configurações do consumidor tem 'Meus cupons'")
            pag2.click('[data-act="emp:novaentrada"]'); pag2.wait_for_selector('form[data-emp-form="nova"]', timeout=15000)
            ok(pag2.inner_text("body").count("Bistrô Teste E2E") == 0, "o painel de outra pessoa não mostra a empresa alheia")
            ok(not pag2.violacoes and not pag2.erros, f"consumidor: sem violação de CSP nem erro de JS ({pag2.violacoes[:1]} {pag2.erros[:1]})")
            ctx2.close()

            pag.click('[data-act="emp:sub:balcao"]'); pag.wait_for_selector('form[data-emp-form="balcao"]')
            pag.fill('[data-f=bc_codigo]', "ZZZZ9999"); pag.click('form[data-emp-form="balcao"] button[type=submit]'); pag.wait_for_timeout(900)
            ok("Código não encontrado" in pag.inner_text("body"), "balcão: código inexistente mostra erro")
            pag.fill('[data-f=bc_codigo]', codigo); pag.click('form[data-emp-form="balcao"] button[type=submit]'); pag.wait_for_timeout(1200)
            ok("Cupom confirmado" in pag.inner_text("body"), "balcão: código real confirma o uso")
            pag.fill('[data-f=bc_codigo]', codigo); pag.click('form[data-emp-form="balcao"] button[type=submit]'); pag.wait_for_timeout(900)
            ok(re.search(r"já foi utilizado|já utilizado", pag.inner_text("body"), re.I) is not None, "balcão: o mesmo código não vale duas vezes")

            # ================= 8. números reais voltam ao painel: visita confirmada = 1 (e só ela)
            pag.click('[data-act="emp:volta"]'); pag.wait_for_timeout(300)
            pag.click('[data-act="emp:aba:visao"]'); pag.wait_for_timeout(1500)
            esperar(pag, "!!document.querySelector('svg.emp-chart')&&/Visita confirmada pelo estabelecimento/i.test(document.body.innerText)", 10)
            ok(pag.evaluate("!!document.querySelector('svg.emp-chart')") and re.search("Visita confirmada pelo estabelecimento", pag.inner_text("body"), re.I) is not None, "com eventos reais: gráfico e fluxo aparecem")
            axe(pag, "visão geral com dados reais"); foto(pag, "06-visao")
            visao = api(ctx, "get", f"/empreendedor/empresas/{eid}/visao-geral?periodo=30d").json()
            ok(visao["metricas"]["visitas_atribuidas"]["valor"] == 1 and visao["metricas"]["cupons_utilizados"]["valor"] == 1, "visão geral: 1 visita confirmada e 1 cupom utilizado (do balcão)")
            m = visao["metricas"]
            ok(m["visualizacoes_perfil"]["valor"] == 1 and m["pessoas_alcancadas"]["valor"] == 1, f"o app mediu 1 visualização do perfil de 1 pessoa ({m['visualizacoes_perfil']['valor']})")
            ok(m["aberturas_localizacao"]["valor"] == 0 and m["cliques_endereco"]["valor"] == 1, "clique no endereço contado como clique (não como visita)")
            ok(m["rotas_abertas"]["valor"] == 1 and m["interesse_em_visitar"]["valor"] == 1, "rota aberta e interesse (favoritar) medidos")
            ok(m["cupons_resgatados"]["valor"] == 1 and m["visitas_atribuidas"]["valor"] == 1, "só o balcão gera visita confirmada")
            ok(m["visualizacoes_pratos"]["valor"] == 1, "visualização de prato medida ao abrir o item")
            fl = api(ctx, "get", f"/empreendedor/empresas/{eid}/fluxo?periodo=30d").json()
            ok(sum(fl["por_hora"]) == 1, "fluxo por horário usa só o evento real")
            pag.click('[data-act="emp:aba:mais"]'); pag.wait_for_timeout(500)
            pag.click('[data-act="emp:notif"]'); pag.wait_for_timeout(1200)
            ok("Cupom" in pag.inner_text("body"), "notificação real: cupom resgatado/usado")
            pag.click('[data-act="emp:volta"]'); pag.wait_for_timeout(300)
            pag.click('[data-act="emp:sub:hist"]'); pag.wait_for_timeout(1000)
            ok(re.search(r"cupom|publica|item|cadastro", pag.inner_text("body"), re.I) is not None, "histórico registra as ações")
            pag.click('[data-act="emp:volta"]'); pag.wait_for_timeout(300)

            # ================= 9. 360 px em todas as abas com dados reais
            ctx3 = nav.new_context(viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True)
            pag3 = ctx3.new_page(); pag3.violacoes = []
            pag3.on("console", lambda m: pag3.violacoes.append(m.text) if ("Content Security Policy" in m.text or "Refused to" in m.text) else None)
            pag3.goto(BASE + "/turiz"); pag3.wait_for_selector("#authform, .splash", timeout=20000)
            pag3.wait_for_selector("#pv-banner", timeout=10000); pag3.click('#pv-banner [data-act="pv:aceitar"]')
            pag3.evaluate("go('login',null,true)"); pag3.wait_for_selector("#authform")
            pag3.fill("#f-mail", "dona.e2e@exemplo.com"); pag3.fill("#f-pass", "uma frase bem longa 2026")
            pag3.evaluate("document.querySelector('#authform').requestSubmit()")
            esperar(pag3, "S.route.n==='prefs'||S.route.n==='home'")
            pag3.evaluate("S.stack=[];go('settings',null,true)"); pag3.wait_for_timeout(800)
            esperar(pag3, "/Acessar painel da empresa/.test(document.body.innerText)", 15)
            pag3.click('[data-act="emp:entrarpainel"]'); pag3.wait_for_selector(".emp-tabs", timeout=20000)
            for aba in ("visao", "empresa", "pub", "mercado", "mkt", "mais"):
                pag3.click(f'[data-act="emp:aba:{aba}"]'); pag3.wait_for_timeout(900)
                ok(pag3.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), f"360 px: aba {aba} sem rolagem lateral (dados reais)")
            ok(not pag3.violacoes, f"360 px: nenhuma violação de CSP ({pag3.violacoes[:2]})")
            ctx3.close()

            # ================= 10. sair do painel, segurança e privacidade finais
            ok(pag.evaluate("window.__xss===undefined&&!document.querySelector('img[src=\"x\"]')"), "XSS: nada injetado no painel da empresa")
            ok(not pag.violacoes, f"nenhuma violação de CSP no fluxo completo ({pag.violacoes[:2]})")
            ok(not pag.erros, f"sem erros de JavaScript ({pag.erros[:2]})")
            ok(not any(cnpj in c or cnpj_fmt in c for c in corpos), f"nenhuma das {len(corpos)} respostas da API contém o CNPJ")
            ok("localStorage" not in str(pag.evaluate("JSON.stringify(Object.keys(localStorage))")) and "cnpj" not in str(pag.evaluate("JSON.stringify(Object.assign({}, localStorage))")).lower(), "nada de CNPJ no armazenamento do navegador")
            ctx.close()
            nav.close()
    finally:
        srv.terminate()
        try:
            srv.wait(10)
        except Exception:
            srv.kill()
    print("TUDO OK" if not falhas else f"{falhas} FALHAS")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
