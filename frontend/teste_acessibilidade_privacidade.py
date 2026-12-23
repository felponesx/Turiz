#!/usr/bin/env python3
"""Acessibilidade (axe-core, WCAG 2 A/AA) e 360 px sem rolagem lateral nas telas de privacidade, notificações e segurança do front de PRODUÇÃO,
nos temas claro e escuro, contra a API real (banco temporário). O axe entra pelo protocolo de depuração: a CSP estrita da página bloqueia script inline.
Uso: TURIZ_AXE=/caminho/axe.min.js python frontend/teste_acessibilidade_privacidade.py dist/turiz.prod.html"""
import os, subprocess, sys, time, httpx, json
from playwright.sync_api import sync_playwright
HTML=os.path.abspath(sys.argv[1]); BASE="http://127.0.0.1:8125"
AXE=open(os.environ.get("TURIZ_AXE","node_modules/axe-core/axe.min.js")).read()
env={**os.environ,"TURIZ_FRONT":HTML,"PYTHONPATH":os.getcwd()}
srv=subprocess.Popen([sys.executable,"scripts/servir_front_teste.py","8125"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
falhas=0
def axe(p,nome):
    global falhas
    # injeta o axe pelo protocolo de depuração (a CSP estrita bloqueia script inline, corretamente)
    cdp=p.context.new_cdp_session(p); cdp.send("Runtime.evaluate",{"expression":AXE})
    r=cdp.send("Runtime.evaluate",{"expression":"axe.run(document,{runOnly:['wcag2a','wcag2aa']}).then(r=>JSON.stringify(r.violations.map(v=>[v.id,v.impact,v.nodes.length,v.nodes[0].target.join(' ')])))","awaitPromise":True,"returnByValue":True})
    v=json.loads(r["result"]["value"]); larg=p.evaluate("document.documentElement.scrollWidth>innerWidth+1")
    ok=not v and not larg; falhas+=0 if ok else 1
    print("OK   " if ok else "FALHA", nome, v if v else "", "ROLAGEM LATERAL" if larg else "")
try:
    for _ in range(60):
        try:
            if httpx.get(BASE+"/health",timeout=1).status_code==200: break
        except Exception: time.sleep(0.5)
    with sync_playwright() as pw:
        exe = os.getenv("TURIZ_CHROMIUM") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
        b=pw.chromium.launch(executable_path=exe,args=["--no-sandbox"]) if exe else pw.chromium.launch()
        for tema in ("light","dark"):
            ctx=b.new_context(viewport={"width":360,"height":740},is_mobile=True,has_touch=True,color_scheme=tema); p=ctx.new_page()
            p.goto(BASE+"/turiz"); p.wait_for_selector("#pv-banner",timeout=15000); p.evaluate("go('login',null,true)"); p.wait_for_timeout(600)
            axe(p,f"[{tema}] login + aviso de cookies")
            p.click('#pv-banner [data-act="pv:prefs"]'); p.wait_for_timeout(700); axe(p,f"[{tema}] preferências de cookies"); p.click('#sheet [data-act="pv:aceitar"]'); p.wait_for_timeout(400)
            p.evaluate(f"applyTheme('{tema}')")
            p.click('[data-act="authmode:reg"]'); p.fill("#f-name","Bia"); p.fill("#f-mail",f"bia.{tema}@exemplo.com"); p.fill("#f-pass","uma frase bem longa 2026")
            p.evaluate("document.querySelector('#authform').requestSubmit()"); p.wait_for_timeout(2500)
            for r in ("notifs","notifprefs","security","privacy","settings","history","badges","missions","ranking","rewards","profile"):
                p.evaluate(f"S.stack=[];go('{r}',null,true)"); p.wait_for_timeout(1300); axe(p,f"[{tema}] {r}")
            p.evaluate("S.stack=[];go('security',null,true)"); p.wait_for_timeout(800); p.click('[data-act="pvn:mfa"]'); p.wait_for_timeout(1200); axe(p,f"[{tema}] folha de ativação 2FA")
            p.evaluate("closeSheet();S.stack=[];go('privacy',null,true)"); p.wait_for_timeout(900); p.click('[data-act="pvn:pedido"]'); p.wait_for_timeout(700); axe(p,f"[{tema}] folha de pedido LGPD")
            p.evaluate("closeSheet();S.stack=[];go('legal',null,true);S.tab.legal='cookies';render()"); p.wait_for_timeout(700); axe(p,f"[{tema}] política de cookies")
            p.evaluate("S.tab.legal='priv';render()"); p.wait_for_timeout(500); axe(p,f"[{tema}] política de privacidade")
            ctx.close()
        b.close()
finally:
    srv.terminate()
print("TUDO OK" if not falhas else f"{falhas} FALHAS")
sys.exit(1 if falhas else 0)
