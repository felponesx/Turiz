"""Pratos/produtos/serviços, publicações, cupons e campanhas da empresa. Tudo escopado pela empresa do caminho; ids de outras empresas viram 404."""
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..seguranca.entrada import IdPositivo, like, LIKE_ESCAPE
from . import schemas as S
from .modelos import (AnaliticoEvento, CupomResgate, Empresa, EmpresaCampanha, EmpresaCategoriaItem, EmpresaCupom, EmpresaItem, EmpresaMidia,
                      EmpresaPublicacao, agora)
from .permissoes import Ctx, com_permissao
from .servicos import (PeriodoInvalido, campanha_dict, cupom_dict, cupom_estado, empresa_publica, hoje_br, item_dict, iso, materializar_programadas, notificar,
                       periodo, publicacao_dict, registrar_hist, total_resgates, utc)

router = APIRouter(prefix="/empreendedor/empresas/{empresa_id}")
MAX_ITENS, MAX_CATEGORIAS, MAX_PUBLICACOES, MAX_CUPONS, MAX_CAMPANHAS = 500, 40, 1000, 200, 100
ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"            # sem 0/O/1/I: o código é lido em voz alta no balcão


def veiculacao_disponivel() -> bool:
    """O Turiz ainda NÃO tem veiculação paga (nenhum anúncio é exibido ao público e nada é cobrado). Mude aqui quando existir de verdade."""
    return False


def _midias_ok(db: Session, empresa_id: int, ids: list[int] | None, tipos: tuple[str, ...]):
    if not ids:
        return
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Imagens repetidas")
    achadas = set(db.scalars(select(EmpresaMidia.id).where(EmpresaMidia.empresa_id == empresa_id, EmpresaMidia.id.in_(ids), EmpresaMidia.removido_em.is_(None),
                                                           EmpresaMidia.tipo.in_(tipos))))
    if achadas != set(ids):
        raise HTTPException(422, "Imagem inválida para esta empresa")


def _item_da_empresa(db: Session, empresa_id: int, item_id: int | None):
    if item_id is not None and not db.scalar(select(EmpresaItem.id).where(EmpresaItem.id == item_id, EmpresaItem.empresa_id == empresa_id, EmpresaItem.excluido_em.is_(None))):
        raise HTTPException(422, "Item inválido para esta empresa")


