# TURIZ AI — Especificação técnica de implementação

Base: a arquitetura proposta (6 camadas, 37 bots especializados, 5 motores, captação por lacunas, ML). Esta especificação a liga ao que **já roda** no TURIZ.
Tudo o que está marcado "existe" ou "parcial" aponta para um bot real de `bots/registry.py`; o catálogo completo está em `bots/catalogo.yml` e é conferido por testes.

## 1. Decisões que precisam de você antes de construir

1. **Foram mantidos os 37 bots das tabelas** (a proposta chamava de 32, mas as tabelas somam 37). "Imagens" aparece em Captação (buscar fotos) e em Qualidade (conferir a correspondência); no catálogo o segundo se chama "Verificação de imagens". Nenhuma fusão foi feita.
2. **CNPJ e MEI batem na regra de privacidade do projeto.** Hoje o bot da Receita usa os dados abertos só para achar estabelecimentos e **nunca grava o CNPJ**; MEI foi excluído de propósito (a razão social costuma ser o nome e o CPF da pessoa). Por isso o bot "CNPJ" é `parcial` (descobre sem guardar o número) e o bot "MEI" está `bloqueado`. Liberar isso exige decisão sua e base legal (LGPD). O contrato de comunicação já **recusa** CNPJ, CPF e e-mail em qualquer campo.
3. **PostgreSQL + PostGIS** muda a infraestrutura. Hoje o "banco" são arquivos `data/*.json` no git, reconstruídos em SQLite a cada execução, sem servidor e sem custo. Postgres exige um servidor hospedado (custo ou plano gratuito limitado) e uma API que o app consuma. Recomendação em etapas na seção 7; **não vou contratar nada sem sua autorização.**
4. **Falta "Redes sociais" nas 6 camadas.** O bot atual (`instagram`) liga cada lugar ao perfil que o próprio lugar publica. No catálogo ele está dentro de "Contatos". Se quiser um bot próprio, passam a ser 38.
5. **Dados do Google não treinam modelos.** Os termos do Google Places restringem armazenamento e uso dos dados. O aprendizado (seção 8) usa só fontes abertas e os dados do próprio TURIZ.

## 2. Contrato único de comunicação (já implementado em `contratos/`)

Todo bot recebe uma `TarefaBot` e devolve um `ResultadoBot`. Validação por Pydantic, campos extras proibidos.

**TarefaBot** (o que o Core entrega): `tarefa_id`, `bot`, `tipo`, `alvo` (lugar, distrito e/ou categoria), `procurar` (campos a encontrar), `fontes_autorizadas`, `resultado_esperado`, `origem` (lacuna, agenda, manual, dependência, reprocessamento), `prioridade`, `limites`.

**ResultadoBot** (o que o bot devolve): `tarefa_id`, `bot`, `versao_bot`, `status` (concluída, parcial, sem resultado, falhou, aguardando credencial, bloqueada), `achados[]`, `precisa_reverificar` (+ `reverificar_em_dias`), `contagens`, `erro`, `duracao_s`, `modelo` (regra, ML ou LLM, com versão).
Cada **Achado**: `campo`, `valor`, `fonte_original` (obrigatória), `coletado_em`, `evidencia[]` (obrigatória: url, trecho, coordenada, arquivo ou registro), `confianca` (0–1), `fonte_independente`.

Regras que o contrato impõe: concluída sem achados é erro (use "sem resultado"); falha exige `erro`; confiança fora de 0–1 é recusada; **CNPJ, CPF, e-mail e razão social nunca trafegam**.
Por que isso ajuda o ML: o campo `modelo` registra qual método produziu cada achado; trocar o método de um bot não muda o resto do sistema, e cada resultado vira um exemplo de treino rastreável.

Prova de encaixe: `contratos/adaptadores.py` converte a saída real do Geo Scanner para o contrato (testado), e `contratos/lacunas.py` transforma a fila de prioridades da cobertura em `TarefaBot` (testado com a fila real).

