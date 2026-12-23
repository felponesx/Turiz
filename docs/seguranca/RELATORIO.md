# TURIZ — Relatório de auditoria e segurança

**Data:** 22/11/2026 · **Escopo:** repositório `felponesx/Turiz` (API FastAPI, coletores, dados, CI) e protótipo do front (artefato). **Não há ambiente de produção ainda** (sem hospedagem, domínio, banco gerenciado, CDN/WAF).

## Revisão de 06/12/2026 — privacidade, notificações, segurança da conta, XP e visual

**Escopo:** API (FastAPI), front do app (artefato + build de produção), painel de bots (`painel/`), CI. Testes só no ambiente local, com banco
temporário. Nenhum ataque a serviço de terceiros, nenhum teste em produção (não existe produção), nenhum dado real alterado.

### Achados e correções (classificação: Crítico · Alto · Médio · Baixo · Informativo)
| # | Sev. | Achado | Correção | Situação |
|---|---|---|---|---|
| R1 | Médio | Excluir a conta falhava quando havia dados ligados em outras tabelas (direito de eliminação não atendido) | `_apagar_dados_pessoais`: apaga o que é da pessoa, desvincula a prova de consentimento, anonimiza a conta se restar referência obrigatória; 409 claro se for a única dona de empresa ativa | Corrigido + teste |
| R2 | Médio | Desativar 2FA e excluir conta sem limite próprio de tentativas (adivinhação de senha por rotas sensíveis) | Limitador `SENSIVEL` (5 por 15 min, por conta, com bloqueio progressivo que não é permanente) | Corrigido + teste |
| R3 | Médio | Sem aviso de mudança de credenciais (senha, e-mail, 2FA, sessões, bloqueio, novo dispositivo) — dificulta perceber tomada de conta | Notificação no app + e-mail; na troca de e-mail, aviso ao endereço **antigo**; avisos de segurança não podem ser desligados | Corrigido + teste |
| R4 | Médio | Painel de bots guardava o **token do GitHub no localStorage** (persistente, legível por qualquer script da página) | Token só no `sessionStorage` (apagado ao fechar o app), migração automática que apaga o antigo, cache do app atualizado | Corrigido + verificado no navegador |
| R5 | Médio | Telas com dados fictícios que pareciam reais (notificações inventadas, biometria, amigos, ranking com pessoas fictícias, 5 medalhas grátis, recompensas fictícias, “Perto de você” sem localização) | Removidos; telas usam dados reais da API ou estado vazio honesto; distâncias rotuladas “do centro” | Corrigido + E2E |
| R6 | Médio | Medição anônima rodava sem consentimento (só respeitava DNT/GPC) | Exige a categoria “Análise e estatísticas”; nada não essencial é gravado antes da escolha | Corrigido + E2E |
| R7 | Médio | Aviso de cookies inexistente; textos de privacidade desatualizados (“localização só no aparelho”, aviso “sem rastreadores” sem escolha) | Aviso sem bloqueio, Rejeitar/Aceitar com o mesmo peso, preferências por categoria, revogação, renovação por versão/12 meses, prova no servidor sem IP; políticas reescritas conforme o código | Corrigido + E2E + axe |
| R8 | Baixo | Exportação pedia senha por `prompt()` e não trazia notificações, consentimentos, pedidos, XP, empresas, cupons | Confirmação de senha em folha própria; exportação completa (sem hash de senha, segredo MFA ou HMAC de nota) | Corrigido + E2E |
| R9 | Baixo | Tentativa de acessar empresa de terceiros e uploads recusados não eram auditados | Auditados + regras de alerta (`app/seguranca/alertas.py`) | Corrigido + teste |
| R10 | Baixo | `Permissions-Policy` permitia geolocalização sem uso | `geolocation=()`, `browsing-topics=()` | Corrigido |
| R11 | Baixo | Trilha de auditoria sem evidência de adulteração | HMAC por linha + verificação em `GET /admin/seguranca/alertas` | Corrigido + teste |
| R12 | Baixo | Bandit B310: `urlopen` com URL montada em `scripts/gerar_artefato.py` | Ramo/caminho validados, host https fixo | Corrigido (Bandit limpo) |
| R13 | Baixo | Aviso de cookies cobria os botões da folha de preferências (encontrado no teste de acessibilidade) | Aviso escondido enquanto a folha está aberta; volta se ela fechar sem escolha | Corrigido |
| R14 | Informativo | XP só existia no protótipo (cálculo no aparelho) | `POST /xp/notas`: chave validada, duplicidade global bloqueada, antifraude segura para revisão humana, XP pendente até a equipe validar | Implementado + teste |

