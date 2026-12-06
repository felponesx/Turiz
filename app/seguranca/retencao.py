"""Retenção (LGPD: guardar só o necessário, pelo tempo necessário). Rode periodicamente (cron/agendador do provedor):
    python -m app.seguranca.retencao
Apaga: trilha de auditoria > 12 meses; sessões expiradas/revogadas há > 90 dias; tokens de conta usados/expirados há > 30 dias;
notificações apagadas há > 90 dias, lidas há > 180 dias e qualquer uma com > 12 meses; inscrições de push sem envio há > 180 dias;
prova de consentimento sem conta com > 24 meses (o app pede de novo depois de 12); identificador de IP das experiências de XP com > 12 meses."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import and_, delete, or_, update
from sqlalchemy.orm import Session
from .modelos import Auditoria, Sessao, TokenConta

AUDITORIA = timedelta(days=365)
SESSOES = timedelta(days=90)
TOKENS = timedelta(days=30)
NOTIF_APAGADA, NOTIF_LIDA, NOTIF_MAX = timedelta(days=90), timedelta(days=180), timedelta(days=365)
PUSH_PARADO = timedelta(days=180)
CONSENT_ANONIMO = timedelta(days=730)
XP_IP = timedelta(days=365)


def limpar(db: Session, agora: datetime | None = None) -> dict:
    agora = agora or datetime.now(timezone.utc)
    r = {}
    r["auditoria"] = db.execute(delete(Auditoria).where(Auditoria.quando < agora - AUDITORIA)).rowcount
    r["sessoes"] = db.execute(delete(Sessao).where(or_(Sessao.expira_em < agora - SESSOES, Sessao.revogada_em < agora - SESSOES))).rowcount
    r["tokens"] = db.execute(delete(TokenConta).where(or_(TokenConta.expira_em < agora - TOKENS, TokenConta.usado_em < agora - TOKENS))).rowcount
    from ..notificacoes.modelos import Notificacao, PushInscricao
    from ..privacidade.modelos import Consentimento
    from ..xp.modelos import ExperienciaXP
    r["notificacoes"] = db.execute(delete(Notificacao).where(or_(Notificacao.apagada_em < agora - NOTIF_APAGADA, Notificacao.lida_em < agora - NOTIF_LIDA,
                                                                  Notificacao.criado_em < agora - NOTIF_MAX))).rowcount
    r["push"] = db.execute(delete(PushInscricao).where(or_(PushInscricao.ultimo_envio_em < agora - PUSH_PARADO,
                                                           and_(PushInscricao.ultimo_envio_em.is_(None), PushInscricao.criado_em < agora - PUSH_PARADO)))).rowcount
    r["consentimentos"] = db.execute(delete(Consentimento).where(Consentimento.usuario_id.is_(None), Consentimento.criado_em < agora - CONSENT_ANONIMO)).rowcount
    r["xp_ip"] = db.execute(update(ExperienciaXP).where(ExperienciaXP.criado_em < agora - XP_IP, ExperienciaXP.ip_hash != "").values(ip_hash="")).rowcount
    db.commit()
    return r


if __name__ == "__main__":
    from ..db import SessionLocal
    from ..migrar import upgrade_head
    upgrade_head()
    with SessionLocal() as db:
        print(limpar(db))
