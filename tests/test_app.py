import threading
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
import yaml
from fastapi.testclient import TestClient

from vnz_edits import config
from vnz_edits.app import CABECALHO, criar_app
from vnz_edits.config import FUSO
from vnz_edits.edits import PostRede
from vnz_edits.motor import Motor
from vnz_edits.simulacao import BufferFalso
from vnz_edits.texto import Texto

BASE = "http://127.0.0.1:8766"


class Relogio:
    def __init__(self):
        self.agora = datetime(2026, 12, 21, 15, 0, tzinfo=FUSO)

    def __call__(self):
        return self.agora


@pytest.fixture
def amb(tmp_path):
    arq = tmp_path / "config.yaml"
    arq.write_text(yaml.safe_dump({"pasta_prontos": str(tmp_path / "Prontos")}), encoding="utf-8")
    rel = Relogio()
    buf = BufferFalso(relogio=rel)
    motor = Motor(lambda: config.ler(arq), buf, relogio=rel,
                  escritor=lambda t, c: Texto("legenda boa", ["#a", "#b", "#c", "#d"], "claude"))
    app = criar_app(motor, iniciar_laco=False, arq_config=arq)
    cli = TestClient(app, base_url=BASE, headers={CABECALHO: "1"})
    return SimpleNamespace(cli=cli, app=app, motor=motor, rel=rel, buf=buf, arq=arq)


def _enviar(amb, titulo="Resenha 011", nome="x.mp4", dados=b"v"):
    return amb.cli.post("/api/edits", files={"arquivo": (nome, dados, "video/mp4")}, data={"titulo": titulo})


def _agendado(amb):
    e = _enviar(amb).json()
    amb.motor.ciclo()
    amb.rel.agora += timedelta(minutes=31)
    amb.motor.ciclo()
    return e["id"]


def test_pagina_inicial(amb):
    r = amb.cli.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]


def test_enviar_edit(amb):
    r = _enviar(amb)
    assert r.status_code == 200 and r.json()["titulo"] == "Resenha 011"
    [e] = amb.cli.get("/api/edits").json()
    assert e["titulo"] == "Resenha 011" and e["situacao"]["codigo"] == "escrevendo"
    assert e["video_url"] == "/midia/Resenha%20011"
    assert e["redes"]["instagram"]["status"] == e["redes"]["youtube"]["status"] == "pendente"


def test_lista_mais_novo_primeiro(amb):
    _enviar(amb, "A")
    amb.rel.agora += timedelta(minutes=1)
    _enviar(amb, "B")
    assert [e["titulo"] for e in amb.cli.get("/api/edits").json()] == ["B", "A"]


def test_enviar_nao_mp4_recusa(amb):
    r = _enviar(amb, nome="x.mov")
    assert r.status_code == 400 and r.json() == {"detail": "Envie um vídeo .mp4."}


def test_titulo_vazio_usa_nome_do_arquivo(amb):
    assert _enviar(amb, titulo="  ", nome="Coringa no Japão.MP4").json()["titulo"] == "Coringa no Japão"


def test_mesmo_titulo_ja_publicado_409(amb):
    id = _enviar(amb).json()["id"]
    e = amb.motor.pasta.carregar(id)
    e.redes["instagram"] = PostRede(status="publicado")
    amb.motor.pasta.salvar(e)
    r = _enviar(amb, dados=b"v2")
    assert r.status_code == 409 and "já foi publicado" in r.json()["detail"]


def test_midia_serve_o_video(amb):
    id = _enviar(amb, dados=b"bytes do video").json()["id"]
    assert amb.cli.get(f"/midia/{id}").content == b"bytes do video"
    assert amb.cli.get("/midia/nada").status_code == 404
    assert amb.cli.get("/midia/..%5Cconfig").status_code == 404


def test_acoes_do_edit(amb):
    id = _agendado(amb)
    url = f"/api/edits/{id}"
    r = amb.cli.put(f"{url}/texto", json={"titulo": "Resenha 011", "legenda": "nova", "hashtags": ["#q", "#w", "#e", "#r"]})
    assert r.status_code == 200 and r.json()["legenda"] == "nova"
    r = amb.cli.put(f"{url}/texto", json={"titulo": "Resenha 011", "legenda": "nova", "hashtags": ["#q"]})
    assert r.status_code == 400 and "hashtags" in r.json()["detail"]
    assert amb.cli.post(f"{url}/reescrever").json()["legenda"] == "legenda boa"
    r = amb.cli.put(f"{url}/horario", json={"rede": "instagram", "quando": "2026-12-23T20:00"})
    assert r.status_code == 200 and r.json()["redes"]["instagram"]["quando"] == "2026-12-23T20:00:00-03:00"
    assert amb.cli.put(f"{url}/horario", json={"rede": "instagram", "quando": "2026-12-21T15:02"}).status_code == 400
    assert amb.cli.put(f"{url}/horario", json={"rede": "instagram", "quando": "lixo"}).status_code == 400
    assert amb.cli.post(f"{url}/postar-agora").status_code == 200
    assert amb.cli.post(f"{url}/tentar", json={"rede": "youtube"}).status_code == 200
    assert amb.cli.post(f"{url}/descartar").status_code == 200
    assert amb.cli.get("/api/edits").json() == [] and amb.buf.posts == {}


