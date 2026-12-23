# Fontes e metodologias (TURIZ V2)

O inventário completo das fontes, com termos, credenciais e frequências, está em `omnidata/fontes.yml` e em [`docs/omnidata/FONTES_E_CREDENCIAIS.md`](../omnidata/FONTES_E_CREDENCIAIS.md). Este documento explica **como** o V2 transforma esses dados no que o app mostra.

## Regras de coleta (valem para todas as fontes)

- Só dados abertos ou publicados pelo próprio estabelecimento: Receita (dados abertos de CNPJ), IBGE (CNEFE e Censo 2022), OpenStreetMap, GeoSampa, Wikidata, Wikimedia Commons, o site oficial de cada lugar e páginas públicas de eventos.
- Respeitamos `robots.txt`, termos de uso e limites de requisição. Não contornamos bloqueios, CAPTCHAs ou logins. Não raspamos áreas privadas.
- **O CNPJ nunca sai da coleta:** é usado para casar registros e descartado. Ele não é gravado no banco, na API, no app nem no GitHub.
- Nenhuma fonte é única: cada campo pode vir de mais de uma, e a troca de fonte fica registrada no histórico do OMNIDATA.

## Estados de cada campo

| Estado | Quando |
|---|---|
| `confirmado` | Reservado para confirmação humana ou do próprio estabelecimento. **O V2 ainda não atribui esse estado sozinho** |
| `verificado` | Veio do site oficial do lugar, ou o cardápio ou a rede social foi conferido pelo bot como sendo do próprio lugar |
| `observado` | Visto numa fonte de observação: OpenStreetMap, IBGE, Wikidata, cardápio publicado |
| `declarado` | Cadastro declarado pela empresa (Receita) |
| `inferido` | Deduzido do nome ou da categoria (exemplo: "Pizzaria X" leva à culinária pizza), ou coordenada aproximada pelo centro do CEP |
| `desatualizado` | O registro não é atualizado há mais de 365 dias |
| `em_conflito` | Fontes discordam. O app mostra os valores de cada fonte e não escolhe um lado |
| `aguardando_revisao` | Ainda sem nota do Revisor |
| `não informado` | Nenhuma fonte tem o campo. O app escreve "não informado" e não preenche nada |

O app nunca mistura os estados: cada informação mostra o seu. Na busca, o peso depende do estado (veja abaixo).

## Confiança explicada

A nota (0 a 100) vem do Revisor (`revisao/score.py`) e é a soma de fatores. Cada lugar mostra os seus fatores no app:

| Fator | Máximo |
|---|---|
| Fontes independentes (Receita, OSM, Google, IBGE; site, redes e cardápio do próprio lugar contam como uma só família, a "oficial") | 40 |
| Localização | 20 |
| Endereço | 15 |
| Nome comercial distinto | 10 |
| Foto rastreável (com licença e crédito) | 10 |
| Atualidade (últimos 90 dias) | 5 |
| Possível duplicidade | desconta |

Faixas: **alta** (90 ou mais), **confiável** (75 a 89), **necessita revisão** (50 a 74). Abaixo de 50 o lugar não é publicado.

## Busca por intenção

1. O texto é normalizado: minúsculas, sem acento, singular.
2. Cada trecho é casado com o vocabulário: prato, culinária, experiência, tipo, distrito ou zona. Erros de digitação são aceitos pela distância de Damerau-Levenshtein, com tolerância proporcional ao tamanho da palavra.
3. Os pontos de cada lugar somam:
   - nome: frase inteira 60, todas as palavras 40, uma palavra 10, aproximado 6;
   - prato: 44 a 20, conforme o estado;
   - culinária: 32 a 12;
   - experiência: 27 a 8;
   - tipo: 10 (6 se inferido);
   - foto: 4.
4. Cada resultado mostra o motivo. Exemplo: "ramen (observado)".

Uma palavra curta no fim da busca (menos de 3 letras) não vale como prefixo. Assim, "bar do ze" encontra "Bar do Zé Gordo", e não "Bar do Zero".

A busca do app é um porte fiel da busca em Python. O teste `tests/inteligencia/test_paridade_js.py` garante os mesmos resultados nos dois.

## Território

- **Distrito oficial** (96 distritos da capital) é calculado pela coordenada. **Bairro declarado** é o que o cadastro diz. O app mostra os dois e não troca um pelo outro.
- Zonas e subprefeituras seguem a divisão oficial.

## Preço

A faixa ($ a $$$$) sai só da **mediana dos preços publicados no cardápio** (até R$ 35 é $, até R$ 70 é $$, até R$ 140 é $$$). Sem cardápio com preço, aparece "não informado". Hoje **nenhum lugar tem faixa de preço**: os 367 cardápios coletados não têm itens com preço que dê para ler.

## Eventos

Estados: `confirmado` (página oficial com data futura), `anunciado` (divulgado, sem confirmação oficial), `cancelado`, `encerrado` (data passou) e `incompleto` (falta data ou local).

## Fotos e direitos de imagem

| Estado | Quando entra no app |
|---|---|
| `verificada` | Licença aberta (Commons ou Wikidata), com autor e crédito |
| `com_ressalva` | Foto do site oficial do próprio lugar. O dono do projeto autorizou (`aprovar_direitos_estabelecimento: true`), mas não há autorização formal de cada estabelecimento. O app mostra o crédito e a ressalva |
| `pendente` | Não entra no app |
| `rejeitada` | Não entra no app. Fica em `descartadas.json` para não ser baixada de novo |

Filtros automáticos descartam logotipos, banners, capturas de tela e fotos pequenas ou com proporção estranha. Depois, uma revisão visual (veja `AUDITORIA_DADOS.md`, item 7).

Qualquer pessoa pode **pedir a remoção de uma foto** pelo app (`POST /sugestoes`, tipo `remocao_imagem`). O pedido vai para a fila de moderação.

## Avaliações e XP

- Só avalia quem tem uma nota fiscal **validada** daquele lugar. Uma nota vale uma avaliação.
- A nota fiscal nunca é publicada nem fica visível a outros usuários. Não existe URL pública para ela.
- O XP é dado uma vez por nota. A proteção contra repetição fica na API.

## Empreendedor

As regras completas estão em [`docs/empreendedor.md`](../empreendedor.md). Em resumo: só números reais e agregados (sem eventos, a tela diz "Ainda não há dados"); nada de faturamento, retorno ou conversão estimados; médias de mercado só com grupos mínimos (3 ou mais lugares e 10 ou mais pessoas); visita "confirmada" só pelo balcão; nenhuma veiculação paga simulada.
