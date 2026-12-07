#!/usr/bin/env python3
"""Amplia a base com bares e restaurantes da Receita Federal (CNPJ) + IBGE (CNEFE e Censo 2022), na capital e no estado de SP.
PRIVACIDADE: o CNPJ nunca é gravado (veja app/sources/receita.py e app/sources/ampliacao.py).
Saídas: data/lugares_receita.json.gz e data/lugares_ibge.json.gz (capital, carregados no banco e no app),
        data/estado/lugares_receita.json.gz e data/estado/lugares_ibge.json.gz (demais municípios), data/estado/resumo.json,
        data/receita_funil.json e data/receita_resumo.md (só contagens).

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
from app.sources import ampliacao, receita
from bots.status import bot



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


def processar(est_zips, emp_zips, simples_zip, cnefe_zip, municipios_zip=None, ibge_municipios=None, osm=None, cnaes=None, secundarios=True):
    """Núcleo sem rede (testável): zips locais -> registros da capital e do estado, Receita e IBGE, e as contagens.
    Regras de inclusão em app/sources/ampliacao.py. O CNPJ não sai desta função."""
    cont, com_nome, sem_nome, inativos = {}, {}, {}, {}
    for z in est_zips:
        a, b, c = ampliacao.filtrar_estado(z, cnaes, secundarios, cont)
        com_nome.update(a); sem_nome.update(b); inativos.update(c)
    todos = {**com_nome, **sem_nome}          # mesmos objetos: anotar em `todos` anota nos dois
    for z in emp_zips:
        receita.anexar_natureza(z, todos)
    if simples_zip:
        receita.anexar_mei(simples_zip, todos)
    return _montar(com_nome, sem_nome, inativos, cnefe_zip, municipios_zip, ibge_municipios, osm, cont)


def _montar(com_nome, sem_nome, inativos, cnefe_zip, municipios_zip, ibge_municipios, osm, cont):
    todos = {**com_nome, **sem_nome}
    comidas = ampliacao.comidas_do_cnefe(cnefe_zip, cont)
    chaves_receita = {(d["cep"], receita._num(d["numero"])) for d in todos.values()}
    exato, centro, perfil = ampliacao.perfil_do_cnefe(cnefe_zip, chaves_receita | set(comidas), {d["cep"] for d in todos.values()} | {k[0] for k in comidas})
    muns, nomes_ibge = ampliacao.nomes_municipios(ampliacao.municipios_rfb(municipios_zip), ibge_municipios or [])
    rec, st = ampliacao.montar_receita(com_nome, sem_nome, exato, centro, perfil, muns)
    ibge, st_ib = ampliacao.montar_ibge(comidas, perfil, chaves_receita, nomes_ibge, osm)
    for e in ("capital", "estado"):
        receita.validar_privacidade(rec[e] + ibge[e])      # trava final: aborta se houver CNPJ/CPF/e-mail
        st[e] |= st_ib[e] | (cont.get(e) or {})
    return {"receita": rec, "ibge": ibge, "inativos": inativos}, st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mes", help="pasta da Receita, ex.: 2026-10 (padrão: a mais recente)")
    ap.add_argument("--arquivos", default="0,1,2,3,4,5,6,7,8,9", help="números dos arquivos Estabelecimentos/Empresas (padrão: todos)")
    ap.add_argument("--sem-secundario", action="store_true", help="só CNAE principal (comportamento antigo)")
    ap.add_argument("--sem-extras", action="store_true", help="só os CNAEs 5611 (sem padaria, sorveteria, comida de rua, marmitaria)")
    a = ap.parse_args()
    with bot("receita") as rep:
        _executar(a, rep)


def _executar(a, rep):
    rep.progresso(0, 0, atual="Procurando a pasta mais recente da Receita")
    mes = a.mes or ultima_pasta()
    nums = [n.strip() for n in a.arquivos.split(",") if n.strip()]
    passos, feitos = 2 * len(nums) + 4, 0   # estabelecimentos + empresas + simples + municípios + IBGE + montagem

    def passo(texto):
        nonlocal feitos
        feitos += 1
        rep.progresso(feitos, passos, atual=texto)   # só texto genérico: nenhum dado de empresa vai para o painel
    auth = (receita.TOKEN, "")
    print(f"Receita: pasta {mes}; arquivos {nums}; escopo: estado de SP")
    cnaes = receita.CNAE_TIPO if getattr(a, "sem_extras", False) else ampliacao.TODOS_CNAES
    with tempfile.TemporaryDirectory() as tmp:
        def pegar(url, nome, auth=None):
            dest = os.path.join(tmp, nome)
            mb = receita.baixar(url, dest, auth) / 1e6
            print(f"  baixado {nome}: {mb:.0f} MB")
            return dest
        cont, com_nome, sem_nome, inativos = {}, {}, {}, {}
        for n in nums:  # um por vez, apagando em seguida (disco do runner é limitado)
            rep.progresso(feitos, passos, atual=f"Baixando e filtrando Estabelecimentos{n}", etapa="Estabelecimentos")
            z = pegar(f"{receita.RECEITA}/{mes}/Estabelecimentos{n}.zip", f"est{n}.zip", auth)
            x, y, w = ampliacao.filtrar_estado(z, cnaes, not getattr(a, "sem_secundario", False), cont)
            com_nome.update(x); sem_nome.update(y); inativos.update(w)
            os.remove(z)
            print(f"  Estabelecimentos{n}: {len(x)} com nome fantasia, {len(y)} sem nome (estado de SP, ativos)")
            rep.contar(candidatos=len(x) + len(y))
            passo(f"Estabelecimentos{n} concluído")
        todos = {**com_nome, **sem_nome}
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
        rep.progresso(feitos, passos, atual="Nomes dos municípios (Receita e IBGE)", etapa="Municípios")
        try:
            mun_zip = pegar(f"{receita.RECEITA}/{mes}/Municipios.zip", "municipios.zip", auth)
        except Exception as exc:   # noqa: BLE001  (sem a tabela, os registros saem sem o nome do município; a coleta continua)
            print(f"  aviso: tabela de municípios da Receita indisponível ({type(exc).__name__})")
            mun_zip = None
        ibge_muns = municipios_ibge()
        passo("Municípios concluídos")
        rep.progresso(feitos, passos, atual="IBGE (CNEFE): coordenadas, perfil do endereço e Censo 2022", etapa="IBGE")
        z = pegar(receita.CNEFE_SP, "cnefe.zip")
        osm = [l for l in (json.load(open("data/lugares.json", encoding="utf-8")) if os.path.exists("data/lugares.json") else []) if l.get("fonte") == "osm"]
        saida, st = _montar(com_nome, sem_nome, inativos, z, mun_zip, ibge_muns, osm, cont)
        os.remove(z)
        passo("IBGE concluído")
    gravar_saidas(saida, st, mes)
    ativos = lambda e: sum(1 for r in saida["receita"][e] if (r.get("extra") or {}).get("ativo") is not False)
    rep.contar(novos=sum(st[e].get("empresa_com_nome", 0) + st[e].get("mei_endereco_comercial", 0) + st[e].get("empresa_sem_nome", 0)
                         + len(saida["ibge"][e]) for e in ("capital", "estado")))
    rep.total_no_sistema(lugares_receita=ativos("capital"), censo_ibge_capital=len(saida["ibge"]["capital"]),
                         lugares_estado_fora_da_capital=ativos("estado") + len(saida["ibge"]["estado"]),
                         universo_receita_5611_capital=st["capital"].get("ativos_5611", 0), universo_receita_5611_estado=st["estado"].get("ativos_5611", 0),
                         coordenada_exata=st["capital"]["coord_exata"], coordenada_aproximada=st["capital"]["coord_aproximada"])


def municipios_ibge(cliente=None) -> list[dict]:
    """Nomes oficiais (com acento) dos municípios de SP, pela API pública do IBGE (sem chave). Falha não derruba a coleta."""
    try:
        cliente = cliente or httpx.Client(timeout=60, headers={"User-Agent": "TurizBot/1.0 (+https://github.com/felponesx/Turiz)"})
        r = cliente.get(ampliacao.IBGE_MUNICIPIOS_SP)
        r.raise_for_status()
        return [{"id": m["id"], "nome": m["nome"]} for m in r.json()]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        print(f"  aviso: nomes dos municípios do IBGE indisponíveis ({type(exc).__name__}); usando os da Receita")
        return []


ARQ = {("receita", "capital"): "data/lugares_receita.json.gz", ("ibge", "capital"): "data/lugares_ibge.json.gz",
       ("receita", "estado"): "data/estado/lugares_receita.json.gz", ("ibge", "estado"): "data/estado/lugares_ibge.json.gz"}


def gravar_saidas(saida: dict, st: dict, mes: str, raiz: str = "."):
    """Grava os quatro arquivos (Receita/IBGE x capital/estado). Receita é incremental (quem sumiu fica marcado, nunca apagado)."""
    from omnidata import arquivos
    caminho = lambda k: os.path.join(raiz, ARQ[k])
    os.makedirs(os.path.join(raiz, "data", "estado"), exist_ok=True)
    incs = {}
    for e in ("capital", "estado"):
        ant = caminho(("receita", e))
        regs, incs[e] = incremental(saida["receita"][e], ant, {f: saida["inativos"][f] for f in _fids_anteriores(ant) if f in saida["inativos"]}, mes)
        saida["receita"][e] = regs
        for fonte in ("receita", "ibge"):
            receita.validar_privacidade(saida[fonte][e])
            with gzip.open(caminho((fonte, e)), "wt", encoding="utf-8") as f:
                json.dump(saida[fonte][e], f, ensure_ascii=False, separators=(",", ":"))
    arquivos.gravar(os.path.join(raiz, "data"), "receita_situacao.json.gz", incs["capital"], gz=True)
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    por_mun = ampliacao.resumo_por_municipio(saida["receita"]["capital"], saida["ibge"]["capital"], saida["receita"]["estado"], saida["ibge"]["estado"])
    with open(os.path.join(raiz, "data", "estado", "resumo.json"), "w", encoding="utf-8") as f:
        json.dump({"mes": mes, "gerado_em": agora, "municipios": len(por_mun), "total": sum(m["total"] for m in por_mun.values()),
                   "por_municipio": por_mun}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(raiz, "data", "receita_funil.json"), "w", encoding="utf-8") as f:
        json.dump({"mes": mes, "gerado_em": agora, "contagens": st, "incremental": {e: incs[e]["resumo"] for e in incs}}, f, ensure_ascii=False, indent=1)
    texto = texto_resumo(st, saida, incs, mes)
    with open(os.path.join(raiz, "data", "receita_resumo.md"), "w", encoding="utf-8") as f:
        f.write(texto)
    print(texto)


def texto_resumo(st: dict, saida: dict, incs: dict, mes: str) -> str:
    """Resumo em texto (só contagens, nenhum dado de empresa)."""
    linhas = [f"# Resumo da coleta Receita + IBGE\n\nGerado em {datetime.now(timezone.utc):%Y-%m-%d %H:%M} (UTC), pasta da Receita **{mes}**. "
              "Escopo: capital e estado de São Paulo. Regras de inclusão: `app/sources/ampliacao.py` (aprovadas em 07/12/2026).\n"]
    ativos = lambda e: sum(1 for r in saida["receita"][e] if (r.get("extra") or {}).get("ativo") is not False) + len(saida["ibge"][e])
    linhas.append(f"**Registros gravados: {ativos('capital') + ativos('estado')}** (capital {ativos('capital')}; demais municípios {ativos('estado')}; "
                  "só os ativos: inativos ficam guardados e marcados)\n")
    for e, rot in (("capital", "Capital (São Paulo)"), ("estado", "Demais municípios do estado")):
        s = st[e]
        listados = len(saida["receita"][e]) + len(saida["ibge"][e])
        ativos = [r for r in saida["receita"][e] if (r.get("extra") or {}).get("ativo") is not False]
        linhas.append(f"## {rot}\n\n**Listados: {len([r for r in ativos]) + len(saida['ibge'][e])}** "
                      f"(Receita ativos: {len(ativos)}; IBGE Censo 2022: {len(saida['ibge'][e])}; arquivos com {listados} registros, inativos incluídos)\n\n"
                      f"- Universo da Receita (ativos, CNAE principal): 5611 restaurantes/lanchonetes/bares {s.get('ativos_5611', 0)} "
                      f"(sem nome fantasia: {s.get('ativos_5611_sem_nome', 0)}); outros CNAEs de alimentação {s.get('ativos_outros_cnaes', 0)} "
                      f"(sem nome: {s.get('ativos_outros_cnaes_sem_nome', 0)})\n"
                      f"- Entraram: empresa com nome {s['empresa_com_nome']}; MEI em endereço comercial {s['mei_endereco_comercial']}; "
                      f"empresa sem nome fantasia {s['empresa_sem_nome']} (com nome descrito pelo IBGE: {s['empresa_sem_nome_com_nome_do_ibge']})\n"
                      f"- Ficaram de fora (só contados): MEI sem nome fantasia {s['mei_sem_nome']}; MEI com moradia no endereço {s['mei_com_moradia_no_endereco']}; "
                      f"MEI cujo endereço o IBGE não registra como estabelecimento {s['mei_endereco_nao_achado_no_ibge']}; sem nome em endereço residencial {s['sem_nome_endereco_residencial']}; "
                      f"sem nome e sem natureza jurídica conhecida {s['sem_nome_natureza_desconhecida']}; "
                      f"sem coordenada {s['sem_coordenada']}; trava de privacidade {s['descartados_privacidade']}; repetidos no mesmo endereço {s['repetidos']}\n"
                      f"- Coordenada exata (CEP + número): {s['coord_exata']}; aproximada (centro do CEP): {s['coord_aproximada']}\n"
                      f"- IBGE Censo 2022: comércio de comida descrito {s.get('ibge_comida_descrita', 0)}; listados {s['ibge_listados']} "
                      f"(nome só genérico, como \"Bar\": {s['ibge_nome_generico']}); já representados pela Receita no mesmo endereço {s['ibge_ja_na_receita']}; "
                      f"endereço com moradia {s['ibge_endereco_com_moradia']}; já no OSM {s['ibge_ja_no_osm']}\n"
                      f"- Incremental da Receita: {incs[e]['resumo']['novos']} novos, {incs[e]['resumo']['atualizados']} atualizados, "
                      f"{incs[e]['resumo']['ausentes']} ausentes da base ativa (mantidos e marcados, nunca apagados)\n")
    linhas.append("Não são gravados: CNPJ, razão social, telefone, e-mail, sócios. MEI sem nome fantasia e MEI com moradia no endereço nunca são listados. "
                  "A trava de privacidade passou.\n")
    return "\n".join(linhas)


if __name__ == "__main__":
    main()
