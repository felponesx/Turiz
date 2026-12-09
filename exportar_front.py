#!/usr/bin/env python3
"""Exporta a base consolidada e compacta para o front estático (TURIZ.html): data/lugares_front.json(.gz) + data/front_manifest.json.

Contrato (veja docs/front/CONTRATO.md). Cada lugar é uma lista posicional de 13 colunas:
  [0 id, 1 tipo_bar, 2 nome, 3 "Rótulo|categoria", 4 lat, 5 lng, 6 endereco, 7 bairro, 8 horario, 9 telefone, 10 site, 11 foto_id, 12 score]

Decisões que protegem o dado e quem usa o app:
  - o ID (coluna 0) é o `Lugar.id` do banco e o que o app guarda em favoritos/visitados/XP. Ele NUNCA é renumerado pela ordenação nem muda
    entre exportações. ATENÇÃO: ele NÃO é o nome do arquivo da foto (veja a coluna 11);
  - a fonte é o snapshot data/lugares.json (já com OSM + Receita + demais fontes). Nenhuma tabela de empresas/contas é lida (a tabela
    `empresas` do projeto é a do Turiz Empreendedor, privada), e nenhum `*.db` solto do repositório (o teste.db é lixo de teste);
  - o que o Revisor marcou como não publicável (duplicado confirmado, problema grave, pouca evidência) fica de fora;
  - o rótulo só afirma o que a fonte diz; sem culinária conhecida vira "Restaurante"/"Bar", nunca "Brasileira" por palpite
    (a categoria padrão é `restaurante`/`bar`: serve só para o ícone do bloco neutro quando não há foto);
  - só existe foto REAL (a do próprio estabelecimento, com crédito, aprovada em data/imagens.json). A coluna 11 (`foto_id`) é o número do arquivo
    data/fotos/<foto_id>.jpg, que é o id da IMAGEM e não o do lugar (a ligação vem de lugar_fonte/lugar_fonte_id); 0 = sem foto real, e então o
    front mostra um bloco neutro com a categoria. Não há foto "ilustrativa"/de exemplo;
  - a saída é determinística (sem data/hora, gzip com mtime=0): sem mudança nos dados, nenhum byte muda e o commit não acontece.
Uso: python exportar_front.py [--data data] [--db caminho.db  (só a tabela `lugares`)]
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from pathlib import Path

try:                                           # raio de fusão do cobertura_config.yml (escala.raio_dedup_metros); 35 m se indisponível
    from app import escala as _escala
except Exception:  # noqa: BLE001 - o exportador roda mesmo sem as dependências do app
    _escala = None
from revisao.texto import numero_do_endereco, rua_do_endereco

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
NOMES_SAIDA = ("lugares_front.json", "lugares_front.json.gz", "front_manifest.json")
COLUNAS = ["id", "tipo_bar", "nome", "rotulo|categoria", "lat", "lng", "endereco", "bairro", "horario", "telefone", "site", "foto_id", "score_qualidade"]
REGIAO = (-24.20, -23.15, -47.20, -46.05)     # sul, norte, oeste, leste
RAIO_PADRAO_M = 35.0
PREFERENCIA_FONTE = {"google": 0, "osm": 1, "sites": 2, "receita": 3}
CNAES_BAR = {"5611202", "5611204", "5611205", "4723700", "9329801", "9329899"}

# Ordem importa: vale a primeira regra que casar. Termos casam no INÍCIO de uma palavra ("hamburg" pega "hamburgueria");
# "$" no fim exige a palavra inteira ("bar$" não pega "barra"; "pub$" não pega "publico").
REGRAS_SLUG = [
    ("acai", ("acai", "sorvet", "gelato", "paleta", "ice cream")),
    ("japonesa", ("japones", "japanese", "sushi", "temaki", "lamen", "ramen", "izakaya", "oriental", "poke")),
    ("italiana", ("italian", "massa", "cantina", "trattoria", "risoto", "nhoque")),
    ("pizzaria", ("pizza", "forneria", "esfiha")),
    ("hamburguer", ("hamburg", "burger", "smash")),
    ("churrasco", ("churrasc", "espeto", "espetinho", "steak", "parrilla", "carne", "costela", "barbecue", "grill$")),
    ("arabe", ("arabe", "arab$", "kibe", "quibe", "shawarma", "kebab", "siria", "libanes", "lebanese", "middle eastern")),
    ("padaria", ("padaria", "panificadora", "boulangerie", "pao$", "paes$", "bakery")),
    ("cafeteria", ("cafe$", "cafes$", "cafeteria", "espresso", "coffee", "torrefacao")),
    ("doces", ("doce", "confeitaria", "bolo", "brigadeiro", "chocolate", "patisserie", "cake$")),
    ("pastel", ("pastel", "pastelaria", "caldo de cana")),
    ("lanchonete", ("lanche", "lanchonete", "hot dog", "cachorro quente", "salgado", "coxinha", "fast food", "sandwich")),
    ("festa", ("balada", "club$", "boate", "discoteca", "karaoke", "samba", "pagode", "forro", "nightclub")),
    ("cultura", ("teatro", "museu", "centro cultural", "galeria", "cinema")),
    ("bar", ("bar$", "boteco", "pub$", "adega", "choperia", "cervejaria", "lounge", "tabacaria", "drink")),
]
ROTULOS = {
    "acai": "Açaí e sorvetes", "japonesa": "Japonesa", "italiana": "Italiana", "pizzaria": "Pizzaria", "hamburguer": "Hambúrguer",
    "churrasco": "Churrasco", "arabe": "Árabe", "padaria": "Padaria", "cafeteria": "Cafeteria", "doces": "Doces", "pastel": "Pastelaria",
    "lanchonete": "Lanchonete", "festa": "Vida noturna", "cultura": "Cultura", "bar": "Bar",
}
CULINARIA_ROTULO = {"burger": "Hambúrguer", "pizza": "Pizzaria", "japanese": "Japonesa", "coffee_shop": "Cafeteria", "italian": "Italiana",
                    "brazilian": "Brasileira", "regional": "Regional", "sandwich": "Sanduíches", "chinese": "Chinesa", "barbecue": "Churrasco",
                    "steak_house": "Churrasco", "sushi": "Japonesa", "chicken": "Frango", "mexican": "Mexicana", "korean": "Coreana",
                    "indian": "Indiana", "french": "Francesa", "thai": "Tailandesa", "portuguese": "Portuguesa", "ice_cream": "Sorvetes",
                    "arab": "Árabe", "middle_eastern": "Árabe", "lebanese": "Árabe", "tea": "Chás", "juice": "Sucos", "hot_dog": "Cachorro-quente",
                    "asian": "Asiática", "international": "Internacional", "peruvian": "Peruana", "american": "Americana", "argentinian": "Argentina",
                    "spanish": "Espanhola", "german": "Alemã", "pie": "Tortas", "donut": "Donuts", "cake": "Bolos e doces", "empanada": "Empanadas"}


def _norm(texto) -> str:
    s = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower().strip()


def _palavras(texto) -> str:
    """Minúsculas, sem acento, só letras/números separados por um espaço (sublinhado do OSM vira espaço)."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", _norm(texto)).split())


