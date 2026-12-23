# Roadmap do TURIZ

Estado em 23/12/2026, depois do V2. A ordem segue o que mais destrava valor real com custo zero ou baixo.

## Feito no V2

- Busca por intenção (prato, culinária, experiência, tipo, distrito e zona), com sinônimos, tolerância a erro de digitação, filtros combinados e o motivo de cada resultado. Python e app dão resultados iguais, e um teste garante isso.
- 49.562 lugares em 96 blocos por distrito, carregados aos poucos no celular.
- Página do lugar com "o que o TURIZ sabe": estado de cada informação, fonte, data, "não informado", conflitos e confiança explicada fator a fator.
- Distrito oficial e bairro declarado separados. Explorar por região, roteiros a pé (190), "Para você" com motivo e diversidade, "Descobertas fora das grandes redes".
- Estados de evento: confirmado, anunciado, cancelado, encerrado e incompleto.
- Os 9 bots planejados do catálogo ganharam executor. Nenhum ficou planejado.
- Central de fontes com 8 estados (API e painel) e nova tela "TURIZ V2" no painel.
- Avaliações verificadas por nota fiscal (API). Pedido de remoção de foto (API e linha de comando).
- Demonstração e CNPJ removidos do app. 7 fotos inadequadas rejeitadas na revisão visual.
- 614 testes passando.

## Próximos passos (em ordem)

1. **Rodar de novo as coletas no GitHub Actions.** Estão paradas desde 09/12, e 12 fontes estão atrasadas. *Responsável: dono do projeto (Actions). Custo: zero.*
2. **Hospedar a API** num plano gratuito ou barato e preencher `API_BASE` no app. Isso liga Empreendedor, sugestões, avaliações, XP e remoção de foto no app publicado. *Custo: zero a baixo.*
3. **Corrigir o artefato "Turiz 3"** (link com CNPJ) ou aplicar o V2 nele, se o V2 for aprovado.
4. **Preços:** extrair os preços dos cardápios em HTML e PDF que já foram coletados (367 cardápios sem item com preço legível). Faixa de preço só a partir de preço publicado.
5. **Grande SP:** levar o modelo territorial aos municípios da região metropolitana (27.632 registros já existem na base do app antigo).
6. **Confirmação humana:** uma sugestão aprovada na fila vira estado "confirmado" no campo.
7. **Mais experiências observadas:** música ao vivo, terraço e pet friendly vindos de fontes observadas, e não só do nome.
8. **Mais fotos com licença aberta** (Commons e Wikidata) e revisão das 26 pendentes.
9. **Hospedar o jsQR** junto com o app, em vez de usar a CDN.
10. **MEI:** continua bloqueado. O MEI costuma ser pessoa física (o CPF aparece na razão social), então só entra com decisão explícita do dono do projeto e base legal (LGPD).

## Fora do escopo, de propósito

- Raspar redes sociais ou sites que proíbem coleta automatizada.
- Usar IA paga em operações básicas.
- Inventar avaliações, preços, horários ou eventos para "encher" o app.
