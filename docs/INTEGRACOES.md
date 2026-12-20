# Integrações com APIs externas

Código em `app/integracoes/` e rotas em `app/integracoes/api.py`. Sem a chave, o provedor fica "aguardando credencial":
as rotas que dependem só dele respondem **503** dizendo qual variável falta, e as respostas agregadas (como `/lugares/{id}/contexto`)
seguem sem aquele pedaço. Status de todas as integrações, sem mostrar valores: `GET /admin/integracoes` (escopo `moderacao`).

Regras: chave só em variável de ambiente (local: `.env`; GitHub: *Settings → Secrets → Actions*), nunca no front, em respostas ou em logs.
Há cache em memória por provedor para economizar cota. `TURIZ_INTEGRACOES=0` desliga todas as chamadas externas.
As rotas que chamam terceiros ficam na classe de limite "cara" (`app/seguranca/limites.py`). A query string delas não vai para o log de acesso.

## No app (`app/static/index.html`, servido em `/`)
A página que a API serve usa tudo isso. Ela pergunta a `GET /integracoes/disponiveis` (público, só sim/não) quais recursos estão ligados e esconde os botões dos que faltam.
- **Topo**: clima de São Paulo agora, chance de chuva, pôr do sol e o feriado de hoje (ou o próximo).
- **Lugares**: busca e filtros; o detalhe traz clima e sugestão, pôr do sol e hora dourada, feriado, resumo da Wikipedia, foto (do lugar ou ilustrativa, marcada como tal), "Como chegar" (a pé, bicicleta ou carro, com a linha no mapa e links para Google Maps e Waze) e ônibus da SPTrans com previsão de chegada.
- **Eventos**: categorias com contagem, busca em linguagem natural ("Entendi: 19/12 a 20/12 · grátis"; marca quando a IA interpretou) e, no detalhe, clima no dia do evento, feriado, pôr do sol e rota até o local.
- **Perto de mim**: localização do aparelho ou endereço digitado, raio, "aberto agora" e "até onde dá para ir a pé em 10/15/20 min" (isócrona, com os lugares dentro da área).
- **Mapa**: botão "Distritos" (contornos do IBGE) e "Limpar rota".
As listas de "perto de mim" seguem a regra do app publicado: sem Censo IBGE, nomes genéricos e lugares encerrados (`todos=true` na API mostra todos).

## No Turiz visual (o app publicado)

As chaves não podem ir para o navegador, então a API roda as integrações **juntas, no servidor**, e entrega o resultado pronto:

```
GitHub Actions (pacote-app.yml, 09:43)          tarefa diária "Atualizar app Turiz" (11:07)
  scripts/gerar_pacote_app.py                     scripts/atualizar_app_turiz.py
    app/integracoes/pacote.py  ──► data/contexto_app.json ──► frontend/build_api_all.py ──► bloco <!--API-CONTEXTO--> da página
    (clima 16 dias, sol, feriados,                            + frontend/patch_contexto.py (uma vez) ──► telas do visual
     Wikipedia, links suspeitos)
```

- `GET /integracoes/pacote` (público, cache de 30 min) devolve o mesmo pacote ao vivo. Servido pela API (`PROTO=false`), o visual busca
  esse endereço ao abrir e troca o pacote embutido pelo do momento.
- O que aparece no visual: **Início** com a faixa "Hoje em São Paulo" (temperatura, mínima e máxima, chuva, sugestão, pôr do sol, feriado
  de hoje ou o próximo); **Festas** com a previsão do dia escolhido (Hoje, Amanhã, Fim de semana); **Evento** com "No dia do evento"
  (previsão até 16 dias antes, pôr do sol e hora dourada, feriado); **Lugar** com "Na Wikipedia" (resumo, crédito e licença).
- Links marcados pelo Google Safe Browsing (`data/links_suspeitos.json`) saem do site dos lugares e dos links de eventos na montagem.
- Ficam **só na API** (página em `/`): rota desenhada, isócrona, ônibus ao vivo, autocompletar endereço e busca com IA. Elas dependem da
  posição de quem usa, e o visual promete não usar a localização do aparelho nem desenhar trajeto (os links de Google Maps, Waze e
  Apple Maps continuam lá).
- Cada parte falha sozinha. Se a página mudar e `patch_contexto.py` não achar o trecho esperado, a atualização diária avisa e publica
  só os dados, como antes.

## Funcionando sem chave

