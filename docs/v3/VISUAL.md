# TURIZ V3: camada visual

O V3 tem os mesmos dados, a mesma busca e as mesmas regras do TURIZ V2. O que muda é a estrutura das telas **Início**, **Explorar** e **Lugar**, no padrão de apps de guia e reserva. O app publicado (Turiz 3) e o pacote V2 não são alterados.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `frontend/v3/turiz_v3.js` | Novas telas `V.home`, `V.explore` e `V.place`. Se uma delas falhar, a tela do V2 aparece no lugar. |
| `frontend/v3/turiz_v3.css` | Estilo da V3, com os mesmos tokens do tema claro e escuro e a fonte Inter. |
| `frontend/v3/icones.svg` | 27 ícones próprios (pratos, serviços e site), no traço do sprite do app. |
| `frontend/build_v3.py` | Copia o pacote V2, injeta os três arquivos e troca o nome para "Turiz V3". Faz a mesma checagem de CNPJ/CPF do V2. |
| `tests/test_build_v3.py` | Testes da montagem, dos ícones e das regras de honestidade. |

```bash
python frontend/build_v2.py --html <index.html do Turiz 3> --extras <pasta mais/> --saida build/turiz-v2-app
python frontend/build_v3.py --v2 build/turiz-v2-app --saida build/turiz-v3-app
```

## Estrutura das telas

### Início

1. Cabeçalho com o local: posição simulada, bairro escolhido ou GPS. Tocar abre a folha "Onde você está?".
2. Busca em pílula e trilho de categorias.
3. "Em destaque perto de você": só lugares com foto conferida e crédito.
4. "O que você quer comer?": pratos com ícone.
5. "Para você": aparece só quando há favoritos ou preferências.
6. "Perto de você" em lista e "Próximos eventos": só eventos confirmados ou anunciados que ainda não acabaram.
7. Regiões, com a contagem de lugares publicados por zona.
8. Roteiros a pé, "Os mais badalados" e um rodapé com as fontes.

### Explorar

- Busca e botão "Filtros" fixos no topo, com filtros rápidos logo abaixo.
- Linha "Mostrando resultados para…" quando a busca corrige um erro de digitação.
- Lista compacta com miniatura e o motivo de cada resultado.
- Mapa: alterna com a lista no celular e fica sempre ao lado no computador.

### Lugar

- Foto em destaque. Sem foto, uma faixa colorida com o ícone do tipo de lugar.
- Abaixo do nome, ações rápidas: Rota, Ligar, Site, Salvar e Compartilhar.
- Abas sublinhadas.
- "Destaques" lista cozinha, pratos e experiências; o que foi deduzido pelo nome aparece como **provável**.
- Horário em português ("Seg a Sex 11:30–15:00") e endereço com mapa.
- O painel "Sobre estas informações" fica recolhido e mostra fonte, data e confiabilidade.
- Barra fixa com "Rota" e "Registrar experiência".

## Regras mantidas

- Nota, preço, horário e foto só aparecem quando vieram de uma fonte.
- Lugar sem foto ganha uma miniatura com ícone, nunca uma foto genérica.
- Os cartões só mostram a cozinha quando ela não foi deduzida pelo nome (regra 18: não misturar confirmado, observado e inferido). A deduzida aparece só nos Destaques, marcada como "provável".
- Os motivos da busca trocam "(inferido)" por "(provável)".
- A distância parte da Praça da Sé (posição simulada) ou do ponto que a pessoa escolheu, e a tela diz qual dos dois está em uso.
- Logotipos claros, que sumiriam no selo branco, ganham fundo escuro. A cor é medida no próprio aparelho.
