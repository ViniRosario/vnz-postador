import copy
import io
import os
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from vnz_edits import config, edits
from vnz_edits.buffer import ErroBuffer
from vnz_edits.config import FUSO
from vnz_edits.edits import situacao
from vnz_edits.motor import Motor
from vnz_edits.simulacao import BufferFalso
from vnz_edits.texto import Texto


class Relogio:
    def __init__(self):
        self.agora = datetime(2026, 12, 21, 15, 0, tzinfo=FUSO)

    def __call__(self):
        return self.agora

    def passa(self, **kw):
        self.agora += timedelta(**kw)


@pytest.fixture
def amb(tmp_path):
    rel = Relogio()
    buf = BufferFalso(relogio=rel)
    cfg = {**copy.deepcopy(config.PADRAO), "pasta_prontos": str(tmp_path / "Prontos"),
           "redes": ["instagram", "youtube"]}  # os testes do TikTok ligam a terceira
    a = SimpleNamespace(rel=rel, buf=buf, cfg=cfg, escritos=[],
                        texto=Texto("legenda boa", ["#a", "#b", "#c", "#d"], "claude"))
    solto = tmp_path / "solto.mp4"
    solto.write_bytes(b"video")
    a.video_solto = solto

    def escritor(titulo, c):
        a.escritos.append(titulo)
        return a.texto

    a.m = Motor(lambda: cfg, buf, escritor=escritor, relogio=rel)
    return a


def _q(iso):
    return datetime.fromisoformat(iso)


def _carregar(amb, id):
    return amb.m.pasta.carregar(id)


def _novo(amb, titulo="Coringa no Japão"):
    """Edit enviado pela interface, com texto escrito e já fora da espera de 30 min."""
    e = amb.m.importar(io.BytesIO(b"video"), titulo)
    amb.m.ciclo()
    amb.rel.passa(minutes=31)
    amb.m.ciclo()
    return _carregar(amb, e.id)


def _manual(amb, rede, quando, texto="Live hoje\n#x"):
    """Post agendado à mão no site do Buffer, fora do app."""
    return amb.buf.criar_post(f"canal-{rede}", texto, amb.video_solto, {}, quando)


def test_edit_novo_ate_agendado(amb):
    e = amb.m.importar(io.BytesIO(b"video"), "Coringa no Japão")
    amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert e.origem_texto == "claude" and e.legenda == "legenda boa" and amb.escritos == ["Coringa no Japão"]
    assert amb.buf.posts == {}
    assert situacao(e, amb.rel(), 30)[0] == "esperando"
    amb.rel.passa(minutes=31)
    amb.m.ciclo()
    e = _carregar(amb, e.id)
    ig, yt = e.redes["instagram"], e.redes["youtube"]
    assert ig.status == yt.status == "agendado"
    assert _q(ig.quando).date() == _q(yt.quando).date() == date(2026, 12, 21)
    assert abs(_q(ig.quando) - _q(yt.quando)) >= timedelta(minutes=5)
    assert {p["canal"] for p in amb.buf.posts.values()} == {"canal-instagram", "canal-youtube"}
    assert amb.buf.posts[yt.post_id]["metadata"]["youtube"]["title"] == "Coringa no Japão"


def test_arquivo_solto_na_pasta_entra_no_ciclo(amb):
    arq = amb.m.pasta.raiz / "Resenha 011.mp4"
    arq.write_bytes(b"video")
    os.utime(arq, (amb.rel().timestamp() - 60,) * 2)
    amb.m.ciclo()
    [e] = amb.m.pasta.listar()
    assert e.titulo == "Resenha 011" and e.origem_texto == "claude"


def test_post_feito_na_mao_ocupa_o_dia(amb):
    _manual(amb, "instagram", datetime(2026, 12, 21, 19, 0, tzinfo=FUSO))
    e = _novo(amb)
    assert _q(e.redes["instagram"].quando).date() == date(2026, 12, 22)
    assert _q(e.redes["youtube"].quando).date() == date(2026, 12, 21)


def test_canal_cheio_fica_na_fila(amb):
    for d in range(1, 11):
        _manual(amb, "instagram", datetime(2026, 12, 21, 12, 0, tzinfo=FUSO) + timedelta(days=d))
    e = _novo(amb)
    assert e.redes["instagram"].status == "pendente" and e.redes["youtube"].status == "agendado"


