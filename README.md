# Turiz

API que coleta restaurantes, bares e eventos de São Paulo de várias fontes, guarda num banco (SQLite por padrão, Postgres via `DATABASE_URL`) e expõe endpoints para os bots.

## Fontes
| Fonte | Dados | Requisito |
|---|---|---|
| `osm` | restaurantes e bares | nenhum (Overpass) |
| `google` | restaurantes e bares, com nota | `GOOGLE_PLACES_API_KEY` (pago) |
| `eventbrite` | eventos das suas organizações | `EVENTBRITE_TOKEN` + `--orgs` |
| `sites` | eventos/lugares via JSON-LD das URLs de `sources.yml` | respeita robots.txt |

Obs.: a Eventbrite não tem mais busca pública, e o Sympla não tem API pública de busca. Para o Sympla, liste as páginas em `sources.yml` (se os termos permitirem).

## Uso
```bash
pip install -r requirements.txt
cp .env.example .env
python coletar.py osm sites    # coleta e atualiza data/*.json
API_KEY=segredo uvicorn app.main:app --reload
```
A API carrega `data/*.json` sozinha no primeiro start (banco vazio). Abra `http://localhost:8000/` para o app (busca, filtros, mapa) e `/docs` para a API.

Endpoints: `GET /lugares` (filtros `tipo`, `q`, `bairro`, `culinaria`, `aberto_agora`), `/lugares/geo`, `/lugares/{id}` (com `horario_estruturado` e `aberto_agora`),
`/lugares/{id}/cardapios`, `/lugares/{id}/eventos`, `/lugares/{id}/avaliacoes`, `/lugares/{id}/imagens`, `/lugares/{id}/redes`, `/eventos`, `/health`;
`POST /ingest/lugares`, `POST /avaliacoes`, `PATCH /avaliacoes/{id}`, `PATCH /imagens/{id}` (header `x-api-key`).

## Git
`.github/workflows/coleta.yml` roda toda segunda (ou manualmente) e commita os snapshots em `data/`. Configure os secrets `GOOGLE_PLACES_API_KEY` e `EVENTBRITE_TOKEN` no repositório.

## Bot de imagens
`python coletar_imagens.py commons site` reúne **referências** de fotos (url, autor, licença) em `data/imagens.json`; não baixa nem republica arquivos.

| Fonte | Origem | Status padrão |
|---|---|---|
| `commons` | Wikimedia Commons via tags `wikimedia_commons`/`wikidata` do OSM | `aprovada` se a licença for livre, senão `pendente` |
| `osm_image` | tag `image` do OSM (URL de outro site) | `pendente` |
| `site` | `og:image` do site do próprio estabelecimento (respeita robots.txt) | `pendente` |

`GET /lugares/{id}/imagens` devolve só as `aprovada` por padrão (`?status=todas`). `PATCH /imagens/{id}?status=aprovada|rejeitada` (header `x-api-key`) modera. Mostre sempre autor e licença ao exibir imagens do Commons. Fotos do Google Places têm termos próprios (não armazenar), por isso ficam de fora por enquanto.
Workflow: `.github/workflows/imagens.yml` (terças, ou manual).

## Automação (pipeline semanal)
Toda segunda 06:00 UTC: **Coleta agendada** (OSM + sites) → **Bot de enderecos** (bairro/CEP/rua) → **Bot de imagens**, encadeados e sem sobreposição (`concurrency: dados`). Cada etapa commita seus arquivos em `data/`. Depois, uma tarefa agendada do Claude sincroniza `data/` com o banco do app e avisa por push.
Qualquer etapa também roda manualmente em Actions → *Run workflow*.

