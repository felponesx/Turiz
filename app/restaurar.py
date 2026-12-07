"""Carrega data/*.json no banco (usado no startup da API, no workflow e manualmente)."""
import gzip
import json
import os
from datetime import datetime
from .db import Base, SessionLocal, engine
from .ingest import upsert
from .models import Cardapio, Evento, Imagem, Lugar, RedeSocial


def restaurar(pasta="data"):
    from .migrar import upgrade_head
    from .eventos import snapshot
    upgrade_head()
    saida = {}
    with SessionLocal() as db:
        v2 = snapshot.restaurar(db, pasta)           # eventos v2 (com relacionamentos); None se não há snapshot ou o banco já tem eventos
        if v2 is not None:
            saida["eventos_v2"] = v2
        tem_v2 = os.path.exists(os.path.join(pasta, snapshot.ARQUIVO))
        for nome, modelo in (("lugares", Lugar), ("eventos", Evento), ("imagens", Imagem), ("redes_sociais", RedeSocial), ("cardapios", Cardapio)):
            p = os.path.join(pasta, f"{nome}.json")
            if not os.path.exists(p) or (nome == "eventos" and tem_v2):   # com snapshot v2, o legado de eventos é redundante
                continue
            regs = json.load(open(p, encoding="utf-8"))
            for r in regs:
                for k in ("inicio", "fim"):
                    if r.get(k):
                        r[k] = datetime.fromisoformat(r[k])
                r.pop("id", None)
            saida[nome] = upsert(db, modelo, regs)
        # base ampliada da CAPITAL (Receita + Censo IBGE 2022): arquivos grandes, comprimidos. Sem CNPJ (veja app/sources/ampliacao.py).
        # Os demais municípios do estado ficam em data/estado/ (contados no painel, fora do banco do app).
        for arq, fonte in (("lugares_receita.json.gz", "receita"), ("lugares_ibge.json.gz", "ibge")):
            p = os.path.join(pasta, arq)
            if not os.path.exists(p):
                continue
            with gzip.open(p, "rt", encoding="utf-8") as f:
                regs = json.load(f)
            if db.query(Lugar).filter(Lugar.fonte == fonte).count() == 0:   # banco novo: carga em bloco (rápida)
                db.bulk_insert_mappings(Lugar, regs)
                db.commit()
                saida[f"lugares_{fonte}"] = {"novos": len(regs), "atualizados": 0}
            else:
                saida[f"lugares_{fonte}"] = upsert(db, Lugar, regs)
        # OMNIDATA (fontes, proveniência, entidades, editorial, social, qualidade, alertas): tabelas derivadas, recarregadas inteiras
        if os.path.isdir(os.path.join(pasta, "omnidata")):
            from omnidata import banco
            saida["omnidata"] = banco.carregar(db, pasta)
    return saida
