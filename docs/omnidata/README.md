# TURIZ OMNIDATA

Camada de inteligência de dados do Turiz. Ela junta o que os bots já coletam (Receita, OSM, sites, eventos, imagens, Instagram, cardápios)
com fontes novas (imprensa, notícias, sites oficiais, APIs oficiais de redes sociais, indicações de usuários) e produz, com evidência:
registro central de fontes, resolução de entidades (duplicados) com desfazer, proveniência por campo, conflitos, score de qualidade 0–100,
detecção de mudanças, cobertura, alertas e insights. Tudo aparece no Revisor em **Base › OMNIDATA** (`#/omnidata/visao`).

Documentos desta pasta:

| Arquivo | Conteúdo |
|---|---|
| `README.md` | arquitetura, componentes, fluxos, saídas, agenda, como executar, monitoramento, testes, solução de problemas |
| `FONTES_E_CREDENCIAIS.md` | todas as fontes do registro, o que cada uma exige e como configurar as credenciais |
| `SEGURANCA.md` | segurança de rede, conteúdo não confiável, IA, LGPD, custos |
| `BANCO.md` | tabelas novas (migração 0004) e como os dados persistem |
| `AUDITORIA.md` | levantamento feito antes da implementação (o que foi reaproveitado) |

## Arquitetura

```
                 GitHub Actions (concorrência "dados": um bot de dados por vez)
 ┌──────────────────────────────────────────────────────────────────────────────────────┐
 │ bots existentes ── data/*.json(.gz)            omnidata.yml                          │
 │ (receita, osm,      lugares, revisao,          ├ editorial --sondar  (confere feeds) │
 │  sites, eventos…)   duplicados, eventos,       ├ editorial --coletar (imprensa)      │
 │        │            cobertura…                 ├ enriquecimento      (sites oficiais)│
 │        ▼                 │                     ├ social              (APIs oficiais) │
 │  branch bot-status ──────┼──────────┐          └ motor               (núcleo)        │
 │  (status/histórico)      ▼          ▼                    │                           │
 │                   omnidata.motor: fontes → entidades → proveniência → qualidade       │
 │                   → mudanças → monitoramento → insights → resumo                      │
 │                          │                                                            │
 │                          ▼                                                            │
 │                   data/omnidata/*.json(.gz)  ── scripts/commitar_dados.sh ──► main    │
 └──────────────────────────────────────────────────────────────────────────────────────┘
        ▲ decisões (control/decisoes.json)                │ leitura (GitHub raw/API)
        │                                                  ▼
  Revisor (painel/) ── comando ──► nucleo.yml ──► core/comandos.aplicar ──► branch bot-control
```

Princípios:

- **Nada é inventado.** Os números vêm dos arquivos de dados reais. Fonte sem credencial ou autorização fica com status
  "aguardando", nunca "funcionando". Sem dados, o painel diz "ainda não há dados".
- **Etapas isoladas.** Cada etapa do motor roda em `Motor.etapa()`: se uma falha, registra o erro (com pilha no log) e as demais seguem.
- **Idempotência.** Reexecutar com os mesmos dados gera os mesmos arquivos (gzip com `mtime=0`, ids derivados de conteúdo, execução
  de fonte identificada por `(fonte, início)`).
- **Reaproveitamento.** Nenhum bot existente foi removido. O OMNIDATA lê o que eles publicam (`data/` e `bot-status`).

## Componentes (`omnidata/`)

