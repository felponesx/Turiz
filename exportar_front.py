#!/usr/bin/env python3
"""Exporta a base consolidada e deduplicada para o front (schema posicional de 13 colunas), só com a biblioteca padrão.

[id, tipo_bar, nome, "Categoria|slug_foto", lat, lng, endereco, bairro, horario, telefone, site, tem_foto_real, score_qualidade]

Fontes: data/lugares.json (OSM + Receita + Censo), data/lugares_receita.json.gz e data/estado/lugares_receita.json.gz (Receita) e, se pedido,
bancos SQLite (--sqlite; desligado por padrão porque o repositório pode ter bancos de teste). coverage_places.json.gz só traz território
(sem nome nem coordenada) e é lido apenas se tiver esses campos.
NÃO entram: registros inativos, do Censo IBGE (confiança menor) e os sem nome comercial ou com nome só genérico.
Gera data/lugares_front.json(.gz), data/front_manifest.json e data/front_fotos.json (id da linha -> arquivo da foto real)."""
import argparse
import gzip
import hashlib
import json
import math
import re
import sqlite3
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
CAIXAS = {"grande_sp": (-24.20, -23.15, -47.20, -46.05),     # lat_min, lat_max, lng_min, lng_max
          "estado": (-25.40, -19.70, -53.20, -44.10)}        # estado de SP (as fontes já são só de SP)
CAIXA = CAIXAS["grande_sp"]
RAIO_DEDUP_M = 35.0
STEP = 0.00036                                  # ~40 m

CNAES_BAR = {"5611202", "5611204", "5611205", "4723700", "9329801", "9329899"}

REGRAS_SLUG = [
    ("acai", ("acai", "sorvete", "gelato", "paleta")),
    ("japonesa", ("japones", "sushi", "temaki", "lamen", "ramen", "izakaya", "oriental", "poke")),
    ("italiana", ("italian", "massa", "cantina", "trattoria", "risoto", "nhoque")),
    ("pizzaria", ("pizza", "forneria", "esfiha")),
    ("hamburguer", ("hamburg", "burger", "smash")),
    ("churrasco", ("churrasc", "espeto", "espetinho", "steak", "parrilla", "carne", "costela")),
    ("arabe", ("arabe", "kibe", "quibe", "shawarma", "kebab", "siria", "libanes")),
    ("padaria", ("padaria", "panificadora", "boulangerie", "pao")),
    ("cafeteria", ("cafe", "cafeteria", "espresso", "coffee", "torrefacao")),
    ("doces", ("doce", "confeitaria", "bolo", "brigadeiro", "chocolate", "patisserie")),
    ("pastel", ("pastel", "pastelaria", "caldo de cana")),
    ("lanchonete", ("lanche", "lanchonete", "hot dog", "cachorro quente", "salgado", "coxinha", "fast food")),
    ("festa", ("balada", "club", "boate", "discoteca", "karaoke", "samba", "pagode", "forro")),
    ("cultura", ("teatro", "museu", "centro cultural", "galeria", "cinema")),
    ("bar", ("bar ", "boteco", "pub", "adega", "choperia", "cervejaria", "lounge", "tabacaria", "drink")),
]

ROTULOS = {"acai": "Açaí & Sorvetes", "japonesa": "Japonesa", "italiana": "Italiana", "pizzaria": "Pizzaria", "hamburguer": "Hambúrguer", "churrasco": "Churrasco",
           "arabe": "Árabe", "padaria": "Padaria", "cafeteria": "Cafeteria", "doces": "Doces", "pastel": "Pastelaria", "lanchonete": "Lanchonete",
           "festa": "Vida Noturna", "cultura": "Cultura", "bar": "Bar", "brasileira": "Brasileira"}


def _norm(texto) -> str:
    s = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower().strip()