## 3. Os 37 bots

### Captação

| Bot | O que faz | Estado | Hoje é | Tarefa (tipo) | Depende de | Devolve |
|---|---|---|---|---|---|---|
| Prospecção | Busca estabelecimentos em várias fontes | parcial | sites, google | `descobrir_estabelecimento` | oportunidades | `descoberta` |
| CNPJ | Identifica empresas ativas (CNAE 5611) por dados abertos | parcial | receita | `identificar_empresa` | — | `descoberta` |
| MEI | Identificar microempreendedores | bloqueado | — | `identificar_empresa` | — | `descoberta` |
| Geolocalização | Busca por coordenadas, áreas e regiões (OpenStreetMap) | existe | osm, geo_scanner | `buscar_por_area` | oportunidades | `descoberta` |
| Busca territorial | Varre distritos, bairros e ruas | parcial | geo_scanner | `buscar_por_area` | oportunidades | `descoberta` |
| Descoberta | Encontra locais ainda não cadastrados | parcial | geo_scanner | `descobrir_estabelecimento` | oportunidades | `descoberta` |
| Eventos | Capta eventos e festivais | existe | eventos | `buscar_eventos` | — | `evento` |
| Imagens | Encontra fotografias com origem e licença | existe | imagens, fotos, fotos_exemplo | `buscar_imagens` | — | `imagem` |
| Cardápios | Identifica menus e pratos | parcial | cardapios | `buscar_cardapio` | sites | `cardapio` |
| Sites | Pesquisa sites oficiais | parcial | sites | `encontrar_site` | — | `site` |

### Inteligência

| Bot | O que faz | Estado | Hoje é | Tarefa (tipo) | Depende de | Devolve |
|---|---|---|---|---|---|---|
| Classificador | Identifica categorias | parcial | cobertura | `classificar` | — | `classificacao` |
| Gastronomia | Reconhece especialidades culinárias | planejado | — | `classificar` | classificador, cardapios | `classificacao` |
| Experiências | Identifica experiências diferenciadas | planejado | — | `classificar` | classificador | `classificacao` |
| Oportunidades | Identifica regiões pouco exploradas | existe | cobertura | `medir_cobertura` | confiabilidade | `pontuacao` |
| Tendências | Detecta novidades e tendências | planejado | — | `detectar_tendencia` | historico | `sinal` |
| Relevância | Calcula a importância para o TURIZ | planejado | — | `pontuar_relevancia` | confiabilidade, classificador | `pontuacao` |

### Qualidade

| Bot | O que faz | Estado | Hoje é | Tarefa (tipo) | Depende de | Devolve |
|---|---|---|---|---|---|---|
| Deduplicador | Evita estabelecimentos repetidos | existe | deduplicador | `identificar_duplicidade` | — | `relacao` |
| Auditor | Confere informações e fontes | parcial | revisor | `validar_registro` | — | `verificacao` |
| Verificador | Confirma dados (endereço, coordenadas, existência) | parcial | location_check | `validar_registro` | — | `verificacao` |
| Verificação de imagens | Confere se a foto corresponde ao lugar | planejado | — | `validar_imagem` | imagens | `verificacao` |
| Monitor | Detecta alterações em registros já conhecidos | planejado | — | `monitorar_mudancas` | historico | `sinal` |
| Confiabilidade | Calcula a confiança dos registros (0–100) | existe | revisor | `pontuar_confiabilidade` | deduplicador | `pontuacao` |

### Enriquecimento