def test_erro_numa_rede_nao_segura_a_outra(amb):
    amb.buf.falhar["youtube"] = "canal desconectado"
    e = _novo(amb)
    assert e.redes["instagram"].status == "agendado"
    assert e.redes["youtube"].status == "erro" and e.redes["youtube"].erro == "canal desconectado"
    amb.buf.falhar.clear()
    amb.m.ciclo()
    assert _carregar(amb, e.id).redes["youtube"].status == "erro"
    assert len(amb.buf.posts) == 1
    e = amb.m.tentar_de_novo(e.id, "youtube")
    assert e.redes["youtube"].status == "agendado" and len(amb.buf.posts) == 2


def test_nao_duplica(amb):
    _novo(amb)
    for _ in range(3):
        amb.m.ciclo()
    assert len(amb.buf.posts) == 2


def test_video_grande_nao_agenda(amb, monkeypatch):
    monkeypatch.setattr(edits, "LIMITE_BYTES", 3)
    e = _novo(amb)
    assert e.redes == {} and amb.buf.posts == {}
    assert situacao(e, amb.rel(), 30)[0] == "erro"


def test_texto_editado_recria_post_no_mesmo_horario(amb):
    e = _novo(amb)
    antigos = {r: p.post_id for r, p in e.redes.items()}
    horarios = {r: p.quando for r, p in e.redes.items()}
    e = amb.m.salvar_texto(e.id, "Coringa no Japão 🇯🇵", "nova", ["#x", "y", "#z", "#w"])
    assert e.legenda == "nova" and e.hashtags == ["#x", "#y", "#z", "#w"] and e.origem_texto == "manual"
    assert all(pid not in amb.buf.posts for pid in antigos.values()) and len(amb.buf.posts) == 2
    for rede, p in e.redes.items():
        assert p.status == "agendado" and p.quando == horarios[rede]
        post = amb.buf.posts[p.post_id]
        assert "nova" in post["texto"] and _q(post["dueAt"]) == _q(horarios[rede])
    assert amb.buf.posts[e.redes["youtube"].post_id]["metadata"]["youtube"]["title"] == "Coringa no Japão 🇯🇵"
    assert _carregar(amb, e.id).legenda == "nova"


@pytest.mark.parametrize("titulo, legenda, hashtags", [
    ("", "ok", ["#a", "#b", "#c", "#d"]),
    ("T", "", ["#a", "#b", "#c", "#d"]),
    ("T", "x" * 151, ["#a", "#b", "#c", "#d"]),
    ("T", "ok", ["#a", "#b", "#c"]),
    ("T", "ok", ["#a", "#b", "#c", "#d", "#e", "#f"]),
    ("T", "ok", ["#a", "#b", "#c", "#com espaço"]),
    ("T", "ok", ["#a", "#A", "#b", "#c"]),
])
def test_salvar_texto_valida(amb, titulo, legenda, hashtags):
    e = _novo(amb)
    with pytest.raises(ValueError):
        amb.m.salvar_texto(e.id, titulo, legenda, hashtags)
    assert _carregar(amb, e.id).legenda == "legenda boa"


def test_reescrever(amb):
    e = _novo(amb)
    antigos = {p.post_id for p in e.redes.values()}
    amb.texto = Texto("outra legenda", ["#q", "#w", "#e", "#r"], "claude")
    e = amb.m.reescrever(e.id)
    assert e.legenda == "outra legenda" and e.origem_texto == "claude"
    assert not antigos & set(amb.buf.posts) and len(amb.buf.posts) == 2
    assert all("outra legenda" in p["texto"] for p in amb.buf.posts.values())


def test_texto_editado_enquanto_claude_escreve_nao_e_sobrescrito(amb):
    e = amb.m.importar(io.BytesIO(b"video"), "X")
    amb.m.salvar_texto(e.id, "X", "minha", ["#a", "#b", "#c", "#d"])
    amb.m.ciclo()
    assert _carregar(amb, e.id).legenda == "minha" and amb.escritos == []


def test_postar_agora(amb):
    e = _novo(amb)
    antigos = {p.post_id for p in e.redes.values()}
    e = amb.m.postar_agora(e.id)
    for p in e.redes.values():
        assert p.status == "agendado" and _q(p.quando) == amb.rel() + timedelta(minutes=2)
    assert not antigos & set(amb.buf.posts) and len(amb.buf.posts) == 2


def test_postar_agora_pula_a_espera(amb):
    e = amb.m.importar(io.BytesIO(b"video"), "X")
    amb.m.ciclo()
    e = amb.m.postar_agora(e.id)
    assert {p.status for p in e.redes.values()} == {"agendado"} and len(amb.buf.posts) == 2