def _compilar(regras):
    out = []
    for slug, termos in regras:
        alt = "|".join((re.escape(t[:-1]) + r"(?![a-z0-9])") if t.endswith("$") else re.escape(t) for t in termos)
        out.append((slug, re.compile(r"(?<![a-z0-9])(?:" + alt + ")")))
    return out


_REGEX_SLUG = _compilar(REGRAS_SLUG)


def classificar_local(nome: str, culinaria: str, cnae: str, tipo: str = "") -> tuple[int, str, str]:
    """-> (tipo_bar 0|1, rótulo, categoria). `tipo` (restaurante|bar) do cadastro manda no tipo_bar; sem ele valem o slug e o CNAE."""
    texto = _palavras(f"{nome} {culinaria}")
    cnae_limpo = re.sub(r"\D", "", str(cnae or ""))
    slug = next((s for s, rx in _REGEX_SLUG if rx.search(texto)), "")
    if tipo in ("bar", "restaurante"):
        is_bar = 1 if tipo == "bar" else 0
    else:
        is_bar = 1 if (slug in ("bar", "festa") or cnae_limpo in CNAES_BAR) else 0
    if not slug and cnae_limpo in CNAES_BAR:
        slug = "bar"
    categoria = slug or ("bar" if is_bar else "restaurante")               # sem pista: categoria neutra, sem afirmar culinária
    bruta = (culinaria or "").split(";")[0].strip()
    chave = bruta.lower().replace(" ", "_")
    if chave in CULINARIA_ROTULO:
        rotulo = CULINARIA_ROTULO[chave]
    elif slug in ROTULOS:
        rotulo = ROTULOS[slug]
    elif bruta:
        rotulo = bruta.replace("_", " ").capitalize()
    else:
        rotulo = "Bar" if is_bar else "Restaurante"                           # a fonte não diz a culinária: não inventamos
    return is_bar, rotulo.replace("|", " ").strip() or ("Bar" if is_bar else "Restaurante"), categoria


