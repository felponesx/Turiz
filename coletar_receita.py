#!/usr/bin/env python3
"""Amplia a base com estabelecimentos de alimentação e bebida da Receita Federal (CNPJ) + coordenadas do IBGE (CNEFE).

Municípios, CNAEs, tamanho do lote e downloads em paralelo vêm de `cobertura_config.yml` (blocos municipios_ibge, cnaes_alvo e lotes;
veja app/escala.py). Sem esses blocos o comportamento é o antigo: só a capital e os CNAEs 5611xxx, tudo de uma vez.

PRIVACIDADE: o CNPJ nunca é gravado (veja app/sources/receita.py). Saída: data/lugares_receita.json.gz, data/receita_resumo.md e
data/receita_cursor.json (só o mês, os números dos arquivos já lidos e contagens: nada de empresa).

LOTES: cada execução lê arquivos Estabelecimentos até juntar `receita_por_execucao` candidatos e guarda onde parou; a próxima continua.
Quando os 10 arquivos do mês terminam, o ciclo fecha e os registros que a Receita não mostrou mais saem da base. Enquanto o ciclo
não fecha, nada encolhe.

Ex.: python coletar_receita.py                            # continua o ciclo do mês mais recente (lote da configuração)
     python coletar_receita.py --lote 0                   # sem lote: todos os arquivos de uma vez (como antes)
     python coletar_receita.py --arquivos 1 --mes 2026-10 # só o Estabelecimentos1 (teste rápido)"""
import argparse
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timezone
import httpx
from app import escala
from app.sources import receita, receita_lote
from bots.status import bot

SEM_INDIVIDUAIS_AVISO = "MEIs e empresários individuais excluídos (privacidade)."
SAIDA = "data/lugares_receita.json.gz"
CURSOR = "data/receita_cursor.json"
RESUMO = "data/receita_resumo.md"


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


def processar(est_zips, emp_zips, simples_zip, cnefe_zip, incluir_individuais=False, municipios=None, cnaes=None, exigir_natureza=False):
    """Núcleo sem rede (testável): zips locais -> (registros, estatísticas). O CNPJ não sai desta função.
    `municipios` = {codigo_da_receita: (ibge, nome)}; sem ele, só São Paulo (comportamento antigo)."""
    rfb = list(municipios) if municipios else None
    ibge = sorted({m[0] for m in municipios.values()}) if municipios else None
    cands = {}
    for z in est_zips:
        cands.update(receita.filtrar_estabelecimentos(z, rfb, cnaes))
    for z in emp_zips:
        receita.anexar_natureza(z, cands)
    if simples_zip:
        receita.anexar_mei(simples_zip, cands)
    ceps = {d["cep"] for d in cands.values()}
    exato, centro = receita.indexar_cnefe(cnefe_zip, ceps, ibge)
    regs, st = receita.montar_registros(cands, exato, centro, incluir_individuais, municipios, exigir_natureza)
    receita.validar_privacidade(regs)          # trava final: aborta se houver CNPJ/CPF/e-mail
    return regs, st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mes", help="pasta da Receita, ex.: 2026-10 (padrão: a mais recente)")
    ap.add_argument("--arquivos", default="0,1,2,3,4,5,6,7,8,9", help="números dos arquivos Estabelecimentos permitidos nesta execução (padrão: todos). Empresas é sempre lido por inteiro")
    ap.add_argument("--lote", type=int, default=None, help="candidatos por execução (padrão: lotes.receita_por_execucao da configuração; 0 = sem lote)")
    ap.add_argument("--reiniciar", action="store_true", help="recomeça o ciclo do mês (ignora o cursor)")
    ap.add_argument("--incluir-individuais", action="store_true", help="NÃO recomendado: inclui MEI e empresário individual")
    a = ap.parse_args()
    with bot("receita") as rep:
        _executar(a, rep)


def _arquivos(texto: str) -> list[int]:
    nums = [n.strip() for n in texto.split(",") if n.strip()]
    if not nums or any(not n.isdigit() or int(n) not in receita_lote.ARQUIVOS for n in nums):
        raise SystemExit(f"--arquivos inválido: use números de 0 a 9 separados por vírgula (veio {texto!r})")
    return [int(n) for n in nums]


