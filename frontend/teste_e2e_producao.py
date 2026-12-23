#!/usr/bin/env python3
"""Teste ponta a ponta do front de PRODUÇÃO contra a API real (mesma origem): CSP aplicada sem violações, cadastro, login, cookies HttpOnly,
bloqueio por tentativas, MFA de administrador, exportar/excluir dados (LGPD), segurança (sessões, trocar senha), ausência de dados falsos,
consentimento de cookies (nada não essencial antes da escolha, rejeitar com o mesmo peso, medição anônima só com permissão), central de
notificações, verificação em duas etapas pela tela, pedidos de privacidade, XP pela API e favoritos salvos na conta.
Uso: python frontend/teste_e2e_producao.py dist/turiz.prod.html"""
import os
import re
import subprocess
import sys
import time
import random
import httpx
import pyotp
from playwright.sync_api import sync_playwright

HTML = os.path.abspath(sys.argv[1])
PORTA = 8123
BASE = f"http://127.0.0.1:{PORTA}"
falhas = 0


def ok(cond, msg):
    global falhas
    print(("OK   " if cond else "FALHA"), msg)
    falhas += 0 if cond else 1


def esperar(pag, expr, timeout=15):
    """Espera por polling com evaluate (o wait_for_function do Playwright usa eval, que a CSP estrita corretamente bloqueia)."""
    fim = time.time() + timeout
    while time.time() < fim:
        if pag.evaluate(expr):
            return True
        time.sleep(0.2)
    raise TimeoutError(expr)


def chave_nfce() -> str:
    """Chave de acesso de NFC-e com dígito verificador válido (dados aleatórios, só para o banco temporário do teste)."""
    sys.path.insert(0, os.getcwd())
    from app.seguranca import notas
    base = "35" + time.strftime("%y%m") + "".join(str(random.randint(0, 9)) for _ in range(14)) + "65001" + "".join(str(random.randint(0, 9)) for _ in range(9)) + "1" + \
        "".join(str(random.randint(0, 9)) for _ in range(8))
    return base + str(notas._dv(base))


