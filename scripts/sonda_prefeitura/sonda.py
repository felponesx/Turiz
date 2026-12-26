"""Sondagem única da agenda oficial da Prefeitura (SPCultura, Mapas Culturais). Só leitura, respeita robots.txt."""
import datetime as dt, json, os, urllib.parse, urllib.request, urllib.robotparser

BASE = "https://spcultura.prefeitura.sp.gov.br"
UA = "TurizBot/1.0 (+https://github.com/felponesx/turiz)"
OUT = os.path.join(os.path.dirname(__file__), "saida")


def ler(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
        return r.status, r.read()


os.makedirs(OUT, exist_ok=True)
rel = {}
try:
    st, txt = ler(BASE + "/robots.txt")
    txt = txt.decode("utf-8", "replace")
except urllib.error.HTTPError as e:
    st, txt = e.code, ""
except Exception as e:
    st, txt = None, ""
    rel["erro_robots"] = repr(e)
rel["robots_status"], rel["robots"] = st, txt[:3000]
rp = urllib.robotparser.RobotFileParser()
rp.parse(txt.splitlines())
hoje = dt.date.today()
q = {"@from": str(hoje), "@to": str(hoje + dt.timedelta(days=60)),
     "@select": "id,name,singleUrl,classificacaoEtaria,terms,occurrences.{startsOn,startsAt,endsAt,until,rule,price},occurrences.space.{name,endereco,location}",
     "@files": "(header,avatar.avatarBig):url", "@limit": "200"}
url = BASE + "/api/event/findByLocation?" + urllib.parse.urlencode(q)
# sem robots legível (erro diferente de 404) não se consulta nada
if st in (200, 404) and all(rp.can_fetch(a, url) for a in (UA, "ClaudeBot")):
    try:
        s, corpo = ler(url)
        rel["api_status"], rel["bytes"] = s, len(corpo)
        open(os.path.join(OUT, "eventos.json"), "wb").write(corpo[:4_000_000])
    except Exception as e:
        rel["erro_api"] = repr(e)
else:
    rel["api_status"] = "não consultada (robots)"
json.dump(rel, open(os.path.join(OUT, "relatorio.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps(rel, ensure_ascii=False)[:2000])
