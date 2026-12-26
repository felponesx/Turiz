"""Sondagem: o site da Prefeitura responde ao runner? Salva robots.txt e o HTML das páginas de programação."""
import json, os, urllib.request, urllib.robotparser

B = "https://prefeitura.sp.gov.br"
UA = "TurizEventosBot/1.0 (+https://github.com/felponesx/Turiz)"
P = ["/web/cultura/w/programa%C3%A7%C3%A3o-regional-do-m%C3%AAs-de-janeiro-2027",
     "/web/cultura/w/programa%C3%A7%C3%A3o-cultural-da-biblioteca-clarice-lispector-janeiro",
     "/web/cultura/w/programa%C3%A7%C3%A3o-cultural-da-biblioteca-ch%C3%A1cara-do-castelo-janeiro",
     "/web/cultura/w/r%C3%A9veillon-na-paulista-2027-traz-grande-variedade-musical-com-eletr%C3%B4nica-gospel-sertanejo-brega-pop-samba-pagode-e-mpb-no-mesmo-dia",
     "/web/cultura"]
OUT = os.path.join(os.path.dirname(__file__), "saida")


def ler(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60) as r:
        return r.status, r.read()


os.makedirs(OUT, exist_ok=True)
rel = {}
try:
    st, txt = ler(B + "/robots.txt")
    rel["robots"] = [st, txt.decode("utf-8", "replace")[:1000]]
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(txt.decode("utf-8", "replace").splitlines())
    for i, p in enumerate(P):
        if not all(rp.can_fetch(a, B + p) for a in (UA, "ClaudeBot")):
            rel[p] = "robots"
            continue
        try:
            s, c = ler(B + p)
            rel[p] = [s, len(c)]
            open(os.path.join(OUT, f"p{i}.html"), "wb").write(c[:1_500_000])
        except Exception as e:
            rel[p] = repr(e)
except Exception as e:
    rel["erro_robots"] = repr(e)
json.dump(rel, open(os.path.join(OUT, "relatorio.json"), "w"), ensure_ascii=False, indent=1)
print(rel)
