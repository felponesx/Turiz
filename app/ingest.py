"""Upsert de registros normalizados no banco."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from .cnpj import contem_cnpj
from .models import Avaliacao, Cardapio, Evento, Imagem, Lugar, RedeSocial

_CAMPOS = {Lugar: {c.name for c in Lugar.__table__.columns} - {"id", "atualizado_em"},
           Evento: {c.name for c in Evento.__table__.columns} - {"id", "atualizado_em"},
           Imagem: {c.name for c in Imagem.__table__.columns} - {"id", "atualizado_em"},
           RedeSocial: {c.name for c in RedeSocial.__table__.columns} - {"id", "atualizado_em"},
           Cardapio: {c.name for c in Cardapio.__table__.columns} - {"id", "atualizado_em"},
           Avaliacao: {c.name for c in Avaliacao.__table__.columns} - {"id"}}


def upsert(db: Session, modelo, registros: list[dict]) -> dict:
    novos = atualizados = 0
    for r in registros:
        r = {k: v for k, v in r.items() if k in _CAMPOS[modelo]}
        if modelo is Lugar and contem_cnpj(r.get("site")):
            r["site"] = ""                        # URL com CNPJ no caminho (ex.: loja de marketplace): regra do projeto é nunca gravar
        if modelo is Imagem:
            if contem_cnpj(r.get("url")) or contem_cnpj(r.get("thumb_url")):
                continue
            if contem_cnpj(r.get("creditos_url")):
                r["creditos_url"] = ""
        if modelo is Imagem:
            cond = (Imagem.lugar_fonte == r["lugar_fonte"], Imagem.lugar_fonte_id == r["lugar_fonte_id"], Imagem.url == r["url"])
        elif modelo is RedeSocial:
            cond = (RedeSocial.lugar_fonte == r["lugar_fonte"], RedeSocial.lugar_fonte_id == r["lugar_fonte_id"],
                    RedeSocial.rede == r.get("rede", "instagram"), RedeSocial.usuario == r["usuario"])
        elif modelo is Cardapio:
            cond = (Cardapio.lugar_fonte == r["lugar_fonte"], Cardapio.lugar_fonte_id == r["lugar_fonte_id"], Cardapio.url == r["url"])
        elif modelo is Avaliacao:
            cond = (Avaliacao.experiencia_ref == r["experiencia_ref"],)
        else:
            cond = (modelo.fonte == r["fonte"], modelo.fonte_id == r["fonte_id"])
        obj = db.scalar(select(modelo).where(*cond))
        if obj is None:
            db.add(modelo(**r))
            novos += 1
        else:
            for k, v in r.items():
                if k == "status" and getattr(obj, "status", None) in ("rejeitada", "rejeitado"):
                    continue                      # rejeição da moderação (PATCH /imagens, /redes...) vale: o bot não reaprova
                if k == "extra" and isinstance(v, dict) and isinstance(obj.extra, dict):
                    v = {**obj.extra, **v}  # preserva chaves de outros bots (ex.: endereço do Nominatim)
                setattr(obj, k, v)
            atualizados += 1
    db.commit()
    return {"novos": novos, "atualizados": atualizados}
