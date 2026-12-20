#!/usr/bin/env python3
"""Atualiza os DADOS embutidos na página do app Turiz (lugares, imagens, redes, cardápios, fotos, eventos) com o que os bots captaram.

  python scripts/atualizar_app_turiz.py <pagina_atual.html> <pagina_nova.html> [--dados data]

Só troca os blocos <!--API-...--> (o resto da página, visual e código, fica idêntico), depois de aplicar, uma única vez, os remendos de
código idempotentes: patch_contexto.py (clima, sol, feriados e Wikipedia vindos da API) e, com --mais, patch_mais_lugares.py. Códigos de saída:
  0 = página nova gerada e DIFERENTE da atual (publicar)    3 = nada mudou (não precisa publicar)    2 = falhou uma verificação (NÃO publicar)
Imprime linhas `chave=valor` com os totais, para o relatório do painel."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

LIMITE_BYTES = 15 * 1024 * 1024          # o Artifact aceita até 16 MB
BLOCOS = ["API-DATA", "API-IMAGENS", "API-REDES", "API-CARDAPIOS", "API-EVENTOS", "API-FOTOS-EX", "API-CONTEXTO"]
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def blocos(html):
    out = {}
    for nome in BLOCOS:
        m = re.search(rf"<!--{nome}-->(.*?)<!--/{nome}-->", html, re.S)
        if m:
            out[nome] = m.group(1)
    return out


def contar(html):
    """Totais lidos dos blocos JSON embutidos (confere que o resultado é um JSON válido)."""
    t = {}
    for ident, chave in (("api-lugares", "lugares"), ("api-imagens", "lugares_com_imagem"), ("api-redes", "lugares_com_rede"),
                         ("api-cardapios", "lugares_com_cardapio"), ("api-eventos", "eventos")):
        m = re.search(rf'<script type="application/json" id="{ident}">(.*?)</script>', html, re.S)
        if m:
            d = json.loads(m.group(1).replace("<\\/", "</"))
            t[chave] = len(d["itens"]) if isinstance(d, dict) and "itens" in d else len(d)
    return t


def chaves(html, ident) -> set:
    """Chaves ("api-<id>") de um bloco JSON em forma de dicionário; vazio se o bloco não existir."""
    m = re.search(rf'<script type="application/json" id="{ident}">(.*?)</script>', html, re.S)
    d = json.loads(m.group(1).replace("<\\/", "</")) if m else {}
    return set(d) if isinstance(d, dict) else set()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("atual")
    ap.add_argument("nova")
    ap.add_argument("--dados", default=os.path.join(RAIZ, "data"))
    ap.add_argument("--mais", help="pasta onde gerar os arquivos extras mais/ (estado + Censo); liga o carregador em segundo plano na página")
    a = ap.parse_args(argv)
    try:
        import PIL.Image  # noqa: F401
        import yaml  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        print(f"ERRO: Python sem Pillow/PyYAML funcionando ({type(exc).__name__}). Rode `pip install -r requirements.txt` ou use /usr/bin/python3.")
        return 2
    antes = open(a.atual, encoding="utf-8").read()
    faltam = [b for b in ("API-DATA", "API-IMAGENS", "API-REDES") if f"<!--{b}-->" not in antes]
    if faltam:
        print("ERRO: a página não tem os blocos de dados esperados:", faltam)
        return 2
    shutil.copyfile(a.atual, a.nova)
    # remendos de código que a página recebe uma vez (idempotentes). A página atual pode ainda não tê-los: compara-se contra a versão
    # remendada dela, para que a checagem "nada mudou fora dos dados" continue valendo.
    # patch_contexto é opcional: se a página mudou e o trecho esperado sumiu, os dados são atualizados do mesmo jeito (com aviso).
    remendos = [("patch_contexto.py", False)] + ([("patch_mais_lugares.py", True), ("patch_badalados.py", False), ("patch_visual_v2.py", True), ("patch_logos.py", False), ("patch_franquias.py", False), ("patch_nome.py", False)] if a.mais else [])
    base_cmp = a.nova + ".base"
    shutil.copyfile(a.atual, base_cmp)
    for remendo, obrigatorio in remendos:
        for alvo in (a.nova, base_cmp):
            rp = subprocess.run([sys.executable, os.path.join(RAIZ, "frontend", remendo), alvo, alvo], capture_output=True, text=True, cwd=RAIZ)
            if rp.returncode in (0, 3):
                continue
            if obrigatorio:
                print(f"ERRO ao aplicar {remendo}:", (rp.stdout + rp.stderr)[-400:])
                os.remove(base_cmp)
                return 2
            print(f"AVISO: {remendo} não aplicado ({(rp.stdout + rp.stderr).strip()[-200:]}); só os dados serão atualizados")
            break
    antes = open(base_cmp, encoding="utf-8").read()
    os.remove(base_cmp)
    r = subprocess.run([sys.executable, os.path.join(RAIZ, "frontend", "build_api_all.py"), a.dados, a.nova], capture_output=True, text=True, cwd=RAIZ)
    if r.returncode != 0:
        print("ERRO no builder:", r.stderr[-600:])
        return 2
    depois = open(a.nova, encoding="utf-8").read()
    for linha in r.stdout.strip().splitlines():
        print("builder:", linha)
    if len(depois.encode("utf-8")) > LIMITE_BYTES:
        print(f"ERRO: página com {len(depois)//1024//1024} MB passa do limite do Artifact")
        return 2
    # o que NÃO é dado precisa ficar idêntico: remove os blocos e compara
    def sem_blocos(h):
        for n in BLOCOS:
            h = re.sub(rf"\s*<!--{n}-->.*?<!--/{n}-->\s*", " ", h, flags=re.S)     # um bloco novo entra com quebra de linha: não conta
        return re.sub(r"\s+", " ", h)
    if sem_blocos(antes) != sem_blocos(depois):
        print("ERRO: o builder mexeu em algo fora dos blocos de dados; não publicar")
        return 2
    try:
        tot = contar(depois)
    except (ValueError, KeyError) as exc:
        print("ERRO: bloco de dados inválido:", type(exc).__name__)
        return 2
    antes_t = contar(antes)
    if "so_com_foto_propria=1" in r.stdout.splitlines():
        # política "só com foto própria" (politicas.yml): a base de comparação dos lugares é quantos já tinham foto. Na primeira vez a
        # queda é grande e proposital; depois disso, perder metade dos lugares COM foto continua barrando a publicação.
        if "lugares_com_imagem" in antes_t and "lugares" in antes_t:
            antes_t["lugares"] = min(antes_t["lugares"], antes_t["lugares_com_imagem"])
        # redes e cardápios dos lugares sem foto saem junto com eles: a base passa a ser só os que já tinham foto
        com_img = chaves(antes, "api-imagens")
        for ident, k in (("api-redes", "lugares_com_rede"), ("api-cardapios", "lugares_com_cardapio")):
            if k in antes_t:
                antes_t[k] = len(chaves(antes, ident) & com_img)
    for k, v in tot.items():
        print(f"{k}={v}")
        if antes_t.get(k, 0) > 0 and v < 0.5 * antes_t[k]:
            print(f"ERRO: {k} caiu de {antes_t[k]} para {v}; não publicar")
            return 2
    print(f"tamanho_mb={len(depois.encode('utf-8'))/1048576:.1f}")
    if a.mais:
        rx = subprocess.run([sys.executable, os.path.join(RAIZ, "frontend", "build_api_extra.py"), a.dados, a.mais, "--censo"], capture_output=True, text=True, cwd=RAIZ)
        print((rx.stdout + rx.stderr).strip()[-600:])
        if rx.returncode != 0:
            print("ERRO ao gerar os arquivos extras mais/")
            return 2
        rb = subprocess.run([sys.executable, "-c", "import sys;from omnidata import badalados as b;print('badalados_na_cidade=%d'%(b.gravar_para_app(sys.argv[1],sys.argv[2]) if (b.gerar(sys.argv[1]) is not None) else 0))", a.dados, a.mais],
                            capture_output=True, text=True, cwd=RAIZ)
        # logos aprovadas pelo robô de logos (data/logos.json + data/logos/); sem elas o app fica só com as fotos
        rl = subprocess.run([sys.executable, os.path.join(RAIZ, "frontend", "build_logos.py"), os.path.join(RAIZ, "data", "logos.json"), os.path.join(RAIZ, "data", "logos"),
                             os.path.join(RAIZ, "data", "lugares.json"), os.path.join(a.mais, "logos.json")], capture_output=True, text=True, cwd=RAIZ)
        print((rl.stdout + rl.stderr).strip()[-300:])
        # franquias e redes (marcas com 4+ unidades) + logo aprovada da marca
        rf = subprocess.run([sys.executable, "-c", "import sys,json;from omnidata import franquias as f;lg=json.load(open(sys.argv[1])) if __import__('os').path.exists(sys.argv[1]) else {};"
                             "print('franquias_no_app=%d'%f.gravar_para_app(json.load(open(sys.argv[2],encoding='utf-8')),sys.argv[3],lg,sys.argv[4]))",
                             os.path.join(RAIZ, "data", "logos.json"), os.path.join(RAIZ, "data", "lugares.json"), os.path.join(a.mais, "franquias.json"),
                             os.path.join(RAIZ, "data", "logos")], capture_output=True, text=True, cwd=RAIZ)
        print((rf.stdout + rf.stderr).strip()[-300:])
        print((rb.stdout + rb.stderr).strip()[-300:])  # falha aqui não derruba a publicação: o app só fica sem a seção
        return 0  # os extras mudam todo dia: sempre publicar a pasta junto
    # o bloco de eventos carrega a hora de geração ("gerado"); ela muda a cada execução e não é dado novo
    sem_hora = lambda t: re.sub(r'"gerado":"[^"]*"', '"gerado":""', t)
    if sem_hora(depois) == sem_hora(antes):
        print("sem_mudancas=1")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