| Bot | O que faz | Estado | Hoje é | Tarefa (tipo) | Depende de | Devolve |
|---|---|---|---|---|---|---|
| Contatos | Telefone e site comerciais públicos | parcial | osm, sites, instagram | `enriquecer` | sites | `campo` |
| Preços | Faixas de preço | planejado | — | `enriquecer` | cardapios | `campo` |
| Horários | Funcionamento | parcial | osm | `enriquecer` | — | `campo` |
| Pratos | Identifica pratos especiais | planejado | — | `enriquecer` | cardapios | `campo` |
| Ambiente | Características do local | planejado | — | `enriquecer` | imagens | `campo` |
| Acessibilidade | Informações de acessibilidade | parcial | osm | `enriquecer` | — | `campo` |

### Inteligência territorial e recomendações

| Bot | O que faz | Estado | Hoje é | Tarefa (tipo) | Depende de | Devolve |
|---|---|---|---|---|---|---|
| Mapa | Organiza estabelecimentos no território (distrito, coordenadas) | parcial | cobertura | `padronizar` | — | `campo` |
| Cobertura | Mede regiões descobertas | existe | cobertura | `medir_cobertura` | confiabilidade | `pontuacao` |
| Roteiros | Agrupa experiências próximas | planejado | — | `agrupar` | relevancia | `agrupamento` |
| Ranking | Classifica relevância | planejado | — | `pontuar_relevancia` | relevancia | `pontuacao` |
| Recomendação | Alimenta as sugestões do aplicativo | planejado | — | `recomendar` | ranking, roteiros | `recomendacao` |

### Banco e distribuição

| Bot | O que faz | Estado | Hoje é | Tarefa (tipo) | Depende de | Devolve |
|---|---|---|---|---|---|---|
| Organizador | Padroniza registros | parcial | enderecos | `padronizar` | — | `campo` |
| Atualizador | Atualiza informações | parcial | osm, receita | `padronizar` | organizador | `campo` |
| Histórico | Registra as mudanças (campo, valor antigo e novo, fonte) | planejado | — | `registrar_mudanca` | — | `mudanca` |
| Publicador | Integra os dados ao aplicativo | parcial | turiz_app | `publicar` | confiabilidade | `publicacao` |

Resumo: 7 existem, 16 existem em parte, 13 são planejados e 1 está bloqueado (MEI).

## 4. Os cinco motores compartilhados

| Motor | Estado | Base que já existe |
|---|---|---|
| Reconhecimento | parcial | `cobertura/categorias.py` (regras de categoria), `revisao/dedup.py` |
| Extração | parcial | `app/sources/sites.py` e `cardapios.py` (JSON-LD, links, PDF). Falta extrair itens e preços de cardápio em escala |
| Geolocalização | existe | `cobertura/geo.py` (distritos oficiais) e `revisao/localizacao.py` |
| Validação | existe | `revisao/score.py` (confiabilidade 0–100 com fontes independentes) |
| Aprendizado | planejado | começa pelo contrato (cada resultado guarda método, versão e confiança) mais as decisões humanas da Revisão |

Regra de uso: um bot chama um motor como biblioteca; nenhum motor é um bot e nenhum tem agenda própria.

## 5. Orquestrador e captação por lacunas

O Core (agenda, fila com prioridade, retry, dead-letter) já é o orquestrador. A captação por lacunas já tem a primeira metade:
- **Detecta a lacuna:** `cobertura` mede, por distrito e categoria, o que falta (poucos lugares, localização imprecisa, confiabilidade baixa) e gera `coverage_priorities` com score 0–100.
- **Traduz em tarefa:** `lacunas_para_tarefas` cria `TarefaBot` com origem `lacuna` para os scanners que **existem** (hoje só o Geo Scanner).
- **Falta:** ligar essas tarefas à fila do Core (hoje o Geo Scanner lê a fila de prioridades direto) e criar as lacunas que a cobertura ainda não mede: lugares sem foto, cardápios sem preço, eventos sem data confirmada. Essas dependem dos bots de Enriquecimento.
- **Evita desperdício:** o intervalo adaptativo e o histórico de buscas já impedem repetir busca sem novidade.

## 6. Dependências entre camadas

