"""Texto e metadados de cada rede. Todas expõem o mesmo jeito de postar: postar(buf, rede, edit, video, quando, cfg)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .buffer import Enum
from .edits import NOMES, SIGLAS, Edit  # noqa: F401  (NOMES e SIGLAS são usados por quem importa redes)


def _base(edit: Edit) -> str:
    return f"{edit.legenda}\n\n{' '.join(edit.hashtags)}".strip()


def texto_instagram(edit: Edit) -> str:
    return _base(edit)[:2200]


def texto_youtube(edit: Edit) -> str:
    return f"{_base(edit)} #shorts"[:5000]


def texto_tiktok(edit: Edit) -> str:
    return _base(edit)[:2200]  # o limite do TikTok com vídeo; o título separado só existe em post de foto


def postar(buf, rede: str, edit: Edit, video: Path, quando: datetime | None, cfg: dict) -> dict:
    """Agenda o edit na rede pelo Buffer. Devolve {"id", "dueAt"} do post."""
    if rede == "instagram":
        meta = {"instagram": {"type": Enum("reel"), "shouldShareToFeed": True}}
        texto = texto_instagram(edit)
    elif rede == "youtube":
        meta = {"youtube": {"title": edit.titulo[:100], "categoryId": cfg["youtube_categoria"], "type": Enum("short"),
                            "madeForKids": False, "notifySubscribers": True}}
        texto = texto_youtube(edit)
    elif rede == "tiktok":
        meta = {"tiktok": {"isAiGenerated": False}}
        texto = texto_tiktok(edit)
    else:
        raise ValueError(f"rede desconhecida: {rede}")
    return buf.criar_post(buf.canal_id(rede), texto, video, meta, quando)
