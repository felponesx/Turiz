"""Política do dono do projeto (politicas.yml, publicacao.so_com_foto_propria): lugar ou evento sem foto própria aprovada
não vai para o app. Foto ilustrativa não conta; foto "pendente" (sem revisão) também não."""
import gzip
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

RAIZ = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(RAIZ, "frontend"))
SCRIPT = os.path.join(RAIZ, "scripts", "atualizar_app_turiz.py")

BASE = {"tipo": "bar", "lat": -23.5, "lon": -46.6}
LUGARES = [{"id": 1, "fonte": "osm", "fonte_id": "node/1", "nome": "Bar Com Foto", **BASE},
           {"id": 2, "fonte": "osm", "fonte_id": "node/2", "nome": "Bar Foto Pendente", **BASE},
           {"id": 3, "fonte": "osm", "fonte_id": "node/3", "nome": "Bar Sem Foto", **BASE},
           {"id": 4, "fonte": "receita", "fonte_id": "a1", "nome": "Cantina Com Foto", **BASE, "extra": {"categoria": "empresa_com_nome"}}]


def img(i, fid, status, fonte="osm"):
    return {"id": i, "lugar_fonte": fonte, "lugar_fonte_id": fid, "url": f"https://x.com/{i}.jpg", "licenca": "CC BY 4.0",
            "autor": "A", "creditos_url": "", "status": status}


