"""Rotas das integrações: contexto (clima, sol, feriados, CEP, IBGE, fotos), mapas e rotas, transporte, Wikipedia e push.

Todas são de leitura pública, exceto /admin/*. As que chamam APIs externas caem na classe de limite "cara" (veja
seguranca/limites.py) e usam cache, para não gastar cota. Sem chave, respondem 503 explicando qual credencial falta."""
import logging
import math
from typing import Annotated
from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Evento, Lugar
from ..seguranca.chaves import exigir_escopo
from ..seguranca.entrada import IdPositivo
from ..sources import horarios as hor
import threading
import time
from . import base, brasil, contexto, conteudo, geo, notificacoes, pacote, transporte

router = APIRouter()


class SemCoordenadasNoLog(logging.Filter):
    """O log de acesso do uvicorn grava a query string; nestas rotas ela tem coordenadas da pessoa. Corta a query."""
    SENSIVEIS = ("/geo/", "/contexto/", "/transporte/")

    def filter(self, record):
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and "?" in args[2]:
            caminho = args[2].split("?", 1)[0]
            if caminho.startswith(self.SENSIVEIS) or caminho.endswith(("/rota", "/contexto")):
                record.args = args[:2] + (caminho + "?…",) + args[3:]
        return True


logging.getLogger("uvicorn.access").addFilter(SemCoordenadasNoLog())
Lat = Annotated[float, Query(ge=-90, le=90)]
Lon = Annotated[float, Query(ge=-180, le=180)]
MODO = "^(a_pe|carro|bicicleta)$"


def _rodar(f, *a, **kw):
    try:
        return f(*a, **kw)
    except base.Indisponivel as exc:
        raise HTTPException(exc.codigo, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))


def _lugar(db, lugar_id) -> Lugar:
    l = db.get(Lugar, lugar_id)
    if not l:
        raise HTTPException(404, "Não encontrado")
    return l


def _opcional(f, *a, **kw):
    """Para respostas agregadas: um provedor fora do ar não derruba a resposta inteira."""
    try:
        return f(*a, **kw)
    except (base.Indisponivel, ValueError) as exc:
        # o detalhe (que pode trazer pedaços da resposta do provedor) fica só no log; o cliente recebe um aviso fixo
        logging.getLogger(__name__).warning("integração indisponível em %s: %s", getattr(f, "__name__", "?"), exc)
        return {"indisponivel": "serviço indisponível agora"}


# ------------------------------------------------------------------ status
@router.get("/admin/integracoes", dependencies=[Depends(exigir_escopo("moderacao"))])
def status_integracoes():
    """Quais APIs estão ativas e quais aguardam chave. Nunca mostra o valor das chaves."""
    itens = [p.status() for p in sorted(base.PROVEDORES.values(), key=lambda p: (p.categoria, p.nome))]
    return {"desligadas": base.desligadas(), "total": len(itens), "configuradas": sum(1 for i in itens if i["configurado"]),
            "aguardando_chave": [i["id"] for i in itens if not i["configurado"]], "provedores": itens}


@router.get("/integracoes/disponiveis")
def disponiveis():
    """Público: só diz ao app quais recursos mostrar (sim/não). Não revela nomes de variáveis nem valores."""
    from . import ia
    ok = not base.desligadas()
    tem = lambda *ps: ok and any(p.configurado() for p in ps)  # noqa: E731
    return {"contexto": ok, "rota_carro": tem(geo.TOMTOM, geo.ORS), "rota_a_pe": tem(geo.ORS, geo.TOMTOM), "isocrona": tem(geo.ORS),
            "autocompletar": tem(geo.GEOAPIFY), "buscar_endereco": ok, "onibus": tem(transporte.SPTRANS),
            "fotos_ilustrativas": tem(conteudo.PEXELS, conteudo.UNSPLASH), "busca_ia": tem(ia.GEMINI)}


_PACOTE: dict = {}
_PACOTE_LOCK = threading.Lock()


@router.get("/integracoes/pacote")
def pacote_do_app(db: Session = Depends(get_db)):
    """Público: tudo o que o Turiz visual mostra das integrações, montado de uma vez no servidor (clima de 16 dias, sol, feriados,
    Wikipedia dos lugares, links suspeitos e quais recursos ao vivo existem). Mesmo formato do bloco embutido na página publicada.
    Cache de 30 minutos: várias pessoas abrindo o app não multiplicam as chamadas aos provedores."""
    with _PACOTE_LOCK:
        hit = _PACOTE.get("p")
        if hit and time.monotonic() - hit[0] < 1800:
            return hit[1]
        lugares = db.execute(select(Lugar.id, Lugar.fonte, Lugar.extra, Lugar.lat).where(Lugar.fonte == "osm")).mappings().all()
        p = pacote.montar(pacote.wikidata_dos_lugares(lugares), recursos=disponiveis())
        _PACOTE["p"] = (time.monotonic(), p)
        return p


def limpar_cache_pacote():
    _PACOTE.clear()