@pytest.mark.parametrize("metodo, caminho, corpo", [
    ("put", "texto", {"titulo": "T", "legenda": "ok", "hashtags": ["#a", "#b", "#c", "#d"]}),
    ("post", "reescrever", None),
    ("post", "postar-agora", None),
    ("put", "horario", {"rede": "instagram", "quando": "2027-01-01T10:00"}),
    ("post", "tentar", {"rede": "youtube"}),
    ("post", "descartar", None),
])
def test_acao_em_edit_inexistente_404(amb, metodo, caminho, corpo):
    r = getattr(amb.cli, metodo)(f"/api/edits/nada/{caminho}", **({"json": corpo} if corpo else {}))
    assert r.status_code == 404 and r.json() == {"detail": "Edit não encontrado."}


def test_regras_ler_e_salvar(amb):
    assert amb.cli.get("/api/regras").json()["horario_base"] == "19:00"
    r = amb.cli.put("/api/regras", json={"horario_base": "20:00"})
    assert r.status_code == 200 and r.json()["horario_base"] == "20:00"
    assert config.ler(amb.arq)["pasta_prontos"].endswith("Prontos")
    assert set(amb.cli.get("/api/regras").json()) == set(config.CHAVES_REGRAS)
    assert amb.cli.put("/api/regras", json={"horario_base": "25:00"}).status_code == 400


def test_estado_e_semana(amb):
    e = amb.cli.get("/api/estado").json()
    assert e["buffer"]["ok"] is True and isinstance(e["claude"]["ok"], bool) and e["simulacao"] is True
    assert e["pasta"].endswith("Prontos") and e["erro_ciclo"] is None
    _agendado(amb)
    s = amb.cli.get("/api/semana").json()
    assert len(s) == 7 and s[0]["rotulo"].startswith("Hoje")
    assert {i["rede"] for i in s[0]["slots"]} == {"instagram", "youtube", "tiktok"}


def test_atualizar(amb):
    _enviar(amb)
    assert amb.cli.post("/api/atualizar").status_code == 200
    assert amb.cli.get("/api/edits").json()[0]["origem_texto"] == "claude"


def test_pedido_sem_cabecalho_recusado(amb):
    """Outra página aberta no navegador não consegue mandar o app postar ou descartar."""
    cru = TestClient(amb.app, base_url=BASE)
    assert cru.post("/api/atualizar").status_code == 403
    assert cru.get("/api/edits").status_code == 200


def test_host_estranho_recusado(amb):
    assert amb.cli.get("/api/edits", headers={"host": "malicioso.exemplo:8766"}).status_code == 403


def test_laco_continua_depois_de_erro(tmp_path):
    chamadas = []
    pronto = threading.Event()

    class MotorFalso:
        def ciclo(self):
            chamadas.append(1)
            if len(chamadas) == 1:
                raise RuntimeError("sem internet")
            pronto.set()

    app = criar_app(MotorFalso(), iniciar_laco=True, arq_config=tmp_path / "c.yaml", intervalo=0.01)
    try:
        assert pronto.wait(5) and len(chamadas) >= 2
    finally:
        app.state.parar.set()
    time.sleep(0.05)


def test_atualizar_le_o_buffer_uma_vez_so_e_ja_mostra_o_que_saiu(amb):
    id = _agendado(amb)
    amb.rel.agora += timedelta(days=2)
    amb.buf.chamadas = 0
    assert amb.cli.post("/api/atualizar").status_code == 200
    assert amb.buf.chamadas == 3  # uma leitura por rede
    assert {p["status"] for p in amb.cli.get("/api/edits").json()[0]["redes"].values()} == {"publicado"}
    amb.cli.get("/api/semana")
    assert amb.buf.chamadas == 3  # a semana sai da leitura que acabou de ser feita


def test_edit_mostra_rede_sem_canal_no_buffer(amb):
    from vnz_edits.app import edit_json
    from vnz_edits.edits import Edit
    e = Edit(id="x", titulo="x", criado_em="2026-12-21T15:00:00-03:00", video_mtime=0.0, origem_texto="claude")
    d = edit_json(e, {"redes": ["instagram", "tiktok"], "carencia_min": 30}, config.agora(), {"tiktok": "Conecte o TikTok."})
    assert d["redes"]["tiktok"]["sem_canal"] == "Conecte o TikTok." and d["redes"]["instagram"]["sem_canal"] is None


def test_navegador_sempre_confere_se_a_tela_mudou(amb):
    for url in ("/", "/web/app.js", "/web/estilo.css"):
        assert amb.cli.get(url).headers.get("cache-control") == "no-cache", url
