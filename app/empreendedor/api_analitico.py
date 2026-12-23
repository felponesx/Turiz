"""Analítico do painel: entrada anônima de eventos, visão geral, fluxo de pessoas, inteligência de mercado e marketing.

Princípios: (1) nada identifica pessoa: o evento não tem usuário nem IP e o 'visitante' é um hash que muda todo dia; (2) a empresa vê só os eventos dela
e agregados do mercado que passam de limites mínimos (grupos pequenos nunca aparecem, para ninguém ser identificado); (3) falta de dado vira aviso, nunca número inventado;
(4) clique no endereço NÃO é visita: visita só existe quando o estabelecimento confirma um cupom no balcão."""
import hashlib
import hmac
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from statistics import median
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Lugar
from ..seguranca import config, limites
from ..seguranca.ip import cliente_ip
from . import schemas as S
from .api_empresa import usuario_opcional
from .modelos import (AnaliticoEvento, CupomResgate, Empresa, EmpresaCampanha, EmpresaCupom, EmpresaItem, EmpresaMembro, EmpresaPublicacao, agora)
from .permissoes import Ctx, com_permissao
from .servicos import BR, PeriodoInvalido, empresa_publica, hoje_br, iso, periodo, periodo_anterior, variacao_pct

router_evento = APIRouter(prefix="/analitico")
router = APIRouter(prefix="/empreendedor/empresas/{empresa_id}")

# limites mínimos para qualquer número do mercado aparecer
MIN_LUGARES, MIN_PESSOAS, MAX_DOMINANCIA = 3, 10, 0.8
MIN_PARES, MIN_PESSOAS_PARES = 5, 30
_POR_ALVO = limites.Limitador(3, 3600, 60, 600)         # o mesmo aparelho/IP não infla o mesmo número: no máximo 3 do mesmo evento no mesmo alvo por hora

TIPOS_COM_EMPRESA = {"item_view", "publicacao_view", "publicacao_click", "publicacao_salvar", "publicacao_compartilhar", "cupom_view", "campanha_impressao", "campanha_clique"}


def hash_visitante(bruto: str, dia: date) -> str:
    return hmac.new(config.segredo_hmac(), f"visitante:{dia.isoformat()}:{bruto}".encode(), hashlib.sha256).hexdigest()[:24]


def _primeiro_termo(culinaria: str) -> str:
    return (culinaria or "").replace(";", ",").split(",")[0].strip().lower()[:80]


def _campos_empresa(e: Empresa) -> dict:
    return {"empresa_id": e.id, "categoria": e.categoria, "bairro": e.bairro, "termo": (e.subcategoria or "").strip().lower()[:80],
            "lugar_ref": str(e.lugar_id) if e.lugar_id else f"e{e.id}"}


def registrar_evento_servidor(db: Session, tipo: str, e: Empresa, ref_id: int | None = None, visitante: str = "", termo: str = "") -> None:
    """Evento criado pelo próprio servidor (resgate/uso de cupom, visita confirmada). Não vem do cliente, então não dá para falsificar pelo endpoint público."""
    agora_br = datetime.now(BR)
    campos = _campos_empresa(e)
    if termo:
        campos["termo"] = termo
    db.add(AnaliticoEvento(tipo=tipo, ref_id=ref_id, visitante_hash=hash_visitante(visitante or "servidor", agora_br.date()), dia=agora_br.date(), hora=agora_br.hour, **campos))


