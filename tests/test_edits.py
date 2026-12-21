import io
import os
from datetime import datetime, timedelta

import pytest

from vnz_edits import edits
from vnz_edits.config import FUSO
from vnz_edits.edits import Edit, JaPublicado, Pasta, PostRede, nome_seguro, situacao

AGORA = datetime(2026, 12, 21, 15, 0, tzinfo=FUSO)


@pytest.fixture
def pasta(tmp_path):
    return Pasta(tmp_path / "Prontos")


def _arquivo(pasta, nome, dados=b"v", idade_s=60):
    arq = pasta.raiz / nome
    arq.write_bytes(dados)
    os.utime(arq, (AGORA.timestamp() - idade_s,) * 2)
    return arq


def test_pasta_cria_a_pasta_e_descartados(tmp_path):
    p = Pasta(tmp_path / "Prontos")
    assert p.raiz.is_dir() and (p.raiz / "descartados").is_dir()


def test_nome_seguro_tira_caracteres_proibidos():
    assert nome_seguro('Coringa: "o rei" do X1?') == "Coringa o rei do X1"
    assert nome_seguro("???") == "edit"
    assert nome_seguro("  fim com ponto. ") == "fim com ponto"
    assert len(nome_seguro("a" * 200)) == 80


def test_importar_guarda_titulo_original(pasta):
    e = pasta.importar(io.BytesIO(b"v1"), 'Coringa: X1?', AGORA)
    assert pasta.video(e.id).read_bytes() == b"v1"
    salvo = pasta.carregar(e.id)
    assert salvo.titulo == 'Coringa: X1?' and salvo.origem_texto is None
    assert salvo.criado_em == AGORA.isoformat()


def test_importar_titulo_vazio_recusa(pasta):
    with pytest.raises(ValueError):
        pasta.importar(io.BytesIO(b"v"), "   ", AGORA)


def test_importar_mesmo_titulo_troca_video_e_mantem_texto(pasta):
    e = pasta.importar(io.BytesIO(b"v1"), "Resenha 011", AGORA)
    e.legenda = "oi"
    pasta.salvar(e)
    e2 = pasta.importar(io.BytesIO(b"v2"), "Resenha 011", AGORA)
    assert e2.id == e.id and e2.video_trocado and e2.legenda == "oi"
    assert pasta.video(e.id).read_bytes() == b"v2"
    assert pasta.carregar(e.id).video_trocado


def test_importar_mesmo_titulo_ja_publicado_recusa(pasta):
    e = pasta.importar(io.BytesIO(b"v1"), "Resenha 011", AGORA)
    e.redes["instagram"] = PostRede(status="publicado")
    pasta.salvar(e)
    with pytest.raises(JaPublicado):
        pasta.importar(io.BytesIO(b"v2"), "Resenha 011", AGORA)
    assert pasta.video(e.id).read_bytes() == b"v1"


def test_ficha_ida_e_volta(pasta):
    e = pasta.importar(io.BytesIO(b"v"), "X", AGORA)
    e.legenda, e.hashtags, e.origem_texto = "leg", ["#a", "#b", "#c", "#d"], "claude"
    e.redes["youtube"] = PostRede(post_id="p1", quando="2026-12-22T19:09:00-03:00", status="agendado")
    pasta.salvar(e)
    assert pasta.carregar(e.id) == e


def test_carregar_inexistente(pasta):
    with pytest.raises(KeyError):
        pasta.carregar("nada")


def test_varrer_espera_o_arquivo_parar_de_mudar(pasta):
    _arquivo(pasta, "Coringa no Japão.mp4", idade_s=5)
    assert pasta.varrer(AGORA) == []
    _arquivo(pasta, "Coringa no Japão.mp4", idade_s=60)
    [e] = pasta.varrer(AGORA)
    assert e.titulo == "Coringa no Japão" and e.id == "Coringa no Japão"
    assert pasta.varrer(AGORA) == []  # não importa de novo


def test_varrer_ignora_o_que_nao_e_edit(pasta):
    for nome in ("a.mov", "desktop.ini", "~tmp.mp4", ".oculto.mp4"):
        _arquivo(pasta, nome)
    assert pasta.varrer(AGORA) == [] and pasta.listar() == []


def test_varrer_reexportado_antes_de_publicar_marca_troca(pasta):
    _arquivo(pasta, "Resenha.mp4", b"v1", idade_s=600)
    [e] = pasta.varrer(AGORA)
    _arquivo(pasta, "Resenha.mp4", b"v2", idade_s=60)
    [e2] = pasta.varrer(AGORA)
    assert e2.id == e.id and e2.video_trocado and e2.aviso is None


