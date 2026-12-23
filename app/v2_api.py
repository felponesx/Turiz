"""API do TURIZ V2: busca por intenção, perfil explicado, recomendação, roteiros, território, eventos e central de fontes.

Lê os arquivos gerados por `python coletar_inteligencia.py` (diretório TURIZ_V2_DIR, padrão build/v2): os mesmos que o app usa,
então API e app nunca divergem. Sem os arquivos, responde 503 dizendo como gerá-los (não inventa resultado).
Avaliações: POST /v2/avaliacoes exige sessão e uma experiência XP ACEITA do próprio usuário no lugar (uma avaliação por experiência);
nota sem comentário é publicada, comentário passa pela moderação existente (PATCH /avaliacoes/{id})."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from inteligencia import busca as _busca
from inteligencia import territorial
from inteligencia.formato import expandir
from inteligencia.vocab import Vocabulario, norm

from .conta import sessoes
from .conta.sessoes import Autenticado
from .db import get_db
from .models import Avaliacao
from .seguranca import limites
from .seguranca.chaves import exigir_escopo
from .seguranca.entrada import texto_limpo

router = APIRouter(tags=["v2"])
RAIZ = Path(__file__).resolve().parent.parent
_LOCK = threading.Lock()
_ESTADO: dict = {}
ZONAS = ("centro", "norte", "sul", "leste", "oeste")
AVALIACOES = limites.Limitador(int(os.getenv("TURIZ_LIM_AVALIACOES", "10")), 3600, 300, 7200)
DADO_PESSOAL = [re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)"),
                re.compile(r"(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}(?!\d)")]


def diretorio() -> Path:
    return Path(os.getenv("TURIZ_V2_DIR", str(RAIZ / "build" / "v2")))


def _ler(nome: str):
    p = diretorio() / nome
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(503, "Índice V2 ainda não gerado. Rode: python coletar_inteligencia.py") from None


def documento_de_linha(r: list, facetas: dict, estados: list, zona_de: dict) -> dict:
    """Linha do índice -> documento de busca (o app faz a mesma conversão)."""
    def dec(lst, f):
        return {facetas[f][c // 8]: estados[c % 8] for c in lst}
    n = norm(r[1])
    return {"id": r[0], "nome": n, "tokens": n.split(), "end": "", "bairro": norm(r[13]), "tipos": dec(r[2], "tipos"), "esp": dec(r[3], "culinarias"),
            "pratos": dec(r[4], "pratos"), "exp": dec(r[5], "experiencias"), "distrito": str(r[6]), "zona": zona_de.get(str(r[6])), "lat": r[7] / 1e5, "lon": r[8] / 1e5,
            "foto": bool(r[9] & 1), "rede": bool(r[9] & 2), "conf": r[10], "inicio": str(r[11] or ""), "horario": r[12],
            "riqueza": len(r[3]) + len(r[4]) + 2 * len(r[5]) + (3 if r[9] & 1 else 0)}


def estado() -> dict:
    """Carrega índice + vocabulário uma vez (recarrega se o manifest mudar)."""
    man = diretorio() / "manifest.json"
    try:
        marca = man.stat().st_mtime_ns
    except FileNotFoundError:
        raise HTTPException(503, "Índice V2 ainda não gerado. Rode: python coletar_inteligencia.py") from None
    with _LOCK:
        if _ESTADO.get("marca") == marca:
            return _ESTADO
        voc = _ler("vocab.json")
        zona_de = {d["codigo"]: d["zona"] for d in voc["distritos"]}
        linhas, docs = {}, []
        for z in ZONAS:
            for r in _ler(f"indice/z-{z}.json"):
                linhas[r[0]] = r
                docs.append(documento_de_linha(r, voc["facetas"], voc["estados"], zona_de))
        _ESTADO.clear()
        _ESTADO.update(marca=marca, voc=voc, v=Vocabulario(distritos=voc["distritos"]), docs=docs, por_id={d["id"]: d for d in docs}, linhas=linhas,
                       bairros={d["bairro"] for d in docs if d["bairro"]}, nomes_dist={d["codigo"]: d["nome"] for d in voc["distritos"]})
        _detalhe.cache_clear()
        return _ESTADO


@lru_cache(maxsize=24)
def _detalhe(distrito: str) -> dict:
    return _ler(f"detalhe/d-{distrito}.json")


def _resumo(e: dict, i: int, motivos=None) -> dict:
    r = e["linhas"][i]
    out = {"id": i, "nome": r[1], "distrito": e["nomes_dist"].get(str(r[6])), "distrito_codigo": str(r[6]), "bairro_declarado": r[13], "lat": r[7] / 1e5,
           "lon": r[8] / 1e5, "confianca": r[10], "foto": bool(r[9] & 1), "rede": bool(r[9] & 2)}
    if motivos is not None:
        out["motivos"] = motivos
    return out


def _perto(lat, lon):
    if lat is None or lon is None:
        return None
    if not (-24.1 <= lat <= -23.3 and -47.0 <= lon <= -46.3):
        raise HTTPException(422, "coordenada fora da região de São Paulo")
    return (lat, lon)


@router.get("/v2/manifest")
def manifest():
    m = _ler("manifest.json")
    return {k: v for k, v in m.items() if k != "arquivos"}


@router.get("/v2/busca")
def buscar(q: str = Query(..., min_length=1, max_length=120), lat: float | None = Query(None), lon: float | None = Query(None),
           limite: int = Query(20, ge=1, le=50), pagina: int = Query(1, ge=1, le=20)):
    e = estado()
    res = _busca.buscar(texto_limpo(q, 120), e["docs"], e["v"], perto=_perto(lat, lon), limite=limite * pagina, bairros=e["bairros"])
    itens = res["itens"][(pagina - 1) * limite:]
    return {"consulta": res["consulta"], "correcoes": res["correcoes"], "total": res["total"], "pagina": pagina,
            "itens": [_resumo(e, it["id"], it["motivos"]) for it in itens]}


@router.get("/v2/lugares/{lugar_id}")
def lugar(lugar_id: int):
    e = estado()
    if lugar_id not in e["linhas"]:
        raise HTTPException(404, "Lugar não publicado no TURIZ V2")
    r = e["linhas"][lugar_id]
    det = _detalhe(str(r[6])).get(str(lugar_id))
    if det is None:
        raise HTTPException(404, "Detalhe não encontrado")
    return {**_resumo(e, lugar_id), **expandir(det, e["voc"]["facetas"])}


@router.get("/v2/recomendacoes")
def recomendacoes(culinarias: str = Query("", max_length=300), pratos: str = Query("", max_length=300), experiencias: str = Query("", max_length=300),
                  distritos: str = Query("", max_length=300), vistos: str = Query("", max_length=2000), lat: float | None = None, lon: float | None = None,
                  limite: int = Query(20, ge=1, le=40)):
    """Sem histórico no servidor: os sinais vêm do aparelho (o que a pessoa escolheu ou salvou) e não são gravados."""
    e = estado()
    lista = lambda s: [x for x in s.split(",") if re.fullmatch(r"[a-z0-9_]{1,40}", x)]   # noqa: E731
    sinais = {"culinarias": lista(culinarias), "pratos": lista(pratos), "experiencias": lista(experiencias), "distritos": lista(distritos),
              "vistos": [int(x) for x in vistos.split(",") if x.isdigit()][:300]}
    recs = territorial.recomendar(e["docs"], sinais, limite=limite, perto=_perto(lat, lon))
    return {"itens": [_resumo(e, r["id"], r["motivos"]) for r in recs]}


@router.get("/v2/roteiros")
def roteiros(distrito: str | None = Query(None, pattern=r"^\d{1,3}$")):
    rs = _ler("roteiros.json")
    return [r for r in rs if not distrito or r["distrito"] == distrito]


@router.get("/v2/territorio")
def territorio():
    return _ler("territorio.json")


@router.get("/v2/eventos")
def eventos(estado_ev: str | None = Query(None, alias="estado", pattern="^(confirmado|anunciado|cancelado|encerrado|incompleto)$")):
    evs = _ler("eventos.json")
    return [x for x in evs if not estado_ev or x["estado"] == estado_ev]


@router.get("/admin/fontes", dependencies=[Depends(exigir_escopo("moderacao"))])
def central_de_fontes():
    """Central de fontes: os 8 estados (Funcionando, Parcial, Desativada, Aguardando credencial, Aguardando autorização, Bloqueada,
    Com falhas, Substituída por fonte alternativa). Só os NOMES das credenciais que faltam; nunca valores."""
    from omnidata import arquivos
    from omnidata import fontes as F
    reg = F.carregar_registro()
    est = arquivos.ler(arquivos.DADOS_PADRAO, "fontes_estado.json", {}) or {}
    return F.painel(reg, est, hospedado=True)


class NovaAvaliacao(BaseModel):
    lugar_id: int = Field(ge=1)
    nota_comida: int = Field(ge=1, le=5)
    nota_ambiente: int = Field(ge=1, le=5)
    nota_atendimento: int = Field(ge=1, le=5)
    comentario: str = Field(default="", max_length=600)

    @field_validator("comentario")
    @classmethod
    def _limpo(cls, v):
        v = texto_limpo(v, 600)
        if any(p.search(v) for p in DADO_PESSOAL):
            raise ValueError("não escreva dados pessoais (e-mail, telefone ou CPF) no comentário")
        return v


@router.post("/v2/avaliacoes", status_code=201)
def avaliar(b: NovaAvaliacao, request: Request, a: Autenticado = Depends(sessoes.sessao_atual), db: Session = Depends(get_db)):
    from .models import Lugar
    from .xp.modelos import ExperienciaXP
    ok, espera = AVALIACOES.verificar(f"av:{a.usuario.id}")
    if not ok:
        raise HTTPException(429, "Muitas avaliações em pouco tempo.", headers={"Retry-After": str(espera)})
    lugar_db = db.get(Lugar, b.lugar_id)
    if not lugar_db:
        raise HTTPException(404, "Lugar não encontrado")
    refs = (f"api-{lugar_db.id}", f"{lugar_db.fonte}:{lugar_db.fonte_id}")          # o app usa "api-<id>"; integrações usam fonte:id
    exps = db.scalars(select(ExperienciaXP).where(ExperienciaXP.usuario_id == a.usuario.id, ExperienciaXP.lugar_ref.in_(refs),
                                                 ExperienciaXP.status == "aceita").order_by(ExperienciaXP.id)).all()
    if not exps:
        raise HTTPException(403, "Só avalia quem registrou uma experiência aceita neste lugar (XP com nota fiscal).")
    usadas = set(db.scalars(select(Avaliacao.experiencia_ref).where(Avaliacao.experiencia_ref.in_([f"xp:{x.id}" for x in exps]))))
    livre = next((x for x in exps if f"xp:{x.id}" not in usadas), None)
    if not livre:
        raise HTTPException(409, "Cada experiência dá direito a uma avaliação.")
    autor = hashlib.sha256(f"turiz-autor:{a.usuario.id}".encode()).hexdigest()[:24]       # id opaco: não identifica a pessoa
    av = Avaliacao(lugar_fonte=lugar_db.fonte, lugar_fonte_id=lugar_db.fonte_id, experiencia_ref=f"xp:{livre.id}", autor_ref=autor,
                   nota_comida=b.nota_comida, nota_ambiente=b.nota_ambiente, nota_atendimento=b.nota_atendimento, comentario=b.comentario,
                   validada=True, status="pendente" if b.comentario else "publicada")
    db.add(av)
    db.commit()
    return {"id": av.id, "status": av.status, "verificada": True,
            "mensagem": "Avaliação publicada." if av.status == "publicada" else "Avaliação recebida; o comentário passa por moderação antes de aparecer."}
