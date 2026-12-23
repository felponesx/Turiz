# Auditoria de dados e de recursos (TURIZ V2)

Feita em 23/12/2026 sobre os dois pacotes entregues (`TURIZ-api.zip` e `TURIZ-visual.zip`), sobre o artefato publicado "Turiz 3" e sobre o repositório no commit `425ea822`. Tudo que está aqui foi medido rodando o código ou lendo os arquivos. Quando algo não pôde ser medido, isso está escrito.

## 1. Testes

| Momento | Resultado |
|---|---|
| Base (`425ea822`) | 579 testes passando |
| Depois do V2 | **614 passando, 0 falhas** (`python -m pytest -q tests`, cerca de 2 min 30 s) |

Os 35 testes novos cobrem: busca por intenção (sinônimos, erros de digitação, palavra curta no fim), perfis com estado por campo, formato compacto, exportação e endpoints `/v2`, avaliações verificadas, **paridade entre a busca em Python e a busca em JavaScript** (23 consultas, mesmo resultado, mesmos motivos e pontos), ícone do novo bot e o espelho dos 8 estados da Central de fontes no painel e o descarte manual de foto.

A paridade foi checada com uma mutação: mudar um peso no JS fez o teste falhar. O peso foi restaurado em seguida.

## 2. Por que 77.522 e 80.232

São contagens de coisas diferentes, e as duas estão certas:

- **80.232** é o total do banco consolidado (`data/omnidata`) da **capital**. Inclui 18.863 anotações do Censo IBGE 2022 (o recenseador anotou um bar ou restaurante sem nome comercial confiável) e 10.821 registros sem nome comercial.
- **77.522** é o que `exportar_front.py` entregava ao app antigo: 50.548 da capital mais 27.632 da Grande SP, menos cerca de 658 duplicados entre os dois blocos.

O V2 publica **49.562** dos 80.232. A diferença está toda explicada:

| Motivo | Registros |
|---|---|
| Anotação do Censo IBGE sem nome comercial confiável | 18.863 |
| Sem nome comercial | 10.821 |
| Duplicado de outro registro | 673 |
| Não publicável pelo Revisor (confiança abaixo de 50) | 266 |
| Fora dos 96 distritos ou sem localização | 47 |

Nada foi apagado: esses registros continuam na base. Eles só não aparecem no app.

**A Grande SP (27.632) ainda não entra no V2.** O modelo territorial do V2 (distrito oficial, subprefeitura, zona) é o da capital. Levar a Grande SP exige a malha de distritos de cada município.

## 3. O artefato publicado "Turiz 3" (não foi alterado)

| Achado | Gravidade | No V2 |
|---|---|---|
| Só 219 lugares embutidos; o `mais/manifest.json` estava vazio, então o "carregar mais" não trazia nada | Alta | 96 blocos por distrito (49.562 lugares), carregados por proximidade |
| `api-imagens` tinha um link `lojalocal.com/amstel/<CNPJ>` com um CNPJ na URL | Alta | Removido. O build barra CNPJ, CPF e `lojalocal.com` e para com erro se encontrar algum |
| Dados de demonstração com cara de reais: usuário "Lucas Ferreira" com 4.320 XP, sessões, recompensas, amigos e avaliações fictícias | Alta | Removidos |
| "Usar nota de exemplo": uma nota fiscal falsa era marcada como validada e dava XP | Alta | Botão removido. XP só vem de nota real validada pela API |
| Placeholder de CNPJ `12345678000190` no formulário do Empreendedor | Média | Trocado por zeros |
| Empreendedor sem conexão: `API_BASE=""`, então as telas não falam com a API | Alta | Continua igual no V2 estático. As ações que dependem da API aparecem desativadas, com aviso. Não fingem funcionar |
| `api-fotos-ex` existia, mas não era usado | Baixa | Esvaziado |
| jsQR carregado de CDN | Baixa | Mantido. O sandbox do artefato bloqueia só no ambiente de teste |

## 4. Matriz de recursos