# ----------------------------------------------------------------------------------------------------------- leitura
def raio_dedup() -> float:
    if _escala is not None:
        try:
            cfg = _escala.carregar()
            return float(cfg.raio_dedup_metros) if cfg.configurada else RAIO_PADRAO_M
        except Exception as exc:  # noqa: BLE001 - configuração quebrada não impede a exportação (usa 35 m), mas o aviso aparece no log
            print(f"::warning::cobertura_config.yml inválido ({exc}); exportando com o raio padrão de {RAIO_PADRAO_M:g} m", file=sys.stderr)
    return RAIO_PADRAO_M


def _ler_json(caminho: Path):
    if caminho.suffix == ".gz":
        with gzip.open(caminho, "rt", encoding="utf-8") as f:
            return json.load(f)
    return json.loads(caminho.read_text(encoding="utf-8"))


def ler_lugares(data_dir: Path, db: str | None = None) -> list[dict]:
    """Registros do banco no formato de data/lugares.json. `db`: lê a tabela `lugares` (e só ela) de um SQLite em vez do snapshot."""
    if db:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            con.row_factory = sqlite3.Row
            regs = [dict(r) for r in con.execute("SELECT * FROM lugares")]
        finally:
            con.close()
        for r in regs:
            if isinstance(r.get("extra"), str):
                try:
                    r["extra"] = json.loads(r["extra"] or "{}")
                except ValueError:
                    r["extra"] = {}
        return regs
    p = Path(data_dir) / "lugares.json"
    return _ler_json(p) if p.exists() else []