# ============================================================ entrada anônima (app do consumidor)
@router_evento.post("/evento", status_code=202)
def receber_evento(b: S.EventoEntrada, request: Request, db: Session = Depends(get_db)):
    """Sempre responde 202, tenha gravado ou não: ninguém descobre por aqui quais empresas existem ou estão aprovadas."""
    empresa = lugar = None
    if b.empresa_id:
        empresa = db.get(Empresa, b.empresa_id)
    else:
        ref = b.lugar_ref[4:] if b.lugar_ref.startswith("api-") else b.lugar_ref
        if not ref.isdigit() or len(ref) > 9:
            return {"ok": True}
        lugar = db.get(Lugar, int(ref))
        if lugar is None:
            return {"ok": True}
        empresa = db.scalar(select(Empresa).where(Empresa.lugar_id == lugar.id))
    if empresa is None and lugar is None:
        return {"ok": True}
    if empresa is not None and not empresa_publica(empresa):
        if lugar is None:
            return {"ok": True}
        empresa = None                                       # lugar cujo dono ainda não foi aprovado: conta só como interesse agregado no mercado
    if b.tipo in TIPOS_COM_EMPRESA and empresa is None:
        return {"ok": True}
    if b.tipo.startswith("campanha_"):
        return {"ok": True}                                  # não existe veiculação paga: nenhuma impressão/clique de campanha pode ser real
    termo, ref_id = "", b.ref_id
    if empresa is not None and b.tipo in TIPOS_COM_EMPRESA:
        if b.tipo == "item_view":
            i = db.scalar(select(EmpresaItem).where(EmpresaItem.id == (ref_id or 0), EmpresaItem.empresa_id == empresa.id, EmpresaItem.status == "publicado", EmpresaItem.excluido_em.is_(None)))
            if i is None:
                return {"ok": True}
            termo = (i.categoria_gastronomica or empresa.subcategoria or "").strip().lower()[:80]
        elif b.tipo.startswith("publicacao_"):
            if not db.scalar(select(EmpresaPublicacao.id).where(EmpresaPublicacao.id == (ref_id or 0), EmpresaPublicacao.empresa_id == empresa.id, EmpresaPublicacao.status == "publicada", EmpresaPublicacao.excluido_em.is_(None))):
                return {"ok": True}
        elif b.tipo == "cupom_view":
            if not db.scalar(select(EmpresaCupom.id).where(EmpresaCupom.id == (ref_id or 0), EmpresaCupom.empresa_id == empresa.id, EmpresaCupom.status == "ativo", EmpresaCupom.excluido_em.is_(None))):
                return {"ok": True}
    elif b.tipo not in TIPOS_COM_EMPRESA:
        ref_id = None
    # a equipe da própria empresa não conta como público (senão ela inflaria os próprios números ao testar)
    if empresa is not None:
        a = usuario_opcional(request, db)
        if a is not None and db.scalar(select(EmpresaMembro.id).where(EmpresaMembro.empresa_id == empresa.id, EmpresaMembro.usuario_id == a.usuario.id)):
            return {"ok": True}
    agora_br = datetime.now(BR)
    dia, hora = agora_br.date(), agora_br.hour
    ip = cliente_ip(request)
    bruto = b.visitante or f"{ip}|{request.headers.get('user-agent', '')[:120]}"
    vh = hash_visitante(bruto, dia)
    if empresa is not None:
        campos = _campos_empresa(empresa)
        if termo:
            campos["termo"] = termo
    else:
        campos = {"empresa_id": None, "categoria": (lugar.tipo or "")[:60], "bairro": (lugar.bairro or "")[:120], "termo": _primeiro_termo(lugar.culinaria), "lugar_ref": str(lugar.id)}
    ja = db.scalar(select(AnaliticoEvento.id).where(AnaliticoEvento.tipo == b.tipo, AnaliticoEvento.lugar_ref == campos["lugar_ref"], AnaliticoEvento.visitante_hash == vh,
                                                    AnaliticoEvento.dia == dia, AnaliticoEvento.hora == hora, AnaliticoEvento.ref_id.is_(None) if ref_id is None else AnaliticoEvento.ref_id == ref_id))
    if ja:
        return {"ok": True}                                  # mesma pessoa, mesma hora, mesmo alvo: conta uma vez
    if not _POR_ALVO.verificar(f"{hash_visitante(ip, dia)}|{b.tipo}|{campos['lugar_ref']}|{ref_id}")[0]:
        return {"ok": True}                                  # só eventos novos contam para o limite do IP
    db.add(AnaliticoEvento(tipo=b.tipo, ref_id=ref_id, visitante_hash=vh, dia=dia, hora=hora, **campos))
    db.commit()
    return {"ok": True}


