# Mapeamento de itens

Cada bot é medido pelos **itens** que mapeia na base do Turiz. Exemplo, bot Redes sociais: Instagram 1,1% dos lugares; Facebook, X, TikTok e YouTube "ainda não coletados" (o bot só busca Instagram).
- **Cálculo:** `python coletar_mapeamento.py` lê `data/*` e grava `data/mapeamento.json` (workflow `mapeamento.yml`, diário 07:30 Brasília). Só lê; não coleta nada novo.
- **Item** = nome, quantos lugares (ou eventos, imagens, distritos) têm aquela informação, o total, a porcentagem e a abertura **por zona** da cidade. Itens que o bot ainda não busca aparecem como "ainda não coletado", nunca como 0%.
- **Base** = média de 9 itens-chave de cada lugar (rua, telefone, site, horário, imagem, cardápio, Instagram, culinária, coordenada precisa). É o número "da base mapeada" na tela Início.
- **No painel:** dentro da conversa de cada bot (aba Bots), a seção "Itens mapeados" mostra cada item com barra e porcentagem; tocar abre por zona. A aba Base reúne todos.
- **Para acrescentar um item:** uma linha em `mapeamento/itens.py` (`itens_por_bot`). Um teste garante que todo bot do registro tem itens.
