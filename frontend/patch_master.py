#!/usr/bin/env python3
"""TURIZ privacidade, notificações e tema branco e ouro: injeta frontend/privacidade/* no protótipo (turiz.html).

O que muda, sem recriar o app:
  1. Tema "branco e ouro" (frontend/privacidade/tema.css) como padrão; o modo escuro continua disponível.
  2. Consentimento de cookies (priv-core.js): banner sem bloqueio, com "Rejeitar" e "Aceitar" do mesmo peso, preferências por categoria,
     prova da escolha no servidor e nenhuma gravação não essencial antes da escolha. Toda gravação de preferência passa por PV.guardar().
  3. Telas com dados reais (priv-app.js): central de notificações, preferências de aviso, segurança da conta (2FA, sessões, atividade),
     central de privacidade (exportar, corrigir, excluir, pedidos LGPD), XP pela API /xp e favoritos salvos na conta.
  4. Remove simulações que pareciam reais: notificações inventadas, biometria, amigos, ranking com pessoas fictícias e as 5 medalhas grátis.
  5. A medição anônima do painel do empreendedor (eventoApp) só roda com consentimento de "Análise e estatísticas".
Idempotente. Uso: python3 patch_master.py turiz.html"""
import pathlib
import sys

AQUI = pathlib.Path(__file__).resolve().parent / "privacidade"
MARCA = "/* ===== TURIZ PRIVACIDADE ===== */"
MODULOS = ["priv-core.js", "priv-app.js"]


def trocar(h: str, antigo: str, novo: str, nome: str, vezes: int = 1) -> str:
    n = h.count(antigo)
    if n != vezes:
        sys.exit(f"patch_master: âncora '{nome}' encontrada {n}x (esperado {vezes}). O protótipo mudou: ajuste o patch.")
    return h.replace(antigo, novo)


def main(caminho: str) -> None:
    p = pathlib.Path(caminho)
    h = p.read_text(encoding="utf-8")
    if MARCA in h:
        print("já aplicado")
        return
    css = (AQUI / "tema.css").read_text(encoding="utf-8")
    js = "\n".join((AQUI / m).read_text(encoding="utf-8") for m in MODULOS)
    if "</script" in js.lower() or "</style" in css.lower():
        sys.exit("patch_master: o código contém '</script' ou '</style'")
    # 1. tema claro por padrão + cor da barra do navegador acompanhando o tema
    h = trocar(h, '<meta name="theme-color" content="#111312">', '<meta name="theme-color" content="#FFFFFF">', "theme-color")
    h = trocar(h, 'function applyTheme(t){document.documentElement.setAttribute("data-theme",t)}',
               'function applyTheme(t){document.documentElement.setAttribute("data-theme",t);const m=document.querySelector(\'meta[name="theme-color"]\');if(m)m.setAttribute("content",t==="dark"?"#111312":"#FFFFFF")}', "applyTheme")
    h = trocar(h, 'function currentTheme(){return document.documentElement.getAttribute("data-theme")||"dark"}',
               'function currentTheme(){return document.documentElement.getAttribute("data-theme")||"light"}', "currentTheme")
    h = trocar(h, 'try{const sv=localStorage.getItem(THEME_KEY);applyTheme(sv==="light"?"light":"dark")}catch(e){applyTheme("dark")}',
               'try{const sv=localStorage.getItem(THEME_KEY);applyTheme(sv==="dark"?"dark":"light")}catch(e){applyTheme("light")}', "tema-inicial")
    # 2. gravações de preferência passam pelo consentimento
    h = trocar(h, 'try{localStorage.setItem(THEME_KEY,a)}catch(e){}', 'PV.guardar(THEME_KEY,a);', "tema-grava")
    h = trocar(h, 'try{on?localStorage.setItem("turiz-motion","reduced"):localStorage.removeItem("turiz-motion")}catch(e){}', 'PV.guardar("turiz-motion",on?"reduced":null);', "motion-grava")
    h = trocar(h, 'try{localStorage.setItem(IMGP_KEY,IMGP.on?"1":"0")}catch(e){}', 'PV.guardar(IMGP_KEY,IMGP.on?"1":"0");', "imgp-grava")
    h = trocar(h, 'try{localStorage.setItem(DEMO_KEY,on?"1":"0")}catch(e){}', 'PV.guardar(DEMO_KEY,on?"1":"0");', "demo-grava")
    # aviso antigo ("não usamos rastreadores") vira o banner de consentimento; a chave antiga é apagada
    h = trocar(h, 'const AVISO_KEY="turiz-aviso-local";let avisoVisto=false;try{avisoVisto=localStorage.getItem(AVISO_KEY)==="1"}catch(e){}\n'
                  'if(!PROTO&&!avisoVisto)setTimeout(()=>{toast("O TURIZ não usa rastreadores. Veja em Configurações → Privacidade e termos.");try{localStorage.setItem(AVISO_KEY,"1")}catch(e){}},2500);\n',
               'try{localStorage.removeItem("turiz-aviso-local")}catch(e){}\n', "aviso-antigo")
    # 3. medição anônima só com consentimento
    h = trocar(h, "  if(PROTO||st.demo)return;\n  if(navigator.globalPrivacyControl",
               '  if(PROTO||st.demo||!(window.PV&&PV.pode("analise")))return;\n  if(navigator.globalPrivacyControl', "eventoApp")
    # 4. medalhas no perfil: contadas de experiências validadas (antes, 5 eram dadas de graça)
    h = trocar(h, "medals=5+Object.values(S.specs).filter(v=>v>=SPEC_MAX).length", "medals=PVN.conquistas().filter(b=>b.ok).length", "medalhas")
    # distâncias: o app não usa GPS; elas partem de um ponto fixo (Praça da Sé). O texto diz isso em vez de "perto de você"
    h = trocar(h, '<span class="m-hx">Perto de você</span>', '<span class="m-hx">Em destaque</span>', "hero-perto")
    h = trocar(h, 'const mKm=p=>p.dist.toFixed(1).replace(".",",")+" km";', 'const mKm=p=>p.dist.toFixed(1).replace(".",",")+" km do centro";', "km-centro")
    h = trocar(h, '${num(KPI.bar)} bares · ${num(KPI.pad)}&nbsp;padarias', '${num(KPI.bar)} bares${KPI.pad?` · ${num(KPI.pad)}&nbsp;padarias`:""}', "kpi-zero")
    # 5. ações pv:* (consentimento) e pvn:* (notificações, segurança, privacidade)
    h = trocar(h, '    case"emp":PNL.act(p,el);break;', '    case"pv":PV.act(p,el);break;\n    case"pvn":PVN.act(p,el);break;\n    case"emp":PNL.act(p,el);break;', "act")
    # 6. módulos e estilos
    h = trocar(h, "applyDemo(PROTO?demoPref():false);", MARCA + "\n" + js + "\napplyDemo(PROTO?demoPref():false);", "init")
    h = trocar(h, "</style>", css + "\n</style>", "style")
    p.write_text(h, encoding="utf-8")
    print("TURIZ privacidade aplicado:", len(js) // 1024, "KB de JS,", len(css) // 1024, "KB de CSS")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