| Módulo | Função |
|---|---|
| `fontes.yml`, `fontes.py` | **Source Registry**: 22 fontes com categoria, tipo, URL oficial, método, termos, frequência, credenciais e autorização. Estado e histórico calculados das execuções reais publicadas pelos bots. Status: Funcionando, Desativada, Aguardando autorização, Aguardando credencial, Aguardando hospedagem da API, Ainda não executada, Com falhas seguidas, Sem resultados recentes, Atrasada. |
| `rede.py` | Cliente HTTP seguro: só HTTPS (ou HTTP na porta 80), bloqueio de IP privado/loopback/link-local (SSRF) inclusive após redirecionamento, robots.txt, limite de redirecionamentos, tamanho e tempo, intervalo por host, User-Agent identificado. |
| `feeds.py` | Leitura de RSS 2.0 e Atom com defusedxml (sem XXE/entidades), texto de elementos com filhos. |
| `editorial.py` | Sondagem dos feeds candidatos (`--sondar`) e coleta (`--coletar`) de imprensa e notícias. Casa menções com estabelecimentos pelo **nome completo** (2+ palavras, 8+ letras, ao menos uma palavra distintiva, inicial maiúscula no texto; nome de rede ou repetido fica ambíguo e não é ligado; nome igual ao de uma avenida, sem tipo de lugar, é ignorado). Guarda só título, link, veículo, data e um trecho curto (≤200 caracteres). Classifica notícias (inauguração, fechamento, expansão, mudança de endereço, novo chef, prêmio, cardápio, evento, tendência, outro) pelo título primeiro; feeds gerais só guardam notícia com tipo útil ou que cite um lugar da base. |
| `enriquecimento.py` | Visita sites oficiais (respeitando robots.txt e um limite por execução), verifica se o site é mesmo do lugar, extrai horário JSON-LD, redes publicadas pelo próprio site, detecta mudanças por hash, agregadores (não oficiais) e domínios que não existem mais ("domínio fora do ar"). |
| `social.py` | Sem raspagem: perfis publicados pelo próprio lugar (site oficial, OSM, Wikidata); vídeos do YouTube que o site oficial ou a imprensa publicaram, completados pelo oEmbed público (sem chave). Opcionais, com chave: YouTube Data API e Instagram Graph `business_discovery`. |
| `descoberta_sites.py` | Busca própria de sites oficiais sem chave: domínios a partir do nome, DNS, visita respeitando robots.txt; oficial só com nome + prova de local; rede só com presença em SP; recusa homônimo de outra região e domínio estacionado. Exporta eventos JSON-LD para o coletor de eventos. |
| `wikidata.py` | Dados abertos CC0 (SPARQL): site, telefone, perfis, abertura/fechamento e prêmios; liga só com nome compatível a até 250 m. |
| `base.py` | Base própria consolidada (`base.json.gz`): um registro por estabelecimento com o valor escolhido de cada campo e [fonte, status, confiança]. |
| `ia/` | IA agnóstica de provedor: `regras` (sem custo, padrão), `claude` (SDK oficial, saída estruturada por JSON Schema), `openai_compat` (qualquer endpoint compatível). Conteúdo de fonte vai delimitado como dado, resposta validada por esquema, teto de chamadas por execução, queda automática para `regras`. |
| `entidades.py` | Resolução de entidades: sinais (nome, proximidade, telefone, site, endereço, CEP, rede/unidade), score 0–1, níveis confirmada ≥0,90 / provável ≥0,70 / incerta ≥0,45 / distinta. **Só nível "confirmada" funde automaticamente**; as demais vão para revisão. Endereço divergente ou número de unidade diferente limita o score a 0,3. Decisões do revisor (aprovar, rejeitar, desfazer, marcar distintos) prevalecem e ficam no histórico. |
| `proveniencia.py` | Proveniência por campo (fonte, método, URL, data, confiabilidade, status confirmado/verificado/observado). Valor confirmado nunca é trocado por um de menor confiança; divergência real vira **conflito**; valores compatíveis (um contém o outro) não. |
| `qualidade.py` | Score 0–100 com 8 dimensões e pesos em `config.yml` (completude, confiabilidade, atualidade, consistência, geográfica, cadastral, fonte, identidade). Faixas: Excelente 80–100, Boa 60–79, Regular 40–59, Fraca 0–39. |
| `mudancas.py` | Retrato dos estabelecimentos a cada execução e diferenças (novo, removido, campo alterado) com histórico limitado. |
| `monitoramento.py` | Alertas com ciclo de vida (ativo/resolvido): bot parado, falhas seguidas, queda de resultado, fonte com falha/sem resultados, conflitos e duplicados pendentes. |
| `insights.py` | Insights só com evidência (números e de onde vieram): lacunas de cobertura, categorias sub-representadas, qualidade baixa, menções na imprensa, aberturas/fechamentos, encerrados na Receita. |
| `motor.py` | Orquestra as etapas e grava `resumo.json`. |
| `api.py` | `POST /sugestoes` (público, antispam), `GET /admin/sugestoes`, `POST /admin/sugestoes/{id}/decisao` (admin), `GET /omnidata/{painel}` (moderação). |
| `banco.py`, `modelos.py` | Carga idempotente dos arquivos no banco (tabelas da migração 0004). Sugestões de usuários nunca são sobrescritas pela carga. |
| `log.py` | Log estruturado (JSON Lines) com nível, componente e contexto, em `data/omnidata/log.jsonl`. |
| `config.yml`, `config.py` | Pesos, limiares, limites e intervalos (mudar não exige mexer no código). |