def classificar_local(nome: str, categoria_raw: str, cnae: str) -> tuple[int, str, str]:
    texto = f" {_norm(nome)} {_norm(categoria_raw)} "
    cnae_limpo = "".join(ch for ch in str(cnae or "") if ch.isdigit())
    slug = next((c for c, palavras in REGRAS_SLUG if any(p in texto for p in palavras)), "brasileira")
    if cnae_limpo in CNAES_BAR and slug == "brasileira":
        slug = "bar"
    is_bar = 1 if (slug in {"bar", "festa"} or cnae_limpo in CNAES_BAR) else 0
    cru = categoria_raw.strip()
    # categoria do OSM vem em código ("pizza;brazilian"): nesse caso mostra o rótulo em português
    exibicao = cru if cru and cru == cru.strip() and not any(ch in cru for ch in ";_") and not cru.islower() else ROTULOS.get(slug, "Restaurante")
    return is_bar, exibicao, slug


def raio_do_config() -> float:
    try:
        import yaml
        cfg = yaml.safe_load((ROOT / "cobertura_config.yml").read_text(encoding="utf-8"))
        return float(cfg["escala"]["raio_dedup_metros"])
    except Exception:  # noqa: BLE001  (config ausente ou sem o bloco: usa o padrão)
        return RAIO_DEDUP_M


def _ler_json(caminho: Path):
    try:
        if caminho.suffix == ".gz":
            with gzip.open(caminho, "rt", encoding="utf-8") as f:
                return json.load(f)
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def url_foto(url) -> str:
    """Mesma normalização do bot de fotos (coletar_fotos.py) para comparar com a URL guardada no índice."""
    return re.sub(r"^http://", "https://", str(url or "").strip()).replace(" ", "%20")


def foto_do_indice(indice: dict, por_url: dict, im: dict) -> dict | None:
    """Entrada do índice de fotos baixadas para esta imagem. O índice é chaveado pelo id da imagem, mas os ids mudam quando
    data/imagens.json é exportado de novo; por isso a entrada só vale se a URL bater, e senão procura pela URL."""
    u = url_foto(im.get("url"))
    th = indice.get(str(im.get("id")))
    if isinstance(th, dict) and (th.get("url") == u or "url" not in th):     # índice antigo, sem a URL: vale o id
        return th
    return por_url.get(u)


def carregar_fotos_reais(data_dir: Path = DATA_DIR) -> dict[tuple[str, str], str]:
    """{(lugar_fonte, lugar_fonte_id): arquivo}: só imagens APROVADAS que já foram baixadas (fotos/indice.json, conferido pela URL)."""
    indice = _ler_json(data_dir / "fotos" / "indice.json") or {}
    indice = indice if isinstance(indice, dict) else {}
    por_url = {v["url"]: v for v in indice.values() if isinstance(v, dict) and v.get("url")}
    imagens = _ler_json(data_dir / "imagens.json") or []
    out: dict[tuple[str, str], str] = {}
    for im in imagens if isinstance(imagens, list) else []:
        th = foto_do_indice(indice, por_url, im)
        if im.get("status") == "aprovada" and th and th.get("arquivo"):
            out.setdefault((im.get("lugar_fonte"), im.get("lugar_fonte_id")), th["arquivo"])
    return out


def _sqlite(raiz: Path, data_dir: Path) -> list[dict]:
    regs = []
    for db_path in list(raiz.glob("*.db")) + list(data_dir.glob("*.db")):
        if db_path.stat().st_size == 0:
            continue
        try:
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            tabelas = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for t in ("lugares", "places", "estabelecimentos", "empresas"):
                if t in tabelas:
                    regs.extend(dict(r) for r in cur.execute(f"SELECT * FROM {t}"))   # nosec B608 - nome da tabela vem da lista fixa acima
            conn.close()
        except sqlite3.Error:
            continue
    return regs


def carregar_registros_brutos(data_dir: Path = DATA_DIR, sqlite: bool = False) -> list:
    regs: list = []
    for nome in ("lugares.json", "lugares_receita.json.gz", "estado/lugares_receita.json.gz", "estado/lugares_ibge.json.gz", "coverage_places.json.gz"):
        d = _ler_json(data_dir / nome)
        if isinstance(d, dict):
            d = d.get("places") or d.get("items") or d.get("lugares") or []
        if isinstance(d, list):
            regs.extend(d)
    if sqlite:
        regs.extend(_sqlite(data_dir.parent, data_dir))
    return regs


