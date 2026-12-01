"""Adaptadores: levam a saída dos bots que JÁ existem para o contrato padrão (prova de que o contrato cabe no sistema atual)."""
from datetime import datetime

from .modelos import Achado, Evidencia, ResultadoBot, StatusTarefa


def de_descobertas(tarefa_id: str, descobertas: list[dict], busca: dict | None = None) -> ResultadoBot:
    """Geo Scanner: descobertas (data/descobertas) + registro da busca (coverage_history.buscas) → ResultadoBot."""
    achados = []
    for d in descobertas:
        coletado = datetime.fromisoformat(d["descoberto_em"])
        ev = [Evidencia(tipo="url", referencia=f"https://www.openstreetmap.org/{d['fonte_id']}"), Evidencia(tipo="coordenada", referencia=f"{d['lat']},{d['lon']}")]
        for campo in ("nome", "endereco", "telefone", "site"):
            if d.get(campo):
                achados.append(Achado(campo=campo, valor=d[campo], fonte_original=f"openstreetmap:{d['fonte_id']}", coletado_em=coletado, evidencia=ev, confianca=0.6))
        achados.append(Achado(campo="coordenadas", valor=[d["lat"], d["lon"]], fonte_original=f"openstreetmap:{d['fonte_id']}", coletado_em=coletado, evidencia=ev, confianca=0.8))
    falhou = bool(busca and busca.get("status") == "falhou")
    return ResultadoBot(tarefa_id=tarefa_id, bot="geo_scanner", versao_bot="1", modelo="regras+overpass", achados=achados,
                        status=StatusTarefa.falhou if falhou else StatusTarefa.concluida if achados else StatusTarefa.sem_resultado,
                        erro=(busca or {}).get("error") if falhou else None, precisa_reverificar=not achados and not falhou, reverificar_em_dias=14 if (not achados and not falhou) else None,
                        contagens={"achados": len(descobertas)} if descobertas else {})