| API | Rota no Turiz | O que faz |
|---|---|---|
| Open-Meteo | `GET /contexto/clima?lat&lon&dias` | Previsão de até 16 dias, temperatura agora e sugestão ("chance de chuva: prefira lugar fechado") |
| Sunrise-Sunset | `GET /contexto/sol?lat&lon&data` | Nascer e pôr do sol, crepúsculo e "hora dourada" |
| BrasilAPI + Nager.Date | `GET /contexto/feriados?ano&uf` | Feriados nacionais, mais 25/01 (cidade de SP) e 09/07 (estado de SP) |
| ViaCEP + BrasilAPI | `GET /contexto/cep/{cep}` | Rua, bairro, cidade e, quando a BrasilAPI tem, coordenadas |
| IBGE | `GET /contexto/municipios?uf`, `/contexto/distritos`, `/contexto/malha` | Municípios, os 96 distritos de SP e o contorno deles em GeoJSON |
| Nominatim (OSM) | `GET /geo/buscar?q`, `/geo/reverso?lat&lon` | Endereço → coordenada e o inverso (1 requisição/s; reserva dos pagos) |
| Wikipedia + Wikidata | `GET /lugares/{id}/wikipedia` | Resumo do artigo, só quando o OSM liga o lugar a um item do Wikidata |
| PageSpeed Insights | `python scripts/pagespeed.py URL` e workflow *Integracoes* | Notas de desempenho, acessibilidade e SEO do front |
| Banco do Turiz | `GET /geo/proximos?lat&lon&raio_m&tipo&aberto_agora` | "Perto de mim", sem API externa |

Combinações: `GET /lugares/{id}/contexto` (clima de hoje, pôr do sol, feriado e Wikipedia) e
`GET /eventos/{id}/contexto` (clima no dia do evento, até 16 dias antes, pôr do sol e se cai em feriado).

## Precisam de chave

| API | Variáveis | Rota/uso no Turiz | Onde criar a chave |
|---|---|---|---|
| TomTom | `TOMTOM_API_KEY` | `GET /geo/rota?...&modo=carro`, `GET /lugares/{id}/rota` (com trânsito ao vivo) | https://developer.tomtom.com/user/register |
| OpenRouteService | `ORS_API_KEY` | `GET /geo/rota` a pé ou de bicicleta e `GET /geo/isocrona` ("o que dá em 15 min a pé", com os lugares dentro) | https://openrouteservice.org/dev/#/signup |
| Geoapify | `GEOAPIFY_API_KEY` | `GET /geo/autocompletar` e geocodificação principal | https://myprojects.geoapify.com/ |
| LocationIQ | `LOCATIONIQ_API_KEY` | Geocodificação (reserva) | https://my.locationiq.com/register |
| OpenCage | `OPENCAGE_API_KEY` | Geocodificação (reserva) | https://opencagedata.com/users/sign_up |
| SPTrans Olho Vivo | `SPTRANS_TOKEN` | `GET /transporte/paradas?termo`, `GET /transporte/previsao/{parada}` | https://www.sptrans.com.br/desenvolvedores/ |
| HG Brasil Weather | `HGBRASIL_KEY` | Clima (reserva do Open-Meteo) | https://console.hgbrasil.com/ |
| Calendarific | `CALENDARIFIC_API_KEY` | Feriados estaduais e municipais completos | https://calendarific.com/signup |
| Pexels | `PEXELS_API_KEY` | `GET /contexto/fotos?categoria=bar` (foto ilustrativa, com crédito) | https://www.pexels.com/api/new/ |
| Unsplash | `UNSPLASH_ACCESS_KEY` | Fotos (reserva do Pexels) | https://unsplash.com/oauth/applications |
| SeatGeek | `SEATGEEK_CLIENT_ID` (secret do Actions) | Fonte `seatgeek` em `fontes_eventos.yml` | https://seatgeek.com/account/develop |
| OneSignal | `ONESIGNAL_APP_ID`, `ONESIGNAL_API_KEY` | `POST /admin/notificar` e alerta automático de eventos novos (`scripts/alertar_eventos.py`) | https://dashboard.onesignal.com/signup |
| Google Gemini (DESATIVADO; religar com `TURIZ_GEMINI=1`) | `GEMINI_API_KEY` (`GEMINI_MODELO` opcional) | `GET /eventos/busca?q=...&ia=auto` usa a IA quando as regras não acham nada | https://aistudio.google.com/apikey |
| Google Safe Browsing | `GOOGLE_SAFE_BROWSING_KEY` | `scripts/verificar_links.py` e workflow *Integracoes* → `data/links_suspeitos.json` | https://console.cloud.google.com/apis/library/safebrowsing.googleapis.com |
| SendGrid | `SENDGRID_API_KEY`, `TURIZ_EMAIL_DE` e `TURIZ_EMAIL_BACKEND=sendgrid` | E-mails de conta (recuperar senha, confirmar e-mail) | https://signup.sendgrid.com/ |
| Open-Meteo (comercial) | `OPEN_METEO_API_KEY` (opcional) | Mesmo clima, pelo servidor comercial | https://open-meteo.com/en/pricing |
| PageSpeed (cota) | `PAGESPEED_API_KEY` (opcional) | Mais cota no PageSpeed | https://developers.google.com/speed/docs/insights/v5/get-started |