### Implementado nesta revisão
- **Notificações:** central (filtros, não lidas, marcar lida/todas, apagar, paginação por cursor, estados vazios), preferências por categoria × canal
  (app, e-mail, aparelho), deduplicação por chave, limite por hora, destinatário validado, só o dono lê (outra pessoa recebe 404), avisos de
  segurança obrigatórios, Web Push opcional com endpoint cifrado e lista de hosts (anti-SSRF), service worker sem cache.
- **Segurança da conta (tela):** 2FA com app autenticador e códigos de recuperação, desativar com senha + código, sessões por dispositivo,
  encerrar uma ou todas, atividade recente, troca de senha.
- **Privacidade (tela):** exportar, corrigir nome, trocar e-mail com código, excluir conta, preferências de cookies e histórico, pedidos ao encarregado.
- **Monitoramento:** `python -m app.seguranca.alertas` (força bruta, credential stuffing, chave de API negada, acesso a outra empresa, uploads
  recusados, nota repetida, documentos em massa, trilha adulterada) → aviso aos administradores.
- **Visual:** tema “branco e ouro” como padrão (fundo branco, neutros quentes, dourado discreto, sombras suaves); modo escuro mantido.

### Testes executados (06/12/2026, ambiente local)
| Teste | Resultado |
|---|---|
| `pytest tests` (unidade, integração, segurança, isolamento, migração 0005) | **425 passaram** |
| E2E do front de produção contra a API real (`frontend/teste_e2e_producao.py`) | **46/46** |
| E2E do Turiz Empreendedor (`frontend/teste_empreendedor_real.py`) | **74/74** |
| Acessibilidade axe WCAG 2 A/AA + 360 px, claro e escuro (`frontend/teste_acessibilidade_privacidade.py`) | **34/34 telas sem violação** |
| Bandit (média/alta) | **0** |
| pip-audit (`requirements.txt`, `requirements-push.txt`) | **0 vulnerabilidades conhecidas** |
| Varredura de segredos (padrões de chaves; Gitleaks roda no CI) e de CNPJ/CPF/e-mail nos dados | **0** |

**Limitações dos testes:** sem DAST externo nem teste de intrusão; sem ambiente de staging; Gitleaks e CodeQL só no CI; Web Push testado sem um
serviço de push real (a entrega depende de VAPID configurado); e-mail testado com o backend de teste (sem SMTP real).

### Riscos remanescentes desta revisão
- A validação de notas não consulta a SEFAZ: uma nota real de outra pessoa (com chave válida) pode ser registrada; mitigado por duplicidade global,
  antifraude e revisão humana antes de qualquer XP valer.
- A prova de consentimento sem login usa um identificador aleatório guardado no aparelho: prova a escolha daquele aparelho, não de uma pessoa.
- Os números do painel do empreendedor passam a contar só quem permite a medição (subcontagem esperada).
- Avisos de segurança por e-mail dependem de SMTP configurado; sem isso, só aparecem no app.
- Textos jurídicos continuam **sem revisão de advogado**; nada aqui atesta conformidade legal.

## G. Status final: **CONTROLADO**
Proteções implementadas e **testadas** no código, no CI e no front; **não** declaramos o TURIZ seguro para lançamento público. Faltam itens que dependem de hospedagem e de decisões do dono (seção C), e a validação de XP/notas no servidor. Desde 06/12/2026, XP, notificações e conquistas usam dados reais da API (XP só vale após validação humana); ranking segue indisponível, sem dados simulados.
Escala: CRÍTICO · VULNERÁVEL · **CONTROLADO** · PREPARADO · VALIDADO. Para chegar a PREPARADO: infraestrutura (item F), backups de banco testados e validação de XP no servidor. VALIDADO exige teste de intrusão externo na infraestrutura real.

