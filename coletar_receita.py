#!/usr/bin/env python3
"""Amplia a base com bares e restaurantes da Receita Federal (CNPJ) + coordenadas do IBGE (CNEFE).
PRIVACIDADE: o CNPJ nunca é gravado (veja app/sources/receita.py). Saída: data/lugares_receita.json.gz + data/receita_resumo.md.

Ex.: python coletar_receita.py                       # base completa, mês mais recente
     python coletar_receita.py --arquivos 1 --mes 2026-10   # só o Estabelecimentos1 (teste rápido)"""
import argparse
import gzip
import json
import os
import re
import tempfile
from datetime import datetime, timezone
import httpx
from app.sources import receita
from bots.status import bot

SEM_INDIVIDUAIS_AVISO = "MEIs e empresários individuais excluídos (privacidade)."


def ultima_pasta(cliente=None) -> str:
    """Pasta mensal mais recente do compartilhamento da Receita (WebDAV público)."""
    from defusedxml import ElementTree as ET   # XML vindo de servidor externo: sem entidades externas nem bombas de expansão
    cliente = cliente or httpx.Client(timeout=60, transport=httpx.HTTPTransport(local_address="0.0.0.0", retries=2))  # nosec B104 - é o endereço LOCAL de saída (força IPv4), não um servidor escutando
    r = cliente.request("PROPFIND", f"{receita.RECEITA}/", auth=(receita.TOKEN, ""), headers={"Depth": "1"})
    r.raise_for_status()
    hrefs = (x.findtext("{DAV:}href", "") for x in ET.fromstring(r.content).findall("{DAV:}response"))
    pastas = sorted(h.replace("/public.php/webdav/", "").rstrip("/") for h in hrefs if re.search(r"/\d{4}-\d{2}/$", h))
    if not pastas:
        raise RuntimeError("nenhuma pasta mensal encontrada no compartilhamento da Receita")
    return pastas[-1]


def _fids_anteriores(caminho) -> set:
    if not os.path.exists(caminho):
        return set()
    with gzip.open(caminho, "rt", encoding="utf-8") as f:
        return {r["fonte_id"] for r in json.load(f)}


CAMPOS_COMPARADOS = ("nome", "tipo", "culinaria", "endereco", "bairro", "cep", "lat", "lon")


def incremental(novos: list, caminho_anterior: str, encerrados: dict, mes: str):
    """Compara com a coleta anterior. Registros que sumiram da base ATIVA não são apagados: ficam com extra.ativo=False e,
    se a Receita informa, a situação (suspensa/inapta/baixada) e desde quando. O app não mostra registros inativos."""
    ant = []
    if os.path.exists(caminho_anterior):
        with gzip.open(caminho_anterior, "rt", encoding="utf-8") as f:
            ant = json.load(f)
    por_fid = {r["fonte_id"]: r for r in ant}
    st = {"novos": 0, "atualizados": 0, "inalterados": 0, "ausentes": 0, "encerrados": 0, "reativados": 0}
    vistos = set()
    out = []
    for r in novos:
        vistos.add(r["fonte_id"])
        a = por_fid.get(r["fonte_id"])
        if a is None:
            st["novos"] += 1
        elif any(a.get(c) != r.get(c) for c in CAMPOS_COMPARADOS):
            st["atualizados"] += 1
        else:
            st["inalterados"] += 1
        if a is not None and (a.get("extra") or {}).get("ativo") is False:
            st["reativados"] += 1
        out.append(r)
    itens = {}
    for fid, a in por_fid.items():
        if fid in vistos:
            continue
        st["ausentes"] += 1
        a = dict(a, extra=dict(a.get("extra") or {}))
        a["extra"]["ativo"] = False
        sit = encerrados.get(fid)
        a["extra"]["situacao_receita"] = sit["situacao"] if sit else "nao_encontrado_na_base_ativa"
        if sit:
            a["extra"]["situacao_desde"] = sit["desde"]
            st["encerrados"] += 1
        a["extra"].setdefault("inativo_desde_coleta", mes)
        itens[fid] = {"situacao": a["extra"]["situacao_receita"], "desde": a["extra"].get("situacao_desde", ""), "coleta": a["extra"]["inativo_desde_coleta"]}
        out.append(a)
    por_sit = {}
    for v in itens.values():
        por_sit[v["situacao"]] = por_sit.get(v["situacao"], 0) + 1
    return out, {"mes": mes, "resumo": st | {"por_situacao": por_sit}, "itens": itens}


