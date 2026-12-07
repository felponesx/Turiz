# Fontes e credenciais

O registro fica em `omnidata/fontes.yml`. O status de cada fonte é calculado a cada execução do motor, a partir das execuções
reais publicadas pelos bots (branch `bot-status`), das credenciais presentes (só o **nome** da variável é verificado; o valor nunca
é lido para exibição nem gravado) e das chaves liga/desliga do painel (`control/config.json` › `fontes`).

Regra: uma fonte que depende de credencial ou autorização que ainda não existe aparece como **Aguardando credencial** ou
**Aguardando autorização**, nunca como funcionando.

## Fontes

| id | Categoria | Bot | Exige | Situação de partida |
|---|---|---|---|---|
| `receita_cnpj` | cadastral | receita | — | dados abertos |
| `ibge_cnefe` | geográfica | receita | — | dados abertos |
| `osm_overpass` | geográfica | geo_scanner | — | API pública (ODbL, com atribuição) |
| `nominatim` | geográfica | enderecos | — | 1 requisição/s, política de uso da OSMF |
| `geosampa` | geográfica | cobertura | — | dados abertos da Prefeitura |
| `sites_oficiais` | site oficial | enriquecimento | — | robots.txt respeitado |
| `google_places` | cadastral | google | `GOOGLE_PLACES_API_KEY` | aguardando credencial (serviço pago: só com autorização explícita) |
| `wikimedia_commons` | imagens | imagens | — | licenças livres |
| `eventos_cadastrados` | eventos | eventos | — | fontes de `fontes_eventos.yml` |
| `ticketmaster` | eventos | eventos | `TICKETMASTER_API_KEY` | aguardando credencial |
| `editorial` | editorial | editorial | — | só feeds RSS/Atom verificados |
| `noticias` | notícias | editorial | — | só feeds RSS/Atom verificados |
| `links_publicados` | social | instagram | — | perfis publicados pelo próprio lugar |
| `instagram_graph` | social | social | `INSTAGRAM_GRAPH_TOKEN`, `INSTAGRAM_IG_USER_ID` | aguardando autorização (app aprovado pela Meta) |
| `youtube_data` | social | social | `YOUTUBE_API_KEY` | aguardando credencial |
| `facebook_pages` | social | social | `FACEBOOK_GRAPH_TOKEN` | aguardando autorização (Page Public Content Access) |
| `tiktok_research` | social | social | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` | aguardando autorização (Research API) |
| `provedor_social_licenciado` | social | social | `TURIZ_SOCIAL_PROVEDOR_URL`, `TURIZ_SOCIAL_PROVEDOR_TOKEN` | aguardando autorização (contrato) |
| `indicacoes_usuarios` | comunitária | omnidata | API hospedada | aguardando hospedagem |
| `ia_regras` | IA | omnidata | — | padrão, sem custo |
| `ia_claude` | IA | omnidata | `ANTHROPIC_API_KEY` | aguardando credencial |
| `ia_openai` | IA | omnidata | `TURIZ_IA_OPENAI_URL`, `TURIZ_IA_OPENAI_KEY`, `TURIZ_IA_MODELO_OPENAI` | aguardando credencial |

Não há raspagem de redes sociais, contorno de login, CAPTCHA, limites ou bloqueios. Quando uma plataforma não oferece API oficial
acessível, a fonte fica aguardando autorização.

## Como configurar uma credencial

Nunca coloque chaves em arquivos do repositório, no chat ou em issues. Use os segredos do GitHub Actions:

1. GitHub › repositório **Turiz** › **Settings** › **Secrets and variables** › **Actions**.
2. **New repository secret**, com o nome exato da tabela acima (por exemplo `YOUTUBE_API_KEY`).
3. Na aba **Variables** ficam valores que não são segredo: `TURIZ_IA_PROVEDOR` (`regras`, `claude` ou `openai`) e
   `TURIZ_IA_MODELO_OPENAI`.
4. Rode Actions › OMNIDATA › Run workflow (ou espere a execução diária). A fonte muda de status sozinha na próxima execução.

Onde obter cada uma:

| Credencial | Onde | Observações |
|---|---|---|
| `YOUTUBE_API_KEY` | Google Cloud Console › APIs › YouTube Data API v3 › Credenciais | Gratuita até 10.000 unidades/dia. O bot faz no máximo 8 buscas (800 unidades) por execução (`social.max_buscas_youtube`). Restrinja a chave à YouTube Data API. |
| `INSTAGRAM_GRAPH_TOKEN`, `INSTAGRAM_IG_USER_ID` | Meta for Developers › app com Instagram Graph API e permissão `instagram_basic` + Business Discovery | Precisa de conta profissional do Turiz e revisão do app pela Meta. Token de longa duração expira: quando o bot recebe o erro 190, para e a fonte volta a "aguardando credencial". |
| `FACEBOOK_GRAPH_TOKEN` | Meta for Developers | Exige o recurso Page Public Content Access aprovado pela Meta. |
| `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` | TikTok for Developers › Research API | Só para instituições aprovadas. |
| `GOOGLE_PLACES_API_KEY` | Google Cloud Console › Places API | **Pago.** Não ative sem decidir o orçamento; restrinja a chave por API. |
| `TICKETMASTER_API_KEY` | developer.ticketmaster.com | Gratuita, com limite diário. |
| `ANTHROPIC_API_KEY` | console.anthropic.com (ou `ant auth login` para uso local) | Pago por uso. Teto de chamadas por execução em `ia.max_chamadas_por_execucao` (40). O SDK só é instalado se a chave existir. |
| `TURIZ_IA_OPENAI_URL`, `TURIZ_IA_OPENAI_KEY` | qualquer provedor compatível com a API da OpenAI (inclusive um modelo local) | Informe também o modelo em `TURIZ_IA_MODELO_OPENAI`. |

## Feeds de imprensa e notícias

`omnidata/feeds_candidatos.yml` lista os candidatos. Nenhum é usado antes da sondagem (`etapa=sondar`), que verifica robots.txt,
resposta HTTP e se o conteúdo é um feed válido com itens. O resultado vai para `omnidata/feeds_verificados.yml`, com os aprovados e
os recusados (com motivo). Para incluir um veículo, acrescente-o aos candidatos e rode a sondagem.

## Ligar e desligar fontes

Painel › OMNIDATA › Central de fontes › Ligar/Desligar. O comando passa pela fila do Núcleo (`config_fonte`) e fica em
`control/config.json`. Fonte desligada aparece como "Desativada (desligada no painel)" e o bot correspondente a ignora.