def ler_fotos(data_dir: Path) -> dict[tuple[str, str], int]:
    """Foto real de cada lugar: {(fonte, fonte_id): número do arquivo em data/fotos/<n>.jpg}.

    O número do arquivo é o ID DA IMAGEM (data/imagens.json), não o do lugar: quem liga uma ao outro é o par (lugar_fonte, lugar_fonte_id).
    Só vale imagem aprovada, presente no índice e com o arquivo no disco. Com mais de uma por lugar, fica a de menor número (determinístico)."""
    d = Path(data_dir) / "fotos"
    imagens, indice = Path(data_dir) / "imagens.json", d / "indice.json"
    if not imagens.exists() or not indice.exists():
        return {}
    try:
        regs, raw = _ler_json(imagens), json.loads(indice.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    if not isinstance(regs, list) or not isinstance(raw, dict):
        return {}
    fotos: dict[tuple[str, str], int] = {}
    for r in regs:
        try:
            n = int(r["id"])
            chave = (_texto(r["lugar_fonte"]), _texto(r["lugar_fonte_id"]))
        except (TypeError, ValueError, KeyError):
            continue
        if r.get("status") != "aprovada" or n < 1 or not chave[0] or not chave[1] or not raw.get(str(n)) or not (d / f"{n}.jpg").exists():
            continue
        if chave not in fotos or n < fotos[chave]:
            fotos[chave] = n
    return fotos


def ler_nao_publicaveis(data_dir: Path) -> set[int]:
    """IDs que o Revisor marcou como não publicáveis (`p` falso: duplicado confirmado, problema grave ou evidência insuficiente)."""
    p = Path(data_dir) / "revisao.json.gz"
    if not p.exists():
        return set()
    try:
        return {int(x["id"]) for x in _ler_json(p).get("lugares", []) if x.get("p") is False}
    except (ValueError, KeyError, TypeError, OSError):
        return set()


# --------------------------------------------------------------------------------------------------------- consolidação
def _distancia_m(lat1, lng1, lat2, lng2) -> float:
    return math.hypot((lat2 - lat1) * 111320.0, (lng2 - lng1) * 101800.0)      # equiretangular: erro <1% nesta região e distâncias curtas


def _texto(v) -> str:
    return str(v or "").strip()


CNPJ_PONTUADO = re.compile(r"(?<!\d)\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}(?!\d)")
CNPJ_CRU = re.compile(r"(?<![\d.])\d{14}(?!\d)")


def _sem_cnpj(valor: str) -> str:
    """Regra do projeto: CNPJ nunca vai para arquivo público. O arquivo posicional não tem nome de campo (a varredura de privacidade não
    consegue isentar `site`), então qualquer campo de texto com cara de CNPJ, pontuado ou 14 dígitos seguidos, é descartado inteiro."""
    return "" if (CNPJ_PONTUADO.search(valor) or CNPJ_CRU.search(valor)) else valor


def normalizar(r: dict, fotos: dict[tuple[str, str], int]) -> dict | None:
    nome, lat, lng = _texto(r.get("nome")), r.get("lat"), r.get("lon", r.get("lng"))
    try:
        lat, lng, i = round(float(lat), 5), round(float(lng), 5), int(r["id"])
    except (TypeError, ValueError, KeyError):
        return None
    if not nome or i < 1 or not (REGIAO[0] <= lat <= REGIAO[1] and REGIAO[2] <= lng <= REGIAO[3]):
        return None
    extra = r.get("extra") if isinstance(r.get("extra"), dict) else {}
    bar, rotulo, slug = classificar_local(nome, _texto(r.get("culinaria")), _texto(extra.get("cnae")), _texto(r.get("tipo")))
    campos = {k: _texto(r.get(k)) for k in ("endereco", "bairro", "horario", "telefone", "site")}
    limpos = {k: _sem_cnpj(v) for k, v in campos.items()}
    removidos = sum(1 for k in campos if campos[k] and not limpos[k])
    if _sem_cnpj(nome) != nome:
        return None
    return {"id": i, "nome": nome, "nome_norm": _norm(nome), "lat": lat, "lng": lng, **limpos, "cep": re.sub(r"\D", "", _texto(r.get("cep"))),
            "fonte": _texto(r.get("fonte")), "aprox": bool(extra.get("coordenada_aproximada")), "foto": fotos.get((_texto(r.get("fonte")), _texto(r.get("fonte_id"))), 0), "bar": bar, "rotulo": rotulo, "slug": slug,
            "mesclados": 0, "cnpj_removidos": removidos}


def _mesmo_lugar(a: dict, b: dict, raio: float) -> bool:
    if _distancia_m(a["lat"], a["lng"], b["lat"], b["lng"]) > raio:
        return False
    na, nb, ra, rb = numero_do_endereco(a["endereco"]), numero_do_endereco(b["endereco"]), rua_do_endereco(a["endereco"]), rua_do_endereco(b["endereco"])
    rua_igual = bool(ra) and ra == rb
    if na and nb and na != nb and rua_igual:
        return False                                                             # unidades diferentes (mesma rua, números diferentes): nunca se une
    if a["aprox"] or b["aprox"]:                                                 # ponto aproximado (centro do CEP) não prova que é o mesmo endereço
        return (bool(a["cep"]) and a["cep"] == b["cep"]) or rua_igual
    return True


def consolidar(brutos: list[dict], fotos: dict[tuple[str, str], int], nao_publicaveis: set[int], raio: float) -> tuple[list[list], dict]:
    contagem = Counter()
    candidatos = []
    for r in brutos:
        if isinstance(r.get("id"), int) and r["id"] in nao_publicaveis:
            contagem["ocultos_pela_revisao"] += 1
            continue
        n = normalizar(r, fotos)
        if n is None:
            contagem["descartados_sem_nome_ou_fora_da_regiao"] += 1
            continue
        candidatos.append(n)
    # o registro que fica é o que tem foto real, depois coordenada exata, depois a fonte preferida, depois o menor id
    candidatos.sort(key=lambda c: (not c["foto"], c["aprox"], PREFERENCIA_FONTE.get(c["fonte"], 9), c["id"]))
    passo = max(0.00036, raio / 101800.0 * 1.1)                                  # célula >= raio nos dois eixos: a vizinhança 3x3 enxerga tudo
    grade: dict[tuple[int, int], dict[str, list[dict]]] = {}
    mantidos = []
    for c in candidatos:
        gx, gy = math.floor(c["lat"] / passo), math.floor(c["lng"] / passo)
        achou = next((e for dx in (-1, 0, 1) for dy in (-1, 0, 1) for e in grade.get((gx + dx, gy + dy), {}).get(c["nome_norm"], ()) if _mesmo_lugar(c, e, raio)), None)
        if achou:
            for k in ("endereco", "bairro", "horario", "telefone", "site", "cep"):
                if not achou[k] and c[k]:
                    achou[k] = c[k]
            achou["mesclados"] += 1
            contagem["duplicados_mesclados"] += 1
            continue
        grade.setdefault((gx, gy), {}).setdefault(c["nome_norm"], []).append(c)
        mantidos.append(c)
    mantidos.sort(key=lambda c: (not c["foto"], -sum(bool(c[k]) for k in ("endereco", "horario", "telefone", "site")), c["id"]))
    linhas = [[c["id"], c["bar"], c["nome"], f"{c['rotulo']}|{c['slug']}", c["lat"], c["lng"], c["endereco"], c["bairro"], c["horario"], c["telefone"], c["site"],
               c["foto"], sum(bool(c[k]) for k in ("endereco", "horario", "telefone", "site"))] for c in mantidos]
    contagem["coordenadas_aproximadas"] = sum(1 for c in mantidos if c["aprox"])
    contagem["campos_com_cara_de_cnpj_removidos"] = sum(c["cnpj_removidos"] for c in mantidos)
    return linhas, dict(contagem)


# ------------------------------------------------------------------------------------------------------------ saída
def _gravar(caminho: Path, dados: bytes) -> None:
    tmp = caminho.with_name(caminho.name + ".tmp")
    tmp.write_bytes(dados)
    os.replace(tmp, caminho)


def exportar(data_dir: Path = DATA_DIR, db: str | None = None) -> dict:
    data_dir = Path(data_dir)
    brutos = ler_lugares(data_dir, db)
    linhas, cont = consolidar(brutos, ler_fotos(data_dir), ler_nao_publicaveis(data_dir), raio_dedup())
    payload = json.dumps(linhas, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    comprimido = gzip.compress(payload, compresslevel=9, mtime=0)                # mtime=0: o mesmo conteúdo gera os mesmos bytes
    ids_snapshot = {r.get("fonte_id") for r in brutos if r.get("fonte") == "receita"}
    gz = data_dir / "lugares_receita.json.gz"
    aguardando = 0
    if gz.exists():
        try:
            aguardando = sum(1 for r in _ler_json(gz) if r.get("fonte_id") not in ids_snapshot)
        except (ValueError, OSError):
            pass
    manifest = {
        "versao": hashlib.sha256(payload).hexdigest()[:12], "schema": "posicional-13", "colunas": COLUNAS, "total": len(linhas),
        "bares": sum(1 for r in linhas if r[1] == 1), "restaurantes": sum(1 for r in linhas if r[1] == 0), "com_foto_real": sum(1 for r in linhas if r[11] > 0),
        "bytes_json": len(payload), "bytes_gz": len(comprimido), "raio_dedup_metros": raio_dedup(), **cont,
        "receita_aguardando_consolidacao": aguardando,     # já coletados pelo bot da Receita, ainda fora de lugares.json (entram na próxima coleta/endereços)
    }
    data_dir.mkdir(parents=True, exist_ok=True)
    _gravar(data_dir / NOMES_SAIDA[0], payload)
    _gravar(data_dir / NOMES_SAIDA[1], comprimido)
    _gravar(data_dir / NOMES_SAIDA[2], (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", default=str(DATA_DIR), help="pasta data/ (padrão: a do repositório)")
    ap.add_argument("--db", default=None, help="SQLite com a tabela `lugares` (padrão: o snapshot data/lugares.json)")
    a = ap.parse_args()
    m = exportar(Path(a.data), a.db)
    print(f"Base front gerada: {m}")


if __name__ == "__main__":
    main()
