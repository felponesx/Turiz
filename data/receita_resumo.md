# Resumo da coleta Receita + IBGE

Gerado em 2026-12-07 14:23 (UTC), pasta da Receita **2026-11**.

- Estabelecimentos candidatos (bar/restaurante/lanchonete ativos em São Paulo, com nome fantasia): 51318
- MEIs e empresários individuais excluídos (privacidade). Excluídos: 8570
- Sem coordenada (descartados): 2382
- Descartados pela trava de privacidade (nome/endereço com '@', documento etc.): 12
- Coordenada exata (CEP + número): 28571
- Coordenada aproximada (centro do CEP): 11795
- **Registros gravados: 39903**

- Incremental: 20737 novos, 17 atualizados, 19149 inalterados, 0 ausentes da base ativa (mantidos e marcados, nunca apagados); encerrados na Receita: 0
- Vindos de CNAE secundário: 14662

Não são gravados: CNPJ, razão social, telefone, e-mail, sócios. A trava de privacidade passou.

## Universo oficial e por que cada parte fica fora (só contagens)

Ativos em São Paulo com CNAE principal 5611 (restaurantes, lanchonetes e bares): **80010**

- Sem nome fantasia: 55315 (MEI ou empresário individual: 40189; empresas: 15126)
  - empresas sem nome com comércio de comida descrito pelo IBGE (CNEFE 2022) no mesmo endereço: 4070
- Com nome fantasia: 24695 (MEI ou empresário individual, fora por privacidade: 3899)
  - MEI/individual em endereço sem nenhum domicílio no CNEFE 2022 (só comercial): 1515; com domicílio no endereço: 1243; endereço não achado no CNEFE: 1141

Os itens "potencial" são só medição: nenhum desses estabelecimentos entra na base sem decisão do responsável (LGPD).

> Execução só de medição (gravar_dados=false): data/lugares_receita.json.gz não foi alterado.