# ------------------------------------------------------------------ contexto
@router.get("/contexto/clima")
def clima(lat: Lat, lon: Lon, dias: int = Query(3, ge=1, le=16)):
    return _rodar(contexto.clima, lat, lon, dias)


@router.get("/contexto/sol")
def sol(lat: Lat, lon: Lon, data: date | None = None):
    return _rodar(contexto.sol, lat, lon, data)


@router.get("/contexto/feriados")
def feriados(ano: int | None = Query(None, ge=2000, le=2100), uf: str = Query("SP", pattern="^[A-Za-z]{2}$")):
    return _rodar(contexto.feriados, ano or datetime.now(contexto.FUSO).year, uf)


@router.get("/contexto/cep/{cep}")
def cep(cep: str):
    return _rodar(brasil.cep, cep)


@router.get("/contexto/municipios")
def municipios(uf: str = Query("SP", pattern="^[A-Za-z]{2}$")):
    return _rodar(brasil.municipios, uf)


@router.get("/contexto/distritos")
def distritos(municipio: int = Query(brasil.SAO_PAULO_IBGE, ge=1000000, le=9999999)):
    return _rodar(brasil.distritos, municipio)


@router.get("/contexto/malha")
def malha(municipio: int = Query(brasil.SAO_PAULO_IBGE, ge=1000000, le=9999999), por_distrito: bool = True):
    return _rodar(brasil.malha, municipio, por_distrito)


@router.get("/contexto/fotos")
def fotos(categoria: str = Query("evento", pattern="^[a-z_]{2,30}$"), n: int = Query(6, ge=1, le=15)):
    return _rodar(conteudo.fotos, categoria, n)


# ------------------------------------------------------------------ mapas e rotas
@router.get("/geo/buscar")
def geo_buscar(q: str = Query(..., min_length=3, max_length=200), limite: int = Query(5, ge=1, le=10)):
    return _rodar(geo.buscar, q, limite)


@router.get("/geo/autocompletar")
def geo_autocompletar(q: str = Query(..., min_length=3, max_length=200), limite: int = Query(5, ge=1, le=10)):
    return _rodar(geo.autocompletar, q, limite)


@router.get("/geo/reverso")
def geo_reverso(lat: Lat, lon: Lon):
    return _rodar(geo.reverso, lat, lon)


@router.get("/geo/rota")
def geo_rota(de_lat: Lat, de_lon: Lon, para_lat: Lat, para_lon: Lon, modo: str = Query("a_pe", pattern=MODO)):
    return _rodar(geo.rota, (de_lat, de_lon), (para_lat, para_lon), modo)


def exibivel(l: Lugar) -> bool:
    """Mesma regra do app publicado (frontend/build_api_all.py): Censo IBGE, nomes que só dizem o tipo e lugares encerrados
    ficam no banco e no painel, mas não na lista para o público."""
    ex = l.extra or {}
    return bool((l.nome or "").strip()) and l.fonte != "ibge" and not ex.get("sem_nome_comercial") and not ex.get("nome_generico") \
        and ex.get("ativo") is not False


def _lugares_resumo(itens, origem=None):
    out = []
    for l in itens:
        d = {"id": l.id, "nome": l.nome, "tipo": l.tipo, "endereco": l.endereco, "bairro": l.bairro, "culinaria": l.culinaria, "lat": l.lat, "lon": l.lon,
             "aberto_agora": hor.aberto_agora(hor.parse(l.horario)) if l.horario else None}
        if origem:
            d["distancia_m"] = round(geo.distancia_m(origem[0], origem[1], l.lat, l.lon))
        out.append(d)
    return out


@router.get("/geo/isocrona")
def geo_isocrona(lat: Lat, lon: Lon, minutos: int = Query(15, ge=1, le=60), modo: str = Query("a_pe", pattern=MODO),
                 com_lugares: bool = True, tipo: str | None = Query(None, pattern="^(restaurante|bar)$"), limit: int = Query(200, ge=1, le=1000),
                 todos: bool = Query(False, description="inclui Censo IBGE e nomes genéricos"), db: Session = Depends(get_db)):
    """Área alcançável em X minutos e (opcional) os lugares do Turiz dentro dela."""
    iso = _rodar(geo.isocrona, lat, lon, minutos, modo)
    if com_lugares and iso.get("geometria"):
        cx = geo.caixa(iso["geometria"])
        dentro = []
        if cx:
            st = select(Lugar).where(Lugar.lat.between(cx[0], cx[2]), Lugar.lon.between(cx[1], cx[3]))
            if tipo:
                st = st.where(Lugar.tipo == tipo)
            dentro = [l for l in db.scalars(st) if (todos or exibivel(l)) and geo.ponto_no_poligono(l.lat, l.lon, iso["geometria"])]
            dentro.sort(key=lambda l: geo.distancia_m(lat, lon, l.lat, l.lon))
        iso["total_lugares"] = len(dentro)
        iso["lugares"] = _lugares_resumo(dentro[:limit], (lat, lon))
    return iso