## Bot de Instagram
`python coletar_instagram.py` vincula perfis do Instagram aos lugares **sem raspar o Instagram** (viola os termos e é bloqueado):
- `osm_tag`: tag `contact:instagram` do OpenStreetMap (confiança 0,90, `confirmado`);
- `site`: link para o Instagram no site oficial do lugar, respeitando robots.txt (0,70, `provavel`);
- `api_oficial`: com `INSTAGRAM_TOKEN` e `INSTAGRAM_USER_ID` (conta profissional sua ligada a uma página do Facebook), confere nome/site do perfil via Business Discovery e eleva para `confirmado` (0,98).
A API oficial não tem busca por nome: sem handle vindo do OSM ou do site, não há vínculo automático. `GET /lugares/{id}/redes` lista os perfis. Roda depois do bot de imagens no pipeline semanal.

## Bot de cardápios
`python coletar_cardapios.py [--limite-sites N] [--dry-run]` acha o cardápio **oficial** no site de cada lugar e guarda a referência em `data/cardapios.json`:
- `jsonld`: o site publica o cardápio em schema.org (itens e preços) → `confirmado`;
- `osm_tag`: tag `website:menu`/`menu:url` do OpenStreetMap → `confirmado`;
- `link_site`: link "Cardápio"/"Menu" na página inicial (próprio site, Goomer, MenuDino, Anota Aí, iFood, PDF ou imagem) → `provavel`.
Respeita robots.txt, visita só a página inicial e **não** segue Instagram/Facebook nem raspa o conteúdo de iFood e similares (só o link). Workflow: `cardapios.yml` (depois do bot de Instagram).

## Horários
`GET /lugares/{id}` devolve `horario_estruturado` (dias e faixas) e `aberto_agora`, a partir do `opening_hours` do OSM. Só interpreta regras simples (dias, faixas, `off`, `24/7`, `PH`); se for complexo demais devolve `null` e o texto bruto fica em `horario`. `GET /lugares?aberto_agora=true` filtra quem está aberto (fuso America/Sao_Paulo).

## Eventos (sistema inteligente de coleta)

Eventos reais de várias fontes, num só catálogo, sem inventar nada. Arquitetura:

- **Conectores independentes** (`app/eventos/conectores/`): `ticketmaster` (Discovery API v2), `jsonld` (sites com schema.org, respeita robots.txt),
  `feed_json`, `feed_xml`, `rss`, `planilha` (CSV/XLSX de organizadores) e `navegador` (Playwright, só para páginas que dependem de JavaScript;
  não contorna CAPTCHA/login/paywall: ao detectar, a fonte vira "bloqueada"). Uma fonte com erro não derruba as outras.
- **Cadastro de fontes** em `fontes_eventos.yml` (e `PUT /admin/eventos/fontes`, protegido por X-API-Key): intervalo, prioridade, autorização,
  saúde (`ok | erro | aguardando_credencial | bloqueada | desativada`). Organizadores/parceiros entram como uma entrada `feed_*`/`planilha`.
- **Banco** versionado com Alembic (`migracoes/`, aplicado no startup e em todos os scripts): `eventos` (evento canônico) + `evento_fontes`,
  `evento_fonte_links`, `evento_locais`, `evento_imagens`, `evento_artistas`, `evento_organizadores`, `evento_categorias`, `evento_atualizacoes`
  (histórico), `evento_coletas_log`, `evento_duplicatas` (fila de revisão). Índices por nome, categoria, local e data.
- **Duplicidade**: nome parecido não basta (precisa da mesma data e do mesmo local); o mesmo evento em várias fontes vira UM evento com vários links;
  dúvidas vão para `GET /admin/eventos/duplicatas` (resolver: `POST .../resolver?decisao=mesmo|distinto`). Nada é apagado: cancelados, adiados e
  encerrados ficam com status e histórico.
