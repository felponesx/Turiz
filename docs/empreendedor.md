# TURIZ Empreendedor

Painel da empresa dentro do app Turiz (Configurações → **Empreendedor**). Restaurantes, bares, padarias, cafés e lojas cadastram a empresa, publicam,
mantêm o cardápio, criam cupons e acompanham números **reais e agregados**. Nada aqui altera o app de quem descobre lugares; o painel é um módulo separado.

## O que existe

| Parte | Onde |
|---|---|
| Backend (FastAPI, 90 rotas) | `app/empreendedor/` (`api_empresa`, `api_catalogo`, `api_analitico`, `api_publico`, `midia`, `permissoes`, `servicos`, `schemas`, `modelos`) |
| Banco | `migracoes/versions/0004_empreendedor.py` (tabelas `empresa*`, `cupom_resgate`, `analitico_evento`, `empresa_notificacao`, `empresa_historico`, …) |
| Front (6 abas + sub-telas) | `frontend/empreendedor/*.js|css`, injetado no protótipo por `frontend/patch_empreendedor.py` |
| Lado de quem descobre lugares | `frontend/empreendedor/emp-app.js`: perfil da empresa aprovada na aba Sobre/Cardápio do lugar, resgate de cupom, “Meus cupons” (Configurações), medição anônima; 3 ganchos em `V.place` e `go()` |
| Build de produção | `frontend/build_producao.py` (remove a demonstração, confere ausência de CNPJ e segredos, CSP por hash) |
| Testes | `tests/empreendedor/` (57), `frontend/teste_empreendedor.js` (protótipo + demonstração), `frontend/teste_empreendedor_real.py` (produção + API real) |

Abas: **Visão geral**, **Empresa**, **Publicações**, **Mercado**, **Marketing**, **Mais**. Sub-telas: cadastro (editor por seções), vínculo com o lugar do Turiz,
verificação (documentos), equipe e convites, cardápio (itens e categorias), publicações (11 tipos), cupons, balcão, campanhas, notificações, configurações,
histórico, ajuda, suporte, termos e privacidade.

## Regras que o código garante (no servidor, não só na tela)

- **Isolamento**: todo dado empresarial é pedido por `/empreendedor/empresas/{id}/…`. Quem não é da equipe recebe **404** (não 403), então nem a existência da empresa vaza.
  Papéis `dono`, `gerente`, `colaborador` com tabela de permissões em `permissoes.py` (espelhada na tela só para esconder o que não vale).
- **CNPJ nunca aparece nem é guardado.** O CNPJ digitado é validado (dígitos verificadores) e vira **HMAC-SHA256** (`cnpj_hash`) apenas para impedir duplicidade. O número
  não volta em nenhuma resposta, no banco, em log ou no repositório. Os testes geram um CNPJ novo a cada execução.
  *Atenção operacional:* trocar `TURIZ_HMAC_KEY` invalida a detecção de duplicidade dos CNPJ já cadastrados (os hashes antigos deixam de bater).
- **Documentos de verificação** são cifrados (Fernet, `TURIZ_ENC_KEY`) fora do banco e do repositório, visíveis só pela equipe do Turiz (chave de API com escopo `moderacao`) e apagados até
  30 dias depois da decisão. O documento em si pode conter um CNPJ: é por isso que fica cifrado e com prazo de vida.
- **Números reais ou nada.** Sem eventos, a tela mostra “Ainda não há dados”. Não há série inventada, nem retorno financeiro estimado.
- **Privacidade nas médias do mercado**: grupos só aparecem com ≥ 3 lugares e ≥ 10 pessoas e sem um lugar com mais de 80% do total; a comparação com pares exige ≥ 5 pares e ≥ 30 pessoas e mostra só percentuais.
  Variações com base anterior < 5 não viram porcentagem.
- **Visita só é “confirmada” pelo balcão.** Clicar no endereço ou abrir a rota são sinais separados e rotulados; o Turiz não usa GPS nem identifica pessoas. O visitante é um hash que muda por dia.
- **Marketing**: campanhas podem ser planejadas, mas **não há veiculação paga** (`veiculacao_disponivel()` é falso); a tela diz isso e mostra investimento R$ 0,00, sem cobrança nem retorno fictício.
- **Exclusão da empresa** exige senha de novo, esconde tudo na hora e apaga de fato depois de 30 dias.

## Configuração (variáveis de ambiente)