# ============================================================ consultas da empresa
def _periodo(nome: str, de: date | None, ate: date | None) -> tuple[date, date]:
    try:
        return periodo(nome, de, ate)
    except PeriodoInvalido as exc:
        raise HTTPException(422, str(exc))


def _contagens(db: Session, empresa_id: int, ini: date, fim: date) -> dict[str, dict]:
    linhas = db.execute(select(AnaliticoEvento.tipo, func.count(AnaliticoEvento.id), func.count(func.distinct(AnaliticoEvento.visitante_hash)))
                        .where(AnaliticoEvento.empresa_id == empresa_id, AnaliticoEvento.dia >= ini, AnaliticoEvento.dia <= fim).group_by(AnaliticoEvento.tipo)).all()
    return {t: {"eventos": n, "pessoas": p} for t, n, p in linhas}


def _metrica(atual: dict, anterior: dict, tipo: str, campo: str = "eventos") -> dict:
    a, p = atual.get(tipo, {}).get(campo, 0), anterior.get(tipo, {}).get(campo, 0)
    return {"valor": a, "anterior": p, "variacao_pct": variacao_pct(a, p)}


def _soma(dic: dict, tipos: tuple[str, ...], campo: str = "eventos") -> int:
    return sum(dic.get(t, {}).get(campo, 0) for t in tipos)


INTERACOES = ("endereco_click", "rota_aberta", "interesse", "publicacao_click", "publicacao_salvar", "publicacao_compartilhar")


