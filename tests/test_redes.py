from datetime import datetime

from vnz_edits import config, redes
from vnz_edits.config import FUSO
from vnz_edits.edits import Edit
from vnz_edits.simulacao import BufferFalso


def _edit(titulo="Coringa no Japão"):
    return Edit(id="x", titulo=titulo, criado_em="2026-12-21T15:00:00-03:00", video_mtime=0.0,
                legenda="boa", hashtags=["#a", "#b", "#c", "#d"], origem_texto="claude")


def test_textos():
    assert redes.texto_instagram(_edit()) == "boa\n\n#a #b #c #d"
    assert redes.texto_youtube(_edit()) == "boa\n\n#a #b #c #d #shorts"


def test_instagram_reel_com_legenda_e_hashtags(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    b = BufferFalso()
    quando = datetime(2026, 12, 22, 18, 51, tzinfo=FUSO)
    r = redes.postar(b, "instagram", _edit(), v, quando, config.PADRAO)
    post = b.posts[r["id"]]
    assert post["canal"] == "canal-instagram" and post["texto"] == "boa\n\n#a #b #c #d"
    assert post["metadata"] == {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    assert datetime.fromisoformat(r["dueAt"]) == quando


def test_youtube_short_titulo_cortado_e_shorts(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    b = BufferFalso()
    r = redes.postar(b, "youtube", _edit("t" * 120), v, None, config.PADRAO)
    meta = b.posts[r["id"]]["metadata"]["youtube"]
    assert meta["title"] == "t" * 100 and meta["categoryId"] == "24" and meta["type"] == "short"
    assert meta["madeForKids"] is False and meta["notifySubscribers"] is True
    assert b.posts[r["id"]]["texto"].endswith("#shorts")


def test_tiktok_legenda_e_hashtags(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"video")
    b = BufferFalso()
    post = b.posts[redes.postar(b, "tiktok", _edit(), v, None, config.PADRAO)["id"]]
    assert post["canal"] == "canal-tiktok" and post["texto"] == "boa\n\n#a #b #c #d"
    assert post["metadata"] == {"tiktok": {"isAiGenerated": False}}
