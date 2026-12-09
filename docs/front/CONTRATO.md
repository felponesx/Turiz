# Contrato de dados entre o sistema (`turiz-sistema`) e o front estático (`TURIZ.html`)

Gerado por `exportar_front.py` (workflow `exportar-front.yml`). Testes: `tests/test_exportar_front.py`.

## Arquivos (em `data/`)

| Arquivo | O que é |
|---|---|
| `front_manifest.json` | pequeno; **sempre** buscar com `cache: "no-store"`. Campo `versao` (12 hex) muda se, e só se, a lista mudar. Também traz `total`, `bares`, `restaurantes`, `com_foto_real`, `bytes_json`, `bytes_gz`, `colunas` e contagens de qualidade. |
| `lugares_front.json` / `.json.gz` | a lista (mesmo conteúdo). ~3 MB (0,8 MB gzip) com 23,5 mil lugares; ~125 B por lugar, então ~10 MB em 80 mil e ~19 MB em 150 mil. |
| `fotos/<id>.jpg` | foto real, só para os lugares com `tem_foto_real = 1`. |
| `fotos_exemplo/<slug>-<1..5>.jpg` | foto **ilustrativa** da categoria (não é do lugar). |

A saída é determinística: sem mudança nos dados nenhum byte muda (gzip com mtime 0), então não há commit e a `versao` não troca.

## Esquema posicional (13 colunas)

`[0 id, 1 tipo_bar, 2 nome, 3 "Rótulo|slug_foto", 4 lat, 5 lng, 6 endereco, 7 bairro, 8 horario, 9 telefone, 10 site, 11 tem_foto_real, 12 score_qualidade]`

- **`id` é o `Lugar.id` do banco** (o mesmo de `fotos/<id>.jpg`). É estável entre exportações e **não é a posição na lista**: pode ser guardado
  em favoritos, visitados e XP. A lista vem ordenada (com foto real primeiro, depois mais completos), mas a ordem não tem significado.
- `tipo_bar`: 1 = bar, 0 = restaurante (o `tipo` do cadastro, o mesmo de `/lugares?tipo=`).
- `Rótulo` só diz o que a fonte diz: sem culinária conhecida é "Restaurante" ou "Bar". **Não vira "Brasileira" por palpite.** O `slug_foto`
  (`bar`, `brasileira`, `cafeteria`, `churrasco`, `festa`, …) é só a categoria da foto ilustrativa; `brasileira` é a foto genérica.
- `score_qualidade` (0 a 4): quantos entre endereço, horário, telefone e site o lugar tem.
- Strings vazias = não informado. `horario` está em formato OSM (`Mo-Fr 10:00-22:00`); o app já tem o interpretador (`app/sources/horarios.py`).

## O que o arquivo não tem (de propósito)

- **Nenhum CNPJ**, CPF ou e-mail. Qualquer campo de texto com 14 dígitos seguidos ou CNPJ pontuado é descartado inteiro, e o workflow roda
  `scripts/verificar_privacidade.py` antes do commit.
- Lugares que o Revisor marcou como não publicáveis (duplicado confirmado, problema grave, pouca evidência) e duplicados de mesmo nome
  dentro do raio `escala.raio_dedup_metros` (35 m; nunca unem unidades de números diferentes na mesma rua).
- A flag `coordenada_aproximada` (cerca de 26% dos pontos são o **centro do CEP**, não o prédio): o esquema fixo de 13 colunas não a carrega.
  O front não deve mostrar essas posições como exatas; `front_manifest.json` informa quantas são (`coordenadas_aproximadas`).
- Lugares que o bot da Receita já coletou mas ainda não entraram em `data/lugares.json` (`receita_aguardando_consolidacao`): entram na
  próxima Coleta/Endereços, que é quando ganham `id`.

## Ajustes recomendados ao Prompt 2 (`TurizEngine`) para este contrato

1. **Buscar a lista por versão:** ``fetch(`${TURIZ_DATA_BASE}/lugares_front.json?v=${versao}`)``. O service worker guarda cada `?v=` como cópia imutável;
   sem isso, uma cópia velha do arquivo seria gravada no IndexedDB com o número da versão nova.
2. **`resolverFoto` está certo como escrito** (`fotos/${item[0]}.jpg`) porque a coluna 0 é o id do banco. Mantenha o `onerror` com a foto de exemplo e
   mostre o selo "Foto ilustrativa" quando `item[11] === 0` (a foto de exemplo não é do lugar; o app principal já usa esse selo).
3. **Busca:** não normalize (`normalize("NFD")…`) 150 mil textos a cada tecla. Monte uma vez, em `_indexar`, um array paralelo com o texto
   normalizado de `nome + rótulo + bairro` e busque só nele (com o debounce de 180 ms).
4. **`proximos`:** troque `candidatos.push(...b)` por laço (spread de listas grandes estoura a pilha) e use a distância ao quadrado só para os
   candidatos da vizinhança, como já está.
5. **IndexedDB:** guarde o texto JSON bruto ou o array **antes** de `_indexar` (que altera `item[3]` e cria `item[13]`), como já está; nunca regrave depois.
6. **Service worker:** o app principal só registra `/sw-turiz.js` quando a pessoa ativa os avisos. O `TURIZ.html` precisa registrá-lo no carregamento
   (`navigator.serviceWorker.register("/sw-turiz.js?app=" + location.pathname, { scope: "/" })`) para ter o cache offline do catálogo; o worker só
   toca em `/data/front_manifest.json`, `/data/lugares_front.json[.gz]`, `/data/fotos/<id>.jpg` e `/data/fotos_exemplo/<slug>-<n>.jpg`.
7. **Origem dos dados:** se `TURIZ.html` e `data/` ficarem em origens diferentes (ex.: `raw.githubusercontent.com`), o service worker não cobre esses
   pedidos (ele só cuida da mesma origem); o `IndexedDB` continua funcionando, e a CDN do GitHub guarda o manifesto por ~5 min.