@router.get("/visao-geral")
def visao_geral(periodo_nome: str = Query("30d", alias="periodo"), de: date | None = None, ate: date | None = None, ctx: Ctx = Depends(com_permissao("ver_metricas"))):
    db, e = ctx.db, ctx.empresa
    ini, fim = _periodo(periodo_nome, de, ate)
    pini, pfim = periodo_anterior(ini, fim)
    atual, ant = _contagens(db, e.id, ini, fim), _contagens(db, e.id, pini, pfim)
    total_eventos = sum(v["eventos"] for v in atual.values())

    # série diária (zeros incluídos, para o gráfico não "pular" dias)
    por_dia = defaultdict(lambda: {"visualizacoes": 0, "pessoas": 0, "interacoes": 0})
    for dia, tipo, n, p in db.execute(select(AnaliticoEvento.dia, AnaliticoEvento.tipo, func.count(AnaliticoEvento.id), func.count(func.distinct(AnaliticoEvento.visitante_hash)))
                                      .where(AnaliticoEvento.empresa_id == e.id, AnaliticoEvento.dia >= ini, AnaliticoEvento.dia <= fim).group_by(AnaliticoEvento.dia, AnaliticoEvento.tipo)).all():
        if tipo == "perfil_view":
            por_dia[dia]["visualizacoes"] += n
            por_dia[dia]["pessoas"] += p
        if tipo in INTERACOES:
            por_dia[dia]["interacoes"] += n
    serie, d = [], ini
    while d <= fim:
        serie.append({"dia": d.isoformat(), **por_dia[d]})
        d += timedelta(days=1)

    # pratos mais vistos e tendência (atual × período anterior)
    def itens_vistos(i, f):
        return dict(db.execute(select(AnaliticoEvento.ref_id, func.count(AnaliticoEvento.id)).where(AnaliticoEvento.empresa_id == e.id, AnaliticoEvento.tipo == "item_view", AnaliticoEvento.dia >= i, AnaliticoEvento.dia <= f,
                                                                                                   AnaliticoEvento.ref_id.is_not(None)).group_by(AnaliticoEvento.ref_id)).all())
    v_atual, v_ant = itens_vistos(ini, fim), itens_vistos(pini, pfim)
    nomes = {i.id: i.nome for i in db.scalars(select(EmpresaItem).where(EmpresaItem.empresa_id == e.id, EmpresaItem.id.in_(set(v_atual) | set(v_ant))))} if (v_atual or v_ant) else {}
    pratos = [{"id": k, "nome": nomes.get(k, "Item removido"), "visualizacoes": n, "anterior": v_ant.get(k, 0), "variacao_pct": variacao_pct(n, v_ant.get(k, 0))}
              for k, n in sorted(v_atual.items(), key=lambda kv: -kv[1])[:10]]
    movimento = [{"id": k, "nome": nomes.get(k, "Item removido"), "atual": v_atual.get(k, 0), "anterior": v_ant.get(k, 0), "variacao_pct": variacao_pct(v_atual.get(k, 0), v_ant.get(k, 0))}
                 for k in set(v_atual) | set(v_ant)]
    movimento = [m for m in movimento if m["variacao_pct"] is not None]
    ganhando = sorted([m for m in movimento if m["variacao_pct"] >= 20], key=lambda m: -m["variacao_pct"])[:5]
    perdendo = sorted([m for m in movimento if m["variacao_pct"] <= -20], key=lambda m: m["variacao_pct"])[:5]

    # publicações que geraram acesso
    pubs = db.execute(select(AnaliticoEvento.ref_id, AnaliticoEvento.tipo, func.count(AnaliticoEvento.id)).where(AnaliticoEvento.empresa_id == e.id, AnaliticoEvento.tipo.like("publicacao_%"),
                                                                                                                AnaliticoEvento.dia >= ini, AnaliticoEvento.dia <= fim, AnaliticoEvento.ref_id.is_not(None))
                      .group_by(AnaliticoEvento.ref_id, AnaliticoEvento.tipo)).all()
    soma_pub = defaultdict(lambda: {"visualizacoes": 0, "interacoes": 0})
    for rid, tipo, n in pubs:
        soma_pub[rid]["visualizacoes" if tipo == "publicacao_view" else "interacoes"] += n
    titulos = {p.id: (p.titulo or p.tipo) for p in db.scalars(select(EmpresaPublicacao).where(EmpresaPublicacao.empresa_id == e.id, EmpresaPublicacao.id.in_(list(soma_pub))))} if soma_pub else {}
    publicacoes_top = sorted([{"id": k, "titulo": titulos.get(k, "Publicação removida"), **v} for k, v in soma_pub.items()], key=lambda x: -(x["visualizacoes"] + x["interacoes"]))[:5]

    ini_dt = datetime.combine(ini, datetime.min.time(), BR).astimezone(timezone.utc)
    fim_dt = datetime.combine(fim + timedelta(days=1), datetime.min.time(), BR).astimezone(timezone.utc)
    publicadas = db.scalar(select(func.count(EmpresaPublicacao.id)).where(EmpresaPublicacao.empresa_id == e.id, EmpresaPublicacao.excluido_em.is_(None), EmpresaPublicacao.status == "publicada",
                                                                          EmpresaPublicacao.publicada_em >= ini_dt, EmpresaPublicacao.publicada_em < fim_dt)) or 0
    cupons_ativos = db.scalar(select(func.count(EmpresaCupom.id)).where(EmpresaCupom.empresa_id == e.id, EmpresaCupom.status == "ativo", EmpresaCupom.excluido_em.is_(None))) or 0
    teve_cupom = bool(db.scalar(select(EmpresaCupom.id).where(EmpresaCupom.empresa_id == e.id, EmpresaCupom.excluido_em.is_(None)).limit(1)))
    avisos = []
    if not empresa_publica(e):
        avisos.append("O perfil ainda não está visível ao público, então não há acessos para medir. Os números aparecem depois da aprovação do cadastro.")
    elif total_eventos == 0:
        avisos.append("Ainda não há dados neste período.")
    return {
        "periodo": {"nome": periodo_nome, "inicio": ini.isoformat(), "fim": fim.isoformat(), "anterior_inicio": pini.isoformat(), "anterior_fim": pfim.isoformat()},
        "tem_dados": total_eventos > 0,
        "metricas": {
            "visualizacoes_perfil": _metrica(atual, ant, "perfil_view"),
            "pessoas_alcancadas": _metrica(atual, ant, "perfil_view", "pessoas"),
            "visualizacoes_pratos": _metrica(atual, ant, "item_view"),
            "cliques_endereco": _metrica(atual, ant, "endereco_click"),
            "aberturas_localizacao": _metrica(atual, ant, "endereco_view"),
            "rotas_abertas": _metrica(atual, ant, "rota_aberta"),
            "interesse_em_visitar": _metrica(atual, ant, "interesse"),
            "cupons_resgatados": _metrica(atual, ant, "cupom_resgate"),
            "cupons_utilizados": _metrica(atual, ant, "cupom_uso"),
            "visitas_atribuidas": {**_metrica(atual, ant, "visita_confirmada"), "mensuravel": teve_cupom},
            "publicacoes_publicadas": {"valor": publicadas}, "cupons_ativos": {"valor": cupons_ativos},
        },
        "pessoas_observacao": "Pessoas = aparelhos distintos por dia, somados no período. A mesma pessoa em dias diferentes conta mais de uma vez (por privacidade, o app não reconhece quem volta).",
        "serie": serie, "pratos_top": pratos, "tendencias": {"ganhando_interesse": ganhando, "perdendo_interesse": perdendo}, "publicacoes_top": publicacoes_top, "avisos": avisos,
    }