def test_postar_agora_sem_legenda_recusa(amb):
    e = amb.m.importar(io.BytesIO(b"video"), "X")
    with pytest.raises(ValueError):
        amb.m.postar_agora(e.id)


def test_postar_agora_nao_estoura_o_limite_de_24h_do_youtube(amb):
    """23/12: o Short de ontem saiu às 19:08 e o "Postar agora" das 11:44 foi recusado pelo Buffer."""
    ontem = datetime(2026, 12, 21, 19, 8, tzinfo=FUSO)
    _manual(amb, "youtube", ontem)
    amb.rel.agora = datetime(2026, 12, 22, 11, 40, tzinfo=FUSO)
    amb.m.atualizar_status()  # leitura do Buffer feita hoje cedo
    e = amb.m.importar(io.BytesIO(b"video"), "X")
    amb.m.ciclo()
    e = amb.m.postar_agora(e.id)
    ig, yt = e.redes["instagram"], e.redes["youtube"]
    assert ig.status == "agendado" and _q(ig.quando) == amb.rel() + timedelta(minutes=2)
    assert yt.status == "agendado" and _q(yt.quando) - ontem >= timedelta(hours=24)
    assert _q(yt.quando).date() == date(2026, 12, 22)


def test_mudar_horario_do_youtube_avisa_o_limite_de_24h(amb):
    _manual(amb, "youtube", datetime(2026, 12, 21, 14, 0, tzinfo=FUSO))
    e = _novo(amb)
    antigo = e.redes["youtube"].post_id
    assert _q(e.redes["youtube"].quando) - datetime(2026, 12, 21, 14, 0, tzinfo=FUSO) >= timedelta(hours=24)
    with pytest.raises(ValueError, match="24 h"):
        amb.m.mudar_horario(e.id, "youtube", datetime(2026, 12, 21, 20, 0, tzinfo=FUSO))
    assert antigo in amb.buf.posts  # recusou sem apagar o post que estava valendo
    e = amb.m.mudar_horario(e.id, "youtube", datetime(2026, 12, 22, 14, 30, tzinfo=FUSO))
    assert _q(e.redes["youtube"].quando) == datetime(2026, 12, 22, 14, 30, tzinfo=FUSO)


def test_mudar_horario_recusa_passado_e_publicado(amb):
    e = _novo(amb)
    antigo = e.redes["instagram"].post_id
    with pytest.raises(ValueError):
        amb.m.mudar_horario(e.id, "instagram", amb.rel() + timedelta(minutes=3))
    novo = datetime(2026, 12, 23, 20, 0, tzinfo=FUSO)
    e = amb.m.mudar_horario(e.id, "instagram", novo)
    ig = e.redes["instagram"]
    assert _q(ig.quando) == novo and _q(amb.buf.posts[ig.post_id]["dueAt"]) == novo and antigo not in amb.buf.posts
    amb.rel.agora = novo + timedelta(minutes=1)
    amb.m.atualizar_status()
    assert _carregar(amb, e.id).redes["instagram"].status == "publicado"
    with pytest.raises(ValueError):
        amb.m.mudar_horario(e.id, "instagram", novo + timedelta(days=1))


def test_video_trocado_reagenda(amb):
    e = _novo(amb)
    antigos = {p.post_id for p in e.redes.values()}
    amb.m.importar(io.BytesIO(b"video2"), e.titulo)
    amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert not e.video_trocado and {p.status for p in e.redes.values()} == {"agendado"}
    assert not antigos & set(amb.buf.posts) and len(amb.buf.posts) == 2


def test_video_trocado_depois_de_sair_numa_rede_nao_repete_essa_rede(amb):
    e = _novo(amb)
    amb.m.mudar_horario(e.id, "youtube", amb.rel() + timedelta(minutes=10))
    amb.rel.passa(minutes=11)  # YT saiu, mas o app ainda não conferiu
    amb.m.importar(io.BytesIO(b"video2"), e.titulo)
    amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert e.redes["youtube"].status == "publicado" and e.redes["instagram"].status == "agendado"
    assert sum(1 for p in amb.buf.posts.values() if p["canal"] == "canal-youtube") == 1


def test_descartar_tira_do_buffer_e_move(amb):
    e = _novo(amb)
    amb.m.descartar(e.id)
    assert amb.buf.posts == {} and amb.m.pasta.listar() == []
    with pytest.raises(KeyError):
        amb.m.pasta.carregar(e.id)


