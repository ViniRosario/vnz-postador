import json
from datetime import datetime, timedelta, timezone

import pytest

from vnz_edits import buffer, simulacao
from vnz_edits.buffer import UPLOAD, Buffer, ErroBuffer, SemCanal, do_ambiente
from vnz_edits.config import FUSO
from vnz_edits.simulacao import BufferFalso


class Resposta:
    def __init__(self, status_code=200, dados=None, headers=None):
        self.status_code, self._dados, self.headers = status_code, dados or {}, headers or {}
        self.text = json.dumps(self._dados)

    def json(self):
        return self._dados

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class Sessao:
    """Finge o requests: responde conforme o trecho da consulta e guarda as chamadas."""

    def __init__(self, respostas):
        self.respostas, self.chamadas = respostas, []

    def post(self, url, **kw):
        self.chamadas.append((url, kw))
        if url == UPLOAD:
            return self.respostas["upload"]
        consulta = kw["json"]["query"]
        for trecho, resp in self.respostas.items():
            if trecho in consulta:
                return resp.pop(0) if isinstance(resp, list) else resp
        raise AssertionError(f"consulta inesperada: {consulta}")

    def consultas(self):
        return [kw["json"]["query"] for url, kw in self.chamadas if url != UPLOAD]


def ok(dados):
    return Resposta(200, {"data": dados})


CANAIS = ok({"channels": [
    {"id": "ig1", "service": "instagram", "isDisconnected": False},
    {"id": "yt9", "service": "youtube", "isDisconnected": True},
]})


def _buf(respostas, **kw):
    return Buffer("tok", organizacao_id="org1", sessao=Sessao(respostas), **kw)


def test_gql_manda_a_chave_e_devolve_data():
    b = _buf({"account": ok({"account": {"x": 1}})})
    assert b.gql("query { account { x } }") == {"account": {"x": 1}}
    url, kw = b.sessao.chamadas[0]
    assert url == buffer.API and kw["headers"]["Authorization"] == "Bearer tok"


def test_gql_401_fala_da_chave():
    with pytest.raises(ErroBuffer, match="chave"):
        _buf({"account": Resposta(401)}).gql("query { account { x } }")


def test_gql_429_fala_do_limite():
    with pytest.raises(ErroBuffer, match="60s"):
        _buf({"account": Resposta(429, headers={"Retry-After": "60"})}).gql("query { account { x } }")


def test_gql_errors_vira_ErroBuffer():
    with pytest.raises(ErroBuffer, match="deu ruim"):
        _buf({"account": Resposta(200, {"errors": [{"message": "deu ruim"}]})}).gql("query { account { x } }")


def test_sem_chave_nao_chama_e_explica():
    b = Buffer("", sessao=Sessao({}))
    assert b.situacao() == (False, "Falta BUFFER_ACCESS_TOKEN no .env (Buffer → Settings → API → Create a new API key).")
    assert b.sessao.chamadas == []


def test_situacao_conectado():
    b = Buffer("tok", sessao=Sessao({"organizations": ok({"account": {"organizations": [{"id": "o1", "name": "x"}]}})}))
    assert b.situacao() == (True, "Buffer conectado")


def test_canal_id_fixo_achado_e_desconectado():
    b = _buf({"channels": CANAIS}, canais_fixos={"youtube": "fixo"})
    assert b.canal_id("youtube") == "fixo"
    assert b.canal_id("instagram") == "ig1"
    b2 = _buf({"channels": CANAIS})
    with pytest.raises(ErroBuffer, match="desconectado"):
        b2.canal_id("youtube")
    b3 = _buf({"channels": ok({"channels": []})})
    with pytest.raises(ErroBuffer, match="Nenhum canal de Instagram"):
        b3.canal_id("instagram")


def test_enviar_video_maior_que_100mb(monkeypatch, tmp_path):
    monkeypatch.setattr(buffer, "LIMITE_BYTES", 10)
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x" * 11)
    b = _buf({})
    with pytest.raises(ErroBuffer, match="100 MB"):
        b.enviar_video(v)
    assert b.sessao.chamadas == []