def processar(est_zips, emp_zips, simples_zip, cnefe_zip, incluir_individuais=False):
    """Núcleo sem rede (testável): zips locais -> (registros, estatísticas). O CNPJ não sai desta função."""
    cands, sem_nome, contagem = {}, {}, {}
    for z in est_zips:
        cands.update(receita.filtrar_completo(z, receita.CNAE_TIPO, secundarios=False, funil=contagem, sem_nome=sem_nome)[0])
    exato, centro, perfil = _anexar_e_localizar(cands, sem_nome, emp_zips, simples_zip, cnefe_zip)
    regs, st = receita.montar_registros(cands, exato, centro, incluir_individuais)
    receita.validar_privacidade(regs)          # trava final: aborta se houver CNPJ/CPF/e-mail
    return regs, st | {"funil": receita.calcular_funil(cands, sem_nome, perfil, contagem)}


def _anexar_e_localizar(cands, sem_nome, emp_zips, simples_zip, cnefe_zip):
    """Natureza jurídica e MEI para os candidatos E para os sem nome (só para o funil); coordenadas do CNEFE e o perfil do endereço."""
    todos = {**cands, **sem_nome}            # mesmos objetos: anotar em `todos` anota nos dois
    for z in emp_zips:
        receita.anexar_natureza(z, todos)
    if simples_zip:
        receita.anexar_mei(simples_zip, todos)
    perfil_de = {(d["cep"], receita._num(d["numero"])) for d in sem_nome.values() if not receita.individual(d)} \
        | {(d["cep"], receita._num(d["numero"])) for d in cands.values() if receita.individual(d)}
    perfil = {}
    exato, centro = receita.indexar_cnefe(cnefe_zip, {d["cep"] for d in todos.values()}, perfil_de, perfil)
    return exato, centro, perfil


def texto_funil(fu: dict) -> str:
    """Funil em texto (só contagens, nenhum dado de empresa)."""
    return ("## Universo oficial e por que cada parte fica fora (só contagens)\n\n"
            f"Ativos em São Paulo com CNAE principal 5611 (restaurantes, lanchonetes e bares): **{fu['universo_5611']}**\n\n"
            f"- Sem nome fantasia: {fu['sem_nome']} (MEI ou empresário individual: {fu['sem_nome_mei_ou_individual']}; empresas: {fu['sem_nome_empresa']})\n"
            f"  - empresas sem nome com comércio de comida descrito pelo IBGE (CNEFE 2022) no mesmo endereço: {fu['potencial_sem_nome_empresa_com_comida_no_ibge']}\n"
            f"- Com nome fantasia: {fu['com_nome']} (MEI ou empresário individual, fora por privacidade: {fu['com_nome_mei_ou_individual']})\n"
            f"  - MEI/individual em endereço sem nenhum domicílio no CNEFE 2022 (só comercial): {fu['potencial_mei_endereco_so_comercial']}; "
            f"com domicílio no endereço: {fu['mei_com_domicilio_no_endereco']}; endereço não achado no CNEFE: {fu['mei_sem_endereco_no_ibge']}\n\n"
            "Os itens \"potencial\" são só medição: nenhum desses estabelecimentos entra na base sem decisão do responsável (LGPD).\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mes", help="pasta da Receita, ex.: 2026-10 (padrão: a mais recente)")
    ap.add_argument("--arquivos", default="0,1,2,3,4,5,6,7,8,9", help="números dos arquivos Estabelecimentos/Empresas (padrão: todos)")
    ap.add_argument("--incluir-individuais", action="store_true", help="NÃO recomendado: inclui MEI e empresário individual")
    ap.add_argument("--sem-secundario", action="store_true", help="só CNAE principal (comportamento antigo)")
    ap.add_argument("--sem-extras", action="store_true", help="só os CNAEs 5611 (sem padaria, sorveteria, comida de rua, marmitaria)")
    a = ap.parse_args()
    with bot("receita") as rep:
        _executar(a, rep)