- **Categorias do TURIZ** (Música e entretenimento · Gastronomia · Cultura e lazer, com subcategorias; um evento pode ter várias): `app/eventos/taxonomia.py`.
- **API pública**: `GET /eventos` (filtros: `q, categoria, cidade, estado, pais, data_de, data_ate, preco_max, gratuito, tipo_local, local, lugar_id, fonte, com_imagem, ordem`),
  `GET /eventos/{id}`, `GET /eventos/categorias`, `GET /eventos/busca?q=shows hoje em São Paulo` (linguagem natural), `GET /lugares/{id}/eventos`.
  Eventos vencidos nunca aparecem como futuros; limite de requisições por IP.
- **Execução**: `python coletar_eventos.py sincronizar | rodar [--fonte SLUG] [--forcar] | fontes | duplicatas | validar-ticketmaster`.
  Workflow "Coleta de eventos" (a cada 6 h; cada fonte só roda quando vence o intervalo). Snapshot em `data/eventos_v2.json.gz`.

### Ticketmaster
Chave **somente** na variável de ambiente `TICKETMASTER_API_KEY` (GitHub: Settings → Secrets → Actions). Sem ela, a fonte fica `aguardando_credencial`.
A chave nunca vai ao front, às respostas da API, aos logs ou ao banco (há testes para isso). Só parâmetros documentados da Discovery API v2 são usados
(`geoPoint` em vez do `latlong` obsoleto; paginação limitada a size×page < 1000, com divisão da janela de datas; 5 req/s; reação a 429).
**A cobertura no Brasil só é conhecida com uma consulta real**: rode o workflow "Coleta de eventos" com "validar_ticketmaster" (ou
`python coletar_eventos.py validar-ticketmaster`) para ver quantos eventos existem no Brasil e em São Paulo.

### Testes
`pytest tests/eventos` (respostas da Ticketmaster SIMULADAS com `httpx.MockTransport`: provam o código, não a API real). Front: `frontend/teste_eventos_front.js`
(Playwright, mobile e desktop). `frontend/build_api_eventos.py` embute os eventos reais do snapshot no protótipo.

## Avaliações
Só avaliações **do próprio TURIZ**, enviadas pelo backend do app depois de uma experiência (`POST /avaliacoes`): três notas (comida, ambiente, atendimento), uma por nota fiscal; só aparecem `publicada`s e, por padrão, só as `validada`s. A tabela **não** é exportada para `data/` (repositório público) e a API nunca devolve o autor. Não guardamos notas de terceiros (Google, TripAdvisor, Foursquare...): os termos desses serviços costumam proibir guardar e republicar.

## Diagnóstico de fontes
`python diagnosticar_fontes.py` (ou Actions → *Diagnostico de fontes*) testa cada fonte candidata a partir do GitHub Actions e gera `FONTES.md` + `data/diagnostico_fontes.json`: abre? robots.txt permite? tem JSON-LD de eventos? precisa de chave? Use o relatório para decidir quais URLs entram em `sources.yml`.

## Segredos (opcionais)
`GOOGLE_PLACES_API_KEY`, `EVENTBRITE_TOKEN`, `TICKETMASTER_API_KEY`, `INSTAGRAM_TOKEN`, `INSTAGRAM_USER_ID` em Settings → Secrets → Actions. Sem eles, a fonte correspondente é simplesmente ignorada.

## Bot da Receita (amplia a base de bares e restaurantes)
`python coletar_receita.py [--arquivos 0,1,...,9]` lê os **dados abertos oficiais da Receita Federal** (CNPJ) e as coordenadas do **IBGE (CNEFE 2022)** e gera `data/lugares_receita.json.gz`: bares, restaurantes e lanchonetes (CNAE 5611-2/01 a 05) **ativos em São Paulo, com nome fantasia**. A coordenada vem do CNEFE por CEP + número (`extra.coordenada_aproximada` = `true` quando só há o centro do CEP). Workflow: `receita.yml` (dias 20 a 27, em lotes, e manual). Municípios, CNAEs e tamanho do lote vêm do `cobertura_config.yml` (veja *Escala* abaixo).