def test_varrer_reexportado_depois_de_sair_numa_rede_troca_so_o_que_falta(pasta):
    _arquivo(pasta, "Resenha.mp4", b"v1", idade_s=600)
    [e] = pasta.varrer(AGORA)
    e.redes["instagram"] = PostRede(status="publicado")
    e.redes["youtube"] = PostRede(status="agendado", post_id="p2", quando=AGORA.isoformat())
    pasta.salvar(e)
    _arquivo(pasta, "Resenha.mp4", b"v2", idade_s=60)
    [e2] = pasta.varrer(AGORA)
    assert e2.video_trocado and e2.aviso is None  # o YouTube sai com o vídeo novo; o Instagram já saiu
    assert situacao(e2, AGORA, 30)[0] != "erro"


def test_varrer_reexportado_depois_de_sair_em_todas_ignora_sem_erro(pasta):
    _arquivo(pasta, "Resenha.mp4", b"v1", idade_s=600)
    [e] = pasta.varrer(AGORA)
    e.redes = {"instagram": PostRede(status="publicado"), "youtube": PostRede(status="publicado")}
    e.origem_texto = "claude"
    pasta.salvar(e)
    _arquivo(pasta, "Resenha.mp4", b"v2", idade_s=60)
    assert pasta.varrer(AGORA) == []
    e2 = pasta.carregar(e.id)
    assert not e2.video_trocado and e2.aviso is None and situacao(e2, AGORA, 30)[0] == "publicado"
    assert pasta.varrer(AGORA) == []


def test_video_grande_fica_com_aviso(pasta, monkeypatch):
    monkeypatch.setattr(edits, "LIMITE_BYTES", 10)
    e = pasta.importar(io.BytesIO(b"x" * 11), "Grande", AGORA)
    assert "100 MB" in e.aviso
    _arquivo(pasta, "Outro grande.mp4", b"x" * 11)
    [e2] = pasta.varrer(AGORA)
    assert "100 MB" in e2.aviso


def test_listar_por_ordem_de_chegada(pasta):
    pasta.importar(io.BytesIO(b"v"), "B", AGORA + timedelta(minutes=5))
    pasta.importar(io.BytesIO(b"v"), "A", AGORA)
    assert [e.titulo for e in pasta.listar()] == ["A", "B"]


def test_descartar_move_pra_descartados(pasta):
    e = pasta.importar(io.BytesIO(b"v"), "X", AGORA)
    pasta.descartar(e.id)
    assert pasta.listar() == []
    assert (pasta.raiz / "descartados" / f"{e.id}.mp4").exists()
    assert (pasta.raiz / "descartados" / f"{e.id}.json").exists()


def _edit(**campos):
    base = dict(id="x", titulo="X", criado_em=(AGORA - timedelta(hours=2)).isoformat(), video_mtime=0.0,
                legenda="leg", hashtags=["#a", "#b", "#c", "#d"], origem_texto="claude")
    base.update(campos)
    return Edit(**base)


@pytest.mark.parametrize("edit, esperado", [
    (_edit(origem_texto=None), ("escrevendo", "Claude escrevendo a legenda…")),
    (_edit(criado_em=(AGORA - timedelta(minutes=8)).isoformat()), ("esperando", "esperando você · fila em 22 min")),
    (_edit(criado_em=(AGORA - timedelta(minutes=29, seconds=30)).isoformat()), ("esperando", "esperando você · fila em 1 min")),
    (_edit(), ("na_fila", "na fila · esperando dia livre")),
    (_edit(redes={"instagram": PostRede(status="pendente")}), ("na_fila", "na fila · esperando dia livre")),
    (_edit(redes={"instagram": PostRede(status="agendado", quando="2026-12-22T18:51:00-03:00"),
                  "youtube": PostRede(status="agendado", quando="2026-12-22T19:09:00-03:00")}),
     ("agendado", "agendado · IG ter 18:51 · YT ter 19:09")),
    (_edit(redes={"instagram": PostRede(status="publicado", quando="2026-12-21T12:00:00-03:00"),
                  "youtube": PostRede(status="agendado", quando="2026-12-27T19:09:00-03:00")}),
     ("agendado", "agendado · IG seg 12:00 · YT dom 19:09")),
    (_edit(redes={"instagram": PostRede(status="agendado", quando="2026-12-22T18:51:00-03:00"),
                  "youtube": PostRede(status="erro", erro="canal desconectado")}), ("erro", "erro no YouTube")),
    (_edit(redes={"instagram": PostRede(status="publicado"), "youtube": PostRede(status="publicado")}),
     ("publicado", "publicado · IG e YT")),
    (_edit(redes={"youtube": PostRede(status="publicado")}), ("publicado", "publicado · YT")),
    (_edit(aviso="Vídeo maior que 100 MB: exporte com tamanho menor."),
     ("erro", "Vídeo maior que 100 MB: exporte com tamanho menor.")),
])
def test_situacao(edit, esperado):
    assert situacao(edit, AGORA, 30) == esperado


@pytest.mark.parametrize("id", ["..\\config", "../config", "a/b", "", ".", ".."])
def test_id_com_caminho_recusado(pasta, id):
    (pasta.raiz.parent / "config.json").write_text("{}", encoding="utf-8")
    with pytest.raises(KeyError):
        pasta.carregar(id)
    with pytest.raises(KeyError):
        pasta.video(id)
    with pytest.raises(KeyError):
        pasta.descartar(id)