def _excluir(item: dict, censo: bool = False) -> bool:
    ex = item.get("extra") or {}
    eh_censo = item.get("fonte") == "ibge" or ex.get("categoria") == "ibge_censo_2022"
    return (ex.get("ativo") is False or bool(ex.get("sem_nome_comercial")) or bool(ex.get("nome_generico")) or (eh_censo and not censo))


def _distancia_metros(lat1, lng1, lat2, lng2) -> float:
    return math.hypot((lat2 - lat1) * 111320.0, (lng2 - lng1) * 101800.0)


def _normalizar(item, idx, censo=False):
    """-> dict padronizado ou None."""
    if isinstance(item, list) and len(item) >= 6:
        g = lambda i: str(item[i] if len(item) > i and item[i] is not None else "").strip()
        return {"nome": g(2), "cat": g(3), "lat": item[4], "lng": item[5], "endereco": g(6), "bairro": g(7), "horario": g(8), "telefone": g(9),
                "site": g(10), "chave": ("lista", str(item[0])), "cnae": ""}
    if isinstance(item, dict):
        if _excluir(item, censo):
            return None
        s = lambda *ks: next((str(item[k]).strip() for k in ks if item.get(k) not in (None, "")), "")
        ex = item.get("extra") or {}
        fonte, fid = item.get("fonte"), item.get("fonte_id")
        return {"nome": s("nome", "name", "nome_fantasia"), "cat": s("culinaria", "categoria", "category"), "lat": item.get("lat", item.get("latitude")),
                "lng": item.get("lng", item.get("lon", item.get("longitude"))), "endereco": s("endereco", "logradouro"), "bairro": s("bairro", "suburb"),
                "horario": s("horario", "opening_hours"), "telefone": s("telefone", "phone"), "site": s("site", "website", "instagram"),
                "chave": (fonte, fid) if fonte and fid else ("idx", str(item.get("id") or idx)), "cnae": str(ex.get("cnae") or item.get("cnae") or item.get("cnae_principal") or ""),
                "tipo_orig": item.get("tipo"), "censo": item.get("fonte") == "ibge"}
    return None


def consolidar(brutos: list, fotos: dict, raio: float = RAIO_DEDUP_M, caixa: tuple = CAIXA, censo: bool = False) -> tuple[list[list], dict]:
    vistos, lista = set(), []
    for idx, item in enumerate(brutos, start=1):
        r = _normalizar(item, idx, censo)
        if not r or not r["nome"] or r["lat"] is None or r["lng"] is None or r["chave"] in vistos:
            continue
        try:
            r["lat"], r["lng"] = round(float(r["lat"]), 5), round(float(r["lng"]), 5)
        except (TypeError, ValueError):
            continue
        if not (caixa[0] <= r["lat"] <= caixa[1] and caixa[2] <= r["lng"] <= caixa[3]):
            continue
        vistos.add(r["chave"])
        lista.append(r)
    lista.sort(key=lambda r: (_norm(r["nome"]), r["lat"], r["lng"], str(r["chave"])))     # ordem fixa: a mesma entrada dá sempre a mesma saída
    grade: dict[tuple[int, int], list[list]] = {}
    meta: dict[int, dict] = {}
    consolidados: list[list] = []
    for r in lista:
        tipo_bar, cat_final, slug = classificar_local(r["nome"], r["cat"], r["cnae"])
        if r.get("tipo_orig") == "bar" and not tipo_bar:
            tipo_bar = 1
        gx, gy = int(r["lat"] / STEP), int(r["lng"] / STEP)
        nome_norm = _norm(r["nome"])
        dup = next((e for dx in (-1, 0, 1) for dy in (-1, 0, 1) for e in grade.get((gx + dx, gy + dy), ())
                    if _norm(e[2]) == nome_norm and _distancia_metros(r["lat"], r["lng"], e[4], e[5]) <= raio), None)
        foto = fotos.get(r["chave"])
        if dup:
            for pos, k in ((6, "endereco"), (7, "bairro"), (8, "horario"), (9, "telefone"), (10, "site")):
                if k == "site" and re.search(r"(?<!\d)\d{14}(?!\d)", r[k]):
                    continue
                if not dup[pos] and r[k]:
                    dup[pos] = r[k]
            if not r.get("censo"):
                meta[id(dup)]["censo"] = False          # confirmado por fonte melhor: deixa de ser só "visto em 2022"
            if foto and not meta[id(dup)]["foto"]:
                meta[id(dup)]["foto"] = foto
            continue
        if re.search(r"(?<!\d)\d{14}(?!\d)", r["site"]):      # URL com 14 dígitos no caminho pode ser CNPJ: regra do projeto é nunca gravar (o site sai, o resto fica)
            r["site"] = ""
        reg = [0, tipo_bar, r["nome"], f"{cat_final}|{slug}", r["lat"], r["lng"], r["endereco"], r["bairro"], r["horario"], r["telefone"], r["site"], 0, 0]
        meta[id(reg)] = {"foto": foto, "censo": bool(r.get("censo"))}
        consolidados.append(reg)
        grade.setdefault((gx, gy), []).append(reg)
    for reg in consolidados:
        reg[11] = 1 if meta[id(reg)]["foto"] else 0
        reg[12] = 0 if meta[id(reg)]["censo"] else sum(bool(x) for x in (reg[6], reg[8], reg[9], reg[10]))   # Censo 2022: confiança menor, nunca prioritário
        if meta[id(reg)]["censo"]:
            reg.append("censo2022")        # posição 13: o front que ler só 13 colunas ignora; quem quiser pode rotular "visto pelo IBGE em 2022"
    consolidados.sort(key=lambda r: (-r[11], -r[12], _norm(r[2]), r[4], r[5]))
    fotos_por_id = {}
    for i, reg in enumerate(consolidados, start=1):
        reg[0] = i
        if meta[id(reg)]["foto"]:
            fotos_por_id[str(i)] = meta[id(reg)]["foto"]
    return consolidados, fotos_por_id