# ============================================================ categorias do cardápio
@router.get("/categorias-itens")
def listar_categorias(ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    return [{"id": c.id, "nome": c.nome, "ordem": c.ordem} for c in ctx.db.scalars(select(EmpresaCategoriaItem).where(EmpresaCategoriaItem.empresa_id == ctx.empresa.id)
                                                                                   .order_by(EmpresaCategoriaItem.ordem, EmpresaCategoriaItem.id))]


@router.post("/categorias-itens", status_code=201)
def criar_categoria(b: S.CategoriaItemEntrada, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    if (ctx.db.scalar(select(func.count(EmpresaCategoriaItem.id)).where(EmpresaCategoriaItem.empresa_id == ctx.empresa.id)) or 0) >= MAX_CATEGORIAS:
        raise HTTPException(409, "Limite de categorias atingido")
    c = EmpresaCategoriaItem(empresa_id=ctx.empresa.id, nome=b.nome, ordem=b.ordem)
    ctx.db.add(c)
    try:
        ctx.db.commit()
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "Já existe uma categoria com esse nome")
    return {"id": c.id, "nome": c.nome, "ordem": c.ordem}


@router.patch("/categorias-itens/{categoria_id}")
def editar_categoria(categoria_id: IdPositivo, b: S.CategoriaItemEntrada, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    c = ctx.db.scalar(select(EmpresaCategoriaItem).where(EmpresaCategoriaItem.id == categoria_id, EmpresaCategoriaItem.empresa_id == ctx.empresa.id))
    if c is None:
        raise HTTPException(404, "Categoria não encontrada")
    c.nome, c.ordem = b.nome, b.ordem
    try:
        ctx.db.commit()
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "Já existe uma categoria com esse nome")
    return {"id": c.id, "nome": c.nome, "ordem": c.ordem}


@router.delete("/categorias-itens/{categoria_id}")
def apagar_categoria(categoria_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    c = ctx.db.scalar(select(EmpresaCategoriaItem).where(EmpresaCategoriaItem.id == categoria_id, EmpresaCategoriaItem.empresa_id == ctx.empresa.id))
    if c is None:
        raise HTTPException(404, "Categoria não encontrada")
    for i in ctx.db.scalars(select(EmpresaItem).where(EmpresaItem.categoria_id == c.id)):
        i.categoria_id = None                       # os pratos continuam; só ficam sem categoria
    ctx.db.delete(c)
    ctx.db.commit()
    return {"ok": True}


# ============================================================ pratos, produtos e serviços
def _item(ctx: Ctx, item_id: int) -> EmpresaItem:
    i = ctx.db.scalar(select(EmpresaItem).where(EmpresaItem.id == item_id, EmpresaItem.empresa_id == ctx.empresa.id, EmpresaItem.excluido_em.is_(None)))
    if i is None:
        raise HTTPException(404, "Item não encontrado")
    return i


def _validar_item(i: EmpresaItem, publicando: bool):
    if i.preco_promocional_centavos is not None and (i.preco_centavos is None or i.preco_promocional_centavos >= i.preco_centavos):
        raise HTTPException(422, "O preço promocional precisa ser menor que o preço")
    if publicando:
        if len((i.nome or "").strip()) < 2:
            raise HTTPException(422, "Informe o nome para publicar")
        if i.tipo in ("prato", "produto") and i.preco_centavos is None:
            raise HTTPException(422, "Informe o preço para publicar")


def _aplicar_item(ctx: Ctx, i: EmpresaItem, dados: dict):
    db = ctx.db
    if dados.get("categoria_id"):
        if not db.scalar(select(EmpresaCategoriaItem.id).where(EmpresaCategoriaItem.id == dados["categoria_id"], EmpresaCategoriaItem.empresa_id == ctx.empresa.id)):
            raise HTTPException(422, "Categoria inválida")
    _midias_ok(db, ctx.empresa.id, dados.get("midia_ids"), ("item",))
    for k, v in dados.items():
        if v is None:
            if k in ("tipo", "disponivel", "destaque", "status"):
                continue
            v = [] if k in ("ingredientes", "caracteristicas", "opcoes_adicionais", "info_alimentar", "midia_ids") else ({} if k == "horario_disponibilidade" else ("" if k in ("nome", "descricao", "categoria_gastronomica") else None))
        setattr(i, k, v)


@router.get("/itens")
def listar_itens(status: str | None = Query(None, pattern="^(rascunho|publicado|inativo)$"), tipo: str | None = Query(None, pattern="^(prato|produto|servico)$"),
                 q: str | None = Query(None, max_length=80), ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    consulta = select(EmpresaItem).where(EmpresaItem.empresa_id == ctx.empresa.id, EmpresaItem.excluido_em.is_(None)).order_by(EmpresaItem.destaque.desc(), EmpresaItem.id.desc()).limit(MAX_ITENS)
    if status:
        consulta = consulta.where(EmpresaItem.status == status)
    if tipo:
        consulta = consulta.where(EmpresaItem.tipo == tipo)
    if q:
        consulta = consulta.where(EmpresaItem.nome.ilike(like(q, 80), escape=LIKE_ESCAPE))
    return [item_dict(ctx.db, i) for i in ctx.db.scalars(consulta)]


@router.post("/itens", status_code=201)
def criar_item(b: S.ItemEntrada, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    if (ctx.db.scalar(select(func.count(EmpresaItem.id)).where(EmpresaItem.empresa_id == ctx.empresa.id, EmpresaItem.excluido_em.is_(None))) or 0) >= MAX_ITENS:
        raise HTTPException(409, "Limite de itens atingido")
    dados = b.model_dump(exclude_unset=True)
    if len((dados.get("nome") or "").strip()) < 2:
        raise HTTPException(422, "Informe o nome do item")
    i = EmpresaItem(empresa_id=ctx.empresa.id, tipo="prato", status="rascunho", disponivel=True)
    _aplicar_item(ctx, i, dados)
    _validar_item(i, i.status == "publicado")
    ctx.db.add(i)
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "item_criado", "item", i.id, list(dados))
    return item_dict(ctx.db, i)


@router.get("/itens/{item_id}")
def ver_item(item_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    return item_dict(ctx.db, _item(ctx, item_id))


@router.patch("/itens/{item_id}")
def editar_item(item_id: IdPositivo, b: S.ItemEntrada, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    i = _item(ctx, item_id)
    dados = b.model_dump(exclude_unset=True)
    _aplicar_item(ctx, i, dados)
    try:
        _validar_item(i, i.status == "publicado")
    except HTTPException:
        ctx.db.rollback()
        raise
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "item_editado", "item", i.id, list(dados))
    return item_dict(ctx.db, i)


@router.delete("/itens/{item_id}")
def apagar_item(item_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    i = _item(ctx, item_id)
    i.excluido_em, i.status = agora(), "inativo"
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "item_excluido", "item", i.id)
    return {"ok": True}


@router.post("/itens/{item_id}/duplicar", status_code=201)
def duplicar_item(item_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    o = _item(ctx, item_id)
    n = EmpresaItem(empresa_id=ctx.empresa.id, tipo=o.tipo, categoria_id=o.categoria_id, nome=(o.nome + " (cópia)")[:160], descricao=o.descricao,
                    categoria_gastronomica=o.categoria_gastronomica, ingredientes=list(o.ingredientes or []), preco_centavos=o.preco_centavos,
                    preco_promocional_centavos=o.preco_promocional_centavos, disponivel=o.disponivel, horario_disponibilidade=dict(o.horario_disponibilidade or {}),
                    caracteristicas=list(o.caracteristicas or []), opcoes_adicionais=list(o.opcoes_adicionais or []), info_alimentar=list(o.info_alimentar or []),
                    destaque=False, status="rascunho", midia_ids=list(o.midia_ids or []))
    ctx.db.add(n)
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "item_duplicado", "item", n.id)
    return item_dict(ctx.db, n)


@router.post("/itens/{item_id}/alternar")
def alternar_disponibilidade(item_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    i = _item(ctx, item_id)
    i.disponivel = not i.disponivel
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "item_disponibilidade", "item", i.id, ["disponivel"])
    return item_dict(ctx.db, i)


@router.get("/itens/{item_id}/previa")
def previa_item(item_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_itens"))):
    """Como o público vê este item (só imagens aprovadas; rascunho e inativo não aparecem para ninguém)."""
    i = _item(ctx, item_id)
    return {"item": item_dict(ctx.db, i, publico=True), "visivel_publicamente": i.status == "publicado" and empresa_publica(ctx.empresa)}


# ============================================================ publicações
def _pub(ctx: Ctx, pub_id: int) -> EmpresaPublicacao:
    p = ctx.db.scalar(select(EmpresaPublicacao).where(EmpresaPublicacao.id == pub_id, EmpresaPublicacao.empresa_id == ctx.empresa.id, EmpresaPublicacao.excluido_em.is_(None)))
    if p is None:
        raise HTTPException(404, "Publicação não encontrada")
    return p


def _validar_publicacao(p: EmpresaPublicacao):
    if not (p.titulo or "").strip() and not (p.texto or "").strip() and not p.midia_ids:
        raise HTTPException(422, "Escreva um título ou texto, ou adicione uma imagem")
    if p.tipo in ("foto", "bastidores") and not p.midia_ids:
        raise HTTPException(422, "Esse tipo de publicação precisa de ao menos uma imagem")
    if p.tipo == "video" and not p.video_url:
        raise HTTPException(422, "Informe o link do vídeo")


def _aplicar_pub(ctx: Ctx, p: EmpresaPublicacao, dados: dict):
    _midias_ok(ctx.db, ctx.empresa.id, dados.get("midia_ids"), ("publicacao",))
    _item_da_empresa(ctx.db, ctx.empresa.id, dados.get("item_id"))
    if dados.get("cupom_id") is not None and not ctx.db.scalar(select(EmpresaCupom.id).where(EmpresaCupom.id == dados["cupom_id"], EmpresaCupom.empresa_id == ctx.empresa.id, EmpresaCupom.excluido_em.is_(None))):
        raise HTTPException(422, "Cupom inválido para esta empresa")
    if dados.get("programada_para") is not None:
        d = utc(dados["programada_para"])
        if d <= agora() or d > agora() + timedelta(days=180):
            raise HTTPException(422, "Escolha uma data futura (até 180 dias)")
        dados["programada_para"] = d
    for k, v in dados.items():
        if v is None:
            if k == "tipo":
                continue
            v = [] if k == "midia_ids" else ("" if k in ("titulo", "texto", "video_url") else None)
        setattr(p, k, v)


@router.get("/publicacoes")
def listar_publicacoes(status: str | None = Query(None, pattern="^(rascunho|programada|publicada|arquivada)$"), ctx: Ctx = Depends(com_permissao("gerir_publicacoes"))):
    materializar_programadas(ctx.db, ctx.empresa.id)
    q = select(EmpresaPublicacao).where(EmpresaPublicacao.empresa_id == ctx.empresa.id, EmpresaPublicacao.excluido_em.is_(None)).order_by(EmpresaPublicacao.id.desc()).limit(200)
    if status:
        q = q.where(EmpresaPublicacao.status == status)
    return [publicacao_dict(ctx.db, p) for p in ctx.db.scalars(q)]


@router.post("/publicacoes", status_code=201)
def criar_publicacao(b: S.PublicacaoEntrada, ctx: Ctx = Depends(com_permissao("gerir_publicacoes"))):
    if (ctx.db.scalar(select(func.count(EmpresaPublicacao.id)).where(EmpresaPublicacao.empresa_id == ctx.empresa.id, EmpresaPublicacao.excluido_em.is_(None))) or 0) >= MAX_PUBLICACOES:
        raise HTTPException(409, "Limite de publicações atingido")
    dados = b.model_dump(exclude_unset=True)
    agendar = dados.pop("programada_para", None)
    p = EmpresaPublicacao(empresa_id=ctx.empresa.id, tipo="novidade", status="rascunho", criado_por=ctx.usuario_id)
    _aplicar_pub(ctx, p, dados)
    if agendar:
        _aplicar_pub(ctx, p, {"programada_para": agendar})
    ctx.db.add(p)
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "publicacao_criada", "publicacao", p.id, list(dados))
    return publicacao_dict(ctx.db, p)


@router.get("/publicacoes/{pub_id}")
def ver_publicacao(pub_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_publicacoes"))):
    materializar_programadas(ctx.db, ctx.empresa.id)
    return publicacao_dict(ctx.db, _pub(ctx, pub_id))


@router.patch("/publicacoes/{pub_id}")
def editar_publicacao(pub_id: IdPositivo, b: S.PublicacaoEntrada, ctx: Ctx = Depends(com_permissao("gerir_publicacoes"))):
    p = _pub(ctx, pub_id)
    dados = b.model_dump(exclude_unset=True)
    _aplicar_pub(ctx, p, dados)
    if p.status in ("publicada", "programada"):
        try:
            _validar_publicacao(p)
        except HTTPException:
            ctx.db.rollback()
            raise
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "publicacao_editada", "publicacao", p.id, list(dados))
    return publicacao_dict(ctx.db, p)


@router.delete("/publicacoes/{pub_id}")
def apagar_publicacao(pub_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_publicacoes"))):
    p = _pub(ctx, pub_id)
    p.excluido_em, p.status = agora(), "arquivada"
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "publicacao_excluida", "publicacao", p.id)
    return {"ok": True}


@router.post("/publicacoes/{pub_id}/publicar")
def publicar(pub_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_publicacoes"))):
    p = _pub(ctx, pub_id)
    _validar_publicacao(p)
    p.status, p.publicada_em, p.programada_para = "publicada", agora(), None
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "publicacao_publicada", "publicacao", p.id)
    return {**publicacao_dict(ctx.db, p), "visivel_publicamente": empresa_publica(ctx.empresa)}


@router.post("/publicacoes/{pub_id}/agendar")
def agendar(pub_id: IdPositivo, b: S.AgendarPublicacao, ctx: Ctx = Depends(com_permissao("gerir_publicacoes"))):
    p = _pub(ctx, pub_id)
    _validar_publicacao(p)
    _aplicar_pub(ctx, p, {"programada_para": b.programada_para})
    p.status = "programada"
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "publicacao_agendada", "publicacao", p.id, ["programada_para"])
    return publicacao_dict(ctx.db, p)


@router.post("/publicacoes/{pub_id}/despublicar")
def despublicar(pub_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_publicacoes"))):
    p = _pub(ctx, pub_id)
    p.status, p.publicada_em, p.programada_para = "rascunho", None, None
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "publicacao_despublicada", "publicacao", p.id)
    return publicacao_dict(ctx.db, p)


@router.get("/publicacoes/{pub_id}/desempenho")
def desempenho_publicacao(pub_id: IdPositivo, ctx: Ctx = Depends(com_permissao("ver_metricas"))):
    """Só contagens agregadas. 'Alcance' é ESTIMADO: aparelhos distintos por dia somados (a mesma pessoa em dias diferentes conta duas vezes)."""
    p = ctx.db.scalar(select(EmpresaPublicacao).where(EmpresaPublicacao.id == pub_id, EmpresaPublicacao.empresa_id == ctx.empresa.id, EmpresaPublicacao.excluido_em.is_(None)))
    if p is None:
        raise HTTPException(404, "Publicação não encontrada")
    linhas = dict(ctx.db.execute(select(AnaliticoEvento.tipo, func.count(AnaliticoEvento.id)).where(AnaliticoEvento.empresa_id == ctx.empresa.id, AnaliticoEvento.ref_id == p.id,
                                                                                                 AnaliticoEvento.tipo.like("publicacao_%")).group_by(AnaliticoEvento.tipo)).all())
    dias = ctx.db.execute(select(AnaliticoEvento.dia, AnaliticoEvento.visitante_hash).where(AnaliticoEvento.empresa_id == ctx.empresa.id, AnaliticoEvento.ref_id == p.id,
                                                                                         AnaliticoEvento.tipo == "publicacao_view").distinct()).all()
    v, c, s, sh = linhas.get("publicacao_view", 0), linhas.get("publicacao_click", 0), linhas.get("publicacao_salvar", 0), linhas.get("publicacao_compartilhar", 0)
    return {"publicacao_id": p.id, "status": p.status, "visualizacoes": v, "alcance_estimado": len(dias), "cliques": c, "salvamentos": s, "compartilhamentos": sh,
            "interacoes": c + s + sh, "tem_dados": (v + c + s + sh) > 0}


# ============================================================ cupons
def _cupom(ctx: Ctx, cupom_id: int) -> EmpresaCupom:
    c = ctx.db.scalar(select(EmpresaCupom).where(EmpresaCupom.id == cupom_id, EmpresaCupom.empresa_id == ctx.empresa.id, EmpresaCupom.excluido_em.is_(None)))
    if c is None:
        raise HTTPException(404, "Cupom não encontrado")
    return c


def _validar_cupom(c: EmpresaCupom, ativando: bool):
    if c.tipo_desconto == "percentual" and c.valor_percentual is None:
        if ativando:
            raise HTTPException(422, "Informe o percentual de desconto")
    if c.tipo_desconto == "fixo" and c.valor_fixo_centavos is None:
        if ativando:
            raise HTTPException(422, "Informe o valor do desconto")
    if c.inicio and c.fim and utc(c.fim) <= utc(c.inicio):
        raise HTTPException(422, "A data final precisa ser depois da inicial")
    if ativando:
        if len((c.nome or "").strip()) < 2 or not c.codigo:
            raise HTTPException(422, "Informe nome e código do cupom")
        if c.fim and utc(c.fim) <= agora():
            raise HTTPException(422, "A data final já passou")


def estatisticas_cupom(db: Session, c: EmpresaCupom) -> dict:
    vistos = db.scalar(select(func.count(AnaliticoEvento.id)).where(AnaliticoEvento.empresa_id == c.empresa_id, AnaliticoEvento.tipo == "cupom_view", AnaliticoEvento.ref_id == c.id)) or 0
    resg = total_resgates(db, c.id)
    usados = db.scalar(select(func.count(CupomResgate.id)).where(CupomResgate.cupom_id == c.id, CupomResgate.estado == "utilizado")) or 0
    return {"visualizados": vistos, "resgatados": resg, "utilizados": usados,
            "taxa_resgate": round(resg * 100 / vistos, 1) if vistos else None,        # resgatados / visualizados
            "taxa_uso": round(usados * 100 / resg, 1) if resg else None,              # utilizados (confirmados no balcão) / resgatados
            "restantes": (c.quantidade_total - resg) if c.quantidade_total is not None else None}


@router.get("/cupons")
def listar_cupons(estado: str | None = Query(None, pattern="^(rascunho|agendado|ativo|pausado|encerrado|expirado|esgotado)$"), ctx: Ctx = Depends(com_permissao("gerir_cupons"))):
    saida = []
    for c in ctx.db.scalars(select(EmpresaCupom).where(EmpresaCupom.empresa_id == ctx.empresa.id, EmpresaCupom.excluido_em.is_(None)).order_by(EmpresaCupom.id.desc()).limit(MAX_CUPONS)):
        d = {**cupom_dict(ctx.db, c), "estatisticas": estatisticas_cupom(ctx.db, c)}
        if not estado or d["estado"] == estado:
            saida.append(d)
    return saida


@router.post("/cupons", status_code=201)
def criar_cupom(b: S.CupomEntrada, ctx: Ctx = Depends(com_permissao("gerir_cupons"))):
    if (ctx.db.scalar(select(func.count(EmpresaCupom.id)).where(EmpresaCupom.empresa_id == ctx.empresa.id, EmpresaCupom.excluido_em.is_(None))) or 0) >= MAX_CUPONS:
        raise HTTPException(409, "Limite de cupons atingido")
    dados = b.model_dump(exclude_unset=True)
    if len((dados.get("nome") or "").strip()) < 2:
        raise HTTPException(422, "Informe o nome do cupom")
    _item_da_empresa(ctx.db, ctx.empresa.id, dados.get("item_id"))
    c = EmpresaCupom(empresa_id=ctx.empresa.id, status="rascunho", limite_por_pessoa=1, tipo_desconto="percentual",
                     codigo=dados.get("codigo") or "".join(secrets.choice(ALFABETO) for _ in range(6)))
    for k, v in dados.items():
        if v is not None:
            setattr(c, k, v)
    if c.inicio:
        c.inicio = utc(c.inicio)
    if c.fim:
        c.fim = utc(c.fim)
    _validar_cupom(c, False)
    ctx.db.add(c)
    try:
        ctx.db.commit()
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "Já existe um cupom com esse código")
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "cupom_criado", "cupom", c.id, list(dados))
    return cupom_dict(ctx.db, c)


@router.get("/cupons/resumo")
def resumo_cupons(ctx: Ctx = Depends(com_permissao("gerir_cupons"))):
    contagem = {"ativo": 0, "agendado": 0, "pausado": 0, "rascunho": 0, "expirado": 0, "esgotado": 0, "encerrado": 0}
    for c in ctx.db.scalars(select(EmpresaCupom).where(EmpresaCupom.empresa_id == ctx.empresa.id, EmpresaCupom.excluido_em.is_(None))):
        contagem[cupom_estado(ctx.db, c)] = contagem.get(cupom_estado(ctx.db, c), 0) + 1
    resg = ctx.db.execute(select(CupomResgate.estado, func.count(CupomResgate.id)).where(CupomResgate.empresa_id == ctx.empresa.id).group_by(CupomResgate.estado)).all()
    r = dict(resg)
    return {"por_estado": contagem, "resgatados": r.get("resgatado", 0) + r.get("utilizado", 0), "utilizados": r.get("utilizado", 0)}


@router.get("/cupons/{cupom_id}")
def ver_cupom(cupom_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_cupons"))):
    c = _cupom(ctx, cupom_id)
    return {**cupom_dict(ctx.db, c), "estatisticas": estatisticas_cupom(ctx.db, c)}


@router.patch("/cupons/{cupom_id}")
def editar_cupom(cupom_id: IdPositivo, b: S.CupomEntrada, ctx: Ctx = Depends(com_permissao("gerir_cupons"))):
    c = _cupom(ctx, cupom_id)
    dados = b.model_dump(exclude_unset=True)
    if c.status == "encerrado":
        raise HTTPException(409, "Cupom encerrado não pode ser editado")
    termos = {"tipo_desconto", "valor_percentual", "valor_fixo_centavos", "item_id", "valor_minimo_centavos", "codigo"}
    if termos & set(dados) and total_resgates(ctx.db, c.id) > 0:
        raise HTTPException(409, "Este cupom já foi resgatado: não dá para mudar desconto, item, valor mínimo ou código. Encerre-o e crie outro.")
    _item_da_empresa(ctx.db, ctx.empresa.id, dados.get("item_id"))
    if "quantidade_total" in dados and dados["quantidade_total"] is not None and dados["quantidade_total"] < total_resgates(ctx.db, c.id):
        raise HTTPException(422, "A quantidade não pode ser menor que a já resgatada")
    for k, v in dados.items():
        if k in ("nome", "tipo_desconto", "limite_por_pessoa", "codigo") and v is None:
            continue
        setattr(c, k, utc(v) if k in ("inicio", "fim") and v is not None else v)
    try:
        _validar_cupom(c, c.status == "ativo")
        ctx.db.commit()
    except HTTPException:
        ctx.db.rollback()
        raise
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "Já existe um cupom com esse código")
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "cupom_editado", "cupom", c.id, list(dados))
    return cupom_dict(ctx.db, c)