## Alertas push automáticos
Depois de cada coleta de eventos, o workflow *Coleta de eventos* roda `scripts/alertar_eventos.py`. Ele envia no máximo 6 avisos por rodada,
um por categoria principal, só para quem segue a categoria (tag `categoria_<slug>=1` no OneSignal). O passo fica desligado até você
criar a *variável* de repositório `TURIZ_ALERTAS_PUSH=1` (Settings → Secrets and variables → Actions → Variables) e os secrets do OneSignal.
`TURIZ_URL_APP` (variável) é o link aberto ao tocar no aviso.
Falta o lado do app: o SDK do OneSignal no PWA e no Android, que inscreve o aparelho e marca as tags.

## Termos a respeitar
- **Open-Meteo** grátis só para uso não comercial. **Safe Browsing Lookup v4** idem; em uso comercial o Google indica a Web Risk API.
- **Nominatim**: no máximo 1 requisição/s e proibido para autocompletar (por isso `/geo/autocompletar` só usa Geoapify).
- **Unsplash**: usar a URL original, dar crédito com link e chamar o `download_location` quando a foto for usada (`conteudo.registrar_download_unsplash`).
- **Wikipedia** (CC BY-SA), **Pexels**, **Sunrise-Sunset**: mostrar crédito e link.
- Fotos do Pexels e do Unsplash são **ilustrativas**: a resposta traz `aviso` para o app não apresentá-las como foto do estabelecimento.

## Não integradas (e por quê)
| API | Motivo |
|---|---|
| Mapbox | Muda só o visual do mapa no front (camada de tiles), não a API. Fica para quando o front for mexido |
| Firebase (FCM) | Exige conta de serviço do Google e o SDK no app Android. O OneSignal cobre push no PWA e no Android com menos configuração |
| Navitia | Sem cobertura conhecida de São Paulo; a SPTrans cobre os ônibus da capital |
| Google Cloud Natural Language | Mandaria os comentários das avaliações (texto de usuários) ao Google: precisa de decisão de privacidade e de uma migração no banco |
| Yelp, Foursquare | Os termos restringem guardar e republicar dados; o projeto não guarda notas de terceiros |
| ReceitaWS, apipj, Radar CNPJ, CPFHub | Regra do projeto: nenhum CNPJ ou CPF é gravado, exibido ou consultado |
| Things To Do, PontoFato, Open Food Facts, TheMealDB | Cobertura no Brasil desconhecida ou pouco útil para bares e restaurantes |

## Testes
`pytest tests/integracoes` usa respostas **simuladas** (`httpx.MockTransport`). Elas provam o código, não as APIs reais: o formato de cada
resposta foi escrito a partir da documentação dos provedores e precisa ser confirmado com uma chamada real em produção ou no Actions.

## Agente próprio do TURIZ (substitui o Gemini)
`app/agente/`: busca de eventos em linguagem natural com correção de digitação, gírias e premissas visíveis (`/eventos/busca`), e julgamento de foto (fotografia x logotipo + caixa do assunto) para o recorte 4:3. Local, sem chave, sem custo, nada sai do sistema. É um agente de **regras e análise de imagem**, não um modelo de linguagem: não entende frases livres como um LLM. O provedor Gemini continua no código, **desativado** (`TURIZ_GEMINI=1` religa).

## Muse (protótipo manual)
`python -m omnidata.muse pedido` gera `data/muse/pedido.md` para colar no Muse; `python -m omnidata.muse importar resposta.json` valida a resposta (dado não confiável) e grava em `data/muse_redes.json` e `data/muse_sinais.json`, sempre como pendente, subindo de nível só com prova independente. Não há API do Muse ligada: a integração depende da pessoa levar o pedido e a resposta.
