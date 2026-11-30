#!/usr/bin/env python3
"""Botão "Salvar"/"Salvo" dos eventos: o nome acessível passa a ser o texto visível (critério WCAG 2.5.3).
O estado continua em aria-pressed. Idempotente. Uso: python3 patch_botao_salvar.py turiz.html"""
import sys

ANTIGO = 'aria-pressed="${on}" aria-label="${on?"Remover dos favoritos":"Salvar nos favoritos"}">'
NOVO = 'aria-pressed="${on}">'

if __name__ == "__main__":
    entrada = sys.argv[1]
    h = open(entrada, encoding="utf-8").read()
    if ANTIGO not in h:
        print("nada a fazer (já aplicado ou trecho mudou)")
        sys.exit(0)
    assert h.count(ANTIGO) == 1, h.count(ANTIGO)
    open(entrada, "w", encoding="utf-8").write(h.replace(ANTIGO, NOVO))
    print("ok:", entrada)