**Privacidade (regra do projeto): o CNPJ de ninguém é gravado, exibido ou devolvido pela API.**
- O número do CNPJ existe só na memória, durante a ligação entre os arquivos da Receita, e é descartado. Os registros de saída nem têm esse campo.
- Não são lidos nem guardados: razão social (em MEI costuma ter o CPF da pessoa), e-mail, telefone (pode ser pessoal) e sócios.
- **MEIs e empresários individuais ficam de fora** por padrão: muitos funcionam na casa da própria pessoa e o endereço seria o endereço residencial dela.
- Uma trava (`validar_privacidade`) examina todos os registros antes de gravar e **aborta** se achar padrão de CNPJ, CPF, e-mail ou número longo em qualquer campo.
- O `fonte_id` é um hash do endereço e do nome (dados públicos), não do CNPJ. Os logs do Actions só mostram contagens.

Limites: "ativo na Receita" não garante que o lugar esteja aberto (pode ser só escritório ou cozinha de delivery) e a coordenada aproximada pode errar algumas centenas de metros. Lugares que já existem no OSM são tratados em `mesclar_com_osm`.

`python sondar_receita.py` (workflow *Sondagem Receita e IBGE*) mostra o formato dos arquivos sem imprimir nenhum dado real.

## Escala (Grande São Paulo, meta de 80.000 a 150.000 estabelecimentos)
Tudo é configurado no `cobertura_config.yml` (lido por `app/escala.py`, que valida e para com a mensagem do campo errado; sem os blocos, o sistema se comporta como antes):

| Bloco | O que controla | Quem lê |
|---|---|---|
| `escala.meta_minima` / `meta_alvo` | metas (80.000 / 150.000) e o progresso em `coverage_summary.json` → `escala` | `cobertura/rodar.py` |
| `escala.passo_grid_graus` (0,025°) | tamanho do quadrante do OSM (~2,7 km); distritos do Geo Scanner maiores que 4× o passo são divididos | `app/sources/grade.py`, `coletar.py`, `geoscanner/scanner.py` |
| `escala.raio_dedup_metros` (35) | raio em que "mesmo nome no mesmo ponto" confirma duplicado (60 m se o bloco faltar). Raio menor = mais pares "possível duplicado" para revisão; nada é apagado | `revisao/dedup.py` (Deduplicador e Geo Scanner) |
| `municipios_ibge` (12) | municípios: código do IBGE validado (dígito verificador) e nome; o código da Receita é achado pelo nome | `coletar_receita.py`, OSM em grade |
| `cnaes_alvo` (13) | CNAEs aceitos da Receita; os que não são restaurante/bar puro passam pelo filtro de nome e viram categoria pelo `categorias` | `app/sources/receita.py` |
| `lotes.receita_por_execucao` (20.000) | candidatos por execução; o cursor `data/receita_cursor.json` (só mês, arquivos lidos e contagens) guarda onde parou | `coletar_receita.py` |
| `lotes.enderecos_por_execucao` (25.000) | teto de lugares por execução do bot de endereços | `coletar_enderecos.py` |
| `lotes.concorrencia_http` (6) | downloads em paralelo da Receita (Estabelecimentos no máximo 2, pelo disco do runner) | `coletar_receita.py` |

- **OSM em grade**: `python coletar.py osm [--osm-max-celulas N] [--osm-max-minutos 70]`. Os limites dos municípios são descobertos uma vez no Overpass (`IBGE:GEOCODIGO`, com o nome como reserva) e guardados em `data/geo/municipios_osm.json`; o cursor `data/osm_grade.json` guarda a próxima posição e os quadrantes pendentes (os que falharam ou ficaram sem tempo são os primeiros da execução seguinte). `python -m app.sources.grade` imprime a consulta de descoberta para conferir no overpass-turbo. Cron extra: terça a sábado só OSM.
- **Receita em lotes**: o ciclo do mês só fecha quando os 10 arquivos foram lidos; só então registros que a Receita deixou de mostrar saem da base. `--reiniciar` recomeça; `--lote 0` volta ao "tudo de uma vez".
- **Endereços**: a Nominatim permite **1 consulta por segundo no total**, então não há paralelismo ali. Em 150 min cabem ~8.100 lugares; em 330 min (máximo, `max_minutos` no *dispatch*), ~18.000. O teto de 25.000 é um limite, não uma garantia por execução; o restante continua nas execuções seguintes.