| Recurso | Existe | Funciona | Está incompleto | Precisa melhorar |
|---|---|---|---|---|
| Base de lugares (Receita, OSM, IBGE) | Sim | Sim (a coleta roda no GitHub Actions) | Grande SP fora do V2; 10.821 sem nome | Coletas paradas desde 09/12 (ver item 6) |
| Deduplicação | Sim | Sim (673 duplicados) | — | Fusões reversíveis pelo painel (`desfazer_fusao`) |
| Revisor / confiabilidade | Sim | Sim | — | 48.910 dos publicados estão em "necessita revisão" (50 a 74) |
| Proveniência por campo | Sim (novo) | Sim | O estado "confirmado" ainda não é atribuído, porque não existe fluxo de confirmação humana | Ligar a fila de sugestões aprovadas ao estado "confirmado" |
| Busca por intenção | Sim (novo) | Sim (Python e JS iguais) | — | Vocabulário cresce à mão (`data/inteligencia/vocabulario.json`) |
| Explorar por região e distrito | Sim (novo) | Sim | — | — |
| Página do lugar com "o que o TURIZ sabe" | Sim (novo) | Sim | Preço: nenhum lugar tem | Coletar cardápios com preço |
| Pratos e especialidades | Sim (novo) | Sim (6.714 com prato, 11.501 com especialidade) | 5.679 pratos são inferidos pelo nome | Mais cardápios observados |
| Experiências | Sim (novo) | Sim (2.768) | 1.739 inferidas | Fontes observadas de música ao vivo e ambiente |
| Cardápios | Sim | Parcial | 367 cardápios com 0 itens com preço | Extração de preço do HTML e PDF |
| Fotos | Sim | Sim (34 no app) | 26 pendentes de revisão | Mais fotos de fontes com licença aberta |
| Roteiros a pé | Sim (novo) | Sim (190) | — | — |
| Recomendação "Para você" | Sim (novo) | Sim, com motivo e diversidade | Usa só favoritos e preferências locais | — |
| Eventos com estado | Sim | Sim (20 confirmados, 122 encerrados) | Nenhum "anunciado" ou "cancelado" nas fontes atuais | Mais fontes de eventos |
| Central de fontes (8 estados) | Sim | Sim (API `/admin/fontes` e painel) | — | — |
| Fila de sugestões e remoção de foto | Sim (API) | Sim (`/sugestoes`, `/admin/sugestoes`) | No app estático as ações ficam desativadas sem API | Hospedar a API |
| Avaliações verificadas | Sim (novo, API) | Sim (com testes) | O app estático não envia sem API | Hospedar a API |
| XP com nota fiscal | Sim (API) | Sim | O app estático não envia sem API | — |
| Empreendedor | Sim (API e front) | Na API, sim (testes); no app publicado, não | `API_BASE` vazio | Hospedar a API e preencher `API_BASE` |
| Painel administrativo | Sim | Sim | — | Nova tela "TURIZ V2" e filtro pelos 8 estados |

## 5. Documentação desatualizada encontrada

| Arquivo | O que está velho |
|---|---|
| `docs/seguranca/RELATORIO.md` e `docs/seguranca/recuperacao-de-desastres.md` | Citam 23.990 lugares e 194 testes (hoje 80.232 na base, 49.562 no V2 e 614 testes) |
| `docs/inteligencia/INVENTARIO.md` | Cita 24.090 registros e 7 bots |
| `docs/inteligencia/ARQUITETURA.md` | Cita 12 bots (hoje: 24 executores no `bots/registry.py`, que cobrem os 37 bots do catálogo) |
| `docs/inteligencia/ESPECIFICACAO_TECNICA.md` | Cita 2.364 lugares |
| `docs/omnidata/README.md` | Cita 22 fontes (hoje 26) |

Esses documentos são registros históricos de cada etapa e **não foram reescritos**, para não apagar histórico (regra 10). Os números atuais estão nesta pasta (`docs/v2`).

## 6. Atualidade das fontes

O `data/omnidata/fontes.json` versionado foi gerado em 09/12/2026 e mostra 15 fontes "Funcionando". Recalculado hoje com o mesmo código, 11 delas passaram de duas vezes a frequência sem rodar e caem em **Parcial (atrasada)**. Os workflows de coleta não rodaram depois de 09/12. É preciso rodar de novo no GitHub Actions (ver `GUIA_DE_OPERACAO.md`).

## 7. Fotos revisadas à mão

Antes de entrar no app, cada foto passou por uma revisão visual. Sete foram rejeitadas e registradas em `data/fotos/descartadas.json`, com o motivo, para o robô não baixá-las de novo:

- 36: anúncio com texto e uma pessoa
- 104, 112 e 158: logotipos
- 116: captura do cabeçalho do site
- 127: colagem com logotipo
- 136: banner promocional

As fotos do site oficial do próprio lugar aparecem como **"com ressalva"**: o dono do projeto autorizou o uso (`aprovar_direitos_estabelecimento: true`), mas não há autorização formal de cada estabelecimento registrada.

## 8. Demonstração exibida como real

O "Turiz 3" mostrava demonstração como se fosse real (item 3). No V2 a regra é: **o que não existe aparece como "não informado"**. Isso vale para horário, telefone, preço, foto e avaliações. Nada é preenchido para a tela parecer cheia.
