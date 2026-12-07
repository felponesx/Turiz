# TURIZ OMNIDATA — Auditoria antes da implementação (2026-12-07)

Só leitura. Objetivo: saber o que já existe para **reaproveitar** e não recriar.

## O que já existe e é reaproveitado

| Componente pedido | Já existe | Onde |
|---|---|---|
| Orquestração, agenda, fila, retry, dead-letter | Sim | `core/` (despachante, fila, agenda, comandos) + `nucleo.yml` + `nucleo-gatilho.yml` |
| Status/progresso/logs dos bots | Sim | `bots/status.py` (branch `bot-status`), painel |
| Contrato tarefa/resultado | Sim | `contratos/` (TarefaBot, ResultadoBot, Achado com fonte e evidência) |
| Captação Receita (CNPJ) | Sim, com limites | `app/sources/receita.py`: só CNAE principal 5611, só situação ativa, sem incremental; CNPJ nunca gravado |
| OpenStreetMap | Sim | `app/sources/osm.py` (grade 4×4) + `geoscanner/` (por distrito e categoria) |
| Sites oficiais (JSON-LD) | Sim | `app/sources/sites.py` (robots.txt, JSON-LD Restaurant/Event) |
| Redes sociais | Parcial | `app/sources/instagram.py` (só perfis publicados pelo próprio lugar) |
| Cardápios | Parcial | `app/sources/cardapios.py` (link/PDF; itens só via JSON-LD) |
| Eventos (com histórico, cancelamento, dedup) | Sim | `app/eventos/` (v2: fontes, links, locais, atualizações, duplicatas, coletas_log) |
| Deduplicação | Sim | `revisao/dedup.py` (lugares), `app/eventos/dedup.py` (eventos) |
| Verificação de localização | Sim | `revisao/localizacao.py` |
| Score de confiabilidade/completude | Sim | `revisao/score.py` |
| Cobertura geográfica | Sim | `cobertura/` (96 distritos oficiais, score, prioridades, histórico de buscas) |
| Mapeamento de itens | Sim | `mapeamento/` |
| Classificação gastronômica | Sim (regras) | `cobertura/categorias.py` + `cobertura_config.yml` |
| Banco | Sim | SQLAlchemy + Alembic (`migracoes/` 0001–0003); dados persistidos em `data/*.json` (git) e SQLite efêmero |
| API protegida | Sim | FastAPI (`app/`), escopos ingest < moderacao < admin, limitadores, auditoria |
| Painel ("Revisor") | Sim | `painel/` (Início, Bots, Calendário, Base, Sistema) |

## Lacunas encontradas

1. Não há **registro central de fontes** com estado, histórico e detecção de falha (só `fontes_eventos.yml` e `sources.yml`, separados).
2. Não há **proveniência por campo** (de onde veio cada endereço, telefone…), nem resolução de conflitos.
3. Não há **inteligência editorial** nem **notícias**.
4. Não há **adaptadores de IA** (nenhum modelo integrado).
5. Resolução de entidades só por regras de dedup; sem níveis, sem desfazer.
6. Não há **detecção de mudanças** em lugares (só em eventos).
7. Não há **indicações de usuários**.
8. Não há **insights**, nem **monitoramento** que aponte bots parados ou fontes falhando.
9. Receita: ignora CNAE secundário, não acompanha encerramentos, não é incremental.
10. Geo Scanner: consulta o distrito inteiro de uma vez; o Overpass público dá timeout em ~60% das buscas.
11. Revisão manual (aprovar/rejeitar) não existe no painel.

## Restrições que continuam valendo

- Repositório **público**: nada de CNPJ, CPF, e-mail ou razão social nos arquivos (regra do projeto, `scripts/verificar_privacidade.py`).
- Sem raspagem que viole termos; robots.txt sempre respeitado.
- Sem custo novo sem autorização; sem chaves em arquivos.
- `data/lugares.json` continua sendo escrito só pelos coletores existentes; o OMNIDATA escreve arquivos próprios em `data/omnidata/`.