## A. Diagnóstico (o que encontramos)
| # | Sev. | Achado | Causa / impacto | Onde | Situação |
|---|---|---|---|---|---|
| 1 | **CRÍTICA** | Login `admin/admin` embutido no front e **qualquer** e-mail+senha(8+) "entrava" | Autenticação inexistente no protótipo; publicado = acesso livre | `turiz.html` (`submitAuth`) | **Contido**: flag `PROTO`; o build de produção remove o código e usa a API real (testado E2E) |
| 2 | **CRÍTICA** | XP, ranking, notas fiscais, recompensas e "usuários" rodam só no navegador | Forjável por qualquer pessoa; ranking/cupons falsos = "promessa falsa" | `turiz.html` | **Resolvido em 06/12/2026**: XP no servidor (`/xp`, `notas.py` + `fraude.py`, revisão humana); conquistas calculadas de experiências validadas; ranking indisponível, sem dados simulados |
| 3 | **ALTA** | **XSS**: `p.cuisine` e outros campos entravam no HTML sem escape (≥ 6 pontos) + links `javascript:` aceitos em site/redes/cardápio | Dado externo (OSM/Receita/sites) poderia executar script na sessão | `turiz.html` | **Corrigido** (escape na saída + saneamento ao carregar + URLs só http(s)); teste dinâmico com payload em todos os campos: 0 execuções |
| 4 | **ALTA** | Limite de requisições contornável (`X-Forwarded-For` falso); só o módulo de eventos tinha limite | Scraping/DoS livres; **achado extra do teste de carga**: `uvicorn --proxy-headers` padrão confia no XFF de 127.0.0.1 | `eventos/api.py`, deploy | **Corrigido** (IP real, `TURIZ_PROXY_HOPS`, `--no-proxy-headers` documentado) |
| 5 | **ALTA** | Chave de API única, comparação não constante, sem bloqueio de força bruta, sem escopos, sem auditoria | Roubo/adivinhação da chave = controle total sem rastro | `main.py` | **Corrigido**: chaves com escopo, `hmac.compare_digest`, bloqueio progressivo, trilha de auditoria, ≥ 32 caracteres em produção |
| 6 | **ALTA** | Rotas caras sem proteção (`/lugares/geo` devolvia 24 mil linhas sem cache; buscas); `/ingest` sem limite de lote/corpo | DoS barato | `main.py` | **Corrigido**: limites por classe, semáforo (503), cache 5 min, lote ≤ 5.000, corpo ≤ 1 MB/8 MB |
| 7 | **ALTA (LGPD)** | Sem política de privacidade/termos, sem exportar/excluir dados, sem aviso de armazenamento | Descumprimento da LGPD | app | **Criado** (textos-base + endpoints + telas). **Pendente**: revisão jurídica e dados da empresa |
| 8 | **ALTA (continuidade)** | Sem backup testado, sem monitor externo, sem plano de incidente/recuperação | Perda de dados/indisponibilidade sem resposta | repo | **Criado** (teste real de restauração OK, workflows, planos) |
| 9 | MÉDIA | `/docs`, `/openapi.json` e `/health` com contagens públicos; sem cabeçalhos de segurança; 500 poderia vazar detalhes | Mapeamento da API e informações internas | `main.py` | **Corrigido** |
| 10 | MÉDIA | Curinga `%`/`_` em buscas; `offset` ilimitado; ids de caminho enormes davam **erro 500**; 422 ecoava a entrada (inclusive senhas) | Varredura de tabela, DoS, eco de dados | `main.py` | **Corrigido** (achados confirmados por teste de fuzz) |
| 11 | MÉDIA | Google Fonts, jsDelivr (jsQR) e Leaflet sem SRI | IP do visitante vai a terceiros; cadeia de suprimentos | front | **Corrigido** no build de produção (fontes e jsQR locais com hash, CSP por hash); Leaflet da página estática com SRI |
| 12 | MÉDIA | XML de servidor externo lido com parser padrão (XXE/expansão) em 2 coletores | Bomba de entidades | `coletar_receita.py`, `sondar_receita.py` | **Corrigido** (`defusedxml`) |
| 13 | MÉDIA | Repositório público sem Dependabot alerts, sem proteção contra *force-push*/exclusão da `main` | Histórico apagável; CVEs sem aviso | GitHub | **Pendente manual** (o ambiente bloqueia mudar configurações do repo). Secret scanning e push protection **já estavam ativos** |
| 14 | MÉDIA | Perda de contexto de privacidade: fotos de terceiros exibidas sem autorização formal | Pedidos de remoção/ação de titulares | dados | **Risco aceito pelo dono do projeto**, mitigado com crédito, link da origem e canal de remoção (aba *Imagens*) |
| 15 | BAIXA | Acessibilidade: `lang` ausente, nomes acessíveis incoerentes, contraste do botão no escuro, foco em folhas | WCAG 2.1 AA | front | **Corrigido** (axe: 0 violações em 13 telas × claro/escuro × celular/desktop; teste de teclado) |
| 16 | BAIXA | SHA-1 só como identificador (Bandit B324); `0.0.0.0` como origem local (B104) | Falsos positivos | coletores | Marcados (`usedforsecurity=False`, `nosec` justificado) |
| 17 | INFO | Token do compartilhamento público da Receita no repo; 2 registros OSM com "@" | Valores públicos por design | `receita.py`, dados | Documentado (allowlist do Gitleaks) |