def _executar(a, rep):
    rep.progresso(0, 0, atual="Procurando a pasta mais recente da Receita")
    mes = a.mes or ultima_pasta()
    nums = [n.strip() for n in a.arquivos.split(",") if n.strip()]
    passos, feitos = 2 * len(nums) + 3, 0   # estabelecimentos + empresas + simples + IBGE + montagem

    def passo(texto):
        nonlocal feitos
        feitos += 1
        rep.progresso(feitos, passos, atual=texto)   # só texto genérico: nenhum dado de empresa vai para o painel
    auth = (receita.TOKEN, "")
    print(f"Receita: pasta {mes}; arquivos {nums}")
    with tempfile.TemporaryDirectory() as tmp:
        def pegar(url, nome, auth=None):
            dest = os.path.join(tmp, nome)
            mb = receita.baixar(url, dest, auth) / 1e6
            print(f"  baixado {nome}: {mb:.0f} MB")
            return dest
        est, inativos, sem_nome, contagem = [], {}, {}, {}
        cnaes = receita.CNAE_TIPO if getattr(a, "sem_extras", False) else {**receita.CNAE_TIPO, **receita.CNAE_EXTRA}
        for n in nums:  # um por vez, apagando em seguida (disco do runner é limitado)
            rep.progresso(feitos, passos, atual=f"Baixando e filtrando Estabelecimentos{n}", etapa="Estabelecimentos")
            z = pegar(f"{receita.RECEITA}/{mes}/Estabelecimentos{n}.zip", f"est{n}.zip", auth)
            at, ina = receita.filtrar_completo(z, cnaes, secundarios=not getattr(a, "sem_secundario", False), funil=contagem, sem_nome=sem_nome)
            est.append(at)
            inativos.update(ina)
            os.remove(z)
            print(f"  Estabelecimentos{n}: {len(est[-1])} bares/restaurantes ativos em SP com nome fantasia")
            rep.contar(candidatos=len(est[-1]))
            passo(f"Estabelecimentos{n} concluído")
        cands = {}
        for e in est:
            cands.update(e)
        print(f"candidatos: {len(cands)}")
        todos = {**cands, **sem_nome}        # os sem nome só entram no funil (contagens), nunca na base
        for n in nums:
            rep.progresso(feitos, passos, atual=f"Natureza jurídica (Empresas{n})", etapa="Empresas")
            z = pegar(f"{receita.RECEITA}/{mes}/Empresas{n}.zip", f"emp{n}.zip", auth)
            receita.anexar_natureza(z, todos)
            os.remove(z)
            passo(f"Empresas{n} concluído")
        rep.progresso(feitos, passos, atual="Separando MEIs (Simples Nacional)", etapa="Simples")
        z = pegar(f"{receita.RECEITA}/{mes}/Simples.zip", "simples.zip", auth)
        receita.anexar_mei(z, todos)
        os.remove(z)
        passo("Simples concluído")
        rep.progresso(feitos, passos, atual="Coordenadas do IBGE (CNEFE)", etapa="IBGE")
        z = pegar(receita.CNEFE_SP, "cnefe.zip")
        exato, centro, perfil = _anexar_e_localizar(cands, sem_nome, [], None, z)
        os.remove(z)
        passo("Coordenadas do IBGE concluídas")
        regs, st = receita.montar_registros(cands, exato, centro, a.incluir_individuais)
        fu = receita.calcular_funil(cands, sem_nome, perfil, contagem)
        sem_nome.clear()
    regs, inc = incremental(regs, "data/lugares_receita.json.gz", receita.situacoes_de_encerrados(inativos, _fids_anteriores("data/lugares_receita.json.gz")), mes)
    receita.validar_privacidade(regs)
    with gzip.open("data/lugares_receita.json.gz", "wt", encoding="utf-8") as f:
        json.dump(regs, f, ensure_ascii=False, separators=(",", ":"))
    from omnidata import arquivos
    arquivos.gravar("data", "receita_situacao.json.gz", inc, gz=True)
    resumo = (f"# Resumo da coleta Receita + IBGE\n\nGerado em {datetime.now(timezone.utc):%Y-%m-%d %H:%M} (UTC), pasta da Receita **{mes}**.\n\n"
              f"- Estabelecimentos candidatos (bar/restaurante/lanchonete ativos em São Paulo, com nome fantasia): {st['candidatos']}\n"
              f"- {'Incluídos MEI/individuais (modo de teste)' if a.incluir_individuais else SEM_INDIVIDUAIS_AVISO} Excluídos: {st['individuais_excluidos']}\n"
              f"- Sem coordenada (descartados): {st['sem_coordenada']}\n- Descartados pela trava de privacidade (nome/endereço com '@', documento etc.): {st['descartados_privacidade']}\n- Coordenada exata (CEP + número): {st['coord_exata']}\n"
              f"- Coordenada aproximada (centro do CEP): {st['coord_aproximada']}\n- **Registros gravados: {len(regs)}**\n\n"
              f"- Incremental: {inc['resumo']['novos']} novos, {inc['resumo']['atualizados']} atualizados, {inc['resumo']['inalterados']} inalterados, "
              f"{inc['resumo']['ausentes']} ausentes da base ativa (mantidos e marcados, nunca apagados); encerrados na Receita: {inc['resumo']['encerrados']}\n"
              f"- Vindos de CNAE secundário: {sum(1 for r in regs if (r.get('extra') or {}).get('cnae_origem') == 'secundario')}\n\n"
              "Não são gravados: CNPJ, razão social, telefone, e-mail, sócios. A trava de privacidade passou.\n\n" + texto_funil(fu))
    open("data/receita_resumo.md", "w", encoding="utf-8").write(resumo)
    print(resumo)
    rep.contar(novos=len(regs))
    rep.total_no_sistema(lugares_receita=len(regs), coordenada_exata=st["coord_exata"], coordenada_aproximada=st["coord_aproximada"],
                         universo_receita_5611=fu["universo_5611"])
    from omnidata import arquivos as _arq
    _arq.gravar("data", "receita_funil.json", {"mes": mes, "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "funil": fu})


if __name__ == "__main__":
    main()