@router.get("/fluxo")
def fluxo_de_pessoas(periodo_nome: str = Query("30d", alias="periodo"), de: date | None = None, ate: date | None = None, ctx: Ctx = Depends(com_permissao("ver_metricas"))):
    """Separa o que a pessoa FEZ: viu o perfil, demonstrou interesse, clicou no endereço, abriu a rota, visita confirmada. Cada etapa é um sinal próprio:
    clicar no endereço não prova que a pessoa foi ao local."""
    db, e = ctx.db, ctx.empresa
    ini, fim = _periodo(periodo_nome, de, ate)
    c = _contagens(db, e.id, ini, fim)
    etapas = [("perfil_view", "Viu o perfil"), ("interesse", "Demonstrou interesse em visitar"), ("endereco_click", "Clicou no endereço"),
              ("rota_aberta", "Abriu a rota no mapa"), ("visita_confirmada", "Visita confirmada pelo estabelecimento")]
    por_hora = [0] * 24
    por_semana = [0] * 7
    for dia, hora, n in db.execute(select(AnaliticoEvento.dia, AnaliticoEvento.hora, func.count(AnaliticoEvento.id)).where(AnaliticoEvento.empresa_id == e.id, AnaliticoEvento.tipo == "perfil_view",
                                                                                                                         AnaliticoEvento.dia >= ini, AnaliticoEvento.dia <= fim).group_by(AnaliticoEvento.dia, AnaliticoEvento.hora)).all():
        por_hora[hora] += n
        por_semana[dia.weekday()] += n
    return {"periodo": {"inicio": ini.isoformat(), "fim": fim.isoformat()}, "tem_dados": any(c.get(t, {}).get("eventos") for t, _ in etapas),
            "etapas": [{"tipo": t, "rotulo": r, "eventos": c.get(t, {}).get("eventos", 0), "pessoas": c.get(t, {}).get("pessoas", 0)} for t, r in etapas],
            "por_hora": por_hora, "por_dia_semana": por_semana,
            "observacao": "A visita só é confirmada quando o estabelecimento valida um cupom no balcão. O Turiz não rastreia a localização das pessoas."}


# ------------------------------------------------------------ mercado
def _grupos(db: Session, dimensao, tipo: str, ini: date, fim: date, minimo_termo: bool = False) -> dict[str, dict]:
    """Agrupa por categoria/bairro/termo e só devolve grupos com lugares e pessoas suficientes e sem um único lugar dominando."""
    q = select(dimensao, AnaliticoEvento.lugar_ref, func.count(AnaliticoEvento.id)).where(AnaliticoEvento.tipo == tipo, AnaliticoEvento.dia >= ini, AnaliticoEvento.dia <= fim, dimensao != "")\
        .group_by(dimensao, AnaliticoEvento.lugar_ref)
    por_grupo = defaultdict(dict)
    for nome, lugar, n in db.execute(q):
        por_grupo[nome][lugar] = n
    if not por_grupo:
        return {}
    pessoas = dict(db.execute(select(dimensao, func.count(func.distinct(AnaliticoEvento.visitante_hash))).where(AnaliticoEvento.tipo == tipo, AnaliticoEvento.dia >= ini, AnaliticoEvento.dia <= fim, dimensao != "")
                              .group_by(dimensao)).all())
    saida = {}
    for nome, lugares in por_grupo.items():
        total = sum(lugares.values())
        if len(lugares) >= MIN_LUGARES and pessoas.get(nome, 0) >= MIN_PESSOAS and max(lugares.values()) / total <= MAX_DOMINANCIA:
            saida[nome] = {"visualizacoes": total, "pessoas": pessoas[nome], "lugares": len(lugares)}
    return saida


