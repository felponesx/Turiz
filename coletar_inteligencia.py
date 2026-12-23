#!/usr/bin/env python3
"""Bot de Inteligência do TURIZ V2: gastronomia, experiências, pratos, preços, ambiente, verificação de imagens, roteiros,
ranking de conhecimento e recomendação (9 bots do catálogo num só executor, sem duplicar coleta). Só lê data/; não usa rede nem IA paga.
Grava os arquivos do app/API em build/v2 (ou TURIZ_V2_DIR) e um resumo versionado em data/inteligencia/resumo.json.
Ex.: python coletar_inteligencia.py"""
import json
import os
from pathlib import Path

from bots.status import bot
from inteligencia import exportar

DADOS = Path(os.environ.get("TURIZ_DADOS", "data"))
SAIDA = Path(os.environ.get("TURIZ_V2_DIR", "build/v2"))


def main():
    with bot("inteligencia") as rep:
        rep.progresso(0, 1, atual="Montando perfis, busca, roteiros e verificação de imagens")
        r = exportar.construir(DADOS, SAIDA)
        (DADOS / "inteligencia").mkdir(parents=True, exist_ok=True)
        tmp = DADOS / "inteligencia" / "resumo.json.tmp"
        tmp.write_text(json.dumps(r, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, DADOS / "inteligencia" / "resumo.json")
        rep.progresso(1, 1)
        rep.definir(publicados=r["publicados"], com_especialidade=r["com_especialidade"], com_prato=r["com_prato"], com_experiencia=r["com_experiencia"],
                    com_preco=r["com_preco"], fotos=r["com_foto"], roteiros=r["roteiros"])
        for motivo, n in r["excluidos"].items():
            rep.item(f"fora do V2: {motivo} ({n})")
        print(f"V2: {r['publicados']} lugares publicados de {r['base_total']}; {r['com_especialidade']} com especialidade, {r['com_prato']} com prato, "
              f"{r['com_experiencia']} com experiência, {r['com_preco']} com faixa de preço, {r['com_foto']} com foto verificada; {r['roteiros']} roteiros")


if __name__ == "__main__":
    main()
