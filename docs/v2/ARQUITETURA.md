# Arquitetura do TURIZ V2

O V2 **não recriou o sistema**. Ele acrescenta uma camada de inteligência sobre a base que já existe e reaproveita os mesmos bots, o mesmo banco, a mesma API, o mesmo painel e o mesmo carregador do app.

```
 Fontes abertas (Receita, OSM, IBGE, sites oficiais, Wikidata/Commons, eventos)
        │  coletores existentes: coletar_*.py  (GitHub Actions, sem custo)
        ▼
 data/  ── base consolidada · OMNIDATA (fontes, fusões, histórico) · Revisor (confiança) · fotos · cardápios · eventos
        │
        │  coletar_inteligencia.py  (bot "inteligencia": sem rede, sem IA paga, só lê data/)
        ▼
 inteligencia/  vocab · perfil (estado por campo) · busca · territorial (roteiros, ranking, recomendação) · imagens · formato · exportar
        │
        ├──► build/v2/ ……… arquivos do app (índice por distrito, detalhe, vocabulário, roteiros, território, fotos verificadas)
        │       └─ frontend/build_v2.py ──► pacote estático (artefato "Turiz V2")
        ├──► app/v2_api.py  /v2/* e /admin/fontes  (FastAPI, mesmo app/main.py)
        └──► data/inteligencia/resumo.json ──► painel (tela "TURIZ V2")
```

## Peças novas

| Peça | Papel |
|---|---|
| `inteligencia/vocab.py` + `data/inteligencia/vocabulario.json` | Vocabulário único de culinárias, pratos, experiências, tipos, sinônimos e zonas. É o mesmo arquivo para o backend e o app |
| `inteligencia/perfil.py` | Monta o perfil de cada lugar. Cada campo tem um estado (`confirmado`, `verificado`, `observado`, `declarado`, `inferido`, `desatualizado`, `em_conflito`, `aguardando_revisao`) e uma fonte. Também explica a confiança fator a fator |
| `inteligencia/busca.py` | Busca por intenção: reconhece prato, culinária, experiência, tipo, distrito e zona; aceita erros de digitação (Damerau-Levenshtein com limite); combina filtros; devolve o motivo de cada resultado |
| `inteligencia/territorial.py` | Distrito oficial (96) contra bairro declarado, roteiros a pé, ranking e recomendação com diversidade |
| `inteligencia/imagens.py` | Estados da foto: `verificada`, `com_ressalva`, `pendente`, `rejeitada` |
| `inteligencia/formato.py` | Formato compacto do detalhe, para não pesar no celular |
| `inteligencia/exportar.py` | Gera `build/v2` e o resumo |
| `frontend/v2/turiz_v2.js` + `.css` | Camada do app: busca (porte fiel da busca em Python), carregamento por distrito, seções da Home, região, roteiro, "o que o TURIZ sabe" e estados de evento |
| `frontend/build_v2.py` | Monta o pacote estático a partir do app atual, aplica as correções (demonstração, CNPJ) e roda a checagem de privacidade |
| `app/v2_api.py` | Endpoints `/v2/manifest`, `/v2/busca`, `/v2/lugares/{id}`, `/v2/recomendacoes`, `/v2/roteiros`, `/v2/territorio`, `/v2/eventos`, `POST /v2/avaliacoes` e `/admin/fontes` |

## Reaproveitamento (regra 12: sem sistemas paralelos)

- **Central de fontes:** amplia o registro do OMNIDATA (`omnidata/fontes.py`) com os 8 estados. Não há um segundo registro.
- **Fila de revisão:** amplia `/sugestoes` do OMNIDATA com o tipo `remocao_imagem` e o campo `lugar_ref`.
- **Avaliações:** usam os modelos que já existiam (`Avaliacao`, `ExperienciaXP`). Só quem tem nota fiscal validada naquele lugar pode avaliar.
- **Fotos rejeitadas:** vão para `data/fotos/descartadas.json`, o mesmo arquivo do bot de fotos.
- **App:** o V2 usa o carregador `mais/` que o app já tinha. Só passou a preenchê-lo, com 96 blocos por distrito.
- **Bots:** um executor (`inteligencia`) cobre 9 bots do catálogo que estavam planejados (gastronomia, experiências, verificação de imagens, preços, pratos, ambiente, roteiros, ranking e recomendação). Eles compartilham o mesmo perfil, então não há coleta duplicada.

## Os 37 bots e os 5 motores

`bots/catalogo.yml` descreve os 37 bots lógicos em 6 camadas (captação, inteligência, qualidade, enriquecimento, territorial e distribuição) e os 5 motores (reconhecimento, extração, geolocalização, validação e aprendizado). `bots/registry.py` tem os 24 executores reais. Um executor pode cobrir vários bots lógicos.

Estado depois do V2: **14 existentes, 22 parciais, 1 bloqueado (MEI), 0 planejados.** Antes havia 9 planejados sem executor.

## Carregamento progressivo (celular)

O app não baixa a cidade inteira:

1. Na abertura, baixa o manifesto (cerca de 20 KB) e o vocabulário. Os blocos vêm do distrito do usuário e dos vizinhos (até 6 km, ou os 6 mais próximos).
2. Numa busca que cita um distrito ou uma zona, baixa só esses blocos.
3. "Buscar na cidade toda" é um botão, que mostra o tamanho antes de baixar.
4. O detalhe de um lugar (`v2/detalhe/d-N.json`) só é baixado quando a página do lugar abre.

Os números da Home (pratos, regiões) vêm das contagens da cidade toda, que estão no manifesto. Por isso não dependem do que já foi carregado.

## IA

Nenhuma operação básica usa IA. Busca, classificação, confiança, recomendação e roteiros são determinísticos e rodam de graça. As fontes `ia_claude` e `ia_openai` são **opcionais**: sem chave, ficam como "Substituída por fonte alternativa" (`ia_regras`).
