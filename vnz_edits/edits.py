"""Os edits na pasta de prontos: cada vídeo (.mp4) tem uma ficha (.json) com o mesmo nome ao lado.

A ficha guarda o título do Vini, o texto do post e o que aconteceu em cada rede.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO

LIMITE_BYTES = 100 * 1024 * 1024
ESPERA_ESTAVEL_S = 20
AVISO_GRANDE = "Vídeo maior que 100 MB: exporte com tamanho menor."

log = logging.getLogger(__name__)

RESERVADOS_WINDOWS = {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)), *(f"LPT{n}" for n in range(1, 10))}

ORDEM_REDES = ("instagram", "youtube", "tiktok")
NOMES = {"instagram": "Instagram", "youtube": "YouTube", "tiktok": "TikTok"}
SIGLAS = {"instagram": "IG", "youtube": "YT", "tiktok": "TT"}
DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


class JaPublicado(Exception):
    """Chegou um vídeo novo pra um edit que já saiu em alguma rede."""


@dataclass
class PostRede:
    post_id: str | None = None
    quando: str | None = None  # ISO com fuso
    status: str = "pendente"   # pendente | enviando | agendado | publicado | erro
    link: str | None = None
    erro: str | None = None


@dataclass
class Edit:
    id: str
    titulo: str
    criado_em: str
    video_mtime: float
    legenda: str = ""
    hashtags: list[str] = field(default_factory=list)
    origem_texto: str | None = None  # "claude" | "modelo"; None = ainda escrevendo
    redes: dict[str, PostRede] = field(default_factory=dict)
    aviso: str | None = None
    video_trocado: bool = False

    def publicado_em_alguma(self) -> bool:
        return any(p.status == "publicado" for p in self.redes.values())

    @classmethod
    def de_dict(cls, d: dict) -> "Edit":
        d = dict(d)
        d["redes"] = {r: PostRede(**p) for r, p in (d.get("redes") or {}).items()}
        return cls(**d)


def nome_seguro(titulo: str) -> str:
    """Nome de arquivo aceito pelo Windows a partir do título (o título original fica na ficha)."""
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", titulo)
    nome = re.sub(r"\s+", " ", nome).strip(" .")
    nome = nome[:80].strip(" .")
    if nome.split(".")[0].strip().upper() in RESERVADOS_WINDOWS:
        nome = "_" + nome  # "NUL", "CON"…: o Windows não aceita como nome de arquivo
    return nome or "edit"


def _aviso_tamanho(video: Path) -> str | None:
    return AVISO_GRANDE if video.stat().st_size > LIMITE_BYTES else None


class Pasta:
    def __init__(self, raiz: Path):
        self.raiz = Path(raiz)
        self.descartados = self.raiz / "descartados"
        self.descartados.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _conferir(id: str) -> str:
        """O id vem da interface: nada de caminho, senão daria pra mexer em arquivo fora da pasta."""
        if not id or id in (".", "..") or any(c in id for c in "/\\:"):
            raise KeyError(id)
        return id

    def video(self, id: str) -> Path:
        return self.raiz / f"{self._conferir(id)}.mp4"

    def _ficha(self, id: str) -> Path:
        return self.raiz / f"{self._conferir(id)}.json"

    def carregar(self, id: str) -> Edit:
        arq = self._ficha(id)
        if not arq.exists():
            raise KeyError(id)
        return Edit.de_dict(json.loads(arq.read_text(encoding="utf-8")))

    def salvar(self, edit: Edit) -> None:
        arq = self._ficha(edit.id)
        tmp = arq.with_name(arq.name + ".tmp")
        tmp.write_text(json.dumps(asdict(edit), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, arq)

    def listar(self) -> list[Edit]:
        lista = []
        for arq in self.raiz.glob("*.json"):
            try:
                lista.append(self.carregar(arq.stem))
            except (ValueError, TypeError, KeyError):
                continue  # ficha estragada: fica de fora em vez de derrubar a lista
        return sorted(lista, key=lambda e: e.criado_em)

    def _id_para(self, titulo: str) -> tuple[str, Edit | None]:
        """O edit desse título, se já existe; senão um nome de arquivo livre.

        Títulos diferentes podem dar o mesmo nome de arquivo ("X1: final?" e "X1 final", ou dois títulos longos
        que só mudam no fim): aí o segundo ganha " (2)" em vez de pisar no vídeo do primeiro.
        """
        base = nome_seguro(titulo)
        id, n = base, 2
        while True:
            try:
                existente = self.carregar(id)
            except KeyError:
                if not self.video(id).exists():  # vídeo solto ainda sem ficha também conta como ocupado
                    return id, None
            except (ValueError, TypeError):
                pass  # ficha estragada: não mexe nela
            else:
                if existente.titulo == titulo:
                    return id, existente
            id = f"{base[:76].rstrip(' .')} ({n})"
            n += 1

    def importar(self, dados: BinaryIO, titulo: str, agora: datetime) -> Edit:
        """Grava um vídeo enviado pela interface. Mesmo título de antes: troca o vídeo (se ainda não saiu)."""
        titulo = titulo.strip()
        if not titulo:
            raise ValueError("Dê um título pro edit.")
        id, existente = self._id_para(titulo)
        if existente and existente.publicado_em_alguma():
            raise JaPublicado(f"“{existente.titulo}” já foi publicado: dê outro título pra postar de novo.")
        video = self.video(id)
        parte = video.with_name(video.name + ".parte")
        with open(parte, "wb") as f:
            shutil.copyfileobj(dados, f, length=1024 * 1024)
        os.replace(parte, video)
        if existente:
            existente.video_trocado = True
            existente.video_mtime = video.stat().st_mtime
            existente.aviso = _aviso_tamanho(video)
            self.salvar(existente)
            return existente
        edit = Edit(id=id, titulo=titulo, criado_em=agora.isoformat(), video_mtime=video.stat().st_mtime,
                    aviso=_aviso_tamanho(video))
        self.salvar(edit)
        return edit

    def varrer(self, agora: datetime) -> list[Edit]:
        """Pega os .mp4 exportados direto pra pasta. Devolve os edits novos ou com vídeo trocado."""
        mudou = []
        for video in sorted(self.raiz.iterdir()):
            if not video.is_file() or video.suffix.lower() != ".mp4" or video.name[0] in "~.":
                continue
            mtime = video.stat().st_mtime
            if agora.timestamp() - mtime < ESPERA_ESTAVEL_S:
                continue  # ainda exportando ou sincronizando
            try:
                edit = self.carregar(video.stem)
            except (ValueError, TypeError) as e:
                log.warning("Ficha estragada, %s fica de fora: %s", video.stem, e)
                continue
            except KeyError:
                edit = Edit(id=video.stem, titulo=video.stem, criado_em=agora.isoformat(), video_mtime=mtime,
                            aviso=_aviso_tamanho(video))
                self.salvar(edit)
                mudou.append(edit)
                continue
            if edit.video_mtime == mtime:
                continue
            edit.video_mtime = mtime
            if edit.redes and all(p.status == "publicado" for p in edit.redes.values()):
                log.info("%s já saiu em todas as redes: o vídeo novo não vai ser postado.", edit.id)
                self.salvar(edit)
                continue
            # Se já saiu numa rede, ela fica como está; as que faltam saem com o vídeo novo.
            edit.video_trocado = True
            edit.aviso = _aviso_tamanho(video)
            self.salvar(edit)
            mudou.append(edit)
        return mudou

    def descartar(self, id: str) -> None:
        """Tira o edit da lista sem apagar: vídeo e ficha vão pra descartados/."""
        self.carregar(id)  # KeyError se não existe
        for origem in (self.video(id), self._ficha(id)):
            if not origem.exists():
                continue
            destino = self.descartados / origem.name
            n = 2
            while destino.exists():
                destino = self.descartados / f"{origem.stem} ({n}){origem.suffix}"
                n += 1
            os.replace(origem, destino)


def _hora(rede: str, quando: str) -> str:
    t = datetime.fromisoformat(quando)
    return f"{SIGLAS[rede]} {DIAS[t.weekday()]} {t:%H:%M}"


def situacao(edit: Edit, agora: datetime, carencia_min: int) -> tuple[str, str]:
    """(código, texto do chip) do momento do edit, pra lista da interface."""
    if edit.aviso:
        return "erro", edit.aviso
    if edit.origem_texto is None:
        return "escrevendo", "Claude escrevendo a legenda…"
    redes = [(r, edit.redes[r]) for r in ORDEM_REDES if r in edit.redes]
    falta = datetime.fromisoformat(edit.criado_em) + timedelta(minutes=carencia_min) - agora
    if falta > timedelta(0) and all(p.status == "pendente" for _, p in redes):
        # "Postar agora" ou "mudar horário" durante a espera já mexeram nas redes: aí vale o estado delas.
        return "esperando", f"esperando você · fila em {math.ceil(falta.total_seconds() / 60)} min"
    com_erro = [r for r, p in redes if p.status == "erro"]
    if com_erro:
        return "erro", f"erro no {NOMES[com_erro[0]]}"
    if redes and all(p.status == "publicado" for _, p in redes):
        siglas = [SIGLAS[r] for r, _ in redes]
        return "publicado", "publicado · " + " e ".join([", ".join(siglas[:-1]), siglas[-1]] if siglas[1:] else siglas)
    marcados = ("enviando", "agendado", "publicado")
    if any(p.status in marcados for _, p in redes):
        horas = [_hora(r, p.quando) for r, p in redes if p.quando and p.status in marcados]
        return "agendado", " · ".join(["agendado", *horas])
    return "na_fila", "na fila · esperando dia livre"
