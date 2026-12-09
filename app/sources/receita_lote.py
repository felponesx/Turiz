"""Lotes da coleta da Receita: o ciclo mensal pode levar várias execuções e nada se perde entre elas.

PRIVACIDADE: o que passa de uma execução para outra (`data/receita_cursor.json`) é só o mês da Receita, os NÚMEROS dos arquivos
já lidos (0 a 9), um resumo (hash) dos critérios e contagens. Nenhum dado de empresa, nenhum CNPJ.

Ciclo: ao aparecer um mês novo (ou mudar município/CNAE/regra de MEI) o cursor recomeça. Cada execução lê arquivos
Estabelecimentos até juntar `lote` candidatos (um arquivo é indivisível: o lote pode passar um pouco do número). Os registros
novos substituem os antigos de mesmo `fonte_id`; os de meses anteriores continuam valendo até o ciclo completar, então a base
nunca encolhe no meio do caminho. Só ao completar (todos os 10 arquivos) saem os que a Receita não mostrou mais neste mês.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor

ARQUIVOS = tuple(range(10))          # Estabelecimentos0..9 e Empresas0..9 (a Receita divide a base em 10 partes)
JANELA_ESTABELECIMENTOS_MAX = 2      # cada Estabelecimentos tem ~2,3 GB: o disco do runner não comporta mais que 2 ao mesmo tempo
JANELA_EMPRESAS_MAX = 6              # cada Empresas tem ~0,6 GB


def hash_criterios(codigos_ibge, cnaes, incluir_individuais: bool = False) -> str:
    """Se isto mudar no meio de um ciclo, os registros já coletados seguiram outro critério: o ciclo recomeça."""
    base = {"m": sorted(codigos_ibge), "c": sorted(cnaes), "i": bool(incluir_individuais)}
    return hashlib.sha1(json.dumps(base, sort_keys=True).encode(), usedforsecurity=False).hexdigest()[:12]


def ler_cursor(caminho: str) -> dict | None:
    try:
        with open(caminho, encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        return None
    ok = isinstance(c, dict) and isinstance(c.get("mes"), str) and isinstance(c.get("concluidos"), list)
    return c if ok else None


def gravar_cursor(caminho: str, cursor: dict) -> None:
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cursor, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, caminho)


def iniciar_ou_continuar(cursor: dict | None, mes: str, criterios: str, reiniciar: bool = False) -> dict:
    """Cursor da execução: continua o ciclo se é o mesmo mês e os mesmos critérios; senão começa um ciclo novo."""
    if cursor and not reiniciar and cursor.get("mes") == mes and cursor.get("criterios") == criterios:
        return {**cursor, "concluidos": sorted({int(n) for n in cursor["concluidos"]})}
    return {"mes": mes, "criterios": criterios, "concluidos": [], "completo": False, "candidatos": 0}


def pendentes(cursor: dict, permitidos) -> list[int]:
    """Arquivos ainda não lidos neste ciclo, na ordem pedida e só entre os permitidos nesta execução."""
    feitos = set(cursor["concluidos"])
    return [n for n in permitidos if n in ARQUIVOS and n not in feitos]


def marcar_concluido(cursor: dict, numero: int, candidatos: int) -> dict:
    feitos = sorted(set(cursor["concluidos"]) | {numero})
    return {**cursor, "concluidos": feitos, "candidatos": cursor.get("candidatos", 0) + candidatos, "completo": set(ARQUIVOS) <= set(feitos)}


def lote_cheio(candidatos_no_lote: int, lote: int | None) -> bool:
    """True quando já deu o tamanho do lote (lote None ou 0 = sem limite: lê todos os arquivos pendentes)."""
    return bool(lote) and candidatos_no_lote >= lote


def mesclar_saida(existentes: list[dict], novos: list[dict], mes: str, ciclo_completo: bool):
    """Junta os registros novos aos que já existem (mesmo `fonte_id` = atualiza). Ao completar o ciclo, remove os que não foram
    vistos no mês (`extra.mes_ref` diferente), porque a Receita não os mostra mais (fechou, virou MEI...).
    Retorna (lista ordenada por fonte_id, {"novos", "atualizados", "removidos"})."""
    por_id = {r["fonte_id"]: r for r in existentes}
    st = {"novos": 0, "atualizados": 0, "removidos": 0}
    for r in novos:
        st["atualizados" if r["fonte_id"] in por_id else "novos"] += 1
        por_id[r["fonte_id"]] = r
    if ciclo_completo:
        velhos = [i for i, r in por_id.items() if (r.get("extra") or {}).get("mes_ref") != mes]
        st["removidos"] = len(velhos)
        for i in velhos:
            del por_id[i]
    return sorted(por_id.values(), key=lambda r: r["fonte_id"]), st


def ler_saida(caminho: str) -> list[dict]:
    try:
        with gzip.open(caminho, "rt", encoding="utf-8") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return []
    return dados if isinstance(dados, list) else []


def gravar_saida(caminho: str, registros: list[dict]) -> None:
    """gzip com mtime=0: o mesmo conteúdo gera os mesmos bytes (reexecutar não gera diferença no git)."""
    tmp = caminho + ".tmp"
    texto = json.dumps(registros, ensure_ascii=False, separators=(",", ":"))
    with open(tmp, "wb") as bruto, gzip.GzipFile(fileobj=bruto, mode="wb", compresslevel=9, mtime=0) as f:
        f.write(texto.encode("utf-8"))
    os.replace(tmp, caminho)


def baixar_em_janela(tarefas, janela: int, baixar, tratar) -> None:
    """Baixa vários arquivos em paralelo e trata um de cada vez, em ordem.
    tarefas: [(chave, argumento)]; `baixar(argumento, parar) -> caminho` roda em até `janela` threads (no máximo `janela` arquivos no disco ao
    mesmo tempo: o que está sendo tratado + os que estão baixando); `tratar(chave, caminho)` roda no fio principal e o arquivo é apagado
    logo depois. Se `tratar` devolver True, para: o que ainda baixa é cancelado e nada novo é pedido. janela=1 = tudo em sequência."""
    tarefas = list(tarefas)
    if not tarefas:
        return
    parar = threading.Event()
    ex = ThreadPoolExecutor(max_workers=max(1, janela))
    fila, proximas = deque(), iter(tarefas)

    def agendar() -> None:
        try:
            chave, arg = next(proximas)
        except StopIteration:
            return
        fila.append((chave, ex.submit(baixar, arg, parar)))

    try:
        for _ in range(max(1, janela)):
            agendar()
        while fila:
            chave, fut = fila.popleft()
            caminho = fut.result()
            try:
                if tratar(chave, caminho) is True:
                    break
            finally:
                try:
                    os.remove(caminho)
                except OSError:
                    pass
            agendar()
    finally:
        parar.set()
        for _, f in fila:
            f.cancel()
        ex.shutdown(wait=True)
        for _, f in fila:                       # downloads interrompidos: apaga o que sobrou no disco
            if f.done() and not f.cancelled() and f.exception() is None:
                try:
                    os.remove(f.result())
                except OSError:
                    pass