def dados(tmp_path, eventos=()):
    d = tmp_path / "data"
    (d / "fotos").mkdir(parents=True)
    (d / "lugares.json").write_text(json.dumps(LUGARES))
    (d / "imagens.json").write_text(json.dumps([img(1, "node/1", "aprovada"), img(2, "node/2", "pendente"), img(3, "node/1", "pendente"),
                                                img(4, "a1", "aprovada", "receita")]))
    (d / "redes_sociais.json").write_text(json.dumps([{"lugar_fonte": "osm", "lugar_fonte_id": f"node/{n}", "rede": "instagram",
                                                       "url": f"https://instagram.com/b{n}", "status": "confirmado"} for n in (1, 2, 3)]))
    (d / "cardapios.json").write_text("[]")
    agora = datetime.now(timezone.utc)
    evs = [{"id": n, "titulo": f"Show {n}", "status": "agendado", "inicio": (agora + timedelta(days=2)).isoformat(), "imagem_url": im}
           for n, im in eventos]
    with gzip.open(d / "eventos_v2.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"locais": [], "categorias": [], "fontes": [], "artistas": [], "eventos": evs}, f)
    return d


def bloco(html, ident):
    return json.loads(re.search(rf'id="{ident}">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))


def test_app_publica_so_lugar_com_foto_aprovada(tmp_path, monkeypatch, capsys):
    import build_api_all
    monkeypatch.setenv("TURIZ_SO_COM_FOTO", "1")
    d = dados(tmp_path)
    html = tmp_path / "t.html"
    html.write_text("<html><!--API-DATA--><!--/API-DATA--></html>")
    build_api_all.main(str(d), str(html))
    h = html.read_text()
    assert sorted(r[2] for r in bloco(h, "api-lugares")) == ["Bar Com Foto", "Cantina Com Foto"]
    imgs = bloco(h, "api-imagens")
    assert set(imgs) == {"api-1", "api-ra1"}
    assert [x[4] for x in imgs["api-1"]] == ["aprovada", "pendente"]        # a aprovada vai para a capa
    assert set(bloco(h, "api-redes")) == {"api-1"}                         # nada de quem ficou fora
    out = capsys.readouterr().out
    assert "so_com_foto_propria=1" in out and "lugares_sem_foto_fora_do_app=2" in out


def test_politica_desligada_publica_todos(tmp_path, monkeypatch):
    import build_api_all
    monkeypatch.setenv("TURIZ_SO_COM_FOTO", "0")
    d = dados(tmp_path)
    html = tmp_path / "t.html"
    html.write_text("<html><!--API-DATA--><!--/API-DATA--></html>")
    build_api_all.main(str(d), str(html))
    assert len(bloco(html.read_text(), "api-lugares")) == 4


def test_politica_vem_do_politicas_yml(monkeypatch):
    import build_api_all
    import yaml
    monkeypatch.delenv("TURIZ_SO_COM_FOTO", raising=False)
    cfg = yaml.safe_load(open(os.path.join(RAIZ, "politicas.yml"), encoding="utf-8"))
    assert cfg["publicacao"]["so_com_foto_propria"] is True
    assert build_api_all.so_com_foto() is True


def test_evento_sem_foto_fica_fora(tmp_path, monkeypatch, capsys):
    import build_api_eventos
    monkeypatch.setenv("TURIZ_SO_COM_FOTO", "1")
    d = dados(tmp_path, eventos=[(10, "https://x.com/capa.jpg"), (11, ""), (12, "")])
    from PIL import Image
    Image.new("RGB", (640, 480), (120, 60, 30)).save(d / "fotos" / "ev-12.jpg")    # miniatura local adaptada conta como foto
    html = tmp_path / "t.html"
    html.write_text("<html><!--API-DATA--><!--/API-DATA--></html>")
    build_api_eventos.main(str(d), str(html))
    assert sorted(e["i"] for e in bloco(html.read_text(), "api-eventos")["itens"]) == [10, 12]
    assert "eventos_sem_foto_fora_do_app=1" in capsys.readouterr().out


def test_prefeitura_liberada_sem_foto():
    import build_api_all
    cfg = build_api_all.fontes_sem_foto()
    assert cfg == {"prefeitura-sp"}


def test_extras_so_com_foto(tmp_path, monkeypatch):
    import build_api_extra
    d = dados(tmp_path)
    monkeypatch.setenv("TURIZ_SO_COM_FOTO", "1")
    assert build_api_extra.com_foto(str(d)) == {("osm", "node/1"), ("receita", "a1")}
    monkeypatch.setenv("TURIZ_SO_COM_FOTO", "0")
    assert build_api_extra.com_foto(str(d)) is None


def _pagina(n_lugares, n_com_imagem):
    b = lambda nome, ident, c: f'<!--{nome}--><script type="application/json" id="{ident}">{c}</script><!--/{nome}-->'
    lug = json.dumps([[f"x{i}", 1, f"L{i}", "", -23.5, -46.6, "", "", "", "", "", 0, 0] for i in range(n_lugares)])
    ims = json.dumps({f"api-x{i}": [["https://x.com/a.jpg", "", "", "", "aprovada"]] for i in range(n_com_imagem)})
    redes = json.dumps({f"api-x{i}": [["instagram", f"https://instagram.com/x{i}", "", "confirmado"]] for i in range(n_lugares)})   # todos com rede
    return ("<!doctype html><html><body>" + b("API-DATA", "api-lugares", lug) + b("API-IMAGENS", "api-imagens", ims)
            + b("API-REDES", "api-redes", redes) + b("API-CARDAPIOS", "api-cardapios", "{}") + b("API-FOTOS-EX", "api-fotos-ex", "{}")
            + b("API-EVENTOS", "api-eventos", '{"gerado":"","itens":[]}') + "</body></html>")


def rodar(tmp_path, pagina, env):
    tmp_path.mkdir(parents=True, exist_ok=True)
    a = tmp_path / "atual.html"
    a.write_text(pagina, encoding="utf-8")
    return subprocess.run([sys.executable, SCRIPT, str(a), str(tmp_path / "nova.html"), "--dados", str(dados(tmp_path))],
                          capture_output=True, text=True, env={**os.environ, **env})


def test_trava_aceita_a_queda_da_politica_mas_nao_perder_lugares_com_foto(tmp_path):
    # app com 100 lugares, 2 com foto: a política deixa 2 publicados -> é a queda esperada, publica
    r = rodar(tmp_path / "a", _pagina(100, 2), {"TURIZ_SO_COM_FOTO": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "lugares=2" in r.stdout
    # app que já tinha 10 lugares com foto e agora só 2 têm: metade das fotos sumiu, não publica
    r = rodar(tmp_path / "b", _pagina(10, 10), {"TURIZ_SO_COM_FOTO": "1"})
    assert r.returncode == 2 and "caiu de" in r.stdout
    # sem a política, cair de 100 para 4 lugares continua barrado
    r = rodar(tmp_path / "c", _pagina(100, 2), {"TURIZ_SO_COM_FOTO": "0"})
    assert r.returncode == 2 and "lugares caiu de 100" in r.stdout
