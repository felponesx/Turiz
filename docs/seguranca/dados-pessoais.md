# Mapa de dados pessoais e LGPD

Princípios: **minimização** (só o necessário), **pseudonimização** (IP e notas viram HMAC com segredo), **retenção curta**
(`app/seguranca/retencao.py`), **direitos do titular automatizados** (Central de privacidade no app).
Atualizado em 06/12/2026. Este documento descreve o funcionamento real do código; **não é parecer jurídico** e não atesta conformidade.

| Dado | Finalidade | Base legal (proposta, a validar) | Onde | Proteção | Retenção |
|---|---|---|---|---|---|
| E-mail | Identificar a conta, recuperar senha, avisos de segurança | Execução de contrato | `usuarios.email_norm` | Acesso só pela API; nunca em logs; respostas não revelam se um e-mail existe | Até excluir a conta |
| Nome | Exibir no app | Contrato | `usuarios.nome` | — | Até excluir a conta |
| Senha | Autenticar | Contrato | `usuarios.senha_hash` | **Argon2id**; nunca em texto, log ou exportação | Até excluir a conta |
| TOTP (MFA) | 2ª etapa | Segurança | `usuarios.mfa_segredo` | **Cifrado (Fernet)**; códigos de recuperação só em hash | Até desativar/excluir |
| Sessão (dispositivo, IP pseudonimizado) | Manter login, detectar acesso suspeito | Legítimo interesse/segurança | `sessoes` | Token só em hash SHA-256; IP só em HMAC truncado | 30 d (7 d ociosa); apagada 90 d após expirar |
| Favoritos | Personalização, lembretes de eventos salvos | Contrato | `favoritos_usuario` | Dono vem da sessão (sem IDOR) | Até excluir a conta |
| Notificações | Avisos de segurança, conta, favoritos, XP, empresa | Contrato / segurança | `notificacoes` | Só o dono lê (outra pessoa recebe 404); sem dados de terceiros no texto | Apagadas: 90 d; lidas: 180 d; qualquer uma: 365 d |
| Preferências de aviso | Escolher o que receber e por onde | Contrato | `notificacao_preferencias` | Avisos de segurança não podem ser desligados (app + e-mail) | Até excluir a conta |
| Inscrição de avisos no aparelho (push) | Entregar avisos fora do app (opcional) | Consentimento (permissão do navegador) | `push_inscricoes` | Endpoint e chaves **cifrados (Fernet)**; só hosts de push conhecidos (anti-SSRF); máx. 5 por pessoa | Apagada ao desligar, se o serviço disser que expirou (404/410), após 10 falhas ou 180 d parada |
| Consentimento de cookies | Prova da escolha (LGPD art. 8º §2º) | Obrigação legal / legítimo interesse | `consentimentos` | Sem IP e sem navegador; identificador aleatório | Ligado à conta: até excluir (desvinculado na exclusão); anônimo: 2 anos |
| Pedidos ao encarregado | Atender direitos do titular | Obrigação legal | `solicitacoes_titular` | Só o dono e a equipe de moderação; resposta auditada | Até excluir a conta |
| Experiências de XP (nota fiscal) | Validar a experiência e somar XP | Contrato | `experiencias_xp` | Só HMAC da nota e do emitente, UF e mês; **nunca a chave, a imagem, o valor ou o CNPJ**; IP em HMAC | Até excluir a conta; HMAC do IP apagado após 365 d |
| Trilha de auditoria | Prevenção a fraudes, segurança | Legítimo interesse | `auditoria` | Sem segredos, sem IP puro; ator = `usuario:<id>`; **cada linha assinada (HMAC)** para detectar adulteração | 12 meses |
| Tokens de recuperação/verificação | Fluxos de e-mail | Contrato | `tokens_conta` | Só hash; expiram em 1–48 h; uso único | Apagados 30 d após uso/expiração |
| Medição anônima (perfis de lugares) | Números agregados para estabelecimentos | **Consentimento** (categoria "Análise") | eventos analíticos | Código aleatório diário no aparelho; sem conta, sem IP; respeita DNT/GPC | Ver `docs/empreendedor.md` |
| **Localização do aparelho** | — | — | **Não usamos** | O app não pede GPS; distâncias partem de um ponto fixo (Praça da Sé) | — |
| **Câmera** | — | — | **Não pedimos** | A pessoa escolhe uma foto da nota; o QR é lido no aparelho; a imagem não sai do aparelho | — |
| Dados públicos coletados (lugares/eventos) | Guia | Interesse legítimo / dados públicos | `data/`, banco | Sem CNPJ, CPF, e-mail ou telefone pessoal (varredura a cada push) | Atualizados nas coletas |

