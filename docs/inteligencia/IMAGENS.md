# Imagens reais dos lugares

Duas etapas, cada uma num bot do GitHub Actions:

1. **Bot de imagens** (`coletar_imagens.py`, workflow `imagens.yml`) guarda **referências** (URL, autor, licença, página de origem) em `data/imagens.json`.
2. **Bot de fotos** (`coletar_fotos.py`, workflow `fotos.yml`) baixa as referências **aprovadas** e grava miniaturas (máx. 640 px) em `data/fotos/<id>.jpg`. O front usa só essas miniaturas, e o exportador (`exportar_front.py`) marca `tem_foto_real`.

## Fontes do bot de imagens

| Fonte (argumento) | De onde vem | Quando é aprovada |
|---|---|---|
| `commons` | tags `wikimedia_commons`, `wikidata` (P18) e `image` dos lugares do OSM | licença livre (CC0, CC BY, CC BY-SA, domínio público, GFDL) |
| `wikidata` | P18 dos itens da Wikidata que o OMNIDATA casou com um lugar (`data/omnidata/wikidata.json`) | licença livre |
| `site` | capa do site do lugar: `og:image`, imagem do negócio no JSON-LD, `twitter:image`, `image_src` e fotos da galeria (até 3 por site). Alvos: site do cadastro + sites "oficial"/"provavel" do OMNIDATA (`sites_descobertos.json`) + "oficial" do `enriquecimento.json` | a **página** tem o nome do lugar (título, `og:site_name`/`og:title`, nome no JSON-LD, `h1` ou descrição) e `politicas.yml` permite. Senão fica `pendente` |
| `commons_geo` | arquivos do Commons fotografados perto do lugar (`list=geosearch`, uma consulta por célula de 0,02°), só para lugares ainda sem foto | nome do lugar no título do arquivo, a até 150 m, e licença livre. Uma só palavra do nome e até 80 m: `pendente` |

O que **não** vira alvo:

- site que o OMNIDATA marcou como agregador ou domínio inexistente;
- **site de rede**: o mesmo site atendendo lugares em endereços diferentes (McDonald's, Subway, Starbucks...). A foto dele é da marca, não da unidade;
- imagem com endereço de logotipo/ícone (`logo`, `icon`, `favicon`, `cropped-` do WordPress, `.svg`/`.ico`/`.gif`, foto de perfil do WhatsApp...).

`pendente` não aparece no app, a não ser que a pessoa ligue "Mostrar fotos ainda não aprovadas" nas configurações. Mesmo nesse caso a foto aparece marcada como "aguardando revisão".

## Filtro do bot de fotos (`app/sources/qualidade_imagem.py`)

Roda sem rede, sobre a imagem já baixada (calibrado nas 184 fotos de dezembro de 2026):

- **pequena demais** (lado < 200 px) ou **faixa/banner** (proporção > 3:1);
- **logotipo**: PNG com fundo transparente, poucas cores (arte chapada) ou uma cor dominante com poucas cores (logo em fundo liso);
- **endereço de logotipo/ícone** e **site de rede** (como acima);
- **a mesma imagem em lugares diferentes**: comparada por hash perceptivo, que pega a mesma imagem mesmo reencodada ou redimensionada. Fica só quando são registros do mesmo estabelecimento: nomes parecidos e a menos de 150 m.

Cada recusa vai para `data/fotos/descartadas.json` (chave: URL normalizada, com o motivo e a data). Por isso o bot não baixa de novo a mesma URL, e nem o `build_api_all.py` nem o exportador a usam. Fotos de eventos (cartazes) não passam por esse filtro.

**A miniatura pertence à URL, não ao id da imagem.** O id muda quando o banco é recriado no Actions. Antes, `data/fotos/<id>.jpg` chegou a mostrar a foto de **outro** lugar: 55 das 184 miniaturas estavam assim. Agora `realinhar()` devolve cada arquivo ao id que hoje tem a mesma URL, e o exportador e o `build_api_all.py` só usam uma miniatura cuja URL bata com a da imagem.

Moderação: `PATCH /imagens/{id}` com `status=rejeitada` vale de vez. O bot pode coletar a mesma URL de novo, mas não a reaprova.

## Como rodar

- No GitHub: **Actions → "Bot de imagens" → Run workflow**, com `encadear=false` para rodar só ele. Fontes padrão: `commons wikidata site commons_geo`. Para um teste curto, use `limite_sites=50` e `limite_celulas=10`.
- Depois: **Actions → "Bot de fotos" → Run workflow**. Ele baixa as novas aprovadas e reaplica o filtro.
- Só o filtro, sem rede (local): `python coletar_fotos.py --sem-rede`.

## Limites conhecidos

- Sem chave de API (Google Places, Mapillary, Foursquare), a cobertura para ~80 mil lugares continua baixa. A maioria dos lugares (Receita/IBGE) não tem site nem item na Wikidata. Os termos do Google Places não permitem guardar fotos em cache.
- O filtro de logotipo é heurístico. Logos muito coloridos (ilustração, moldura ornamentada) e prints de site ainda passam, enquanto fotos de produto em fundo branco com poucas cores podem cair. Na dúvida, rejeite pela moderação.
- O nome conferido na página prova que a página é do lugar, não que a foto é do salão: pode ser foto de prato ou de evento.
- `commons_geo` depende de quem fotografou e de como nomeou o arquivo. É raro para bares e restaurantes pequenos.