@router.get("/geo/proximos")
def geo_proximos(lat: Lat, lon: Lon, raio_m: int = Query(1000, ge=50, le=10000),
                 tipo: str | None = Query(None, pattern="^(restaurante|bar)$"), aberto_agora: bool | None = None,
                 limit: int = Query(50, ge=1, le=200), todos: bool = Query(False, description="inclui Censo IBGE e nomes genéricos"),
                 db: Session = Depends(get_db)):
    """"Perto de mim": lugares do Turiz num raio, do mais perto ao mais longe. Não chama API externa."""
    dlat = raio_m / 111_320
    dlon = raio_m / (111_320 * max(0.01, math.cos(math.radians(lat))))
    st = select(Lugar).where(Lugar.lat.between(lat - dlat, lat + dlat), Lugar.lon.between(lon - dlon, lon + dlon))
    if tipo:
        st = st.where(Lugar.tipo == tipo)
    perto = [(geo.distancia_m(lat, lon, l.lat, l.lon), l) for l in db.scalars(st) if todos or exibivel(l)]
    perto = sorted([x for x in perto if x[0] <= raio_m], key=lambda x: x[0])
    itens = _lugares_resumo([l for _, l in perto], (lat, lon))
    if aberto_agora is not None:
        itens = [i for i in itens if i["aberto_agora"] is aberto_agora]
    return {"total": len(itens), "itens": itens[:limit]}


# ------------------------------------------------------------------ transporte
@router.get("/transporte/paradas")
def paradas(termo: str = Query(..., min_length=2, max_length=100)):
    return _rodar(transporte.paradas, termo)


@router.get("/transporte/previsao/{codigo_parada}")
def previsao(codigo_parada: IdPositivo):
    return _rodar(transporte.previsao, codigo_parada)


# ------------------------------------------------------------------ por lugar / evento
@router.get("/lugares/{lugar_id}/wikipedia")
def wikipedia_do_lugar(lugar_id: IdPositivo, db: Session = Depends(get_db)):
    l = _lugar(db, lugar_id)
    return _rodar(conteudo.wikipedia_por_wikidata, (l.extra or {}).get("wikidata", ""))


@router.get("/lugares/{lugar_id}/rota")
def rota_ate_lugar(lugar_id: IdPositivo, de_lat: Lat, de_lon: Lon, modo: str = Query("a_pe", pattern=MODO),
                   db: Session = Depends(get_db)):
    l = _lugar(db, lugar_id)
    if l.lat is None or l.lon is None:
        raise HTTPException(422, "lugar sem coordenadas")
    return _rodar(geo.rota, (de_lat, de_lon), (l.lat, l.lon), modo)


@router.get("/lugares/{lugar_id}/contexto")
def contexto_do_lugar(lugar_id: IdPositivo, db: Session = Depends(get_db)):
    """Tudo que ajuda a decidir "vou agora?": clima, pôr do sol, feriado de hoje e resumo da Wikipedia (quando houver)."""
    l = _lugar(db, lugar_id)
    hoje = datetime.now(contexto.FUSO).date()
    out = {"lugar_id": l.id, "feriado_hoje": contexto.feriado_em(hoje)}
    if l.lat is not None and l.lon is not None:
        out["clima"] = _opcional(contexto.clima, l.lat, l.lon, 1)
        out["sol"] = _opcional(contexto.sol, l.lat, l.lon, hoje)
    qid = (l.extra or {}).get("wikidata", "")
    out["wikipedia"] = _opcional(conteudo.wikipedia_por_wikidata, qid) if qid else None
    return out


@router.get("/eventos/{evento_id}/contexto")
def contexto_do_evento(evento_id: IdPositivo, db: Session = Depends(get_db)):
    """Previsão do tempo para o dia do evento (até 16 dias antes), pôr do sol e se cai em feriado."""
    e = db.get(Evento, evento_id)
    if not e:
        raise HTTPException(404, "evento não encontrado")
    out = {"evento_id": e.id, "clima": None, "sol": None, "feriado": None}
    if e.inicio:
        inicio = e.inicio if e.inicio.tzinfo else e.inicio.replace(tzinfo=timezone.utc)      # SQLite devolve sem fuso (UTC)
        dia = inicio.astimezone(contexto.FUSO).date()
        out["feriado"] = contexto.feriado_em(dia)
        if e.lat is not None and e.lon is not None:
            out["clima"] = _opcional(contexto.clima_no_dia, e.lat, e.lon, inicio)
            out["sol"] = _opcional(contexto.sol, e.lat, e.lon, dia)
    return out


# ------------------------------------------------------------------ push
class Aviso(BaseModel):
    titulo: str = Field(min_length=2, max_length=60)
    mensagem: str = Field(min_length=2, max_length=180)
    url: str = Field(default="", max_length=400)
    tags: dict[str, str] | None = None


@router.post("/admin/notificar", dependencies=[Depends(exigir_escopo("admin"))])
def notificar(a: Aviso):
    """Envia um push pelo OneSignal (para todos ou para quem tem as tags informadas)."""
    if a.tags and len(a.tags) > 5:
        raise HTTPException(422, "no máximo 5 tags")
    return _rodar(notificacoes.enviar, a.titulo, a.mensagem, a.url, a.tags)