def _ranking(db: Session, dimensao, tipo: str, ini, fim, pini, pfim) -> list[dict]:
    atual, ant = _grupos(db, dimensao, tipo, ini, fim), _grupos(db, dimensao, tipo, pini, pfim)
    linhas = [{"nome": k, **v, "variacao_pct": variacao_pct(v["visualizacoes"], ant[k]["visualizacoes"]) if k in ant else None} for k, v in atual.items()]
    return sorted(linhas, key=lambda x: -x["visualizacoes"])[:10]


@router.get("/mercado")
def mercado(periodo_nome: str = Query("30d", alias="periodo"), de: date | None = None, ate: date | None = None, ctx: Ctx = Depends(com_permissao("ver_mercado"))):
    """Tendências agregadas do Turiz inteiro (não só desta empresa). Cada grupo só aparece com ≥3 lugares, ≥10 pessoas e nenhum lugar com mais de 80% das visualizações."""
    db, e = ctx.db, ctx.empresa
    ini, fim = _periodo(periodo_nome, de, ate)
    pini, pfim = periodo_anterior(ini, fim)
    A = AnaliticoEvento
    categorias = _ranking(db, A.categoria, "perfil_view", ini, fim, pini, pfim)
    culinarias = _ranking(db, A.termo, "perfil_view", ini, fim, pini, pfim)
    pratos = _ranking(db, A.termo, "item_view", ini, fim, pini, pfim)
    bairros = _ranking(db, A.bairro, "perfil_view", ini, fim, pini, pfim)
    crescimento = sorted([{"dimensao": d, **x} for d, lst in (("categoria", categorias), ("culinaria", culinarias), ("prato", pratos), ("bairro", bairros)) for x in lst if x["variacao_pct"] is not None],
                         key=lambda x: -x["variacao_pct"])[:8]
    suficiente = bool(categorias or culinarias or pratos or bairros)
    return {"periodo": {"inicio": ini.isoformat(), "fim": fim.isoformat()}, "suficiente": suficiente,
            "motivo": None if suficiente else f"Ainda não há dados suficientes para mostrar tendências sem identificar estabelecimentos (mínimo de {MIN_LUGARES} lugares e {MIN_PESSOAS} pessoas por grupo).",
            "regras": {"min_lugares": MIN_LUGARES, "min_pessoas": MIN_PESSOAS},
            "categorias": categorias, "culinarias": culinarias, "pratos": pratos, "bairros": bairros, "crescimento": crescimento,
            "sua_categoria": e.categoria, "seu_bairro": e.bairro}


