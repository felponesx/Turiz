# Cookies e armazenamento no navegador — inventário real

Mantenha esta tabela **igual** ao inventário de `frontend/privacidade/priv-core.js` (`INV` e `INV_PROTO`).
O teste `tests/seguranca/test_front_privacidade.py` falha se os dois divergirem: nada inventado, nada escondido.

Conferido no código em 06/12/2026 (versão da política `2026-12-06`, igual a `VERSAO_POLITICA` em `app/privacidade/api.py`).

## O que existe

| Nome | Tipo | Categoria | Para quê | Duração |
|---|---|---|---|---|
| `turiz_sessao` | Cookie HttpOnly, Secure, SameSite=Lax | Essencial | Mantém a pessoa conectada. O JavaScript da página não consegue ler. | Até 30 dias ou até sair |
| `turiz_csrf` | Cookie Secure, SameSite=Lax | Essencial | Token contra pedidos forjados por outros sites (enviado no cabeçalho `X-CSRF-Token`). | Até 30 dias ou até sair |
| `turiz-consent` | localStorage | Essencial | A escolha de cookies: versão da política, data, categorias e um identificador aleatório do registro. | 12 meses (depois o app pergunta de novo) |
| `turiz-session` | localStorage | Essencial | Só a marca "já entrou" (`"1"`), para abrir direto no Início. Sem senha, sem token. | Até sair da conta |
| `turiz-theme` | localStorage | Preferências | Tema claro ou escuro. | Até mudar ou revogar |
| `turiz-motion` | localStorage | Preferências | Reduzir animações. | Até mudar ou revogar |
| `turiz-vis` | localStorage | Análise e estatísticas | Código aleatório **diário** para contar visitas únicas a perfis de lugares sem identificar a pessoa. | Trocado todo dia |
| `turiz-demo` | localStorage | Preferências (só na prévia) | Mostrar dados de exemplo. Não existe no build de produção. | Até mudar |
| `turiz-imgpend` | localStorage | Preferências (só na prévia) | Mostrar fotos aguardando revisão. Não existe no build de produção. | Até mudar |

**Marketing e publicidade:** o TURIZ não usa. Não há cookie, pixel, SDK de anúncios ou rastreador de terceiros.
A categoria aparece no aviso como "Não usamos", sem botão, para não sugerir que existe.

**Cópia offline do catálogo público (Cache Storage e, no app estático `TURIZ.html`, IndexedDB):** o service worker (`/sw-turiz.js`) guarda no
aparelho só arquivos públicos do catálogo, por uma lista fechada: o manifesto (`front_manifest.json`), a lista de lugares (`lugares_front.json`)
e as fotos de `data/fotos/` e `data/fotos_exemplo/` (no máximo 400 fotos). É a mesma lista que qualquer pessoa vê no app; **não há dado pessoal,
nada da conta, nada de formulários e nada da API**. O worker só intercepta pedidos GET da mesma origem para esses caminhos (testado em
`tests/seguranca/test_sw_catalogo.py`). Serve para o app abrir sem rede; quem quiser apaga em "limpar dados do site". Como é função
essencial do app e o conteúdo é público, não pede consentimento nem mudou a `VERSAO` da política; se algum dia o worker passar a guardar
algo além dessa lista, isso muda: revise esta página e a `VERSAO`.

**Não usamos:** `sessionStorage`, cookies de terceiros, fingerprinting, localização do aparelho. Nenhum cookie, `localStorage` ou
IndexedDB guarda dado pessoal por causa do catálogo.

**Conteúdo de terceiros:** fotos de alguns lugares são carregadas dos sites dos próprios estabelecimentos. O navegador faz esse pedido
diretamente (o site de origem recebe o IP e o endereço da imagem, como em qualquer página com imagens). Nenhum cookie do TURIZ vai junto.

## Como o consentimento funciona

- **Antes da escolha:** só o essencial é gravado. Se a pessoa muda o tema antes de decidir, a escolha vale só na memória da aba
  (`PV.guardar` → memória). A medição anônima (`eventoApp`) não roda sem a categoria "Análise e estatísticas".
- **Banner:** não bloqueia o app (`aria-modal="false"`), "Rejeitar não essenciais" e "Aceitar todos" têm o mesmo tamanho, cor e peso;
  "Personalizar" abre as categorias. Links para a Política de cookies e a Política de privacidade.
- **Revogar ou mudar:** Configurações → Cookies e armazenamento, ou Central de privacidade. Ao revogar, as chaves da categoria são apagadas
  do aparelho na hora.
- **Prova da escolha:** `POST /privacidade/consentimento` guarda versão, categorias, origem (banner/preferências) e data, ligados a um
  identificador aleatório (e à conta, se a pessoa estiver conectada). **Sem IP e sem navegador.** Registros anônimos são apagados após
  2 anos (`app/seguranca/retencao.py`). A pessoa vê o histórico em `GET /privacidade/consentimentos` (Central de privacidade).
- **Nova versão da política:** o app compara `turiz-consent.v` com `VERSAO`; diferente (ou mais de 12 meses) → pergunta de novo.
  O servidor recusa (409) registro de versão antiga.
- **Sinais do navegador:** com "Do Not Track" ou "Global Privacy Control", a medição anônima não roda mesmo com permissão.

## Ao mudar algo

1. Atualize `INV`/`CHAVES` em `priv-core.js` e esta tabela.
2. Se a mudança for relevante (nova finalidade, nova categoria, terceiro novo), troque `VERSAO` em `priv-core.js` **e**
   `VERSAO_POLITICA` em `app/privacidade/api.py` para a nova data. Todo mundo verá o aviso de novo.
3. Atualize a Política de cookies e a Política de privacidade (`cookiesHtml`/`privHtml`) para refletir o funcionamento real.
