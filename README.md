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
`python coletar_imagens.py commons site galeria` reúne **referências** de fotos (url, autor, licença) em `data/imagens.json`; não baixa nem republica arquivos. A fonte `galeria` abre as páginas de galeria/ambiente do site oficial (respeitando robots.txt) para achar fotos do ambiente e da fachada.

| Fonte | Origem | Status padrão |
|---|---|---|
| `commons` | Wikimedia Commons via tags `wikimedia_commons`/`wikidata` do OSM | `aprovada` se a licença for livre, senão `pendente` |
| `osm_image` | tag `image` do OSM (URL de outro site) | `pendente` |
| `site` | `og:image` do site do próprio estabelecimento (respeita robots.txt) | `pendente` |

`GET /lugares/{id}/imagens` devolve só as `aprovada` por padrão (`?status=todas`). `PATCH /imagens/{id}?status=aprovada|rejeitada` (header `x-api-key`) modera. Mostre sempre autor e licença ao exibir imagens do Commons. Fotos do Google Places têm termos próprios (não armazenar), por isso ficam de fora por enquanto.
Workflow: `.github/workflows/imagens.yml` (terças, ou manual).

## Pesquisa de imagens, fotos adaptadas e "só com foto"
- **Só publica quem tem foto própria** (`politicas.yml` → `publicacao.so_com_foto_propria`): lugar ou evento sem foto própria aprovada fica
  no banco, mas não vai para o app. Foto ilustrativa não conta. A atualização diária do app passa a comparar o total de lugares com quantos
  já tinham foto, então a queda proposital passa e a perda acidental de fotos continua barrando a publicação.
- **Robô de pesquisa** (`python coletar_busca_imagens.py [commons openverse eventos] --limite 400`, workflow `busca-imagens.yml`, diário
  04:17): procura foto para quem ainda não tem, os lugares mais completos primeiro. Commons: foto a até 150 m com o nome do lugar no título
  ou na descrição. Openverse: só fotografias, médias ou grandes, de licença com uso comercial; aprovada quando o texto traz o nome e São
  Paulo (ou o bairro). Eventos futuros sem imagem: a capa da página oficial do evento (robots.txt respeitado). Quem foi pesquisado sem
  sucesso volta à fila em 30 dias (`data/busca_imagens.json`). Não usa busca do Google/Bing nem raspa redes sociais.
- **Fotos adaptadas ao bloco** (`app/sources/qualidade_foto.py`, usado pelo bot de fotos): nenhuma foto é descartada. Cada uma vira um JPEG
  4:3 (640x480): tarjas cortadas, foto enquadrada no assunto, logotipo ou cartaz inteiro sobre um fundo da própria imagem, foto pequena
  ampliada com cuidado. Uma nota (resolução, foto x arte, nitidez) põe a melhor foto na capa. O agente próprio do TURIZ (app/agente, sem chave) confirma se é
  foto ou arte e aponta o assunto (só a imagem reduzida vai para o Google). Análises em `data/fotos/qualidade.json`.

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
`python coletar_receita.py [--arquivos 0,1,...,9]` lê os **dados abertos oficiais da Receita Federal** (CNPJ) e o **IBGE (CNEFE 2022)** e gera os registros da **capital** (`data/lugares_receita.json.gz` e `data/lugares_ibge.json.gz`, carregados no banco) e dos **demais municípios do estado** (`data/estado/`, com `resumo.json` por município). Coordenada pelo CNEFE por CEP + número (`extra.coordenada_aproximada` = `true` quando só há o centro do CEP). Workflow: `receita.yml` (todo dia 20 e manual). Regras em `app/sources/ampliacao.py`.