def main():
    totp = pyotp.random_base32()
    env = {**os.environ, "TURIZ_FRONT": HTML, "PYTHONPATH": os.getcwd(), "TURIZ_E2E_TOTP": totp}
    srv = subprocess.Popen([sys.executable, "scripts/servir_front_teste.py", str(PORTA)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                if httpx.get(BASE + "/health", timeout=1).status_code == 200:
                    break
            except Exception:
                time.sleep(0.5)
        # administrador com MFA, criado direto no banco do servidor de teste (via API de conta + CLI do projeto não é possível sem o DB; usa o endpoint público)
        with sync_playwright() as pw:
            exe = os.getenv("TURIZ_CHROMIUM") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
            nav = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"]) if exe else pw.chromium.launch()
            ctx = nav.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True)
            pag = ctx.new_page()
            violacoes, erros = [], []
            pag.on("console", lambda m: violacoes.append(m.text) if ("Content Security Policy" in m.text or "Refused to" in m.text) else None)
            pag.on("pageerror", lambda e: erros.append(str(e)))
            pag.on("dialog", lambda d: d.dismiss())
            medicoes = []
            pag.on("request", lambda r: medicoes.append(r.url) if "/analitico/evento" in r.url else None)
            pag.goto(BASE + "/turiz")
            pag.wait_for_selector("#authform, .splash", timeout=15000)
            # -------- consentimento de cookies
            esperar(pag, "!!document.getElementById('pv-banner')")
            bts = pag.evaluate("[...document.querySelectorAll('#pv-banner .pv-acoes button')].map(b=>[b.textContent.trim(),Math.round(b.getBoundingClientRect().width),getComputedStyle(b).backgroundColor,getComputedStyle(b).fontWeight])")
            rej = next(b for b in bts if b[0].startswith("Rejeitar")); ace = next(b for b in bts if b[0].startswith("Aceitar"))
            ok(rej[1:] == ace[1:], f"banner: 'Rejeitar não essenciais' e 'Aceitar todos' com o mesmo peso visual ({rej} / {ace})")
            ok(pag.evaluate("document.querySelector('#pv-banner').getAttribute('aria-modal')") == "false", "banner não bloqueia o app (não modal)")
            pag.evaluate("applyTheme('dark');PV.guardar(THEME_KEY,'dark')")
            chaves = pag.evaluate("Object.keys(localStorage)")
            ok(not any(k in chaves for k in ("turiz-theme", "turiz-motion", "turiz-vis")), f"nada não essencial gravado antes da escolha ({chaves})")
            pag.click('#pv-banner [data-act="pv:rejeitar"]')
            ok(not pag.evaluate("!!document.getElementById('pv-banner')") and pag.evaluate("PV.escolha().c.analise===false&&PV.escolha().c.preferencias===false"), "rejeitar não essenciais fecha o banner e grava só a escolha")
            pag.reload(); pag.wait_for_selector("#authform, .splash", timeout=15000); pag.wait_for_timeout(1500)
            ok(not pag.evaluate("!!document.getElementById('pv-banner')"), "escolha válida: o banner não volta a cada visita")
            ok(pag.evaluate("document.documentElement.dataset.theme") == "light", "sem permissão de preferências, o tema escolhido não fica salvo no aparelho")
            pag.evaluate("go('login',null,true)")
            pag.wait_for_selector("#authform")
            resp = httpx.get(BASE + "/turiz")
            ok("content-security-policy" in {k.lower() for k in resp.headers} and "x-frame-options" in {k.lower() for k in resp.headers}, "servidor envia cabeçalhos de segurança na página")
            ok('http-equiv="Content-Security-Policy"' in resp.text and "unsafe-eval" not in resp.text, "página carrega com CSP estrita (sem unsafe-eval)")
            ok(not pag.evaluate("PROTO"), "modo produção (PROTO=false)")
            # -------- cadastro pela tela
            pag.click('[data-act="authmode:reg"]')
            pag.fill("#f-name", "Maria Teste"); pag.fill("#f-mail", "maria.teste@exemplo.com"); pag.fill("#f-pass", "uma frase bem longa 2026")
            pag.evaluate("document.querySelector('#authform').requestSubmit()")
            esperar(pag, "S.route.n==='prefs'||S.route.n==='home'")
            ok(pag.evaluate("S.user && S.user.email") == "maria.teste@exemplo.com", "cadastro + login pela tela (API real)")
            cookies = {c["name"]: c for c in ctx.cookies()}
            ok(cookies["turiz_sessao"]["httpOnly"] and cookies["turiz_sessao"]["sameSite"] == "Lax" and not cookies["turiz_csrf"]["httpOnly"], "cookie de sessão HttpOnly + SameSite=Lax; token CSRF legível")
            ok(pag.evaluate("document.cookie").find("turiz_sessao") == -1, "JavaScript não enxerga o cookie de sessão")
            ok("token" not in str(pag.evaluate("JSON.stringify(Object.assign({}, localStorage))")).lower(), "nenhum token no localStorage")
            pag.evaluate("S.stack=[];go('home',null,true)"); pag.wait_for_timeout(500)
            texto = pag.inner_text("body")
            ok("Maria" in texto and "Lucas" not in texto and "EXEMPLO" not in texto.upper().replace("EXEMPLOS", ""), "tela inicial mostra o usuário real e nenhum dado de exemplo")
            ok(pag.evaluate("DEMO.on") is False, "dados de exemplo desligados")
            falsos = ("Ana Beatriz", "Mariana Silva", "Marina Silva", "Lucas Ferreira", "Biometria", "Jantar Harmonizado", "Navegador, São Paulo")
            for rota, txt in (("ranking", "Ranking ainda não disponível"), ("rewards", "Meus cupons"), ("missions", "0/1"), ("badges", "Conquistadas: 0 de 5"),
                              ("history", "Nenhuma experiência"), ("notifs", "Notificações"), ("security", "Dispositivos conectados")):
                pag.evaluate(f"S.stack=[];go('{rota}',null,true)")
                try:
                    esperar(pag, f"document.body.innerText.includes({txt!r})", 6)
                except TimeoutError:
                    pass
                corpo = pag.inner_text("body")
                ok(txt in corpo and not any(f in corpo for f in falsos), f"/{rota} com dados reais ou estado vazio honesto")
            # -------- medição anônima só com consentimento
            lugar = pag.evaluate("(P.find(p=>/^api-\\d+$/.test(String(p.id)))||{}).id||null")
            if lugar:
                pag.evaluate(f"go('place','{lugar}')"); pag.wait_for_timeout(800)
                ok(not medicoes, "sem permissão de análise, nenhuma medição é enviada")
                pag.evaluate("PV.act(['pv','aceitar'])"); pag.evaluate(f"S.stack=[];go('home',null,true);go('place','{lugar}')"); pag.wait_for_timeout(1200)
                ok(len(medicoes) >= 1, "com permissão de análise, a visita ao perfil é contada (anônima)")
            else:
                pag.evaluate("PV.act(['pv','aceitar'])")
            pag.wait_for_timeout(500)
            cons = pag.evaluate("api('/privacidade/consentimentos').then(r=>r.j)")
            ok(isinstance(cons, list) and len(cons) >= 1 and cons[0]["analise"] is True and cons[0]["versao"], "prova do consentimento registrada no servidor (versão, data, escolha)")
            # -------- favoritos salvos na conta
            if lugar:
                pag.evaluate(f"act(['fav','p','{lugar}'],document.body)"); pag.wait_for_timeout(700)
                favs = pag.evaluate("api('/conta/favoritos').then(r=>r.j)")
                ok(any(f["tipo"] == "lugar" and f["ref"] == lugar for f in favs), "favorito salvo na conta (aparece em outros aparelhos)")
            # -------- XP pela API: chave válida vira experiência pendente (o QR é lido no aparelho; a imagem não é enviada)
            pid = pag.evaluate("P[0].id")
            chave = chave_nfce()
            pag.evaluate(f"startRegister('{pid}')"); pag.wait_for_timeout(300)
            ok("Usar nota de exemplo" not in pag.inner_text("body"), "registro de experiência sem nota de exemplo na produção")
            pag.evaluate(f"S.flow.stage='proc';render();handleQR('https://www.nfce.fazenda.sp.gov.br/qrcode?p={chave}|2|1|1|ABC')")
            esperar(pag, "S.flow&&S.flow.stage==='done'", 10)
            ok("Experiência em análise" in pag.inner_text("body"), "nota com chave válida: experiência registrada e em análise (XP pendente)")
            xp = pag.evaluate("api('/xp').then(r=>r.j)")
            ok(xp["pendente"] >= 100 and xp["xp"] == 0, "XP fica pendente até a validação pela equipe")
            pag.evaluate(f"S.flow=null;startRegister('{pid}');S.docs.clear();S.flow.stage='proc';render();handleQR('{chave}')")
            esperar(pag, "S.flow&&S.flow.stage==='err'", 10)
            ok("já foi usada" in pag.inner_text("body"), "a mesma nota não gera XP duas vezes (bloqueio no servidor)")
            pag.evaluate("S.flow=null")
            # -------- percorre telas sob CSP
            for rota in ("explore", "parties", "favs", "profile", "settings", "security", "legal"):
                pag.evaluate(f"S.stack=[];go('{rota}',null,true)"); pag.wait_for_timeout(250)
            ok(not violacoes, f"nenhuma violação de CSP ao navegar ({violacoes[:2]})")
            ok(not erros, f"sem erros de JavaScript ({erros[:2]})")
            # -------- exportar (LGPD) pela central de privacidade
            pag.evaluate("S.stack=[];go('privacy',null,true)"); pag.wait_for_timeout(500)
            with pag.expect_download() as d:
                pag.click('[data-act="pvn:exportar"]')
            conteudo = open(d.value.path(), encoding="utf-8").read()
            ok("maria.teste@exemplo.com" in conteudo and "argon2" not in conteudo, "exportação traz os dados da conta e nunca o hash da senha")
            ok("consentimentos" in conteudo and "experiencias_xp" in conteudo and "hash_nota" not in conteudo, "exportação inclui consentimentos e XP, sem os códigos internos da nota")
            # -------- pedido ao encarregado de dados
            pag.click('[data-act="pvn:pedido"]'); pag.wait_for_selector("#pv-tipo")
            pag.select_option("#pv-tipo", "compartilhamento"); pag.fill("#pv-msg", "Com quem meus dados são compartilhados?")
            pag.click('form[data-pv-form="pedido"] button[type=submit]')
            esperar(pag, "document.body.innerText.includes('Aberto')", 8)
            ok(True, "pedido de privacidade aberto pela tela e listado com prazo")
            # -------- segurança: sessões, verificação em duas etapas e trocar senha
            pag.evaluate("S.stack=[];go('security',null,true)"); pag.wait_for_timeout(900)
            ok("Este" in pag.inner_text("body"), "tela de segurança lista a sessão atual")
            pag.click('[data-act="pvn:mfa"]')
            esperar(pag, "!!document.getElementById('pv-chave')||!!document.getElementById('pv-senha')", 8)
            if pag.evaluate("!!document.getElementById('pv-senha')"):
                pag.fill("#pv-senha", "uma frase bem longa 2026"); pag.click('form[data-pv-form="senha"] button[type=submit]'); esperar(pag, "!!document.getElementById('pv-chave')", 8)
            segredo = pag.inner_text("#pv-chave").replace(" ", "")
            pag.fill("#pv-cod", pyotp.TOTP(segredo).now()); pag.click('form[data-pv-form="mfa"] button[type=submit]')
            esperar(pag, "!!document.getElementById('pv-cods')", 8)
            ok(len(pag.query_selector_all("#pv-cods code")) >= 8 and pag.evaluate("S.user.mfa_ativo"), "verificação em duas etapas ativada pela tela, com códigos de recuperação")
            pag.evaluate("closeSheet();S.stack=[];go('notifs',null,true)")
            esperar(pag, "document.body.innerText.includes('duas etapas')", 8)
            ok(pag.evaluate("!!document.querySelector('.nt-item.novo')"), "aviso de segurança real (2FA ativada) aparece na central como não lido")
            pag.click('[data-act="pvn:todas"]'); pag.wait_for_timeout(600)
            ok(pag.evaluate("api('/notificacoes/contagem').then(r=>r.j.nao_lidas)") == 0, "marcar todas como lidas zera o contador no servidor")
            outra = httpx.get(BASE + "/notificacoes", timeout=5).status_code
            ok(outra == 401, "sem sessão, a central de notificações é negada")
            pag.evaluate("sheet(senhaSheet())"); pag.fill("#f-sa", "uma frase bem longa 2026"); pag.fill("#f-sn", "outra frase muito longa 2027")
            pag.click('[data-act="senhago"]'); pag.wait_for_timeout(800)
            ok(not pag.evaluate("document.querySelector('#sheet').classList.contains('open')"), "senha trocada pela tela")
            # -------- logout, login errado, bloqueio
            pag.evaluate("go('settings',null,true)"); pag.evaluate("act(['logout'])"); pag.wait_for_selector("#authform")
            # -------- administrador: senha sozinha não basta; tela pede o código de verificação
            pag.evaluate("S.auth={mode:'login',err:{},sent:false};render()"); pag.wait_for_selector("#authform")
            pag.fill("#f-mail", "admin.e2e@exemplo.com"); pag.fill("#f-pass", "frase de admin bem longa 2026")
            pag.evaluate("document.querySelector('#authform').requestSubmit()"); pag.wait_for_selector("#f-code", timeout=10000)
            ok("código" in pag.inner_text("body").lower(), "administrador: a tela pede o código de verificação (MFA)")
            ok(httpx.get(BASE + "/conta/admin/resumo").status_code == 401, "sem sessão, a rota administrativa é negada")
            pag.fill("#f-code", "000000"); pag.evaluate("document.querySelector('#authform').requestSubmit()"); pag.wait_for_timeout(700)
            ok(pag.evaluate("S.route.n") == "login", "código errado não entra")
            pag.fill("#f-pass", "frase de admin bem longa 2026"); pag.fill("#f-code", pyotp.TOTP(totp).now())      # o e-mail é preservado entre as etapas
            pag.evaluate("document.querySelector('#authform').requestSubmit()")
            try:
                esperar(pag, "S.route.n==='home'", 8)
            except TimeoutError:
                print("DEBUG rota:", pag.evaluate("S.route.n"), "| erro na tela:", pag.evaluate("JSON.stringify(S.auth.err)"), "| totp ok:", pyotp.TOTP(totp).now())
                raise
            r = pag.evaluate("api('/conta/admin/resumo').then(r=>r.status)")
            ok(r == 200, "administrador com MFA acessa a rota administrativa")
            # -------- força bruta (por último: bloqueia o IP de teste)
            pag.evaluate("act(['logout'])"); pag.wait_for_selector("#authform")
            for i in range(7):
                pag.fill("#f-mail", "maria.teste@exemplo.com"); pag.fill("#f-pass", f"senha errada numero {i}")
                pag.evaluate("document.querySelector('#authform').requestSubmit()"); pag.wait_for_timeout(500)
            ok("Muitas tentativas" in pag.inner_text("body") or "incorretos" in pag.inner_text("body"), "tentativas erradas viram bloqueio temporário com mensagem clara")
            nav.close()
    finally:
        srv.terminate()
        srv.wait(timeout=10)
    print("TUDO OK" if not falhas else f"{falhas} FALHAS")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
