# Segurança, privacidade e custos

## Rede (`omnidata/rede.py`)

- Só `https://` ou `http://` na porta 80; nada de usuário/senha na URL, outras portas ou esquemas (`ftp:`, `file:`…).
- **SSRF**: o host é resolvido e todos os IPs precisam ser públicos (sem rede privada, loopback, link-local, multicast, reservado,
  IPv6 mapeado para IPv4 interno). A checagem se repete a **cada redirecionamento**, no máximo 3.
- **robots.txt** respeitado (RFC 9309): 4xx = liberado; 5xx ou falha de rede = não visitar. Vale para o User-Agent do Turiz e para `*`.
- Limite de tamanho (3 MB por resposta, robots 500 kB), tempo (20 s) e intervalo mínimo por host (1,5 s). User-Agent identificado com link do projeto.
- Lista de domínios por fonte: um feed só pode ser lido no próprio domínio; APIs oficiais só nos domínios delas (`googleapis.com`,
  `graph.facebook.com`).

## Conteúdo de fontes é dado, nunca instrução

- XML lido com `defusedxml` (sem entidades externas, sem "billion laughs").
- HTML nunca é executado nem inserido no painel: o painel usa só `textContent` (há teste que proíbe `innerHTML`).
- Para a IA, o texto da fonte vai entre delimitadores com aviso explícito de que é dado não confiável; a resposta precisa passar no
  JSON Schema da tarefa (`omnidata/ia/esquemas.py`), senão é descartada e a classificação cai para as regras locais.
- Do conteúdo editorial guardamos só título, link, veículo, data e um trecho de até 200 caracteres ao redor da menção (direito autoral).

## Fusões e correções

- Só correspondências com score ≥ 0,90 (nível "confirmada") são fundidas automaticamente. Endereço divergente ou número de unidade
  diferente no nome ("Loja 2", "II") limitam o score a 0,3: filiais não são fundidas.
- Toda fusão e correção pode ser desfeita; as decisões ficam em `control/decisoes.json` (branch `bot-control`) com data.
- Um valor **confirmado** nunca é substituído por um de menor confiança; divergência vira conflito para revisão.
- Os comandos do painel são validados no Núcleo (`core/comandos.py`): tipos permitidos, formato da referência, campos corrigíveis,
  tamanho, e recusa de e-mail/CPF/CNPJ no valor ou na nota.

## LGPD e repositório público

- Nunca gravamos CNPJ, CPF, razão social, sócios ou e-mails. O id de registros da Receita é derivado de CEP + número + nome.
- Indicações de usuários: sem cadastro; o texto é recusado se contiver e-mail, telefone ou CPF; campo-isca (honeypot) contra robôs;
  limite por IP (5/h) e global (300/h); IP não é gravado em claro. Ficam pendentes até um admin decidir.
- Redes sociais: só perfis comerciais/publicações públicas pelas APIs oficiais; nenhum dado de pessoa física é coletado.
- O workflow `seguranca.yml` roda um verificador de privacidade (padrões de CNPJ/CPF/e-mail nos dados publicados) a cada push.
  Ele varre `data/` e todas as subpastas, inclusive `data/omnidata/` (`.json`, `.json.gz` e `.jsonl`). Ids internos no formato
  `fonte:hash` (16 caracteres hexadecimais) são ignorados, porque um hash pode conter 14 dígitos seguidos sem ser CNPJ.

## Credenciais

- Só em segredos do GitHub Actions; o código verifica apenas **se a variável existe**. O painel e os arquivos mostram o nome da
  credencial que falta, nunca valores. Há teste que garante que o workflow só referencia `${{ secrets.* }}`.
- `gitleaks` roda a cada push (histórico inteiro). A única exceção documentada em `.gitleaks.toml` são URLs públicas de download de
  imagens do Firebase Storage (o token nelas é de leitura pública da imagem, não uma credencial).

## Custos

- Provedor de IA padrão: `regras` (local, sem custo). Claude ou OpenAI-compatível só são usados se a chave existir **e**
  `TURIZ_IA_PROVEDOR` apontar para eles; teto de 40 chamadas pagas por execução; esforço baixo no Claude.
- YouTube: no máximo 8 buscas por execução (800 de 10.000 unidades gratuitas/dia). Instagram: no máximo 25 perfis por execução.
- Google Places é pago e fica fora de uso automático sem autorização explícita.
- Nenhum serviço pago é contratado pelo sistema.

## Análise estática e dependências

`seguranca.yml`: pytest, bandit (média/alta severidade), pip-audit, gitleaks e verificador de privacidade. CodeQL roda à parte.