Meta: chegar perto das estatísticas públicas do setor (Abrasel-SP: ~110 mil bares e restaurantes na capital, ~390 mil no estado) só com dados abertos. Cada registro diz em `extra.categoria` por que entrou (inclusões aprovadas pelo responsável em 07/12/2026):
- `empresa_com_nome`: empresa (não MEI) ativa com nome fantasia (a regra original);
- `mei_endereco_comercial`: MEI com nome fantasia, **só** quando o IBGE registra um estabelecimento no endereço e nenhuma moradia;
- `empresa_sem_nome`: empresa sem nome fantasia (CNAE principal de alimentação). Nome = a descrição de comida que o IBGE anotou no endereço, ou "<tipo> (sem nome comercial registrado)"; a razão social nunca é usada;
- `ibge_censo_2022` (fonte `ibge`): bar/lanchonete/restaurante que o recenseador anotou em 2022, inclusive informal, onde não há moradia nem CNPJ de alimentação. Confiança menor (0,55): pode ter fechado desde 2022; nunca vira o registro principal numa fusão.

**Privacidade (regra do projeto): o CNPJ de ninguém é gravado, exibido ou devolvido pela API.**
- O número do CNPJ existe só na memória, durante a ligação entre os arquivos da Receita, e é descartado. Os registros de saída nem têm esse campo.
- Não são lidos nem guardados: razão social (em MEI costuma ter o CPF da pessoa), e-mail, telefone (pode ser pessoal) e sócios.
- **MEI sem nome fantasia e MEI em endereço com moradia nunca são listados** (só contados): o endereço seria o residencial da pessoa. Empresa sem nome em endereço só residencial, ou sem natureza jurídica conhecida, também não.
- Uma trava (`validar_privacidade`) examina todos os registros antes de gravar e **aborta** se achar padrão de CNPJ, CPF, e-mail ou número longo em qualquer campo.
- O `fonte_id` é um hash do endereço e do nome (dados públicos), não do CNPJ. Os logs do Actions e `data/receita_resumo.md` / `data/receita_funil.json` só mostram contagens.

No app: entram os registros com nome de verdade; o Censo IBGE e os nomes que só dizem o tipo ficam no banco e no painel. Se a página passar do limite de tamanho, as inclusões novas de posição aproximada saem primeiro (`frontend/build_api_all.py`).

Limites: "ativo na Receita" não garante que o lugar esteja aberto (pode ser só escritório ou cozinha de delivery), a coordenada aproximada pode errar algumas centenas de metros e o Censo é de 2022. Lugares que já existem no OSM são tratados em `mesclar_com_osm`.

`python sondar_receita.py` (workflow *Sondagem Receita e IBGE*) mostra o formato dos arquivos sem imprimir nenhum dado real.

## Integrações externas (clima, feriados, CEP, rotas, ônibus, fotos, push, IA)
Módulo `app/integracoes/`. Detalhes, rotas e onde criar cada chave: [docs/INTEGRACOES.md](docs/INTEGRACOES.md). Status: `GET /admin/integracoes`.
- **Sem chave**: clima (Open-Meteo), pôr do sol, feriados (BrasilAPI/Nager.Date + feriados de SP), CEP (ViaCEP/BrasilAPI), IBGE (distritos e contornos),
  geocodificação (Nominatim), Wikipedia (via Wikidata do OSM) e "perto de mim" (`/geo/proximos`, só o banco do Turiz).
- **Com chave**: rotas com trânsito (TomTom), rotas a pé e isócronas (OpenRouteService), autocompletar endereço (Geoapify), ônibus de SP (SPTrans),
  fotos ilustrativas (Pexels/Unsplash), eventos do SeatGeek, push (OneSignal), busca com o agente próprio do TURIZ (sem chave; o Gemini foi desativado), links suspeitos (Safe Browsing), e-mail (SendGrid).
- Por lugar/evento: `GET /lugares/{id}/contexto`, `/lugares/{id}/rota`, `/lugares/{id}/wikipedia`, `GET /eventos/{id}/contexto`.
- **No app servido em `/`**: abas Lugares, Eventos e Perto de mim, com clima, feriado, rotas no mapa, ônibus, isócrona e distritos (detalhes em docs/INTEGRACOES.md).