def test_situacao_postado_antes_da_espera_acabar_mostra_as_redes():
    recente = (AGORA - timedelta(minutes=2)).isoformat()
    agendado = _edit(criado_em=recente, redes={
        "instagram": PostRede(status="agendado", quando="2026-12-21T15:02:00-03:00"),
        "youtube": PostRede(status="agendado", quando="2026-12-21T15:02:00-03:00")})
    assert situacao(agendado, AGORA, 30) == ("agendado", "agendado · IG seg 15:02 · YT seg 15:02")
    com_erro = _edit(criado_em=recente, redes={"youtube": PostRede(status="erro", erro="x")})
    assert situacao(com_erro, AGORA, 30) == ("erro", "erro no YouTube")
    so_pendente = _edit(criado_em=recente, redes={"instagram": PostRede(status="pendente")})
    assert situacao(so_pendente, AGORA, 30)[0] == "esperando"


# --- revisão final ----------------------------------------------------------------------------------------------
def test_titulos_diferentes_com_o_mesmo_nome_de_arquivo_nao_se_sobrescrevem(pasta):
    a = pasta.importar(io.BytesIO(b"v1"), "X1: final?", AGORA)
    b = pasta.importar(io.BytesIO(b"v2"), "X1 final", AGORA)
    longo = "Coringa reage ao funk do Tsuley e vira meme na resenha mais longa do ano inteiro de 2026, parte "
    c = pasta.importar(io.BytesIO(b"v3"), longo + "1", AGORA)
    d = pasta.importar(io.BytesIO(b"v4"), longo + "2", AGORA)
    assert len({a.id, b.id, c.id, d.id}) == 4
    assert pasta.carregar(a.id).titulo == "X1: final?" and pasta.video(a.id).read_bytes() == b"v1"
    assert pasta.carregar(b.id).titulo == "X1 final" and pasta.video(b.id).read_bytes() == b"v2"
    assert pasta.carregar(d.id).titulo == longo + "2" and pasta.video(c.id).read_bytes() == b"v3"
    de_novo = pasta.importar(io.BytesIO(b"v5"), "X1 final", AGORA)  # mesmo título: é o mesmo edit
    assert de_novo.id == b.id and de_novo.video_trocado and pasta.video(b.id).read_bytes() == b"v5"


def test_importar_nao_pisa_em_video_solto_ainda_sem_ficha(pasta):
    _arquivo(pasta, "Resenha.mp4", b"exportando", idade_s=5)
    e = pasta.importar(io.BytesIO(b"v1"), "Resenha", AGORA)
    assert e.id != "Resenha" and (pasta.raiz / "Resenha.mp4").read_bytes() == b"exportando"


def test_ficha_estragada_nao_trava_a_varredura(pasta):
    _arquivo(pasta, "Estragado.mp4")
    (pasta.raiz / "Estragado.json").write_text("", encoding="utf-8")
    _arquivo(pasta, "Novo.mp4")
    novos = pasta.varrer(AGORA)
    assert [e.id for e in novos] == ["Novo"]
    assert (pasta.raiz / "Estragado.json").read_text(encoding="utf-8") == ""  # não apaga o que estava lá


def test_situacao_enviando_mostra_agendando(pasta):
    e = Edit(id="x", titulo="X", criado_em=(AGORA - timedelta(hours=1)).isoformat(), video_mtime=0,
             legenda="l", hashtags=["#a"], origem_texto="claude",
             redes={"instagram": PostRede(status="enviando", quando=datetime(2026, 12, 22, 19, 0, tzinfo=FUSO).isoformat())})
    assert situacao(e, AGORA, 30) == ("agendado", "agendado · IG ter 19:00")


@pytest.mark.parametrize("titulo", ["NUL", "con", "Aux.final", "COM1", "lpt9"])
def test_titulo_com_nome_reservado_do_windows_vira_nome_aceito(pasta, titulo):
    nome = nome_seguro(titulo)
    assert nome.split(".")[0].upper() not in {"CON", "PRN", "AUX", "NUL", "COM1", "LPT9"}
    e = pasta.importar(io.BytesIO(b"v1"), titulo, AGORA)
    assert pasta.carregar(e.id).titulo == titulo and pasta.video(e.id).read_bytes() == b"v1"


def test_chip_publicado_nas_tres_redes(pasta):
    _arquivo(pasta, "Resenha.mp4", b"v1", idade_s=600)
    [e] = pasta.varrer(AGORA)
    e.origem_texto = "claude"
    e.criado_em = "2020-01-01T00:00:00-03:00"
    e.redes = {r: PostRede(status="publicado") for r in ("instagram", "youtube", "tiktok")}
    assert situacao(e, AGORA, 30) == ("publicado", "publicado · IG, YT e TT")
