# Segurança (TURIZ V2)

O relatório completo de segurança do projeto continua em [`docs/seguranca/RELATORIO.md`](../seguranca/RELATORIO.md) (contas, sessões, MFA, CSP, limites, cifra e backups), junto com [`docs/omnidata/SEGURANCA.md`](../omnidata/SEGURANCA.md) e [`SECURITY.md`](../../SECURITY.md). Este documento cobre **o que o V2 acrescentou ou mudou**.

**Isto não é uma declaração de que o sistema é totalmente seguro.** Os riscos que continuam estão no fim.

## O que o V2 garante

| Regra | Como |
|---|---|
| Nenhum CNPJ ou CPF publicado | `frontend/build_v2.py` procura CNPJ ou CPF formatados, 14 dígitos seguidos (fora de imagens embutidas, decimais e nomes de arquivo), chaves `cnpj`, `cpf` ou `razao_social` e links `lojalocal.com`. Se achar, **o build para com erro**. Os perfis do V2 não têm campo de CNPJ |
| Sem demonstração com cara de real | O build remove o usuário fictício, o XP, as sessões, os amigos, as recompensas, as avaliações e a nota fiscal de exemplo. Cada remoção é conferida por contagem: se o app mudar e a correção não se aplicar, o build para |
| Nota fiscal nunca exposta | As avaliações (`POST /v2/avaliacoes`) só aceitam quem tem nota **validada** daquele lugar. A nota não aparece em resposta pública nem em URL permanente |
| Uma nota, uma avaliação, um XP | Conferido no servidor, não na tela |
| Pedidos sem abuso e sem bloquear quem usa de verdade | `/sugestoes` e `/v2/avaliacoes` têm limite por usuário (`TURIZ_LIM_SUGESTOES`, `TURIZ_LIM_AVALIACOES`) e um limite global. Não existe bloqueio por conta que um atacante consiga provocar contra outra pessoa |
| Área administrativa protegida | `/admin/fontes` e `/admin/sugestoes` exigem chave com escopo `moderacao`. O painel estático não guarda chave |
| Nenhum segredo no front | O app V2 não tem chave nenhuma. As fontes pagas leem a chave só de variáveis de ambiente ou secrets do GitHub |
| Fotos | Só com licença, crédito ou ressalva explícita. Qualquer pessoa pode pedir remoção |
| Sem rastreamento | O V2 não adiciona cookies, rastreadores nem permissões novas. A localização só é usada se o usuário permitir; sem permissão, o app parte da Sé |

## Coleta responsável

O V2 **não faz coleta nova**: o bot de Inteligência só lê `data/`. Os coletores que já existiam seguem `robots.txt`, termos e limites de requisição. Fontes que recusam acesso automatizado ficam como "Bloqueada" e são trocadas por uma alternativa, sem contorno.

## Testes que cobrem segurança

- `tests/inteligencia/test_avaliacoes_v2.py`: sem sessão não avalia; sem nota não avalia; nota ainda pendente não vale; uma avaliação por nota (a segunda responde 409); comentário com telefone é recusado; comentário passa por moderação.
- `tests/inteligencia/test_exportar_api.py`: os arquivos do V2 não têm número de CNPJ nem campos `cnpj` ou `razao_social`; `/admin/fontes` sem chave responde 401.
- `tests/test_imagens_reais.py`: o descarte manual de foto tira a miniatura, registra a URL e exige motivo.
- A suíte que já existia: contas, sessões, CSRF, MFA, isolamento do Empreendedor, consentimento e privacidade.

## Riscos que continuam

1. **O artefato "Turiz 3" ainda publica o link com CNPJ** (`lojalocal.com/amstel/<CNPJ>`). Ele não foi alterado porque o pedido foi não mexer no original. Recomendo corrigir.
2. **App estático sem API:** no artefato, sugestões, avaliações e Empreendedor ficam desativados. Quando a API for hospedada, revisar CORS, hosts permitidos e HTTPS (`TURIZ_FORCE_HTTPS`).
3. **jsQR vem de uma CDN pública** (cdn.jsdelivr.net) sem fixação por hash no app visual. Recomendo hospedar o arquivo junto com o app.
4. **Fotos "com ressalva":** a autorização de imagem é do dono do projeto, não de cada estabelecimento. Um pedido de remoção precisa de atendimento rápido.
5. **Os testes rodaram só localmente** (SQLite, sem Postgres de produção e sem varredura dinâmica na internet). Nenhum teste destrutivo foi feito em produção.