def test_publicado_enquanto_app_fechado(amb):
    e = _novo(amb)
    amb.rel.passa(days=3)
    amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert {p.status for p in e.redes.values()} == {"publicado"}
    assert all(p.link.startswith("https://") for p in e.redes.values())
    assert situacao(e, amb.rel(), 30) == ("publicado", "publicado · IG e YT")


def test_app_fechado_dias_nao_agenda_no_passado(amb):
    e = amb.m.importar(io.BytesIO(b"video"), "X")
    amb.rel.passa(days=3)
    amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert {p.status for p in e.redes.values()} == {"agendado"}
    assert all(_q(p.quando) > amb.rel() for p in e.redes.values())


def test_itens_semana_inclui_post_feito_na_mao(amb):
    _manual(amb, "instagram", datetime(2026, 12, 22, 12, 0, tzinfo=FUSO))
    e = _novo(amb)
    itens = amb.m.itens_semana()
    assert {(i["rede"], i["titulo"]) for i in itens} == {
        ("instagram", "Live hoje"), ("instagram", e.titulo), ("youtube", e.titulo)}
    manual = next(i for i in itens if i["titulo"] == "Live hoje")
    assert manual["status"] == "agendado" and manual["quando"] == datetime(2026, 12, 22, 12, 0, tzinfo=FUSO)
    assert manual["edit_id"] is None
    assert {i["edit_id"] for i in itens if i["titulo"] == e.titulo} == {e.id}


@pytest.mark.parametrize("acao", [
    lambda m: m.salvar_texto("nada", "T", "ok", ["#a", "#b", "#c", "#d"]),
    lambda m: m.reescrever("nada"),
    lambda m: m.postar_agora("nada"),
    lambda m: m.mudar_horario("nada", "instagram", datetime(2027, 1, 1, tzinfo=FUSO)),
    lambda m: m.descartar("nada"),
    lambda m: m.tentar_de_novo("nada", "instagram"),
])
def test_id_inexistente(amb, acao):
    with pytest.raises(KeyError):
        acao(amb.m)


# --- revisão final ----------------------------------------------------------------------------------------------
def test_app_aberto_o_dia_todo_gasta_pouco_do_limite_do_buffer(amb):
    """Plano grátis do Buffer: 2 canais = 2.000 requisições a cada 30 dias (~66 por dia)."""
    e = _novo(amb)
    amb.buf.chamadas = 0
    for _ in range(24 * 60):  # um dia: o laço roda a cada minuto e a tela pede a semana
        amb.rel.passa(minutes=1)
        amb.m.ciclo()
        amb.m.itens_semana()
    assert {p.status for p in _carregar(amb, e.id).redes.values()} == {"publicado"}
    assert amb.buf.chamadas <= 30


def test_confere_logo_depois_do_horario_e_nao_a_cada_minuto(amb):
    e = _novo(amb)
    amb.m.mudar_horario(e.id, "instagram", amb.rel() + timedelta(minutes=6))
    amb.rel.passa(minutes=7)
    amb.m.ciclo()  # acabou de passar da hora: dá uns minutos pro Buffer publicar
    assert _carregar(amb, e.id).redes["instagram"].status == "agendado"
    amb.rel.passa(minutes=5)
    amb.m.ciclo()
    assert _carregar(amb, e.id).redes["instagram"].status == "publicado"


def test_editar_texto_depois_que_saiu_nao_posta_de_novo(amb):
    e = _novo(amb)
    amb.m.mudar_horario(e.id, "instagram", amb.rel() + timedelta(minutes=10))
    amb.rel.passa(minutes=11)  # o IG saiu, o app ainda não conferiu
    e = amb.m.salvar_texto(e.id, e.titulo, "corrigida", ["#a", "#b", "#c", "#d"])
    ig = [p for p in amb.buf.posts.values() if p["canal"] == "canal-instagram"]
    assert len(ig) == 1 and "corrigida" not in ig[0]["texto"]
    assert e.redes["instagram"].status == "publicado" and e.redes["instagram"].link
    assert "corrigida" in amb.buf.posts[e.redes["youtube"].post_id]["texto"]


def test_mudar_horario_de_post_que_ja_saiu_avisa_e_nao_reposta(amb):
    e = _novo(amb)
    amb.m.mudar_horario(e.id, "instagram", amb.rel() + timedelta(minutes=10))
    amb.rel.passa(minutes=11)
    with pytest.raises(ValueError, match="já saiu"):
        amb.m.mudar_horario(e.id, "instagram", amb.rel() + timedelta(days=1))
    assert _carregar(amb, e.id).redes["instagram"].status == "publicado"
    assert sum(1 for p in amb.buf.posts.values() if p["canal"] == "canal-instagram") == 1


