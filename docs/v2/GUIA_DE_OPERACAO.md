# Guia de operação (TURIZ V2)

## Rotina automática (GitHub Actions, sem custo)

| Workflow | O que faz |
|---|---|
| `receita.yml`, `coleta.yml` (OSM), `geo-scanner.yml`, `enderecos.yml` | Base de lugares |
| `omnidata.yml` | Fontes, fusões, histórico e qualidade |
| `revisao.yml` | Nota de confiança |
| `fotos.yml`, `imagens.yml` | Fotos e verificação |
| `cardapios.yml`, `eventos.yml` | Cardápios e eventos |
| **`inteligencia.yml`** (novo) | Roda `coletar_inteligencia.py` depois das coletas e versiona `data/inteligencia/resumo.json` |
| `exportar-front.yml` | Base do app antigo |

**Atenção:** as coletas não rodam desde 09/12/2026 (veja `AUDITORIA_DADOS.md`, item 6). Para voltar a atualizar:

1. Reconecte o GitHub ao Claude, se for usar o Claude para isso.
2. No GitHub, abra **Actions** e rode, na ordem: `receita`, `coleta`, `omnidata`, `revisao`, `fotos`, `inteligencia`.

## Central de fontes (8 estados)

Fica no painel em **Base → OMNIDATA → Central de fontes** e na API em `GET /admin/fontes` (chave com escopo `moderacao`).

| Estado | O que fazer |
|---|---|
| Funcionando | Nada |
| Parcial | Rodou com pouco resultado, ou está atrasada. Rode o workflow da fonte |
| Desativada | Foi desligada no painel. Ligue de novo se quiser |
| Aguardando credencial | Falta um secret no GitHub. A fonte diz qual |
| Aguardando autorização | Falta uma aprovação oficial do dono da fonte |
| Bloqueada | A fonte recusa acesso automatizado. **Não contorne.** Use a alternativa |
| Com falhas | Erros seguidos. Veja o histórico da fonte |
| Substituída por fonte alternativa | Fonte opcional (geralmente paga) sem chave. Outra fonte aberta cobre o mesmo dado |

Toda troca de estado fica no histórico da fonte. Ligar ou desligar uma fonte vale a partir da próxima execução.

## Fila de revisão

- **Sugestões e correções:** o app envia `POST /sugestoes` (tipos `restaurante`, `bar`, `evento`, `correcao` e `remocao_imagem`). A moderação lista com `GET /admin/sugestoes?status=pendente` e decide com `POST /admin/sugestoes/{id}/decisao`.
- **Pedido de remoção de foto:** tem prioridade. Rode:

  ```bash
  python coletar_fotos.py --descartar <id> --motivo "pedido de remoção"
  ```

  Isso tira a miniatura e registra a URL em `data/fotos/descartadas.json`, para o bot não baixá-la de novo. Depois rode `inteligencia` e atualize o app.
- **Duplicados:** no painel, em **OMNIDATA → Qualidade**, dá para aprovar, rejeitar ou **desfazer** uma fusão. A decisão humana vale mais que o cálculo e não é refeita pelo robô.

## Vocabulário da busca

Pratos, culinárias, experiências, sinônimos e zonas ficam em `data/inteligencia/vocabulario.json`. Para ensinar um sinônimo novo à busca:

1. Edite o arquivo.
2. Rode `python -m pytest -q tests/inteligencia`. O teste de paridade garante que o app e a API continuam iguais.
3. Rode `inteligencia`.

## Atualizar o artefato "Turiz V2"

1. Gere o V2 (`coletar_inteligencia.py`).
2. Monte com `frontend/build_v2.py` (veja o guia de instalação).
3. Republique o mesmo artefato.

O "Turiz 3" original não é tocado.

## O que nunca fazer

- Publicar dado de demonstração.
- Preencher horário, preço, telefone ou avaliação que nenhuma fonte deu.
- Colocar CNPJ ou CPF em qualquer arquivo versionado.
- Contornar bloqueio de site.
- Trocar uma fonte por outra sem deixar registro.
