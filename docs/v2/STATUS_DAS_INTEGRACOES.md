# Status das integrações (TURIZ V2)

Recalculado em 23/12/2026 com o código da Central de fontes (`omnidata/fontes.py`) sobre `data/omnidata/fontes_estado.json`, **sem credenciais** no ambiente. Nenhuma integração é dada como funcionando sem execução registrada.

## Resumo pelos 8 estados

| Estado | Fontes |
|---|---|
| Funcionando | 4 |
| Parcial | 12 (todas atrasadas: passaram de duas vezes a frequência sem rodar) |
| Aguardando credencial | 1 |
| Substituída por fonte alternativa | 9 |
| Desativada, Aguardando autorização, Bloqueada, Com falhas | 0 |

As 12 atrasadas rodaram pela última vez entre 07 e 09/12/2026. Elas só voltam a "Funcionando" quando os workflows rodarem de novo no GitHub Actions.

## Fonte a fonte

| Fonte | Categoria | Estado | Última execução | Observação |
|---|---|---|---|---|
| Receita Federal (dados abertos de CNPJ) | cadastral | Funcionando | 07/12 | O CNPJ é usado só para casar registros e não é gravado |
| IBGE CNEFE 2022 | geográfica | Funcionando | 07/12 | Endereços e coordenadas |
| IBGE Censo 2022 (estabelecimentos) | cadastral | Funcionando | 07/12 | 18.863 anotações sem nome comercial ficam fora do app |
| GeoSampa | geográfica | Funcionando | 08/12 | Território oficial |
| OpenStreetMap (Overpass) | geográfica | Parcial (atrasada) | 07/12 | |
| Nominatim | geográfica | Parcial (atrasada) | 07/12 | |
| Sites oficiais | site oficial | Parcial (atrasada) | 08/12 | Respeita `robots.txt` |
| Descoberta de sites | site oficial | Parcial (atrasada) | 08/12 | |
| Wikidata | cadastral | Parcial (atrasada) | 08/12 | |
| Wikimedia Commons | imagens | Parcial (atrasada) | 07/12 | Fotos com licença aberta |
| Eventos cadastrados | eventos | Parcial (atrasada) | 08/12 | |
| Editorial | editorial | Parcial (atrasada) | 09/12 | |
| Notícias | notícias | Parcial (atrasada) | 09/12 | |
| Links publicados pelo próprio lugar | social | Parcial (atrasada) | 08/12 | |
| YouTube oEmbed | social | Parcial (atrasada) | 08/12 | |
| IA por regras | ia | Parcial (atrasada) | 09/12 | Determinística e gratuita: é a IA padrão |
| Indicações de usuários | comunitária | Aguardando credencial | — | Precisa da API hospedada |
| Google Places | cadastral | Substituída | 07/12 | Opcional e pago (`GOOGLE_PLACES_API_KEY`). Coberto por Receita, OSM e IBGE |
| Ticketmaster | eventos | Substituída | 08/12 | Opcional (`TICKETMASTER_API_KEY`, só como secret do GitHub). Coberto pelos eventos cadastrados |
| Instagram Graph | social | Substituída | — | `INSTAGRAM_GRAPH_TOKEN`, `INSTAGRAM_IG_USER_ID` |
| YouTube Data | social | Substituída | — | `YOUTUBE_API_KEY` |
| Facebook Pages | social | Substituída | — | `FACEBOOK_GRAPH_TOKEN` |
| TikTok Research | social | Substituída | — | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`; exige aprovação da TikTok |
| Provedor social licenciado | social | Substituída | — | `TURIZ_SOCIAL_PROVEDOR_URL`, `TURIZ_SOCIAL_PROVEDOR_TOKEN` |
| IA Claude | ia | Substituída | — | Opcional (`ANTHROPIC_API_KEY`). Sem ela, vale a IA por regras |
| IA compatível com OpenAI | ia | Substituída | — | Opcional (`TURIZ_IA_OPENAI_URL`, `TURIZ_IA_OPENAI_KEY`, `TURIZ_IA_MODELO_OPENAI`) |

## Dependem de credencial (opcionais, nenhuma é necessária para o app funcionar)

`GOOGLE_PLACES_API_KEY`, `TICKETMASTER_API_KEY`, `INSTAGRAM_GRAPH_TOKEN` + `INSTAGRAM_IG_USER_ID`, `YOUTUBE_API_KEY`, `FACEBOOK_GRAPH_TOKEN`, `TIKTOK_CLIENT_KEY` + `TIKTOK_CLIENT_SECRET`, `ANTHROPIC_API_KEY`, `TURIZ_IA_OPENAI_*`, `EVENTBRITE_TOKEN`. Para os backups: `BACKUP_S3_*` e `BACKUP_PASSPHRASE`.

## Dependem de autorização de terceiros

- **TikTok Research API**: aprovação da TikTok.
- **Instagram e Facebook Graph**: app aprovado pela Meta e token da conta do próprio estabelecimento.
- **Sympla e Ticket360**: não têm API pública de busca. Só páginas listadas em `sources.yml`, se os termos permitirem.
- **Autorização de imagem de cada estabelecimento**: hoje vale a autorização geral do dono do projeto (veja "com ressalva" em `FONTES_E_METODOLOGIAS.md`).

## Limitações do ambiente de desenvolvimento

O ambiente onde o V2 foi construído não acessa OSM, Receita, GeoSampa, Ticket360 nem cdn.jsdelivr.net. Por isso, **nenhuma coleta nova foi feita aqui**. O V2 foi gerado a partir dos dados já versionados em `data/`, e as coletas reais rodam no GitHub Actions.