def test_buffer_falhando_ao_apagar_nao_deixa_post_duplicado(amb):
    from vnz_edits.buffer import ErroBuffer, ErroLimite
    e = _novo(amb)
    antes = {r: p.post_id for r, p in e.redes.items()}
    amb.buf.falhar_apagar = ErroLimite("Buffer: limite de requisições atingido, tente de novo em 60s.")
    with pytest.raises(ErroBuffer):
        amb.m.salvar_texto(e.id, e.titulo, "nova", ["#a", "#b", "#c", "#d"])
    e = _carregar(amb, e.id)
    assert {r: p.post_id for r, p in e.redes.items()} == antes
    assert {p.status for p in e.redes.values()} == {"agendado"} and len(amb.buf.posts) == 2
    with pytest.raises(ErroBuffer):
        amb.m.descartar(e.id)
    assert _carregar(amb, e.id).titulo == e.titulo and len(amb.buf.posts) == 2


def test_video_trocado_com_buffer_fora_do_ar_espera_em_vez_de_duplicar(amb):
    from vnz_edits.buffer import ErroConexao
    e = _novo(amb)
    amb.m.importar(io.BytesIO(b"video2"), e.titulo)
    amb.buf.falhar_ver = ErroConexao("Sem conexão com o Buffer (ConnectionError).")
    amb.m.ciclo()
    assert len(amb.buf.posts) == 2 and _carregar(amb, e.id).video_trocado
    amb.buf.falhar_ver = None
    amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert not e.video_trocado and len(amb.buf.posts) == 2
    assert {p.status for p in e.redes.values()} == {"agendado"}


def test_video_sumido_nao_trava_os_outros_edits(amb):
    a = amb.m.importar(io.BytesIO(b"video"), "Primeiro")
    amb.rel.passa(minutes=1)
    b = amb.m.importar(io.BytesIO(b"video"), "Segundo")
    amb.m.ciclo()
    amb.m.pasta.video(a.id).unlink()
    amb.rel.passa(minutes=31)
    amb.m.ciclo()
    a, b = _carregar(amb, a.id), _carregar(amb, b.id)
    assert {p.status for p in a.redes.values()} == {"erro"}
    assert "pasta Prontos" in a.redes["instagram"].erro
    assert {p.status for p in b.redes.values()} == {"agendado"}


def test_resposta_perdida_depois_de_criar_nao_duplica(amb):
    e = amb.m.importar(io.BytesIO(b"video"), "X")
    amb.m.ciclo()
    amb.rel.passa(minutes=31)
    amb.buf.perder_resposta = True
    amb.m.ciclo()  # o Buffer criou o post, mas a resposta não chegou
    assert len(amb.buf.posts) == 1 and _carregar(amb, e.id).redes["instagram"].status == "enviando"
    amb.buf.perder_resposta = False
    for _ in range(10):
        amb.rel.passa(minutes=1)
        amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert {p.status for p in e.redes.values()} == {"agendado"} and len(amb.buf.posts) == 2
    assert e.redes["instagram"].post_id in amb.buf.posts


def test_envio_que_nao_chegou_no_buffer_volta_pra_fila(amb):
    from vnz_edits.buffer import ErroConexao
    e = amb.m.importar(io.BytesIO(b"video"), "X")
    amb.m.ciclo()
    amb.rel.passa(minutes=31)
    amb.buf.falhar["instagram"] = ErroConexao("Sem conexão com o Buffer (ConnectionError).")
    amb.m.ciclo()
    assert _carregar(amb, e.id).redes["instagram"].status == "enviando"
    amb.buf.falhar.clear()
    for _ in range(10):
        amb.rel.passa(minutes=1)
        amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert {p.status for p in e.redes.values()} == {"agendado"} and len(amb.buf.posts) == 2


def test_limite_do_buffer_nao_marca_erro_e_tenta_depois(amb):
    from vnz_edits.buffer import ErroLimite
    e = amb.m.importar(io.BytesIO(b"video"), "X")
    amb.m.ciclo()
    amb.rel.passa(minutes=31)
    amb.buf.falhar["instagram"] = ErroLimite("Buffer: limite de requisições atingido, tente de novo em 60s.")
    amb.m.ciclo()
    assert _carregar(amb, e.id).redes["instagram"].status == "pendente"
    amb.buf.falhar.clear()
    for _ in range(15):
        amb.rel.passa(minutes=1)
        amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert {p.status for p in e.redes.values()} == {"agendado"} and len(amb.buf.posts) == 2


