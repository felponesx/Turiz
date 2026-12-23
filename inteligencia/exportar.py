"""Monta os dados do TURIZ V2 a partir do que já existe em data/ (nada é coletado aqui, nada é inventado).

Base publicada: registros da capital com nome comercial, que o Revisor marca como publicáveis, que não são duplicados de outro
registro e que caem num dos 96 distritos oficiais (GeoSampa). Os demais ficam fora e o motivo de cada exclusão é contado.

Saída (diretório `saida`, fora do git):
  manifest.json            contagens, arquivos, créditos e exclusões
  vocab.json               vocabulário + distritos (código, nome, zona, subprefeitura, centro)
  indice/z-<zona>.json     linhas compactas para busca e listas, uma por lugar (carregadas por zona, sob demanda)
  detalhe/d-<distrito>.json perfis completos do distrito (carregados só quando a pessoa abre um lugar)
  territorio.json          resumo por distrito (cobertura, categorias, lacunas)
  roteiros.json            roteiros a pé
  ranking.json             "mais bem documentados" por distrito (não é ranking de qualidade)
  eventos.json             eventos com estado (confirmado/anunciado/cancelado/encerrado/incompleto)
  fontes.json              central de fontes (8 estados, sem segredos)
  imagens.json             verificação de cada foto + créditos
  fotos/<arquivo>          só as fotos verificadas ou com ressalva"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import busca as _busca
from . import territorial
from .formato import compactar
from .imagens import verificar_todas
from .perfil import ESTADOS, Construtor, redes_de_franquia
from .vocab import Vocabulario

RAIZ = Path(__file__).resolve().parent.parent
ESTADO_COD = {e: i for i, e in enumerate(ESTADOS)}          # 0 confirmado ... 7 aguardando_revisao
ZONAS = ("Centro", "Norte", "Sul", "Leste", "Oeste")
F_FOTO, F_REDE, F_APROX, F_SITE, F_TEL, F_HOR, F_BORDA, F_CARD = 1, 2, 4, 8, 16, 32, 64, 128


def _json(p: Path, padrao=None):
    try:
        if p.suffix == ".gz":
            with gzip.open(p, "rt", encoding="utf-8") as f:
                return json.load(f)
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _grava(p: Path, obj) -> dict:
    p.parent.mkdir(parents=True, exist_ok=True)
    dados = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    p.write_bytes(dados)
    return {"bytes": len(dados), "sha256": hashlib.sha256(dados).hexdigest()[:16]}


def _centro(poligonos):
    pts = [pt for poly in poligonos for anel in poly[:1] for pt in anel]
    if not pts:
        return None
    return [round(sum(p[1] for p in pts) / len(pts), 5), round(sum(p[0] for p in pts) / len(pts), 5)]


# O arquivo oficial (GeoSampa) traz os nomes em maiúsculas e sem acento. Só a grafia de exibição muda; a busca ignora acentos.
ACENTOS = {"Agua Rasa": "Água Rasa", "Belem": "Belém", "Bras": "Brás", "Brasilandia": "Brasilândia", "Butanta": "Butantã", "Cangaiba": "Cangaíba",
           "Capao Redondo": "Capão Redondo", "Carrao": "Carrão", "Cidade Lider": "Cidade Líder", "Consolacao": "Consolação", "Freguesia do O": "Freguesia do Ó",
           "Grajau": "Grajaú", "Jacana": "Jaçanã", "Jaguare": "Jaguaré", "Jaragua": "Jaraguá", "Jardim Angela": "Jardim Ângela", "Jardim Sao Luis": "Jardim São Luís",
           "Jose Bonifacio": "José Bonifácio", "Limao": "Limão", "Republica": "República", "Sacoma": "Sacomã", "Santa Cecilia": "Santa Cecília",
           "Sao Domingos": "São Domingos", "Sao Lucas": "São Lucas", "Sao Mateus": "São Mateus", "Sao Miguel": "São Miguel", "Sao Rafael": "São Rafael",
           "Saude": "Saúde", "Se": "Sé", "Tatuape": "Tatuapé", "Tremembe": "Tremembé", "Vila Curuca": "Vila Curuçá", "Vila Jacui": "Vila Jacuí", "Vila Sonia": "Vila Sônia",
           # subprefeituras
           "Aricanduva-Formosa-Carrao": "Aricanduva-Formosa-Carrão", "Freguesia-Brasilandia": "Freguesia-Brasilândia", "Jacana-Tremembe": "Jaçanã-Tremembé",
           "M Boi Mirim": "M'Boi Mirim", "Pirituba-Jaragua": "Pirituba-Jaraguá"}


def _nome_exibicao(bruto: str) -> str:
    n = (bruto or "").title().replace(" Da ", " da ").replace(" Do ", " do ").replace(" De ", " de ").replace(" Dos ", " dos ")
    return ACENTOS.get(n, n)


def carregar_distritos(dados: Path) -> list[dict]:
    g = _json(dados / "geo" / "distritos_sp.json.gz", {}) or {}
    out = []
    for d in g.get("distritos", []):
        out.append({"codigo": str(d["codigo"]), "nome": _nome_exibicao(d["nome_oficial"]),
                    "sigla": d.get("sigla"), "zona": d.get("zona"), "subprefeitura": _nome_exibicao(d.get("subprefeitura") or ""), "area_km2": d.get("area_km2"),
                    "centro": _centro(d.get("poligonos") or [])})
    return out


def motivo_exclusao(l: dict, rev: dict | None, cob: dict | None) -> str | None:
    e = l.get("extra") or {}
    if l.get("fonte") == "ibge" or e.get("categoria") == "ibge_censo_2022":
        return "IBGE Censo 2022 (anotação do recenseador, sem nome comercial confiável)"
    if e.get("sem_nome_comercial") or e.get("nome_generico"):
        return "sem nome comercial"
    if e.get("situacao") and str(e.get("situacao")).lower() not in ("ativa", "02"):
        return "empresa não ativa"
    if not rev:
        return "ainda não revisado"
    if rev.get("dup_de"):
        return "duplicado de outro registro"
    if not rev.get("p"):
        return "não publicável pelo Revisor (confiança < 50)"
    if not cob or not cob.get("d") or cob.get("s") == "unknown":
        return "fora dos 96 distritos (ou sem localização)"
    return None


def estado_evento(ev: dict, agora: datetime) -> str:
    def dt(s):
        try:
            t = datetime.fromisoformat(str(s))
            return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None
    st = (ev.get("status") or "").lower()
    if st in ("cancelado", "cancelled"):
        return "cancelado"
    ini, fim = dt(ev.get("inicio")), dt(ev.get("fim"))
    if (fim or ini) and (fim or ini).date() < agora.date():
        return "encerrado"
    if st == "encerrado":
        return "encerrado"
    if not ini or not (ev.get("local_nome") or ev.get("endereco")):
        return "incompleto"
    if ev.get("data_incerta") or st in ("adiado", "anunciado"):
        return "anunciado"
    if ev.get("url") or ev.get("ingresso_url"):
        return "confirmado"
    return "anunciado"


def _fontes(dados: Path) -> list[dict]:
    from omnidata import fontes as F
    try:
        reg = F.carregar_registro()
        estado = _json(dados / "omnidata" / "fontes_estado.json", {}) or {}
        linhas = F.painel(reg, estado, env={k: v for k, v in os.environ.items() if k.isupper()})
    except Exception as e:                                  # o painel de fontes nunca derruba a exportação
        return [{"id": "erro", "nome": "Central de fontes", "estado_central": "Com falhas", "motivo": type(e).__name__}]
    campos = ("id", "nome", "categoria", "tipo", "url", "metodo", "termos", "autorizacao", "status", "status_rotulo", "estado_central", "motivo",
              "credenciais_faltando", "ultima_execucao", "proxima_execucao", "confiabilidade", "totais", "substituida_por")
    return [{k: r.get(k) for k in campos} for r in linhas]


def construir(dados: Path | str = RAIZ / "data", saida: Path | str = RAIZ / "build" / "v2", agora: datetime | None = None, copiar_fotos: bool = True) -> dict:
    dados, saida = Path(dados), Path(saida)
    agora = agora or datetime.now(timezone.utc)
    if saida.exists():
        shutil.rmtree(saida)
    saida.mkdir(parents=True)
    lugares = _json(dados / "lugares.json", []) or []
    rev = {r["id"]: r for r in (_json(dados / "revisao.json.gz", {}) or {}).get("lugares", [])}
    cob = {c["id"]: c for c in (_json(dados / "coverage_places.json.gz", {}) or {}).get("lugares", [])}
    distritos = carregar_distritos(dados)
    zona_de = {d["codigo"]: d["zona"] for d in distritos}
    v = Vocabulario(distritos=distritos)
    try:
        from cobertura.categorias import config as _cfg
        cat_defs = (_cfg(str(RAIZ / "cobertura_config.yml")) or {}).get("categorias", {})
    except Exception:
        cat_defs = {}
    con = Construtor(v, agora, cat_defs)

    excl = Counter()
    base = []
    for l in lugares:
        m = motivo_exclusao(l, rev.get(l["id"]), cob.get(l["id"]))
        if m:
            excl[m] += 1
        else:
            base.append(l)
    chave = lambda l: f"{l.get('fonte')}:{l.get('fonte_id')}"       # noqa: E731
    por_chave = {chave(l): l for l in base}

    # ---- contexto: cardápios, redes, imagens, conflitos
    ctx = {"revisao": rev, "territorio": cob, "cardapios": {}, "redes": {}, "imagens": {}, "conflitos": {}, "fotos": {}}
    for c in _json(dados / "cardapios.json", []) or []:
        ctx["cardapios"].setdefault(f"{c.get('lugar_fonte')}:{c.get('lugar_fonte_id')}", []).append(c)
    for r in _json(dados / "redes_sociais.json", []) or []:
        ctx["redes"].setdefault(f"{r.get('lugar_fonte')}:{r.get('lugar_fonte_id')}", []).append(r)
    imagens = _json(dados / "imagens.json", []) or []
    for im in imagens:
        ctx["imagens"].setdefault(f"{im.get('lugar_fonte')}:{im.get('lugar_fonte_id')}", []).append(im)
    for cf in (_json(dados / "omnidata" / "proveniencia.json.gz", {}) or {}).get("conflitos", []):
        ctx["conflitos"].setdefault(cf.get("ref"), []).append(cf)
    ctx["redes_de_franquia"] = redes_de_franquia(base)

    # ---- verificação de imagens (bot Verificação de imagens)
    politicas = yaml.safe_load((RAIZ / "politicas.yml").read_text(encoding="utf-8")) if (RAIZ / "politicas.yml").exists() else {}
    direitos = bool(((politicas or {}).get("imagens") or {}).get("aprovar_direitos_estabelecimento"))
    indice = _json(dados / "fotos" / "indice.json", {}) or {}
    descartadas = _json(dados / "fotos" / "descartadas.json", {}) or {}
    verif = verificar_todas(imagens, por_chave, indice, descartadas, direitos)
    im_por_id = {im.get("id"): im for im in imagens}
    fotos_saida = {}
    for r in verif:
        if r["estado"] in ("verificada", "com_ressalva") and r["chave"] in por_chave and r["chave"] not in fotos_saida:
            im = im_por_id[r["id"]]
            arq = indice[str(r["id"])]["arquivo"]
            fotos_saida[r["chave"]] = {"arquivo": arq, "licenca": im.get("licenca") or "", "autor": im.get("autor") or "", "credito": im.get("creditos_url") or "",
                                       "estado": r["estado"], "fonte": im.get("fonte")}
    ctx["fotos"] = fotos_saida

    # ---- perfis
    perfis = [con.perfil(l, ctx) for l in base]
    for p in perfis:
        if p["chave"] in fotos_saida:
            p["foto_info"] = fotos_saida[p["chave"]]
    docs = [_busca.documento(p, v, zona_de) for p in perfis]
    por_id = {p["id"]: p for p in perfis}

    # ---- vocab (códigos estáveis por faceta)
    facetas = {f: list(v.d[f].keys()) for f in ("tipos", "culinarias", "pratos", "experiencias")}
    cod = {f: {s: i for i, s in enumerate(lst)} for f, lst in facetas.items()}

    def codes(f, lista):
        return [cod[f][e["slug"]] * 8 + ESTADO_COD[e["estado"]] for e in lista if e["slug"] in cod[f]]

    arquivos = {}
    arquivos["vocab.json"] = _grava(saida / "vocab.json", {"versao": v.d.get("versao"), "estados": list(ESTADOS), "facetas": facetas,
                                                           "rotulos": {f: {s: v.d[f][s].get("rotulo", s) for s in lst} for f, lst in facetas.items()},
                                                           "termos": {f: {s: v.d[f][s].get("termos", []) for s in lst} for f, lst in facetas.items()},
                                                           "pratos_culinarias": {s: v.d["pratos"][s].get("culinarias", []) for s in facetas["pratos"]},
                                                           "intencoes": v.d.get("intencoes", {}), "zonas": v.d.get("zonas", {}), "parada": v.d.get("parada", []),
                                                           "tipo_prato": _busca.TIPO_PRATO, "singular": {s: v.d["tipos"][s].get("singular", s) for s in facetas["tipos"]},
                                                           "experiencias_suaves": sorted(_busca.EXPERIENCIAS_SUAVES), "exp_pela_culinaria": _busca.EXP_PELA_CULINARIA,
                                                           "distritos": distritos})
    # ---- índice por zona: [id, nome, tipos, esp, pratos, exp, distrito, lat*1e5, lon*1e5, flags, conf, inicio, horario, bairro]
    por_zona = {z: [] for z in ZONAS}
    for p, d in zip(perfis, docs):
        t = p["territorio"] or {}
        flags = (F_FOTO if d["foto"] else 0) | (F_REDE if d["rede"] else 0) | (F_APROX if p["proveniencia"]["coordenadas"]["estado"] == "inferido" else 0) \
            | (F_SITE if p["site"] else 0) | (F_TEL if p["telefone"] else 0) | (F_HOR if p["horario"] else 0) | (F_BORDA if t.get("status") == "boundary_conflict" else 0) \
            | (F_CARD if p["cardapios"] else 0)
        linha = [p["id"], p["nome"], codes("tipos", p["tipos"]), codes("culinarias", p["especialidades"]), codes("pratos", p["pratos"]),
                 codes("experiencias", p["experiencias"]), int(d["distrito"]), round(p["lat"] * 1e5), round(p["lon"] * 1e5), flags, d["conf"],
                 int(p["inicio_atividade"]) if str(p["inicio_atividade"]).isdigit() else 0, p["horario"] if p["horario"] and len(p["horario"]) <= 120 else "",
                 p["bairro_declarado"][:40]]
        por_zona.setdefault(d["zona"] or "Centro", []).append(linha)
    for z, linhas in por_zona.items():
        linhas.sort(key=lambda x: x[0])
        arquivos[f"indice/z-{z.lower()}.json"] = _grava(saida / "indice" / f"z-{z.lower()}.json", linhas)
    # ---- detalhe por distrito (formato compacto: inteligencia/formato.py)
    por_dist: dict[str, dict] = {}
    for p in perfis:
        dist = str((p["territorio"] or {}).get("distrito"))
        por_dist.setdefault(dist, {})[str(p["id"])] = compactar(p, cod)
    for dist, m in por_dist.items():
        arquivos[f"detalhe/d-{dist}.json"] = _grava(saida / "detalhe" / f"d-{dist}.json", m)
    # ---- território
    metricas = {m["id"]: m for m in (_json(dados / "coverage_metrics.json.gz", {}) or {}).get("metricas", [])}
    cont_dist = Counter(d["distrito"] for d in docs)
    esp_dist: dict[str, Counter] = {}
    for d in docs:
        c = esp_dist.setdefault(d["distrito"], Counter())
        c.update(d["esp"].keys())
        c.update("prato:" + k for k in d["pratos"])
    terr = []
    for dd in distritos:
        m = metricas.get(dd["codigo"]) or {}
        terr.append({"codigo": dd["codigo"], "nome": dd["nome"], "zona": dd["zona"], "subprefeitura": dd["subprefeitura"], "lugares_v2": cont_dist.get(dd["codigo"], 0),
                     "lugares_base": m.get("total_places"), "cobertura": m.get("coverage_score"), "cobertura_status": m.get("coverage_status"),
                     "diversidade": m.get("diversity_score"), "confiabilidade_media": m.get("confiabilidade_media"), "ausentes": m.get("missing_categories", []),
                     "localizacao": m.get("territorial_status", {}), "destaques": [k for k, _ in (esp_dist.get(dd["codigo"]) or Counter()).most_common(6)]})
    arquivos["territorio.json"] = _grava(saida / "territorio.json", terr)
    # ---- roteiros e ranking
    rots = territorial.roteiros(docs)
    arquivos["roteiros.json"] = _grava(saida / "roteiros.json", rots)
    rank = territorial.ranking_conhecimento(docs, por_id)
    arquivos["ranking.json"] = _grava(saida / "ranking.json", {"rotulo": "Mais bem documentados pelo TURIZ (registro mais completo e confiável; não é nota de qualidade)", "distritos": rank})
    # ---- eventos
    ev_raw = (_json(dados / "eventos_v2.json.gz", {}) or {}).get("eventos") or _json(dados / "eventos.json", []) or []
    eventos = []
    for e in ev_raw:
        eventos.append({"id": e.get("id"), "titulo": e.get("titulo"), "descricao": (e.get("descricao") or "")[:400], "inicio": e.get("inicio"), "fim": e.get("fim"),
                        "local": e.get("local_nome"), "endereco": e.get("endereco"), "lat": e.get("lat"), "lon": e.get("lon"), "categoria": e.get("categoria"),
                        "preco_min": e.get("preco_min"), "preco_max": e.get("preco_max"), "gratuito": e.get("gratuito"), "url": e.get("url_oficial") or e.get("url"),
                        "ingresso": e.get("ingresso_url"), "fonte": e.get("fonte"), "estado": estado_evento(e, agora), "data_incerta": bool(e.get("data_incerta")),
                        "lugar": f"{e.get('lugar_fonte')}:{e.get('lugar_fonte_id')}" if e.get("lugar_fonte") else None, "atualizado_em": (e.get("atualizado_em") or "")[:10]})
    arquivos["eventos.json"] = _grava(saida / "eventos.json", eventos)
    arquivos["fontes.json"] = _grava(saida / "fontes.json", _fontes(dados))
    arquivos["imagens.json"] = _grava(saida / "imagens.json", {"politica_direitos_estabelecimento": direitos, "verificacoes": verif})
    if copiar_fotos:
        for f in fotos_saida.values():
            src = dados / "fotos" / f["arquivo"]
            if src.exists():
                (saida / "fotos").mkdir(exist_ok=True)
                shutil.copyfile(src, saida / "fotos" / f["arquivo"])
    # ---- cobertura das facetas (para o relatório e o painel)
    def conta(campo):
        c = Counter()
        for p in perfis:
            for e in p[campo]:
                c[e["estado"]] += 1
        return dict(c)
    resumo = {"gerado_em": agora.isoformat(timespec="seconds"), "base_total": len(lugares), "publicados": len(perfis), "excluidos": dict(excl.most_common()),
              "por_zona": {z: len(l) for z, l in por_zona.items()}, "por_fonte": dict(Counter(l["fonte"] for l in base)),
              "com_especialidade": sum(1 for p in perfis if p["especialidades"]), "com_prato": sum(1 for p in perfis if p["pratos"]),
              "com_experiencia": sum(1 for p in perfis if p["experiencias"]), "com_preco": sum(1 for p in perfis if p["preco"]),
              "com_foto": len(fotos_saida), "fotos_verificacao": dict(Counter(r["estado"] for r in verif)),
              "estados_especialidades": conta("especialidades"), "estados_pratos": conta("pratos"), "estados_experiencias": conta("experiencias"),
              "faixas_confianca": dict(Counter(p["confianca"]["faixa"] for p in perfis)), "roteiros": len(rots),
              "eventos": dict(Counter(e["estado"] for e in eventos)), "fontes": dict(Counter(f.get("estado_central") for f in json.loads((saida / "fontes.json").read_text()))),
              "descobertas_fora_de_rede": sum(1 for d in docs if territorial.descoberta(d))}
    manifest = {**resumo, "formato": 1, "colunas_indice": ["id", "nome", "tipos", "culinarias", "pratos", "experiencias", "distrito", "lat_e5", "lon_e5", "flags", "conf",
                                                           "inicio_atividade", "horario", "bairro_declarado"],
                "codigo_faceta": "slug_index*8 + estado_index (ver vocab.estados)", "flags": {"foto": F_FOTO, "rede": F_REDE, "coordenada_aproximada": F_APROX,
                                                                                               "site": F_SITE, "telefone": F_TEL, "horario": F_HOR, "borda_de_distrito": F_BORDA, "cardapio": F_CARD},
                "creditos": ["Dados © colaboradores do OpenStreetMap, licença ODbL (openstreetmap.org/copyright)", "Receita Federal do Brasil — dados abertos de empresas (nenhum número de inscrição é publicado)",
                             "IBGE — CNEFE 2022 (coordenadas)", "Prefeitura de São Paulo — GeoSampa (distritos)", "Wikimedia Commons (fotos com licença indicada em cada uma)"],
                "arquivos": arquivos}
    _grava(saida / "manifest.json", manifest)
    return resumo
