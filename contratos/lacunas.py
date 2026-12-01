"""Captação inteligente por lacunas: transforma a fila de prioridades da cobertura em TarefaBot. Só GERA tarefas; quem as executa é o Core."""
from .modelos import TarefaBot

TIPO_POR_CATEGORIA_SEM_LUGARES = "descobrir_estabelecimento"
FONTES_PADRAO = {"geo": ["openstreetmap_overpass"], "web": ["sites_oficiais"], "instagram": ["api_oficial_ou_links_publicados"]}


def lacunas_para_tarefas(prioridades: list[dict], catalogo: dict, limite: int = 20, disponiveis_apenas: bool = True) -> list[TarefaBot]:
    """prioridades: linhas de coverage_priorities. Cada linha vira uma tarefa para o bot recomendado (só scanners que existem, por padrão)."""
    tarefas = []
    for p in sorted(prioridades, key=lambda x: (-x["priority_score"], x["id"])):
        for s in p.get("recommended_scanners", []):
            if disponiveis_apenas and not s.get("disponivel"):
                continue
            if s["id"] not in FONTES_PADRAO:
                continue
            alvo = {"distrito": p["neighborhood_id"], **({"categoria": p["category"]} if p.get("category") else {})}
            tarefas.append(TarefaBot(tarefa_id=f"lacuna:{p['id'].replace('*', 'distrito')}:{s['id']}", bot={"geo": "geo_scanner"}.get(s["id"], s["id"]), tipo=TIPO_POR_CATEGORIA_SEM_LUGARES, alvo=alvo,
                                     procurar=["nome", "endereco", "coordenadas", "categoria"], fontes_autorizadas=FONTES_PADRAO[s["id"]],
                                     resultado_esperado=p.get("objective") or "descobrir estabelecimentos", origem="lacuna",
                                     prioridade="alta" if p["priority_score"] >= 80 else "normal"))
            break
        if len(tarefas) >= limite:
            break
    return tarefas