def _mudar_status_cupom(ctx: Ctx, cupom_id: int, novo: str):
    c = _cupom(ctx, cupom_id)
    if c.status == "encerrado":
        raise HTTPException(409, "Cupom encerrado")
    if novo == "ativo":
        _validar_cupom(c, True)
        if not empresa_publica(ctx.empresa):
            raise HTTPException(409, "O cupom só pode ser ativado quando o perfil da empresa está aprovado e visível")
    c.status = novo
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, f"cupom_{novo}", "cupom", c.id, ["status"])
    return cupom_dict(ctx.db, c)


@router.post("/cupons/{cupom_id}/ativar")
def ativar_cupom(cupom_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_cupons"))):
    return _mudar_status_cupom(ctx, cupom_id, "ativo")


@router.post("/cupons/{cupom_id}/pausar")
def pausar_cupom(cupom_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_cupons"))):
    return _mudar_status_cupom(ctx, cupom_id, "pausado")


@router.post("/cupons/{cupom_id}/encerrar")
def encerrar_cupom(cupom_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_cupons"))):
    return _mudar_status_cupom(ctx, cupom_id, "encerrado")


@router.delete("/cupons/{cupom_id}")
def apagar_cupom(cupom_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_cupons"))):
    c = _cupom(ctx, cupom_id)
    if total_resgates(ctx.db, c.id) > 0:
        raise HTTPException(409, "Este cupom já foi resgatado. Encerre-o em vez de excluir.")
    c.excluido_em, c.status = agora(), "encerrado"
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "cupom_excluido", "cupom", c.id)
    return {"ok": True}


@router.post("/cupons-uso")
def confirmar_uso(b: S.UsoCupom, request: Request, ctx: Ctx = Depends(com_permissao("confirmar_cupom"))):
    """Balcão: a equipe digita o código que a pessoa mostra e confirma que o desconto foi dado. É isso que separa 'resgatado' de 'utilizado'."""
    db = ctx.db
    r = db.scalar(select(CupomResgate).where(CupomResgate.codigo == b.codigo.upper().replace(" ", ""), CupomResgate.empresa_id == ctx.empresa.id))
    if r is None:
        raise HTTPException(404, "Código não encontrado")
    if r.estado == "utilizado":
        raise HTTPException(409, "Este código já foi utilizado")
    if r.estado == "cancelado":
        raise HTTPException(409, "Este código foi cancelado")
    c = db.get(EmpresaCupom, r.cupom_id)
    if c is None or c.excluido_em is not None or c.status in ("encerrado", "pausado"):
        raise HTTPException(409, "Este cupom não está mais valendo")
    if c.fim and utc(c.fim) < agora():
        raise HTTPException(409, "Este cupom expirou")
    if c.valor_minimo_centavos and (b.valor_compra_centavos is None or b.valor_compra_centavos < c.valor_minimo_centavos):
        raise HTTPException(422, "O valor da compra está abaixo do mínimo do cupom")
    r.estado, r.utilizado_em, r.confirmado_por = "utilizado", agora(), ctx.usuario_id
    from .api_analitico import registrar_evento_servidor
    registrar_evento_servidor(db, "cupom_uso", ctx.empresa, ref_id=c.id, visitante=f"pessoa:{r.pessoa_hash}")
    registrar_evento_servidor(db, "visita_confirmada", ctx.empresa, ref_id=c.id, visitante=f"pessoa:{r.pessoa_hash}")      # única medição de visita física que o Turiz tem hoje
    db.commit()
    notificar(db, ctx.empresa.id, "cupons", "cupom_usado", "Cupom utilizado", f"“{c.nome}” foi usado no balcão.", f"uso:{r.id}")
    registrar_hist(db, ctx.empresa.id, ctx.usuario_id, "cupom_uso_confirmado", "cupom", c.id)
    return {"ok": True, "cupom": cupom_dict(db, c, publico=True)}


# ============================================================ campanhas (planejamento; sem veiculação paga ainda)
def _camp(ctx: Ctx, cid: int) -> EmpresaCampanha:
    c = ctx.db.scalar(select(EmpresaCampanha).where(EmpresaCampanha.id == cid, EmpresaCampanha.empresa_id == ctx.empresa.id, EmpresaCampanha.excluido_em.is_(None)))
    if c is None:
        raise HTTPException(404, "Campanha não encontrada")
    return c


def _validar_campanha(c: EmpresaCampanha, completa: bool):
    if c.inicio and c.fim and c.fim < c.inicio:
        raise HTTPException(422, "A data final precisa ser depois da inicial")
    if completa:
        falta = []
        if len((c.nome or "").strip()) < 2: falta.append("nome")
        if not ((c.titulo or "").strip() or (c.texto or "").strip()): falta.append("texto da campanha")
        if not c.inicio or not c.fim: falta.append("período")
        if not c.orcamento_centavos: falta.append("orçamento")
        if c.objetivo == "visualizar_prato" and not c.item_id: falta.append("prato")
        if falta:
            raise HTTPException(422, "Complete: " + ", ".join(falta))


@router.get("/campanhas")
def listar_campanhas(ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    return {"veiculacao_disponivel": veiculacao_disponivel(),
            "itens": [campanha_dict(ctx.db, c) for c in ctx.db.scalars(select(EmpresaCampanha).where(EmpresaCampanha.empresa_id == ctx.empresa.id, EmpresaCampanha.excluido_em.is_(None))
                                                                       .order_by(EmpresaCampanha.id.desc()).limit(MAX_CAMPANHAS))]}


@router.post("/campanhas", status_code=201)
def criar_campanha(b: S.CampanhaEntrada, ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    dados = b.model_dump(exclude_unset=True)
    if len((dados.get("nome") or "").strip()) < 2:
        raise HTTPException(422, "Informe o nome da campanha")
    _item_da_empresa(ctx.db, ctx.empresa.id, dados.get("item_id"))
    _midias_ok(ctx.db, ctx.empresa.id, dados.get("midia_ids"), ("publicacao", "item"))
    c = EmpresaCampanha(empresa_id=ctx.empresa.id, status="rascunho", criado_por=ctx.usuario_id, objetivo="visibilidade")
    for k, v in dados.items():
        if v is not None:
            setattr(c, k, v)
    _validar_campanha(c, False)
    ctx.db.add(c)
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "campanha_criada", "campanha", c.id, list(dados))
    return campanha_dict(ctx.db, c)


@router.get("/campanhas/{campanha_id}")
def ver_campanha(campanha_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    return campanha_dict(ctx.db, _camp(ctx, campanha_id))


@router.patch("/campanhas/{campanha_id}")
def editar_campanha(campanha_id: IdPositivo, b: S.CampanhaEntrada, ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    c = _camp(ctx, campanha_id)
    if c.status == "encerrada":
        raise HTTPException(409, "Campanha encerrada não pode ser editada")
    dados = b.model_dump(exclude_unset=True)
    _item_da_empresa(ctx.db, ctx.empresa.id, dados.get("item_id"))
    _midias_ok(ctx.db, ctx.empresa.id, dados.get("midia_ids"), ("publicacao", "item"))
    for k, v in dados.items():
        if v is None and k in ("nome", "objetivo"):
            continue
        setattr(c, k, [] if (v is None and k == "midia_ids") else v)
    try:
        _validar_campanha(c, c.status in ("planejada", "ativa", "pausada"))
    except HTTPException:
        ctx.db.rollback()
        raise
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "campanha_editada", "campanha", c.id, list(dados))
    return campanha_dict(ctx.db, c)


@router.post("/campanhas/{campanha_id}/planejar")
def planejar_campanha(campanha_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    """Marca a campanha como pronta. Ela só começa a rodar quando a veiculação paga do Turiz existir (hoje não existe: nada é cobrado nem exibido)."""
    c = _camp(ctx, campanha_id)
    if c.status == "encerrada":
        raise HTTPException(409, "Campanha encerrada")
    _validar_campanha(c, True)
    c.status = "planejada"
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "campanha_planejada", "campanha", c.id, ["status"])
    return campanha_dict(ctx.db, c)


@router.post("/campanhas/{campanha_id}/ativar")
def ativar_campanha(campanha_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    c = _camp(ctx, campanha_id)
    if not veiculacao_disponivel():
        raise HTTPException(409, "A veiculação paga ainda não está disponível no Turiz. A campanha fica planejada e nada é cobrado.")
    _validar_campanha(c, True)
    c.status = "ativa"
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "campanha_ativada", "campanha", c.id, ["status"])
    return campanha_dict(ctx.db, c)


@router.post("/campanhas/{campanha_id}/pausar")
def pausar_campanha(campanha_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    c = _camp(ctx, campanha_id)
    if c.status != "ativa":
        raise HTTPException(409, "Só campanhas ativas podem ser pausadas")
    c.status = "pausada"
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "campanha_pausada", "campanha", c.id, ["status"])
    return campanha_dict(ctx.db, c)


@router.post("/campanhas/{campanha_id}/encerrar")
def encerrar_campanha(campanha_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    c = _camp(ctx, campanha_id)
    c.status = "encerrada"
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "campanha_encerrada", "campanha", c.id, ["status"])
    return campanha_dict(ctx.db, c)


@router.delete("/campanhas/{campanha_id}")
def apagar_campanha(campanha_id: IdPositivo, ctx: Ctx = Depends(com_permissao("gerir_marketing"))):
    c = _camp(ctx, campanha_id)
    if c.status == "ativa":
        raise HTTPException(409, "Pause ou encerre a campanha antes de excluir")
    c.excluido_em = agora()
    ctx.db.commit()
    registrar_hist(ctx.db, ctx.empresa.id, ctx.usuario_id, "campanha_excluida", "campanha", c.id)
    return {"ok": True}
