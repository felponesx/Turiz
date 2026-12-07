# Banco de dados

O Turiz guarda os dados oficiais em arquivos versionados no git (`data/`), e o banco (SQLAlchemy + Alembic, SQLite por padrão)
é reconstruído a partir deles na subida da API (`app/restaurar.py`). O OMNIDATA segue o mesmo modelo: os arquivos de
`data/omnidata/` são a fonte da verdade e `omnidata/banco.py` os carrega no banco.

## Migração `migracoes/versions/0004_omnidata.py`

Só **acrescenta** tabelas e um índice (`lugares(lat, lon)`, para busca por proximidade); nenhuma tabela ou dado existente é alterado.
`downgrade()` remove apenas o que a migração criou.

| Tabela | Conteúdo |
|---|---|
| `fontes` | registro de fontes com status calculado, motivo e confiabilidade |
| `fonte_execucoes` | histórico de execuções por fonte (início, fim, status, encontrados, novos, atualizados, rejeitados, erros) |
| `execucoes_bots` | execuções publicadas pelos bots (`bot-status`) |
| `observacoes` | proveniência por campo: valor, fonte, método, URL, data, confiabilidade, status |
| `relacoes_entidades` | pares avaliados na resolução de entidades: score, nível, sinais, motivo, decisão |
| `historico_mudancas` | mudanças detectadas entre execuções |
| `verificacoes` | verificações de sites oficiais |
| `mencoes_editoriais` | menções na imprensa (título, link, veículo, data, trecho curto) |
| `noticias` | notícias classificadas |
| `referencias_sociais` | perfis e vídeos de APIs oficiais e links publicados pelos lugares |
| `qualidade_lugares` | score 0–100 e dimensões por estabelecimento |
| `insights` | insights com evidência |
| `alertas` | alertas com ciclo de vida |
| `jobs_descoberta` | tarefas de descoberta (busca por proximidade/grade) |
| `pratos` | itens de cardápio extraídos de JSON-LD |
| `sugestoes_usuarios` | indicações de usuários (pendente/aprovada/rejeitada), com hash do IP, nunca o IP |

## Carga

`omnidata.banco.carregar(db, dados)` é **idempotente**: apaga e recarrega as tabelas derivadas dos arquivos a cada subida.
`sugestoes_usuarios` **não** é apagada pela carga, porque é o único dado que nasce na própria API.

A carga roda automaticamente em `app.restaurar.restaurar()` (subida da API) quando existe `data/omnidata/`. Manualmente:

```bash
alembic upgrade head
python -c "from app.restaurar import restaurar; print(restaurar('data'))"
```

A API expõe os painéis carregados em `GET /omnidata/{painel}` (escopo moderação) e as indicações em `/sugestoes` e `/admin/sugestoes`.