## B. Correções executadas
**API** (`app/seguranca/*`, `app/main.py`): middleware ASGI (cabeçalhos CSP/nosniff/HSTS/Permissions-Policy/COOP/CORP, `no-store` em `/admin` e `/conta`, `X-Request-ID`), limitador de janela deslizante com bloqueio **progressivo e temporário** por IP e classe (leitura 240/min, cara 30/min, escrita 60/min, auth 8/10 min), limite de corpo, timeout de 30 s, semáforo de concorrência, erros 500 sem detalhes, 422 sem eco, CORS fechado, `TrustedHost` opcional, docs desligados, `/health` mínimo, ids limitados, curingas escapados, cache do mapa, ingest validado (lote, campos, URLs).
**Chaves e auditoria**: `TURIZ_API_KEYS` (escopos ingest < moderacao < admin), comparação em tempo constante, tabela `auditoria` (ator, rota, resultado, IP **pseudonimizado**, sem segredos).
**Contas** (`app/conta/*`): Argon2id, política de senha NIST, sessões de servidor (token só em hash, 30 d/7 d ociosa, teto de 10 dispositivos), cookie HttpOnly + SameSite + CSRF por HMAC + checagem de Origin, **MFA TOTP** (segredo cifrado, anti-replay, 8 códigos de recuperação em hash), **admin só com MFA**, bloqueio progressivo por conta e por IP, recuperação/troca de e-mail e senha **sem enumeração** (respostas e tempo equalizados), reautenticação para operações sensíveis, alerta de novo dispositivo, exportar/excluir (LGPD), favoritos isolados por dono (sem IDs de usuário em rota alguma).
**Uploads/notas/fraude** (bibliotecas prontas e testadas, ainda sem endpoint): `uploads.py` (formato real, bomba de descompressão, reencode sem EXIF/GPS, nome do servidor, sem path traversal, 0600, cota), `notas.py` (valida a chave, devolve só HMACs, **nunca guarda CNPJ**), `fraude.py` (sinaliza e retém, não bane).
**Banco**: migração `0003` aditiva (tabelas de contas/auditoria), `retencao.py` (auditoria 12 m, sessões 90 d, tokens 30 d), papéis de mínimo privilégio (`postgres-roles.sql`).
**Front**: escape/saneamento/URLs; sem handlers inline; **build de produção** (`build_producao.py`): `PROTO=false`, sem login de teste, sem exemplos, sem CDN, CSP por hash, com guardas (empresa preenchida + revisão jurídica); páginas legais (privacidade, termos, armazenamento, ingressos/reembolso, imagens, empresa); exportar/excluir dados; tela de segurança real (sessões, trocar senha, sair de todos); acessibilidade (foco preso nas folhas, nomes, contraste, `lang`).
**Repositório/CI**: Dependabot (pip + Actions), workflow *Segurança* (pytest, Bandit, pip-audit, Gitleaks no histórico completo, varredura de privacidade), CodeQL (Python + JS), backup + teste de restauração, monitor externo, vendor do front com hash.
**Dependências**: adicionadas `argon2-cffi`, `pyotp`, `cryptography`, `Pillow`; `pip-audit`: **nenhuma vulnerabilidade conhecida**.