Mudanças em módulos existentes:

- **Receita** (`app/sources/receita.py`, `coletar_receita.py`): CNAEs secundários de alimentação, atualização incremental pelo mês
  dos arquivos, estabelecimentos encerrados marcados (não apagados). CNPJ, razão social, CPF e sócios continuam fora do repositório;
  o id é derivado de CEP + número + nome.
- **OSM/geoscanner**: grade de busca (cada distrito é dividido em quadrículas de ~2,2 km, para não estourar o tempo do Overpass
  público) e busca por proximidade (raio de 100 a 3000 m). A busca por proximidade roda em Actions › Geo Scanner › Run workflow,
  campo `perto` = `lat,lon,raio_m` (ex.: `-23.5665,-46.6915,800`), ou localmente com `python coletar_geo.py --perto=-23.5665,-46.6915,800` (com `=`, porque a latitude começa com `-`).
  Os achados viram **descobertas aguardando validação**; nada entra em `lugares.json` sem revisão.
- **Núcleo** (`core/comandos.py`): ações `config_fonte` (ligar/desligar fonte) e `decisao_revisao` (fusões e correções de campo), validadas.
- **Frontend** (`frontend/build_api_all.py`): esconde encerrados e registros fundidos; a imagem passa para o registro canônico.
- **Painel** (`painel/app.js`): seção TURIZ OMNIDATA com 13 subseções.

## Fluxos

1. **Coleta** — cada bot coleta da sua fonte e publica status/histórico em `bot-status` e dados em `data/`.
2. **Imprensa** — `editorial --sondar` testa cada feed candidato (robots, HTTP, XML válido com itens) e grava os aprovados em
   `omnidata/feeds_verificados.yml`. `--coletar` só usa feeds verificados.
3. **Sites e redes** — `enriquecimento` e `social` produzem observações (`observacoes.json.gz`) e referências (`social.json`).
4. **Motor** — fontes → entidades → proveniência → qualidade → mudanças → monitoramento → insights → resumo.
5. **Revisão** — no painel, o revisor aprova/rejeita/desfaz fusões ou corrige um campo. O comando vai pela fila do Núcleo
   (`nucleo.yml`), é validado e gravado em `control/decisoes.json` (branch `bot-control`). Na próxima execução do motor a decisão é
   aplicada, e tudo pode ser desfeito.
6. **Indicações** — quando a API estiver hospedada, `POST /sugestoes` recebe indicações (com honeypot, limite por IP e global,
   bloqueio de e-mail/telefone/CPF no texto); elas ficam pendentes até um admin decidir.

## Saídas (`data/omnidata/`)

| Arquivo | Conteúdo |
|---|---|
| `resumo.json` | números gerais, situação de cada etapa, configuração em uso |
| `fontes.json`, `fontes_estado.json` | painel de fontes e histórico de execuções por fonte |
| `entidades.json.gz`, `entidades_historico.json.gz`, `fusoes.json`, `revisao_entidades.json` | relações, fusões, histórico e fila de revisão |
| `proveniencia.json.gz` | valor escolhido por campo, origem e conflitos |
| `qualidade.json.gz` | score e dimensões por estabelecimento |
| `retrato_lugares.json.gz`, `mudancas.json.gz` | retrato atual e histórico de mudanças |
| `alertas.json`, `insights.json` | alertas (com ciclo de vida) e insights com evidência |
| `editorial.json`, `mencoes.json.gz`, `noticias.json` | imprensa e notícias |
| `enriquecimento.json`, `observacoes.json.gz` | sites oficiais e observações extraídas |
| `social.json` | referências sociais (links próprios e APIs oficiais) |
| `log.jsonl` | log estruturado da última execução |