## Segurança
Auditoria completa, correções e status: [docs/seguranca/RELATORIO.md](docs/seguranca/RELATORIO.md). Política de reporte: [SECURITY.md](SECURITY.md).
- **API**: cabeçalhos de segurança, limites por IP e por classe de rota com bloqueio progressivo (nunca permanente), limite de corpo, timeout, erros sem vazamento, `/docs` desligado por padrão, chaves de API com escopo (`ingest` < `moderacao` < `admin`) e trilha de auditoria. Variáveis em `.env.example`.
- **Contas** (`/conta/*`): Argon2id, sessões de servidor com cookie HttpOnly + CSRF, MFA (TOTP) obrigatório para administradores, recuperação de senha sem enumeração de e-mails, exportar/excluir dados (LGPD). Primeiro admin: `python -m app.conta.cli seu@email.com`.
- **Front de produção**: `python frontend/build_producao.py turiz.html dist/turiz.html --vendor frontend/vendor --empresa empresa.json --juridico-revisado` gera uma página com CSP estrita, sem CDN, sem login de teste e sem dados de exemplo (o build recusa se faltar dado da empresa ou revisão jurídica).
- **Testes**: `pytest tests` (inclui `tests/seguranca`); `python scripts/verificar_privacidade.py`; `python scripts/testar_restauracao.py`; E2E `frontend/teste_e2e_producao.py`; carga controlada `scripts/teste_carga.py`.
- **CI** (`.github/workflows`): testes, Bandit, pip-audit, Gitleaks, CodeQL, Dependabot, backup com teste de restauração e monitor externo.


## Central de bots (painel no celular)
`painel/` é um app estático (PWA) que mostra **cada bot separadamente**: porcentagem captada, o que está captando agora, contagens, total já guardado no sistema, avisos, log e histórico. Use a pasta como app (veja `painel/LEIA-ME.txt`); com um token do GitHub ele também roda/cancela bots e adiciona sites de eventos.
- **Como funciona**: cada bot usa `bots/status.py` (`with bot("osm") as rep:`) e publica o andamento em `status/<bot>.json` no branch órfão `bot-status` (a cada ~20 s). Só publica com `TURIZ_STATUS_PUBLICAR=1` + token (os workflows já passam). Segredos são mascarados; falha de publicação nunca derruba o bot.
- **Bots** (registro em `bots/registry.py`; regenere o painel com `python -m bots.registry > painel/bots.json` e `--js > painel/bots.js`): osm, receita, sites, google, enderecos, imagens, busca_imagens, instagram (redes), cardapios, fotos, fotos_exemplo, eventos (uma linha por fonte) e turiz_app.
- **Cadeia semanal**: Coleta → Endereços → Imagens → Redes → Cardápios → Fotos → Google. Cada bot dispara o próximo no último passo (`gh workflow run`), mesmo se ele falhou (só não dispara se foi cancelado). Não use `workflow_run` para isso: o GitHub corta encadeamentos com mais de 3 níveis (foi o que impediu Cardápios/Fotos/Google de rodarem). Eventos: a cada 6 h. Receita: dia 20.
- **Sem aprovação**: tudo que é captado entra direto. Os status das imagens (`aprovada`/`pendente`) são só rótulo de origem/licença.
- **App Turiz**: uma tarefa agendada diária (11:07 Brasília) roda `scripts/atualizar_app_turiz.py` sobre a página publicada, troca **só** os blocos de dados e republica no mesmo link; recusa se algo fora dos dados mudar ou se algum total despencar. Status no card "App Turiz".
- **Pacote do app**: `pacote-app.yml` (diário, 09:43 Brasília) roda as integrações juntas (`scripts/gerar_pacote_app.py`) e grava `data/contexto_app.json`; a atualização do app embute no bloco `API-CONTEXTO` e o visual mostra clima, sol, feriados e Wikipedia (veja `docs/INTEGRACOES.md`).
- **Redes sociais**: só vínculos publicados pelo próprio lugar (tag do OSM, links do site) e, com credenciais, a API oficial. Não se raspa Instagram/TikTok/Facebook.