Cookies e armazenamento no navegador: inventário completo em [`docs/privacidade/cookies.md`](../privacidade/cookies.md).

## Direitos do titular (art. 18) — como são atendidos
- **Acesso/portabilidade**: `GET /conta/exportar` (JSON; exige senha recente). *Central de privacidade → Exportar meus dados*. Inclui conta,
  favoritos, sessões, notificações, preferências de aviso, aparelhos com push, consentimentos, pedidos de privacidade, experiências de XP,
  empresas de que participa e cupons resgatados. Nunca inclui hash de senha, segredo de MFA ou HMAC da nota.
- **Correção**: nome (`PATCH /conta/eu`), e-mail (`POST /conta/email` + código no novo endereço; aviso ao endereço antigo), senha.
- **Eliminação**: `DELETE /conta` (exige senha) apaga conta, sessões, tokens, favoritos, notificações, preferências, push, pedidos e XP; desvincula
  consentimentos. Se a pessoa for a **única dona** de uma empresa ativa, a exclusão é recusada (409) até transferir ou excluir a empresa — para não
  deixar uma empresa sem responsável. Se restarem referências obrigatórias, a linha do usuário é **anonimizada** em vez de apagada.
- **Revogar consentimento**: Configurações → Cookies e armazenamento (apaga as chaves da categoria na hora); push: Preferências de aviso ou
  configurações do navegador.
- **Oposição, informação sobre compartilhamento, revisão de decisão automatizada e outros**: `POST /privacidade/solicitacoes`
  (*Central de privacidade → Abrir um pedido*); prazo exibido de 15 dias; a equipe responde em `PATCH /privacidade/admin/solicitacoes/{id}`
  (chave com escopo `moderacao`; recusa exige motivo); a pessoa recebe notificação.
- **Decisão automatizada**: a avaliação antifraude de XP só **segura** a experiência para revisão humana; nenhuma recusa é automática.

## Notas fiscais — política de retenção
O app lê o QR **no aparelho** e envia só o texto do QR. `app/seguranca/notas.py` valida o dígito verificador e devolve dois HMACs (nota e
emitente), UF e mês — **a chave de acesso, a imagem, o PDF, o valor e o CNPJ não são armazenados**. A mesma nota não vale duas vezes
(índice único no HMAC). O XP fica **pendente** até validação por uma pessoa da equipe (não há integração com a SEFAZ).

## Pendências de privacidade
1. Preencher no build: razão social, CNPJ **da empresa TURIZ**, endereço, contato, encarregado e prazo de remoção (o build de produção recusa se faltar).
2. **Revisão jurídica** dos textos (o build exige `--juridico-revisado`). Os textos são pontos de partida, não parecer jurídico.
3. Agendar `python -m app.seguranca.retencao` (diário), `python -m app.notificacoes.agendador` (de hora em hora) e
   `python -m app.seguranca.alertas` (a cada 10–15 min) no ambiente de produção.
4. Contratos de operador (hospedagem, e-mail, serviços de push do navegador) e avaliação de transferência internacional.
5. Relatório de impacto (RIPD) se o tratamento de notas fiscais ou a medição crescerem.