def test_buffer_fora_do_ar_nao_vira_uma_chamada_por_minuto(amb):
    from vnz_edits.buffer import ErroBuffer
    amb.m.importar(io.BytesIO(b"video"), "X")
    amb.m.ciclo()
    amb.rel.passa(minutes=31)
    amb.buf.falhar_tudo = ErroBuffer("Buffer: algo deu errado")
    amb.buf.chamadas = 0
    for _ in range(60):
        amb.rel.passa(minutes=1)
        amb.m.ciclo()
    assert amb.buf.chamadas <= 30  # no máximo uma leitura (2 canais) a cada 5 min


def test_video_reexportado_na_pasta_depois_de_sair_numa_rede_posta_a_outra(amb):
    e = _novo(amb)
    amb.m.mudar_horario(e.id, "instagram", amb.rel() + timedelta(minutes=10))
    amb.rel.passa(minutes=16)
    amb.m.ciclo()
    assert _carregar(amb, e.id).redes["instagram"].status == "publicado"
    yt_antigo = _carregar(amb, e.id).redes["youtube"].post_id
    video = amb.m.pasta.video(e.id)
    video.write_bytes(b"video corrigido")
    os.utime(video, (amb.rel().timestamp() - 60,) * 2)
    amb.m.ciclo()
    e = _carregar(amb, e.id)
    assert e.aviso is None and e.redes["instagram"].status == "publicado"
    assert e.redes["youtube"].status == "agendado" and e.redes["youtube"].post_id != yt_antigo
    assert sum(1 for p in amb.buf.posts.values() if p["canal"] == "canal-instagram") == 1
    assert situacao(e, amb.rel(), 30)[0] == "agendado"


# --- TikTok -----------------------------------------------------------------------------------------------------
TRES = ["instagram", "youtube", "tiktok"]


def test_agenda_nas_tres_redes_em_minutos_diferentes(amb):
    amb.cfg["redes"] = TRES
    e = _novo(amb)
    assert {r: p.status for r, p in e.redes.items()} == dict.fromkeys(TRES, "agendado")
    horas = sorted(_q(p.quando) for p in e.redes.values())
    assert all(b - a >= timedelta(minutes=5) for a, b in zip(horas, horas[1:]))


def test_tiktok_sem_conectar_no_buffer_nao_segura_as_outras_redes(amb):
    amb.cfg["redes"] = TRES
    amb.buf.sem_canal = {"tiktok"}
    e = _novo(amb)
    assert e.redes["instagram"].status == e.redes["youtube"].status == "agendado"
    assert "tiktok" not in e.redes and "tiktok" in amb.m.sem_canal
    assert {i["rede"] for i in amb.m.itens_semana()} == {"instagram", "youtube"}
    amb.buf.sem_canal = set()  # o Vini conectou e clicou em Atualizar agora
    amb.rel.passa(minutes=2)
    amb.m.atualizar_status()
    amb.m.ciclo()
    assert _carregar(amb, e.id).redes["tiktok"].status == "agendado" and amb.m.sem_canal == {}


def test_nenhuma_rede_conectada_avisa(amb):
    amb.buf.sem_canal = set(TRES)
    with pytest.raises(ErroBuffer, match="Nenhum canal"):
        amb.m.sincronizar(forcar=True)


@pytest.mark.parametrize("fora, maximo", [(set(), 45), ({"tiktok"}, 45)])
def test_tres_redes_cabem_no_limite_do_buffer(amb, fora, maximo):
    amb.cfg["redes"] = TRES
    amb.buf.sem_canal = fora
    _novo(amb)
    amb.buf.chamadas = 0
    for _ in range(24 * 60):
        amb.rel.passa(minutes=1)
        amb.m.ciclo()
        amb.m.itens_semana()
    assert amb.buf.chamadas <= maximo


def test_envio_sem_resposta_em_canal_desconectado_nao_le_sem_parar(amb):
    e = _novo(amb)
    e.redes["youtube"] = edits.PostRede(status="enviando", quando=(amb.rel() + timedelta(days=1)).isoformat())
    amb.m.pasta.salvar(e)
    amb.buf.sem_canal = {"youtube"}
    amb.buf.chamadas = 0
    for _ in range(60):
        amb.rel.passa(minutes=1)
        amb.m.ciclo()
    assert amb.buf.chamadas <= 6