## C. Pendências
| O que | Por quê / depende de | Custo |
|---|---|---|
| Hospedagem (API + Postgres + domínio) | Não existe | Provedor (decisão) |
| CDN/WAF/anti-DDoS, DNSSEC, TLS, firewall de origem | Depende da hospedagem (`infraestrutura.md`) | Cloudflare tem plano gratuito; WAF/bot management avançados são pagos |
| Backup do Postgres com PITR + cópia imutável fora do GitHub | Depende do provedor; defina `BACKUP_PASSPHRASE` e `BACKUP_S3_*` | Armazenamento (baixo) |
| Validação de XP/notas **no servidor** | Decisão de produto (regras de XP) + endpoint de experiência | Desenvolvimento |
| Provedor de e-mail (recuperação de senha) | Sem ele, o fluxo responde mas o e-mail não chega | SMTP/serviço transacional |
| Dependabot alerts/security updates, proteção da `main` (sem *force-push*/exclusão), *private vulnerability reporting* | Configurações do repositório (bloqueadas no ambiente de trabalho); **ative em Settings → Code security / Branches** | Grátis |
| 2FA na conta do GitHub, do registrador e do provedor | Só você | Grátis |
| Textos legais: **revisão jurídica**; preencher razão social, CNPJ **da empresa**, endereço, contato, encarregado, prazo de remoção | Só você/advogado (o build de produção recusa sem isso) | Honorários |
| Canal de segurança em `SECURITY.md` | Defina o e-mail | — |
| Contratos de operador e avaliação de transferência internacional | Depende do provedor | — |
| Teste de intrusão externo | Depende da infraestrutura real | Serviço pago |
| Fotos de terceiros | Autorização formal de uso (decisão sua, já anunciada) | — |

## D. Testes (executados em 22/11/2026)
| Teste | Resultado |
|---|---|
| `pytest tests`: **194 testes** (auth, contas, IDOR, CSRF, MFA, brute force, credential stuffing, rate limit, injeção/fuzz em todas as rotas GET, sessões forjadas/JWT *alg=none*, CORS, uploads maliciosos, notas, fraude, privacidade, migrações, retenção, restauração, monitor) | **194 aprovados** |
| Bandit (média/alta) / pip-audit | 0 / 0 vulnerabilidades |
| CI no GitHub: testes + Bandit + pip-audit + **Gitleaks (histórico completo)** + CodeQL (Python/JS) | **Todos verdes** (alertas do CodeQL só são legíveis na aba Security do repositório) |
| `scripts/verificar_privacidade.py` (CNPJ/CPF/e-mail em `data/`) | 0 ocorrências |
| **Restauração real** dos snapshots num banco novo | **OK**: 23.990 lugares e 71 eventos, `integrity_check` ok, 0 chaves estrangeiras quebradas, ~14 s |
| XSS dinâmico (payload em todos os campos externos, com e sem o saneador) | 0 execuções, 0 URLs `javascript:`, 0 injeções |
| E2E do front de produção + API real (CSP **enforçada**): cadastro, login, cookies, MFA de admin, exportar, segurança, bloqueio | **Tudo OK**, 0 violações de CSP |
| Acessibilidade (axe WCAG 2.1 A/AA, 13 telas × 2 temas × 2 tamanhos) + teclado | **0 violações**; foco preso nas folhas, Esc fecha |
| **Carga controlada** (1.500 req em ~10 s, 60 simultâneas, servidor local) | 1.470 recusadas com 429 + `Retry-After`, 0 erros 500/502/504, corpo de 500 KB recusado (413), servidor normal após a janela |
| Rollback de migração (`downgrade`) | Testado (`test_migracoes.py`) |
**Falhas encontradas durante os testes (e corrigidas):** erro 500 com ids enormes; 422 ecoando a entrada; limite de IP anulado por `--proxy-headers`; 5 pontos de XSS; foco que escapava das folhas; contraste do botão no escuro; `lang` ausente; cartões sem nome acessível coerente.
**Não executados** (dependem de infraestrutura/ações): teste de restauração do Postgres, DDoS volumétrico real, teste de intrusão externo, envio real de e-mail, SMTP.

