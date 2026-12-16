#!/usr/bin/env python3
"""Arquivos EXTRAS de lugares para o app Turiz: o que não cabe na página (limite de 16 MB) mas vai publicado junto dela.

A página embute só os lugares da capital (OSM + Receita). Aqui saem os do resto do estado (Receita ativa, com nome) e, se pedido,
os do Censo IBGE 2022 (informais, com nome real), no MESMO formato de linha do app:
  [id, tipo(1=bar), nome, culinária, lat, lon, endereço, bairro, horário, telefone, site, src, aproximada]
  src: 0 = OSM, 1 = Receita, 2 = Censo 2022 (o app mostra o aviso de que pode ter fechado desde 2022).

Nada de CNPJ, razão social, sócios, e-mail. Mesmas regras de inclusão de frontend/build_api_all.py (ativo, nome real, sem '@').

  python frontend/build_api_extra.py <data_dir> <pasta_saida> [--censo] [--max-kb 3000]
Grava <pasta_saida>/manifest.json e os arquivos de linhas (um por tile de 1 grau, divididos em partes de até --max-kb)."""
import argparse
import gzip
import json
import math
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _json(caminho, padrao):
    if not os.path.exists(caminho):
        return padrao
    if caminho.endswith(".gz"):
        with gzip.open(caminho, "rt", encoding="utf-8") as f:
            return json.load(f)
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def elegivel(r, censo=False):
    """Mesmas regras do app (build_api_all.add): nome real, ativo, sem nome genérico. O Censo só entra se `censo`."""
    nome = (r.get("nome") or "").strip()
    ex = r.get("extra") or {}
    if not nome or "@" in nome or r.get("lat") is None or r.get("lon") is None:
        return False
    if ex.get("ativo") is False or ex.get("sem_nome_comercial") or ex.get("nome_generico"):
        return False
    if r.get("fonte") == "ibge":
        return censo
    return True


def linha(r):
    ex = r.get("extra") or {}
    fonte = r["fonte"]
    prefixo = {"receita": "r", "ibge": "c"}.get(fonte, "")
    src = {"receita": 1, "ibge": 2}.get(fonte, 0)
    return [prefixo + str(r["fonte_id"]), 1 if r.get("tipo") == "bar" else 0, (r.get("nome") or "").strip(), (r.get("culinaria") or "") if src else "",
            round(float(r["lat"]), 5), round(float(r["lon"]), 5), (r.get("endereco") or "").strip(), (r.get("bairro") or "").strip(), "", "", "",
            src, 1 if ex.get("coordenada_aproximada") else 0]


def com_foto(pasta):
    """{(fonte, fonte_id)} com foto própria APROVADA, ou None se a política não exige foto (politicas.yml)."""
    from build_api_all import so_com_foto
    if not so_com_foto():
        return None
    return {(i["lugar_fonte"], str(i["lugar_fonte_id"])) for i in _json(f"{pasta}/imagens.json", []) if i.get("status") == "aprovada"}


def coletar(pasta, censo=False):
    """-> (linhas_receita, linhas_censo), sem repetir o que a página já embute nem fusões confirmadas.
    Com a política de foto própria, só entra quem tem foto aprovada."""
    fotos = com_foto(pasta)
    ja = set()      # o que a página já embute: OSM e Receita da capital (o Censo nunca vai embutido, por isso não conta aqui)
    for r in _json(f"{pasta}/lugares.json", []) + _json(f"{pasta}/lugares_receita.json.gz", []):
        if r.get("fonte") != "ibge":
            ja.add((r.get("fonte"), str(r.get("fonte_id"))))
    pf = f"{pasta}/omnidata/fusoes.json"
    fusoes = _json(pf, {}).get("fusoes", {}) if os.path.exists(pf) else {}
    receita, cens = [], []
    fontes = [f"{pasta}/estado/lugares_receita.json.gz"]
    if censo:
        fontes += [f"{pasta}/lugares_ibge.json.gz", f"{pasta}/estado/lugares_ibge.json.gz"]
    vistos = set()
    for arq in fontes:
        for r in _json(arq, []):
            k = (r.get("fonte"), str(r.get("fonte_id")))
            if k in ja or k in vistos or not elegivel(r, censo) or (fotos is not None and k not in fotos):
                continue
            vistos.add(k)
            if f"{k[0]}:{k[1]}" in fusoes:
                continue
            (cens if r["fonte"] == "ibge" else receita).append(linha(r))
    return receita, cens


def _tamanho(l):
    return len(json.dumps(l, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) + 1


def gravar(grupos, saida, max_bytes=3_000_000):
    """grupos: {"receita": [linhas], "censo": [linhas]} -> arquivos por tile de 1 grau + manifest.json. Devolve o manifest."""
    os.makedirs(saida, exist_ok=True)
    for f in os.listdir(saida):
        if f.endswith(".json"):
            os.remove(os.path.join(saida, f))
    arquivos = []
    for grupo, linhas in grupos.items():
        tiles = {}
        for l in linhas:
            tiles.setdefault((math.floor(l[4]), math.floor(l[5])), []).append(l)
        for (la, lo), ls in sorted(tiles.items()):
            ls.sort(key=lambda l: (l[4], l[5], l[0]))
            parte, usado, partes = [], 0, []
            for l in ls:
                t = _tamanho(l)
                if parte and usado + t > max_bytes:
                    partes.append(parte)
                    parte, usado = [], 0
                parte.append(l)
                usado += t
            if parte:
                partes.append(parte)
            for k, p in enumerate(partes):
                nome = f"{grupo[0]}_{la}_{lo}_{k}.json".replace("-", "m")
                with open(os.path.join(saida, nome), "w", encoding="utf-8") as f:
                    f.write(json.dumps(p, ensure_ascii=False, separators=(",", ":")))
                arquivos.append({"f": nome, "n": len(p), "grupo": grupo, "lat": round(sum(x[4] for x in p) / len(p), 3),
                                 "lon": round(sum(x[5] for x in p) / len(p), 3)})
    manifest = {"gerado_em": date.today().isoformat(), "total": sum(a["n"] for a in arquivos), "arquivos": arquivos}
    with open(os.path.join(saida, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, separators=(",", ":"))
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta_dados")
    ap.add_argument("saida")
    ap.add_argument("--censo", action="store_true", help="inclui o Censo IBGE 2022 (informais, nome real)")
    ap.add_argument("--max-kb", type=int, default=3000)
    a = ap.parse_args(argv)
    receita, cens = coletar(a.pasta_dados, a.censo)
    m = gravar({"receita": receita, "censo": cens} if a.censo else {"receita": receita}, a.saida, a.max_kb * 1000)
    print(f"extras_receita={len(receita)} extras_censo={len(cens)} arquivos={len(m['arquivos'])} total={m['total']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