**Limites que não dependem de código**: a meta *não* é preenchida com registro estimado. O último levantamento real da capital deu ~24.700 candidatos na Receita e ~19.200 registros depois das regras de privacidade (sem MEI, sem empresário individual, com nome fantasia). Chegar a 80.000 depende de os 12 municípios entregarem o suficiente depois dessas regras; o progresso real aparece em `escala` no resumo da cobertura. Tamanho: `data/lugares.json` tem ~550 B por lugar (13 MB com 24 mil); a 80.000 serão ~44 MB e a 150.000 ~82 MB, perto do limite de 100 MB por arquivo do GitHub, e um pacote estático que embuta tudo precisa de formato compacto/dividido.

## Base para o front estático (`TURIZ.html`)
`python exportar_front.py` gera `data/lugares_front.json(.gz)` e `data/front_manifest.json`: lista compacta de 13 colunas, deduplicada pelo raio de `escala.raio_dedup_metros`, sem CNPJ e só com o que o Revisor liberou. O **id é o do banco** (o mesmo de `data/fotos/<id>.jpg`) e não muda entre exportações. Workflow `exportar-front.yml` (ao fim de Coleta, Receita, Endereços, Fotos, Revisão e Cobertura, e manual); sem mudança nos dados não há commit. Contrato completo, o que o arquivo não tem e ajustes para o `TurizEngine`: `docs/front/CONTRATO.md`. O `app/static/sw-turiz.js` agora também guarda cópia offline **só** desse catálogo público (lista fechada; teste em `tests/seguranca/test_sw_catalogo.py`). Geocodificação local por CEP (`app/sources/geocoder_rapido.py`, usa `data/ceps_sp.csv` se existir) roda antes da Nominatim e marca o ponto como aproximado.

## Segurança
Auditoria completa, correções e status: [docs/seguranca/RELATORIO.md](docs/seguranca/RELATORIO.md). Política de reporte: [SECURITY.md](SECURITY.md).
- **API**: cabeçalhos de segurança, limites por IP e por classe de rota com bloqueio progressivo (nunca permanente), limite de corpo, timeout, erros sem vazamento, `/docs` desligado por padrão, chaves de API com escopo (`ingest` < `moderacao` < `admin`) e trilha de auditoria. Variáveis em `.env.example`.
- **Contas** (`/conta/*`): Argon2id, sessões de servidor com cookie HttpOnly + CSRF, MFA (TOTP) obrigatório para administradores, recuperação de senha sem enumeração de e-mails, exportar/excluir dados (LGPD). Primeiro admin: `python -m app.conta.cli seu@email.com`.
- **Front de produção**: `python frontend/build_producao.py turiz.html dist/turiz.html --vendor frontend/vendor --empresa empresa.json --juridico-revisado` gera uma página com CSP estrita, sem CDN, sem login de teste e sem dados de exemplo (o build recusa se faltar dado da empresa ou revisão jurídica).
- **Testes**: `pytest tests` (inclui `tests/seguranca`); `python scripts/verificar_privacidade.py`; `python scripts/testar_restauracao.py`; E2E `frontend/teste_e2e_producao.py`, `frontend/teste_empreendedor_real.py` e `frontend/teste_acessibilidade_privacidade.py` (axe); carga controlada `scripts/teste_carga.py`.
- **Privacidade e notificações** (`/privacidade/*`, `/notificacoes/*`, `/xp/*`): consentimento de cookies com prova da escolha (sem IP), pedidos ao
  encarregado de dados, central de notificações (dedupe, limite por hora, alertas de segurança que não podem ser desligados), avisos no aparelho
  (Web Push opcional: `pip install -r requirements-push.txt` + `TURIZ_VAPID_PUBLICA`, `TURIZ_VAPID_PRIVADA`, `TURIZ_VAPID_CONTATO`) e XP por nota
  fiscal (só HMAC da nota; validação humana). O front entra pelo `frontend/patch_master.py` (tema branco e ouro, aviso de cookies, telas reais).
  A última camada visual é `frontend/patch_polimento.py` (`frontend/polimento/`): abas e filtros num só estilo, ícones com tamanho exato,
  correções de contraste no modo claro, painel da empresa no computador e animações que respeitam "Reduzir animações". Reaplicável (troca o bloco).
  Teste: `node frontend/teste_polimento.js turiz.html`.
  Inventário de cookies: [docs/privacidade/cookies.md](docs/privacidade/cookies.md). Mapa de dados: [docs/seguranca/dados-pessoais.md](docs/seguranca/dados-pessoais.md).