## E. Segurança restante (riscos)
- **Sem hospedagem**, não há proteção de rede, DDoS volumétrico, TLS, DNS nem monitoramento ao vivo: **risco aberto** até existir.
- Limitador **em memória por processo**: com vários servidores o limite global precisa ser feito também na borda (CDN) ou em Redis.
- Bloqueio de conta por tentativas permite que um atacante **pause** a conta de alguém por até 15 min (troca de conveniência por proteção contra força bruta; mitigado pelo limite por IP e pela recuperação de senha).
- `style-src 'unsafe-inline'` na CSP do front (estilos em atributos): risco residual baixo de injeção de CSS.
- Fotos de terceiros em uso sem autorização formal (risco jurídico aceito, não técnico).
- Dados de OSM/Receita/sites são **não confiáveis por natureza**: o front os trata assim, mas qualquer novo campo exibido precisa de escape (há teste dinâmico para regressão).
- A auditoria cobre o que está no repositório e no protótipo; **não** cobre provedores ainda inexistentes.

## F. Infraestrutura (estado real)
Anti-DDoS: **não ativo** (configuração pronta em `infraestrutura.md`). Firewall/WAF: **não ativo**. Backups: workflow e teste de restauração **ativos**; cópia criptografada depende de `BACKUP_PASSPHRASE`; backup do Postgres **inexistente** (sem banco de produção). Monitoramento: workflow externo **ativo mas ocioso** até definir a variável `TURIZ_URL`; alertas por issue (e webhook opcional).

## Cruzamento com a lista "17 coisas" (captura enviada)
| # | Item | Situação |
|---|---|---|
| 1 Política de privacidade | Criada (rascunho para revisão) |
| 2 Termos de serviço | Criados (rascunho) |
| 3 Aviso de cookies | Aba "Armazenamento e cookies": só itens essenciais, **sem rastreadores**; aviso de transparência na 1ª abertura (produção) |
| 4 Política de reembolso | Aba "Ingressos": o TURIZ **não vende** ingressos; reembolso é do organizador |
| 5 Formulários na LGPD | Exportar/excluir/corrigir em Configurações; links de Termos/Privacidade no cadastro |
| 6 Só dados necessários | Mapa de dados em `dados-pessoais.md`; localização só no aparelho; nota fiscal só em hash; sem CNPJ |
| 7 Scripts de tracking | **Nenhum**; fontes e jsQR locais (sem Google Fonts/CDN no build de produção) |
| 8 Acessibilidade | axe 0 violações; foco e teclado testados |
| 9 Alt nas imagens | Fotos de lugar com `alt`; decorativas sem |
| 10 Contraste | Corrigido (AA) nos dois temas |
| 11 Navegação por teclado | Testada (Tab, Enter, Esc, foco preso e devolvido) |
| 12 Sem avaliações falsas | **Em produção os exemplos ficam desligados**; avaliações e ranking simulados não aparecem; cupons são os reais das empresas aprovadas |
| 13 Sem promessas falsas | Telas simuladas (segurança/2FA, recompensas, missões) removidas do build de produção |
| 14 Copyright das imagens | Crédito + link + canal de remoção; **autorização formal pendente (sua decisão)** |
| 15 Dados da empresa | Aba "Empresa"; o build **recusa** se razão social, CNPJ da empresa, endereço, contato e encarregado estiverem vazios |
| 16 Conformidade LGPD | Direitos implementados; **revisão jurídica e RIPD pendentes** |
| 17 Riscos jurídicos | Textos-base + checklist; **precisa de advogado** |
