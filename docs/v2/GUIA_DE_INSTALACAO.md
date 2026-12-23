# Guia de instalação (TURIZ V2)

Tudo roda de graça: Python, SQLite (ou Postgres) e GitHub Actions. Nenhuma chave paga é necessária.

## 1. Requisitos

- Python 3.11 ou mais novo (testado com 3.13)
- Node 18 ou mais novo, só para o teste de paridade da busca e para os testes de navegador
- Git

## 2. Backend

```bash
pip install -r requirements.txt
```

```bash
cp .env.example .env
```

```bash
alembic upgrade head
```

```bash
API_KEY=troque-isto uvicorn app.main:app --reload
```

Variáveis importantes, todas no `.env` e **nunca no repositório**:

| Variável | Para quê |
|---|---|
| `DATABASE_URL` | Postgres em produção (o padrão é SQLite) |
| `TURIZ_HMAC_KEY` | Hash do CNPJ do Empreendedor, que só serve para evitar duplicidade |
| `TURIZ_ENC_KEY` | Cifra dos documentos de verificação |
| `TURIZ_API_KEYS` | Chaves de API com escopo (exemplo: `moderacao`, para `/admin/*`) |
| `TURIZ_CORS_ORIGINS`, `TURIZ_ALLOWED_HOSTS` | Origens e hosts permitidos |
| `TURIZ_V2_DIR` | De onde a API lê os arquivos do V2 (o padrão é `build/v2`) |
| `TURIZ_LIM_SUGESTOES`, `TURIZ_LIM_AVALIACOES` | Limites por usuário, para evitar abuso sem bloquear quem usa de verdade |

## 3. Gerar o V2

```bash
python coletar_inteligencia.py
```

Lê `data/`, sem rede e sem IA, e grava `build/v2/` (os arquivos do app e da API) e `data/inteligencia/resumo.json`. Leva cerca de 1 minuto. Depois disso, os endpoints `/v2/*` respondem.

## 4. Montar o app estático (o mesmo do artefato "Turiz V2")

```bash
python frontend/build_v2.py --html <app/index.html do pacote visual> --extras <pasta mais/ do app atual> --v2 build/v2 --saida build/v2site
```

O build:

1. copia o app atual;
2. remove a demonstração (usuário fictício, nota de exemplo, recompensas, amigos e avaliações falsas);
3. coloca os 96 blocos por distrito e as fotos verificadas;
4. **para com erro** se encontrar CNPJ, CPF, chaves `cnpj`, `cpf` ou `razao_social`, ou links `lojalocal.com`.

Para ver o resultado:

```bash
python -m http.server 8000 --directory build/v2site
```

Abra `http://127.0.0.1:8000/`.

## 5. Testes

```bash
python -m pytest -q tests
```

São 614 testes. O teste de paridade da busca (`tests/inteligencia/test_paridade_js.py`) precisa do `node` e é pulado se ele não existir.

## 6. Painel

Abra `painel/index.html`. Ele lê os arquivos do GitHub (`data/`, `status/` e `control/`). A nova tela fica em **Sistema → TURIZ V2**.

Para testar com arquivos locais, passe `?base=<pasta>/`. Os nomes que o painel procura nessa pasta são:

- `inteligencia_resumo.json`
- `omnidata_fontes.json`
- `mapeamento.json`