def _executar(a, rep):
    cfg = escala.carregar()
    lote = cfg.receita_por_execucao if a.lote is None else (a.lote or None)
    criterios = receita_lote.hash_criterios(cfg.codigos_ibge, cfg.cnaes, a.incluir_individuais)
    faltam_cnae = set(cfg.cnaes) - set(receita.CNAE_TIPO)
    if faltam_cnae:
        raise SystemExit(f"CNAE(s) de `cnaes_alvo` sem classificação em app/sources/receita.py (CNAE_TIPO): {sorted(faltam_cnae)}")
    rep.progresso(0, 0, atual="Procurando a pasta mais recente da Receita")
    mes = a.mes or ultima_pasta()
    cursor = receita_lote.iniciar_ou_continuar(receita_lote.ler_cursor(CURSOR), mes, criterios, a.reiniciar)
    fila = receita_lote.pendentes(cursor, _arquivos(a.arquivos))
    if cursor.get("completo") or not fila:
        msg = f"O ciclo de {mes} já está completo." if cursor.get("completo") else f"Nenhum dos arquivos pedidos está pendente em {mes}."
        print(msg + " Nada a fazer (use --reiniciar para recomeçar).")
        rep.aviso(msg + " Nada a fazer nesta execução.")
        return
    print(f"Receita: pasta {mes}; municípios: {len(cfg.municipios)}; CNAEs: {len(cfg.cnaes)}; lote: {lote or 'sem limite'}; "
          f"ciclo: {len(cursor['concluidos'])}/{len(receita_lote.ARQUIVOS)} arquivos lidos; pendentes agora: {fila}")
    passos, feitos = 1 + len(fila) + len(receita_lote.ARQUIVOS) + 3, 0   # municípios + estabelecimentos + empresas + simples + IBGE + montagem

    def passo(texto):
        nonlocal feitos
        feitos += 1
        rep.progresso(feitos, passos, atual=texto)   # só texto genérico: nenhum dado de empresa vai para o painel
    auth = (receita.TOKEN, "")
    with tempfile.TemporaryDirectory() as tmp:
        def pegar(url, nome, auth_=None, parar=None):
            dest = os.path.join(tmp, nome)
            mb = receita.baixar(url, dest, auth_, parar=parar) / 1e6
            print(f"  baixado {nome}: {mb:.0f} MB")
            return dest

        rep.progresso(feitos, passos, atual="Códigos dos municípios (Receita)", etapa="Municípios")
        z = pegar(f"{receita.RECEITA}/{mes}/Municipios.zip", "municipios.zip", auth)
        municipios = receita.resolver_municipios(receita.ler_tabela_zip(z), cfg.municipios)
        os.remove(z)
        rfb = sorted(municipios)
        print(f"  municípios resolvidos na Receita: {len(rfb)} códigos para {len(cfg.municipios)} municípios")
        passo("Municípios resolvidos")

        cands, lido = {}, []

        def baixar_est(n, parar):
            return pegar(f"{receita.RECEITA}/{mes}/Estabelecimentos{n}.zip", f"est{n}.zip", auth, parar)

        def tratar_est(n, caminho):
            nonlocal cursor
            rep.progresso(feitos, passos, atual=f"Filtrando Estabelecimentos{n}", etapa="Estabelecimentos")
            achados = receita.filtrar_estabelecimentos(caminho, rfb, cfg.cnaes)
            cands.update(achados)
            lido.append(n)
            cursor = receita_lote.marcar_concluido(cursor, n, len(achados))
            print(f"  Estabelecimentos{n}: {len(achados)} estabelecimentos ativos nos municípios e CNAEs da configuração")
            rep.contar(candidatos=len(achados))
            passo(f"Estabelecimentos{n} concluído")
            return receita_lote.lote_cheio(len(cands), lote) and len(lido) < len(fila)

        janela_est = min(cfg.concorrencia_http, receita_lote.JANELA_ESTABELECIMENTOS_MAX)
        receita_lote.baixar_em_janela([(n, n) for n in fila], janela_est, baixar_est, tratar_est)
        if len(lido) < len(fila):
            rep.aviso(f"Lote de {lote} candidatos atingido após {len(lido)} arquivo(s); os outros ficam para a próxima execução")
        print(f"candidatos neste lote: {len(cands)} (arquivos lidos agora: {lido})")

        exigir_natureza = not a.incluir_individuais
        if cands:
            def baixar_emp(n, parar):
                return pegar(f"{receita.RECEITA}/{mes}/Empresas{n}.zip", f"emp{n}.zip", auth, parar)

            def tratar_emp(n, caminho):
                rep.progresso(feitos, passos, atual=f"Natureza jurídica (Empresas{n})", etapa="Empresas")
                receita.anexar_natureza(caminho, cands)
                passo(f"Empresas{n} concluído")
            # SEMPRE todos os 10 arquivos de Empresas: o estabelecimento de um arquivo pode ter a empresa em qualquer outro
            receita_lote.baixar_em_janela([(n, n) for n in receita_lote.ARQUIVOS], min(cfg.concorrencia_http, receita_lote.JANELA_EMPRESAS_MAX), baixar_emp, tratar_emp)
            rep.progresso(feitos, passos, atual="Separando MEIs (Simples Nacional)", etapa="Simples")
            z = pegar(f"{receita.RECEITA}/{mes}/Simples.zip", "simples.zip", auth)
            receita.anexar_mei(z, cands)
            os.remove(z)
            passo("Simples concluído")
            rep.progresso(feitos, passos, atual="Coordenadas do IBGE (CNEFE)", etapa="IBGE")
            z = pegar(receita.CNEFE_SP, "cnefe.zip")
            exato, centro = receita.indexar_cnefe(z, {d["cep"] for d in cands.values()}, cfg.codigos_ibge)
            os.remove(z)
            passo("Coordenadas do IBGE concluídas")
            regs, st = receita.montar_registros(cands, exato, centro, a.incluir_individuais, municipios, exigir_natureza)
        else:
            regs, st = [], receita.montar_registros({}, {}, {}, a.incluir_individuais, municipios, exigir_natureza)[1]
    for r in regs:
        r["extra"]["mes_ref"] = mes                # mês da Receita que originou o registro (serve para limpar o que sumiu ao fechar o ciclo)
    receita.validar_privacidade(regs)
    saida, mescla = receita_lote.mesclar_saida(receita_lote.ler_saida(SAIDA), regs, mes, cursor["completo"])
    receita_lote.gravar_saida(SAIDA, saida)
    cursor = {**cursor, "atualizado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "registros": len(saida)}
    receita_lote.gravar_cursor(CURSOR, cursor)
    resumo = _resumo(mes, cfg, cursor, lido, st, mescla, saida, lote, a.incluir_individuais)
    open(RESUMO, "w", encoding="utf-8").write(resumo)
    print(resumo)
    rep.contar(novos=mescla["novos"])
    rep.total_no_sistema(lugares_receita=len(saida), coordenada_exata=st["coord_exata"], coordenada_aproximada=st["coord_aproximada"])


def _resumo(mes, cfg, cursor, lido, st, mescla, saida, lote, incluir_individuais):
    por_mun = Counter((r.get("extra") or {}).get("municipio_ibge") or "3550308" for r in saida)   # registros antigos, sem município gravado, são da capital
    linhas_mun = "\n".join(f"  - {m.nome}: {por_mun.get(m.ibge, 0)}" for m in cfg.municipios)
    mil = lambda n: f"{n:,}".replace(",", ".")
    meta = ""
    if cfg.meta_minima:
        meta = (f"- **Meta mínima {mil(cfg.meta_minima)}: {mil(len(saida))} registros gravados ({100 * len(saida) / cfg.meta_minima:.0f}%)**"
                + (f"; meta alvo {mil(cfg.meta_alvo)}" if cfg.meta_alvo else "")
                + ". O número é o que a Receita entregou depois dos filtros de privacidade, nunca completado à mão.\n")
    return (f"# Resumo da coleta Receita + IBGE\n\nGerado em {datetime.now(timezone.utc):%Y-%m-%d %H:%M} (UTC), pasta da Receita **{mes}**.\n\n"
            f"- Ciclo do mês: {len(cursor['concluidos'])} de {len(receita_lote.ARQUIVOS)} arquivos lidos"
            + (" (**ciclo completo**: registros que sumiram da Receita foram removidos: " + str(mescla["removidos"]) + ")" if cursor["completo"] else " (os registros anteriores continuam valendo até completar)")
            + f". Neste lote: arquivos {lido}, limite {lote or 'sem limite'} candidatos.\n"
            f"- Estabelecimentos candidatos neste lote ({len(cfg.cnaes)} CNAEs, {len(cfg.municipios)} municípios, ativos, com nome fantasia): {st['candidatos']}\n"
            f"- {'Incluídos MEI/individuais (modo de teste)' if incluir_individuais else SEM_INDIVIDUAIS_AVISO} Excluídos: {st['individuais_excluidos']}\n"
            f"- Sem natureza jurídica conhecida (descartados por segurança): {st['sem_natureza']}\n"
            f"- CNAE guarda-chuva sem nome de bar/balada/adega (descartados): {st['cnae_generico_descartado']}\n"
            f"- Sem coordenada (descartados): {st['sem_coordenada']}\n- Descartados pela trava de privacidade (nome/endereço com '@', documento etc.): {st['descartados_privacidade']}\n- Coordenada exata (CEP + número): {st['coord_exata']}\n"
            f"- Coordenada aproximada (centro do CEP): {st['coord_aproximada']}\n- Registros do lote: {mescla['novos'] + mescla['atualizados']} (novos {mescla['novos']}, atualizados {mescla['atualizados']})\n"
            f"- **Registros gravados no total: {len(saida)}**\n{meta}"
            f"- Por município (total gravado):\n{linhas_mun}\n\n"
            "Não são gravados: CNPJ, razão social, telefone, e-mail, sócios. A trava de privacidade passou.\n")


if __name__ == "__main__":
    main()