## Agenda

| Quando (Brasília) | O quê |
|---|---|
| diário 07:17 | `omnidata.yml` etapa `tudo` (editorial, enriquecimento, social, motor) |
| diário 19:17 | `omnidata.yml` etapa `editorial` (notícias mudam ao longo do dia) |
| sob demanda | painel › OMNIDATA › Central de bots › Executar (vai pela fila do Núcleo) ou Actions › OMNIDATA › Run workflow |

O workflow usa o grupo de concorrência `dados` (o mesmo dos outros bots de dados), então nunca roda junto com outra coleta.

## Como executar

Na nuvem (recomendado): Actions › **OMNIDATA** › Run workflow, com `etapa` = `tudo`, `motor`, `editorial`, `enriquecimento`,
`social` ou `sondar`. Pelo painel: Central de bots › Executar.

Localmente:

```bash
pip install -r requirements.txt
python -m omnidata.editorial --sondar
python -m omnidata.editorial --coletar
python -m omnidata.enriquecimento --max 20
python -m omnidata.social
python -m omnidata.motor
```

Sem rede (só recalcula a partir dos arquivos): `python -m omnidata.motor --sem-rede`.

## Monitoramento e observabilidade

- Cada execução publica progresso e resultado em `bot-status` (como os demais bots) e aparece na Central de bots.
- `resumo.json` traz a duração e o resultado de cada etapa; `log.jsonl` traz os eventos com nível e contexto.
- `alertas.json` abre e resolve alertas automaticamente; o painel mostra os ativos em Visão geral e Histórico & logs.
- Uma etapa que falha não derruba as outras, mas o workflow termina com falha para aparecer no Actions.

## Testes

```bash
python -m pytest tests/omnidata -q
python -m pytest -q
```

`tests/omnidata/` cobre: registro de fontes e status, idempotência, credenciais (só nomes, nunca valores), SSRF, robots,
redirecionamento e limite de tamanho, RSS/Atom e XXE, delimitação e validação de saída da IA, adaptador Claude com transporte
simulado, níveis e limites da resolução de entidades, decisões e desfazer, proveniência e conflitos, qualidade, mudanças,
monitoramento, insights, editorial, sites oficiais, social sem chaves (sem rede) e com APIs simuladas, Receita (secundários,
encerrados, incremental), API de sugestões (dados pessoais, honeypot, limite, autenticação), carga no banco, painel (13 subseções,
sem `innerHTML`) e workflow (concorrência, segredos). O workflow `seguranca.yml` roda a suíte, bandit, pip-audit, gitleaks e o
verificador de privacidade a cada push.

## Solução de problemas

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Fonte "Aguardando credencial" | segredo não configurado | ver `FONTES_E_CREDENCIAIS.md` |
| Fonte "Aguardando autorização" | depende de aprovação da plataforma (Meta, TikTok, provedor licenciado) | solicitar a aprovação; não há atalho |
| Fonte "Aguardando hospedagem da API" | a API FastAPI não está publicada | hospedar a API; até lá não há indicações de usuários |
| Imprensa vazia | nenhum feed verificado | rodar `etapa=sondar` e ver `omnidata/feeds_verificados.yml` (lista recusados com motivo) |
| "Com falhas seguidas" | o bot da fonte falhou 3+ vezes | ver o log do bot no Actions e em Histórico & logs |
| Etapa do motor com falha | erro numa etapa | `resumo.json` › `etapas` e `log.jsonl` (pilha) |
| Instagram parou | token expirado (erro 190) | gerar um token novo e atualizar o segredo |
| Duplicado fundido errado | — | Duplicados › Desfazer (a decisão é registrada e reversível) |
