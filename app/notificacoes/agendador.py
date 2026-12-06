"""Notificações que nascem de DADOS REAIS (nunca inventadas). Rode de hora em hora:  python -m app.notificacoes.agendador

- eventos: lembrete de evento salvo nos favoritos que começa nas próximas 24 h (data confirmada pela fonte);
- favoritos: publicação nova de um lugar favoritado cuja empresa está aprovada no Turiz Empreendedor;
- restaurantes: cupom novo ativo de um lugar favoritado.
Cada fato tem chave única (deduplicação) e passa pelos limites e preferências de `servico.notificar`."""
import re
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..empreendedor.modelos import Empresa, EmpresaCupom, EmpresaPublicacao
from ..models import Evento
from ..seguranca.modelos import FavoritoUsuario
from .servico import notificar

_NUM = re.compile(r"(\d{1,10})$")
MAX_POR_EXECUCAO = 5000


def _id(ref: str) -> int | None:
    m = _NUM.search(ref or "")
    return int(m.group(1)) if m else None


def _utc(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def lembretes_de_eventos(db: Session, agora: datetime) -> int:
    n = 0
    favs = db.scalars(select(FavoritoUsuario).where(FavoritoUsuario.tipo == "evento").limit(MAX_POR_EXECUCAO)).all()
    ids = {i for i in (_id(f.ref) for f in favs) if i}
    if not ids:
        return 0
    eventos = {e.id: e for e in db.scalars(select(Evento).where(Evento.id.in_(ids), Evento.inicio.is_not(None)))}
    for f in favs:
        e = eventos.get(_id(f.ref))
        if e is None or e.data_incerta or e.status in ("cancelado", "adiado", "encerrado"):
            continue
        ini = _utc(e.inicio)
        if agora < ini <= agora + timedelta(hours=24):
            quando = ini.astimezone(timezone(timedelta(hours=-3))).strftime("%d/%m às %H:%M")
            if notificar(db, f.usuario_id, "eventos", f"Começa em breve: {(e.titulo or 'Evento salvo')[:80]}", f"Evento salvo nos seus favoritos, {quando}.",
                         chave=f"evento:{e.id}:lembrete", link=f"event:{f.ref}"[:80]):
                n += 1
    return n


def _favoritos_de_lugar(db: Session, lugar_ids: set[int]) -> dict[int, list[tuple[int, str]]]:
    por_lugar: dict[int, list[tuple[int, str]]] = {}
    for f in db.scalars(select(FavoritoUsuario).where(FavoritoUsuario.tipo == "lugar").limit(MAX_POR_EXECUCAO)):
        i = _id(f.ref)
        if i in lugar_ids:
            por_lugar.setdefault(i, []).append((f.usuario_id, f.ref))
    return por_lugar


def novidades_de_lugares(db: Session, agora: datetime, janela: timedelta = timedelta(hours=26)) -> int:
    n = 0
    empresas = {e.id: e for e in db.scalars(select(Empresa).where(Empresa.status_cadastro == "aprovado", Empresa.lugar_id.is_not(None),
                                                                   Empresa.exclusao_solicitada_em.is_(None)))}
    if not empresas:
        return 0
    favs = _favoritos_de_lugar(db, {e.lugar_id for e in empresas.values()})
    pubs = db.scalars(select(EmpresaPublicacao).where(EmpresaPublicacao.empresa_id.in_(empresas), EmpresaPublicacao.status == "publicada",
                                                      EmpresaPublicacao.publicada_em >= agora - janela)).all()
    for p in pubs:
        emp = empresas[p.empresa_id]
        for uid, ref in favs.get(emp.lugar_id, []):
            if notificar(db, uid, "favoritos", f"Novidade em {emp.nome_comercial[:60]}", (p.titulo or "Nova publicação")[:160],
                         chave=f"pub:{p.id}", link=f"place:{ref}"[:80]):
                n += 1
    cupons = db.scalars(select(EmpresaCupom).where(EmpresaCupom.empresa_id.in_(empresas), EmpresaCupom.status == "ativo", EmpresaCupom.excluido_em.is_(None),
                                                   EmpresaCupom.atualizado_em >= agora - janela)).all()
    for c in cupons:
        if c.fim is not None and _utc(c.fim) < agora:
            continue
        emp = empresas[c.empresa_id]
        for uid, ref in favs.get(emp.lugar_id, []):
            if notificar(db, uid, "restaurantes", f"Cupom novo em {emp.nome_comercial[:60]}", (c.nome or "Cupom disponível")[:160],
                         chave=f"cupom:{c.id}", link=f"place:{ref}"[:80]):
                n += 1
    return n


def executar(db: Session, agora: datetime | None = None) -> dict:
    agora = agora or datetime.now(timezone.utc)
    return {"eventos": lembretes_de_eventos(db, agora), "lugares": novidades_de_lugares(db, agora)}


if __name__ == "__main__":
    from ..db import SessionLocal
    from ..migrar import upgrade_head
    upgrade_head()
    with SessionLocal() as db:
        print(executar(db))