def test_enviar_video_sobe_uma_vez_por_arquivo(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    b = _buf({"upload": Resposta(200, {"id": "asset1"})})
    assert b.enviar_video(v) == "asset1" and b.enviar_video(v) == "asset1"
    assert sum(1 for url, _ in b.sessao.chamadas if url == UPLOAD) == 1


def _criar(post=None):
    return ok({"createPost": {"__typename": "PostActionSuccess",
                              "post": post or {"id": "p1", "status": "scheduled", "dueAt": "2026-12-22T21:51:00.000Z"}}})


def test_criar_post_manda_horario_em_utc(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    b = _buf({"upload": Resposta(200, {"id": "asset1"}), "createPost": _criar()})
    r = b.criar_post("ig1", "texto", v, {"instagram": {"type": buffer.Enum("reel")}},
                     datetime(2026, 12, 22, 18, 51, tzinfo=FUSO))
    assert r == {"id": "p1", "dueAt": "2026-12-22T21:51:00.000Z"}
    consulta = b.sessao.consultas()[-1]
    assert 'dueAt: "2026-12-22T21:51:00.000Z"' in consulta and "type: reel" in consulta
    assert 'channelId: "ig1"' in consulta and "asset1" in consulta


def test_criar_post_sem_horario_sai_em_2_minutos(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    b = _buf({"upload": Resposta(200, {"id": "a"}), "createPost": _criar()})
    antes = datetime.now(timezone.utc)
    b.criar_post("ig1", "t", v, {}, None)
    dueAt = b.sessao.consultas()[-1].split('dueAt: "')[1].split('"')[0]
    quando = datetime.strptime(dueAt, "%Y-%m-%dT%H:%M:%S.000Z").replace(tzinfo=timezone.utc)
    assert timedelta(minutes=1) <= quando - antes <= timedelta(minutes=3)


def test_criar_post_recusado_vira_ErroBuffer(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    b = _buf({"upload": Resposta(200, {"id": "a"}),
              "createPost": ok({"createPost": {"__typename": "InvalidInputError", "message": "texto grande"}})})
    with pytest.raises(ErroBuffer, match="texto grande"):
        b.criar_post("ig1", "t", v, {}, None)


def test_apagar_post_usa_deletePost():
    b = _buf({"deletePost": ok({"deletePost": {"__typename": "DeletePostSuccess", "id": "p1"}})})
    b.apagar_post("p1")
    assert 'deletePost(input: {id: "p1"})' in b.sessao.consultas()[0]


def test_apagar_post_com_erro():
    b = _buf({"deletePost": ok({"deletePost": {"__typename": "VoidMutationError", "message": "não achei"}})})
    with pytest.raises(ErroBuffer, match="não achei"):
        b.apagar_post("p1")


def test_ver_post_normaliza_status():
    b = _buf({"post(": ok({"post": {"id": "p1", "status": "sending", "dueAt": "x", "sentAt": None,
                                    "externalLink": None, "error": None}})})
    assert b.ver_post("p1")["status"] == "scheduled"
    b2 = _buf({"post(": ok({"post": {"id": "p1", "status": "error", "dueAt": "x", "sentAt": None,
                                     "externalLink": None, "error": {"message": "vídeo curto"}}})})
    assert b2.ver_post("p1") == {"id": "p1", "status": "error", "dueAt": "x", "sentAt": None,
                                 "externalLink": None, "erro": "vídeo curto"}


def test_posts_do_canal_pagina_e_normaliza():
    def pagina(nos, prox):
        return ok({"posts": {"edges": [{"node": n} for n in nos],
                             "pageInfo": {"hasNextPage": prox, "endCursor": "c1" if prox else None}}})
    b = _buf({"posts(": [
        pagina([{"id": "a", "status": "sent", "dueAt": "2026-12-21T22:00:00.000Z", "text": "A"}], True),
        pagina([{"id": "b", "status": "sending", "dueAt": "2026-12-22T22:00:00.000Z", "text": "B"},
                {"id": "c", "status": "error", "dueAt": "2026-12-23T22:00:00.000Z", "text": "C"}], False),
    ]})
    posts = b.posts_do_canal("ig1", desde=datetime(2026, 12, 21, tzinfo=FUSO))
    assert [(p["id"], p["status"]) for p in posts] == [("a", "sent"), ("b", "scheduled"), ("c", "error")]
    q1, q2 = b.sessao.consultas()
    assert 'channelIds: ["ig1"]' in q1 and 'start: "2026-12-21T03:00:00.000Z"' in q1 and 'after: "c1"' in q2


def test_do_ambiente(monkeypatch):
    monkeypatch.setenv("MODO_SIMULACAO", "sim")
    assert isinstance(buffer.do_ambiente(), BufferFalso)
    monkeypatch.setenv("MODO_SIMULACAO", "nao")
    monkeypatch.setenv("BUFFER_ACCESS_TOKEN", "tok")
    monkeypatch.setenv("BUFFER_CANAL_YOUTUBE", "yt-fixo")
    b = buffer.do_ambiente()
    assert isinstance(b, Buffer) and b.canal_id("youtube") == "yt-fixo"


# --- Buffer falso -------------------------------------------------------------------------------------------------

class Relogio:
    def __init__(self, agora):
        self.agora = agora

    def __call__(self):
        return self.agora


def test_buffer_falso_agenda_publica_e_apaga(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    rel = Relogio(datetime(2026, 12, 21, 15, 0, tzinfo=FUSO))
    b = BufferFalso(relogio=rel)
    canal = b.canal_id("instagram")
    r = b.criar_post(canal, "oi", v, {}, datetime(2026, 12, 21, 19, 0, tzinfo=FUSO))
    assert [p["id"] for p in b.posts_do_canal(canal)] == [r["id"]]
    assert b.ver_post(r["id"])["status"] == "scheduled"
    rel.agora = datetime(2026, 12, 21, 19, 1, tzinfo=FUSO)
    visto = b.ver_post(r["id"])
    assert visto["status"] == "sent" and visto["externalLink"].startswith("https://")
    b.apagar_post(r["id"])
    assert b.posts_do_canal(canal) == []
    with pytest.raises(ErroBuffer):
        b.apagar_post(r["id"])


def test_buffer_falso_sem_horario_sai_em_2_minutos(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    rel = Relogio(datetime(2026, 12, 21, 15, 0, tzinfo=FUSO))
    b = BufferFalso(relogio=rel)
    r = b.criar_post(b.canal_id("youtube"), "oi", v, {}, None)
    assert datetime.fromisoformat(r["dueAt"]) == rel.agora + timedelta(minutes=2)


def test_buffer_falso_falha_por_rede(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    b = BufferFalso(falhar={"youtube": "canal desconectado"})
    b.criar_post(b.canal_id("instagram"), "oi", v, {}, None)
    with pytest.raises(ErroBuffer, match="canal desconectado"):
        b.criar_post(b.canal_id("youtube"), "oi", v, {}, None)


def test_buffer_falso_guarda_no_arquivo(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    arq = tmp_path / "simulacao.json"
    b = BufferFalso(arquivo=arq)
    r = b.criar_post(b.canal_id("instagram"), "oi", v, {"instagram": {"type": buffer.Enum("reel")}}, None)
    assert BufferFalso(arquivo=arq).posts[r["id"]]["texto"] == "oi"


def test_buffer_falso_recusa_video_grande(monkeypatch, tmp_path):
    monkeypatch.setattr(simulacao, "LIMITE_BYTES", 10)
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x" * 11)
    with pytest.raises(ErroBuffer, match="100 MB"):
        BufferFalso().criar_post("canal-instagram", "oi", v, {}, None)


# --- revisão final: limite de requisições, post que sumiu, queda de conexão -------------------------------------
def test_429_pausa_as_chamadas_seguintes_sem_gastar_requisicao():
    from vnz_edits.buffer import ErroLimite
    b = _buf({"account": Resposta(429, headers={"Retry-After": "120"})})
    with pytest.raises(ErroLimite, match="120s"):
        b.gql("query { account { x } }")
    with pytest.raises(ErroLimite):
        b.gql("query { account { x } }")
    assert len(b.sessao.chamadas) == 1  # a segunda nem saiu do PC


def test_sem_conexao_e_erro_5xx_viram_ErroConexao():
    import requests
    from vnz_edits.buffer import ErroConexao

    class Caiu(Sessao):
        def post(self, url, **kw):
            raise requests.Timeout("demorou")
    with pytest.raises(ErroConexao):
        Buffer("tok", organizacao_id="org1", sessao=Caiu({})).gql("query { account { x } }")
    with pytest.raises(ErroConexao):
        _buf({"account": Resposta(502)}).gql("query { account { x } }")


def test_post_que_nao_existe_mais_e_PostSumiu():
    from vnz_edits.buffer import PostSumiu
    with pytest.raises(PostSumiu):
        _buf({"post(": ok({"post": None})}).ver_post("p1")
    with pytest.raises(PostSumiu):
        _buf({"post(": Resposta(200, {"errors": [{"message": "Post not found"}]})}).ver_post("p1")
    b = _buf({"deletePost": ok({"deletePost": {"__typename": "NotFoundError", "message": "Post not found"}})})
    with pytest.raises(PostSumiu):
        b.apagar_post("p1")


def test_posts_do_canal_pede_todos_os_status_e_traz_link_e_erro():
    b = _buf({"posts(": ok({"posts": {"edges": [{"node": {
        "id": "a", "status": "sent", "dueAt": "2026-12-21T22:00:00.000Z", "text": "A",
        "externalLink": "https://instagram.com/p/x", "error": None}}],
        "pageInfo": {"hasNextPage": False, "endCursor": None}}})})
    [p] = b.posts_do_canal("ig1", desde=datetime(2026, 12, 21, tzinfo=FUSO))
    assert p["externalLink"] == "https://instagram.com/p/x" and p["erro"] is None
    q = b.sessao.consultas()[0]
    assert "status: [draft, error, needs_approval, scheduled, sending, sent]" in q
    assert "externalLink" in q and "error { message }" in q


def test_situacao_com_organizacao_no_env_confere_a_chave_uma_vez():
    b = _buf({"account": Resposta(401)})  # organização já vem do .env
    ok, txt = b.situacao()
    assert not ok and "chave" in txt
    b.situacao()
    assert len(b.sessao.chamadas) == 1  # não fica perguntando a cada atualização da tela


def test_situacao_mostra_a_ultima_queda_e_volta_quando_o_buffer_responde():
    import requests

    class Instavel(Sessao):
        caiu = True

        def post(self, url, **kw):
            if self.caiu:
                raise requests.ConnectionError("sem rede")
            return super().post(url, **kw)
    s = Instavel({"account": ok({"account": {"organizations": [{"id": "org1"}]}}),
                  "posts(": ok({"posts": {"edges": [], "pageInfo": {"hasNextPage": False, "endCursor": None}}})})
    b = Buffer("tok", organizacao_id="org1", sessao=s)
    assert b.situacao()[0] is False and "conexão" in b.situacao()[1]
    s.caiu = False
    b.posts_do_canal("ig1")
    assert b.situacao() == (True, "Buffer conectado")


def test_canal_conectado_depois_e_achado_sem_reabrir_o_app():
    b = _buf({"channels": ok({"channels": []})})
    with pytest.raises(SemCanal, match="TikTok"):
        b.canal_id("tiktok")
    b.sessao = Sessao({"channels": ok({"channels": [{"id": "tt1", "service": "tiktok", "isDisconnected": False}]})})
    assert b.canal_id("tiktok") == "tt1"


def test_canal_do_tiktok_pode_vir_do_env(monkeypatch):
    monkeypatch.setenv("MODO_SIMULACAO", "nao")
    monkeypatch.setenv("BUFFER_CANAL_TIKTOK", "tt9")
    assert do_ambiente().canal_id("tiktok") == "tt9"