def exportar(data_dir: Path = DATA_DIR, sqlite: bool = False, escopo: str = "grande_sp", censo: bool = False) -> dict:
    consolidados, fotos_por_id = consolidar(carregar_registros_brutos(data_dir, sqlite), carregar_fotos_reais(data_dir), raio_do_config(), CAIXAS[escopo], censo)
    payload = json.dumps(consolidados, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    (data_dir / "lugares_front.json").write_bytes(payload)
    with open(data_dir / "lugares_front.json.gz", "wb") as bruto, gzip.GzipFile(fileobj=bruto, mode="wb", compresslevel=9, mtime=0) as gz:   # mtime=0: mesmo conteúdo, mesmo arquivo
        gz.write(payload)
    (data_dir / "front_fotos.json").write_text(json.dumps(fotos_por_id, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    manifest = {"versao": hashlib.sha256(payload).hexdigest()[:12], "total": len(consolidados), "bares": sum(1 for r in consolidados if r[1] == 1),
                "restaurantes": sum(1 for r in consolidados if r[1] == 0), "com_foto_real": len(fotos_por_id), "bytes_json": len(payload),
                "escopo": escopo, "com_censo_2022": sum(1 for r in consolidados if len(r) > 13), "bytes_gz": (data_dir / "lugares_front.json.gz").stat().st_size,
                "colunas": ["id", "tipo_bar", "nome", "categoria|slug_foto", "lat", "lng", "endereco", "bairro", "horario", "telefone", "site", "tem_foto_real", "score_qualidade"]}
    (data_dir / "front_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--escopo", choices=sorted(CAIXAS), default="grande_sp", help="área exportada (padrão: Grande São Paulo)")
    ap.add_argument("--incluir-censo", action="store_true", help="inclui o Censo IBGE 2022 (nome real; confiança menor, score 0, marcado na posição 13)")
    ap.add_argument("--sqlite", action="store_true", help="também lê bancos *.db (lugares/places/estabelecimentos/empresas)")
    a = ap.parse_args()
    print("Base front gerada:", exportar(sqlite=a.sqlite, escopo=a.escopo, censo=a.incluir_censo))


if __name__ == "__main__":
    main()