| Variável | Para quê |
|---|---|
| `TURIZ_HMAC_KEY` | segredo do HMAC (CNPJ, pessoa do cupom, visitante). Obrigatória em produção. |
| `TURIZ_ENC_KEY` | chave Fernet dos documentos de verificação. Obrigatória em produção. |
| `TURIZ_UPLOADS_DIR` | imagens enviadas (padrão `uploads/empreendedor`). Disco persistente. |
| `TURIZ_DOCS_DIR` | documentos de verificação cifrados (padrão `uploads/verificacao`). Disco persistente, **fora** da pasta servida. |
| `TURIZ_API_KEYS` | inclua uma chave com escopo `moderacao` (análise de cadastros e imagens) e uma `admin` (limpeza). |

Aplicar a migração: `alembic upgrade head` (0004).

## Rotina diária

`POST /empreendedor/admin/limpeza` (chave `admin`) — apaga documentos de verificação vencidos e empresas excluídas há mais de 30 dias. Agende 1x por dia.

## Fluxo de aprovação (equipe do Turiz)

1. `GET /empreendedor/admin/empresas?status=enviado` lista a fila (sem CNPJ).
2. `GET …/{id}/documentos/{doc}` abre um documento (fica registrado na auditoria).
3. `POST …/{id}/decisao` com `{"cadastro":"aprovado"|"recusado","verificacao":"verificada"|"recusada"|"necessita_atualizacao","motivo":"…"}`.
4. `GET /empreendedor/admin/midias` e `POST …/{id}/moderar` aprovam as imagens antes de aparecerem ao público.
O selo “Verificada” só existe depois de uma decisão real de verificação; aprovar o cadastro não dá selo.

## Como testar

```bash
python3 -m pytest tests/empreendedor -q                      # backend
python3 frontend/patch_empreendedor.py turiz.html            # injeta o painel no protótipo (idempotente)
NODE_PATH=/opt/node-tools/node_modules node frontend/teste_empreendedor.js turiz.html     # 360 px, axe, demonstração
python3 frontend/build_producao.py turiz.html dist/turiz.prod.html --vendor frontend/vendor --empresa empresa.json --juridico-revisado
python3 frontend/teste_empreendedor_real.py dist/turiz.prod.html      # produção + API real + CSP estrita
```

No protótipo (sem servidor) o painel mostra “Prévia sem servidor” e nenhum número; o botão “Ver com dados de exemplo” abre uma demonstração marcada como tal. Esse código
(`emp-demo.js`) é **removido** do arquivo pelo `build_producao.py`, que também recusa o build se achar `EMP-DEMO`, `Casa Exemplo`, CNPJ formatado no código do painel ou segredos.

## Ainda depende de fora do código

- **Servidor com a API publicada** e as variáveis acima (o protótipo no claude.ai não tem backend).
- **E-mail de suporte** (`SUPORTE_EMAIL` em `emp-mais.js`): vazio, a tela diz “Canal de atendimento ainda não configurado” e oferece copiar um diagnóstico.
- **Revisão jurídica** dos Termos do empreendedor v1 e da Política de privacidade do painel (o build de produção já exige `--juridico-revisado`).
- **Anúncios pagos**: não há infraestrutura de cobrança nem de veiculação; a tela está pronta para quando existir.
- **Medição anônima e consentimento** (atualizado em 06/12/2026): visualização do perfil, abertura de localização/rota e favoritar (arquivo `emp-app.js`) só são medidos
  com a permissão “Análise e estatísticas” do aviso de cookies (`PV.pode("analise")` em `eventoApp`). Sem GPS, conta ou identificação; “Não rastrear” e
  Global Privacy Control continuam respeitados. A Política de privacidade e a de cookies do app já descrevem essa medição (ver `docs/privacidade/cookies.md`);
  a revisão jurídica continua pendente. Consequência: os números do painel contam só quem permitiu a medição (subcontagem esperada).
- **Risco residual**: eventos anônimos podem ser inflados por quem controla muitos aparelhos (e a própria equipe da empresa, ao abrir o perfil do seu lugar, gera uma visualização); há limite por visitante/dia e por IP, mas não há como provar “pessoa real” sem identificar pessoas.

## Meu restaurante: entrada, equipe e nota (migração 0007)
- `POST /empreendedor/entrar` `{cnpj, senha, codigo?}`: o CNPJ escolhe o restaurante e a senha PESSOAL identifica quem entra. Sem senha compartilhada.
- Equipe de no máximo 5 pessoas (quem cadastrou + 4), por convite de uso único.
- `POST /xp/notas` responde `cnpj_confere` quando o lugar tem restaurante verificado com CNPJ. Se não confere, a nota vai para revisão.
- O CNPJ continua sem ser gravado. Quem cadastrou o CNPJ antes da migração 0007 precisa informar de novo para a conferência da nota.
- Só funciona com o servidor no ar; o app publicado como artefato ainda não tem servidor.