Captação → Qualidade (deduplicar, pontuar) → Inteligência (classificar) → Enriquecimento (completar) → Territorial (cobertura, ranking) → Distribuição (publicar). As dependências bot a bot estão em `bots/catalogo.yml` (campo `depende`); um teste garante que não há ciclo.

## 7. Banco de dados: PostGIS em etapas

1. **Agora:** manter `data/*.json` + SQLite efêmero + Alembic. Sem custo, versionado, funciona.
2. **Preparar:** manter os modelos SQLAlchemy compatíveis com Postgres e acrescentar coluna de geometria só em migração. Nenhum bot depende de SQLite específico.
3. **Quando houver servidor:** subir um Postgres com PostGIS (gratuito limitado ou pago, decisão sua), importar `lugares` e as tabelas novas por migração, ligar a API e só então mudar o app de dados embutidos para API.
4. **Ganho real do PostGIS:** busca por raio ("perto de mim"), roteiros, junção espacial com distritos e deduplicação por distância no banco.
O limite do desenho atual: `lugares.json` já passa de 13 MB e é reescrito a cada ciclo; é o primeiro motivo concreto para migrar.

## 8. Machine Learning: o que há de dado hoje

| Modelo candidato | Rótulos disponíveis hoje | Situação |
|---|---|---|
| Classificador de culinária | 2.364 lugares do OSM com culinária (a Receita não traz culinária) | dá para um primeiro modelo de texto (nome → culinária), com validação separada |
| Par duplicado (sim/não) | 349 duplicados confirmados e 497 "unidade diferente" por regra | são rótulos **fracos** (saem de regras). Precisam de decisão humana para treino confiável |
| Calibração do score de confiabilidade | nenhum | falta decisão humana: a tela de aprovar/rejeitar ainda não existe |
| Correspondência de imagem | 166 imagens aprovadas por política, sem verificação visual | insuficiente |
| Relevância e recomendação | nenhum sinal de uso | precisa de dados do app (cliques, favoritos) |

Conclusão honesta: hoje **há dado para o classificador de culinária e quase nada para o resto**. O primeiro passo útil é construir a tela de **Revisão manual** (aprovar, rejeitar, corrigir, vincular): cada decisão vira rótulo confiável. Sem isso, o "motor de aprendizado" treinaria nas próprias regras e só as reproduziria.
Regras do aprendizado: treino só com fontes abertas e dados do TURIZ; conjunto de teste separado por distrito; todo modelo registra versão e métrica; o modelo nunca substitui uma regra de segurança ou de privacidade; **um modelo só entra em produção se vencer a regra atual no conjunto de teste**.

## 9. Ordem de implementação recomendada

1. **Contrato nos bots existentes** (adaptadores para Revisor, Deduplicador, Cobertura, Eventos): cada um passa a gravar `ResultadoBot`. Sem mudar o que eles fazem.
2. **Tela de Revisão manual** no painel (rótulos humanos, base do ML).
3. **Bots de Enriquecimento** de maior valor com dado aberto: horários e contatos a partir do OSM e dos sites; preços e pratos a partir dos cardápios.
4. **Histórico** (campo, valor antigo e novo, fonte): base do Monitor e das Tendências.
5. **Web Scanner** (descoberta por guias e sites) e o filtro de publicação por nota (Fase 9).
6. **Classificador de culinária** (primeiro modelo) e, depois, relevância e ranking.
7. **Postgres/PostGIS**, quando houver servidor autorizado.

## 10. O que foi implementado nesta etapa

`bots/catalogo.yml` e `bots/catalogo.py` (37 bots, 6 camadas, 5 motores, estados reais) · `contratos/` (modelos, adaptador do Geo Scanner, geração de tarefas por lacuna) · `tests/contratos/` (10 testes: catálogo consistente com o registro, sem ciclos, privacidade do contrato, encaixe com dados reais). Nada existente foi alterado e nenhum bot novo foi ativado.