@router.get("/comparacao")
def comparacao(periodo_nome: str = Query("30d", alias="periodo"), de: date | None = None, ate: date | None = None, ctx: Ctx = Depends(com_permissao("ver_mercado"))):
    """Compara com empresas parecidas só em % e só com grupo grande o bastante (≥5 empresas e ≥30 pessoas): ninguém consegue saber quem é quem."""
    db, e = ctx.db, ctx.empresa
    ini, fim = _periodo(periodo_nome, de, ate)
    def grupo(extra):
        return [r for r in db.scalars(select(Empresa.id).where(Empresa.id != e.id, Empresa.categoria == e.categoria, Empresa.status_cadastro == "aprovado", Empresa.pausada.is_(False),
                                                              Empresa.exclusao_solicitada_em.is_(None), *extra))]
    pares, rotulo = grupo([Empresa.bairro == e.bairro]) if e.bairro else [], "mesmo bairro"
    if len(pares) < MIN_PARES:
        pares, rotulo = (grupo([Empresa.cidade == e.cidade]) if e.cidade else []), "mesma cidade"
    base = {"disponivel": False, "grupo": rotulo, "periodo": {"inicio": ini.isoformat(), "fim": fim.isoformat()}, "regras": {"min_empresas": MIN_PARES, "min_pessoas": MIN_PESSOAS_PARES}}
    if len(pares) < MIN_PARES or not e.categoria:
        return {**base, "motivo": "Ainda não há empresas parecidas suficientes para uma comparação que proteja a identidade de todas."}
    def por_empresa(tipo):
        d = dict(db.execute(select(AnaliticoEvento.empresa_id, func.count(AnaliticoEvento.id)).where(AnaliticoEvento.empresa_id.in_(pares), AnaliticoEvento.tipo == tipo,
                                                                                                    AnaliticoEvento.dia >= ini, AnaliticoEvento.dia <= fim).group_by(AnaliticoEvento.empresa_id)).all())
        return [d.get(p, 0) for p in pares]
    pessoas = db.scalar(select(func.count(func.distinct(AnaliticoEvento.visitante_hash))).where(AnaliticoEvento.empresa_id.in_(pares), AnaliticoEvento.tipo == "perfil_view",
                                                                                              AnaliticoEvento.dia >= ini, AnaliticoEvento.dia <= fim)) or 0
    if pessoas < MIN_PESSOAS_PARES:
        return {**base, "motivo": "Ainda não há acessos suficientes nas empresas parecidas para comparar com segurança."}
    proprio = _contagens(db, e.id, ini, fim)
    saida = {}
    for chave, tipo in (("visualizacoes_perfil", "perfil_view"), ("cliques_endereco", "endereco_click"), ("visualizacoes_pratos", "item_view")):
        med = median(por_empresa(tipo))
        meu = proprio.get(tipo, {}).get("eventos", 0)
        saida[chave] = {"diferenca_pct": round((meu - med) * 100 / med, 1) if med > 0 else None}
    return {**base, "disponivel": True, "motivo": None, "pares": len(pares), "metricas": saida}


# ------------------------------------------------------------ marketing
@router.get("/marketing/resumo")
def marketing_resumo(periodo_nome: str = Query("30d", alias="periodo"), de: date | None = None, ate: date | None = None, ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    from .api_catalogo import veiculacao_disponivel
    db, e = ctx.db, ctx.empresa
    ini, fim = _periodo(periodo_nome, de, ate)
    c = _contagens(db, e.id, ini, fim)
    por_status = dict(db.execute(select(EmpresaCampanha.status, func.count(EmpresaCampanha.id)).where(EmpresaCampanha.empresa_id == e.id, EmpresaCampanha.excluido_em.is_(None))
                                 .group_by(EmpresaCampanha.status)).all())
    impressoes, cliques = c.get("campanha_impressao", {}).get("eventos", 0), c.get("campanha_clique", {}).get("eventos", 0)
    investido = 0                                          # nada é cobrado enquanto não houver veiculação paga
    return {"periodo": {"inicio": ini.isoformat(), "fim": fim.isoformat()}, "veiculacao_disponivel": veiculacao_disponivel(),
            "aviso": None if veiculacao_disponivel() else "A veiculação paga ainda não está disponível no Turiz. Você já pode planejar campanhas; elas só começam a rodar quando o recurso for liberado, e nada é cobrado até lá.",
            "campanhas": {"total": sum(por_status.values()), **{k: por_status.get(k, 0) for k in ("rascunho", "planejada", "ativa", "pausada", "encerrada")}},
            "indicadores": {"valor_investido_centavos": investido, "campanhas_ativas": por_status.get("ativa", 0), "impressoes": impressoes, "visualizacoes": c.get("perfil_view", {}).get("eventos", 0),
                            "cliques": cliques, "interacoes": _soma(c, INTERACOES), "custo_por_clique_centavos": round(investido / cliques) if investido and cliques else None,
                            "custo_por_resultado_centavos": None, "retorno_estimado_centavos": None},
            "retorno_observacao": "O retorno estimado só será calculado quando houver investimento real e dados confiáveis de vendas ligados às campanhas."}