- **Tarefas agendadas (produção)**: `python -m app.seguranca.retencao` (diária), `python -m app.notificacoes.agendador` (de hora em hora: lembretes de
  eventos salvos e novidades de lugares favoritos) e `python -m app.seguranca.alertas` (a cada 10–15 min: força bruta, credential stuffing, acesso a
  outra empresa, uploads recusados, trilha adulterada → aviso aos administradores). Limites ajustáveis: `TURIZ_LIM_XP`, `TURIZ_LIM_SENSIVEL`.
- **CI** (`.github/workflows`): testes, Bandit, pip-audit, Gitleaks, CodeQL, Dependabot, sintaxe do front, backup com teste de restauração e monitor externo.


## Central de bots (painel no celular)
`painel/` é um app estático (PWA) que mostra **cada bot separadamente**: porcentagem captada, o que está captando agora, contagens, total já guardado no sistema, avisos, log e histórico. Use a pasta como app (veja `painel/LEIA-ME.txt`); com um token do GitHub ele também roda/cancela bots e adiciona sites de eventos.
- **Como funciona**: cada bot usa `bots/status.py` (`with bot("osm") as rep:`) e publica o andamento em `status/<bot>.json` no branch órfão `bot-status` (a cada ~20 s). Só publica com `TURIZ_STATUS_PUBLICAR=1` + token (os workflows já passam). Segredos são mascarados; falha de publicação nunca derruba o bot.
- **Bots** (registro em `bots/registry.py`; regenere o painel com `python -m bots.registry > painel/bots.json` e `--js > painel/bots.js`): osm, receita, sites, google, enderecos, imagens, instagram (redes), cardapios, fotos, fotos_exemplo, eventos (uma linha por fonte) e turiz_app.
- **Cadeia semanal**: Coleta → Endereços → Imagens → Redes → Cardápios → Fotos → Google. Cada bot dispara o próximo no último passo (`gh workflow run`), mesmo se ele falhou (só não dispara se foi cancelado). Não use `workflow_run` para isso: o GitHub corta encadeamentos com mais de 3 níveis (foi o que impediu Cardápios/Fotos/Google de rodarem). Eventos: a cada 6 h. Receita: dia 20.
- **Sem aprovação**: tudo que é captado entra direto. Os status das imagens (`aprovada`/`pendente`) são só rótulo de origem/licença.
- **App Turiz**: uma tarefa agendada diária (11:07 Brasília) roda `scripts/atualizar_app_turiz.py` sobre a página publicada, troca **só** os blocos de dados e republica no mesmo link; recusa se algo fora dos dados mudar ou se algum total despencar. Status no card "App Turiz".
- **Redes sociais**: só vínculos publicados pelo próprio lugar (tag do OSM, links do site) e, com credenciais, a API oficial. Não se raspa Instagram/TikTok/Facebook.
