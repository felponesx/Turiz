# Protótipo sem dados de exemplo

O protótipo (`PROTO=true`, o arquivo publicado como artefato) trazia por cima dos lugares reais uma camada de demonstração. Ela foi **removida do
código**, não só desligada. Hoje o app mostra só o que existe nos dados reais (`data/lugares.json`, fontes `receita` e `osm`; eventos reais; fotos reais).

## O que saiu

| Era | Agora |
|---|---|
| Notas, avaliações, preços, cardápios, descrições e horários inventados | Campo vazio: "Sem avaliações", "Horário não informado". Os filtros de preço e de nota só aparecem se algum lugar tiver o dado |
| Eventos de exemplo (`demo-…`) em restaurantes e bares | Só eventos reais (`data/eventos*.json`) |
| Foto "ilustrativa" de banco de imagens (Commons) por categoria | Só foto real do lugar, com crédito. Sem foto: bloco neutro com a categoria |
| Histórico, extrato e favoritos de uma pessoa fictícia | Começam vazios |
| Botão "Mostrar dados de exemplo" e a chave `turiz-demo` no navegador | Não existem (inventário de cookies/armazenamento atualizado) |
| Painel do Empreendedor com servidor simulado ("Casa Exemplo") | Estado offline honesto: "Prévia sem servidor". O painel de verdade precisa da API |
| Rota desenhada e tempo de viagem simulados | "Como chegar": links reais para Google Maps, Waze (carro) e Apple Maps. O TURIZ não desenha trajeto, não estima tempo e não usa a localização do aparelho |
| `data/fotos_exemplo/`, bot `fotos_exemplo` e workflow `fotos-exemplo.yml` | Removidos (continuam no histórico do Git) |

## Como regenerar

```bash
NODE_PATH=/opt/node-tools/node_modules python3 frontend/patch_sem_exemplos.py ENTRADA.html SAIDA.html
```

O script localiza as declarações de topo com `acorn`, aplica edições ancoradas (cada uma com a contagem esperada) e **falha** se sobrar qualquer
resquício (`DEMO`, `applyDemo`, selo "Exemplo", "foto ilustrativa", `Casa Exemplo`, `turiz-demo`…). Teste: `frontend/teste_sem_exemplos.js`
(celular e computador: nenhum lugar com nota/preço/descrição inventados, só eventos reais, telas sem a palavra "exemplo", lugar sem foto sem imagem genérica).

`frontend/build_producao.py` continua válido sobre o protótipo já limpo (o bloco `EMP-DEMO` ausente é aceito).

## O que ainda é simulação do protótipo (não é lugar nem foto)

Perfil de demonstração ("Lucas", 4.320 XP), recompensas/cupons, sessão de teste (`admin`/`admin`, removida no build de produção) e a nota fiscal de
teste ("Usar nota de exemplo"). Em produção, esses dados vêm da API e do login real.

## Fotos

- O arquivo de cada foto é `data/fotos/<id da IMAGEM>.jpg` (`data/imagens.json`), e **não** o id do lugar. Na exportação (`exportar_front.py`) a coluna 11
  (`foto_id`) traz o número do arquivo, ligado ao lugar por `lugar_fonte`/`lugar_fonte_id`. Veja `docs/front/CONTRATO.md`.
- `tests/test_fotos_consistencia.py` confere índice × arquivos × tamanhos, ausência de arquivo solto, JPEG de verdade e a ligação foto → lugar.
