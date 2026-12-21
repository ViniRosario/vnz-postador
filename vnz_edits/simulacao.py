"""Buffer de mentira: usado nos testes e no modo simulação (MODO_SIMULACAO=sim), sem postar nada de verdade.

Tem os mesmos métodos do Buffer. Um post "sai" quando o horário dele passa.
Pros testes: `chamadas` conta as requisições que iriam pro Buffer, e dá pra simular falhas
(`falhar` por rede na criação, `falhar_tudo`, `falhar_apagar`, `falhar_ver` e `perder_resposta`).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config
from .buffer import ErroBuffer, ErroConexao, PostSumiu, SemCanal

LIMITE_BYTES = 100 * 1024 * 1024


class BufferFalso:
    def __init__(self, arquivo: Path | None = None, relogio=config.agora, falhar: dict[str, str] | None = None):
        self.arquivo = Path(arquivo) if arquivo else None
        self.relogio = relogio
        self.falhar = falhar if falhar is not None else {}
        self.posts: dict[str, dict] = {}
        self._seq = 0
        self.chamadas = 0
        self.sem_canal: set[str] = set()  # redes que não estão conectadas
        self.falhar_tudo: Exception | None = None
        self.falhar_apagar: Exception | None = None
        self.falhar_ver: Exception | None = None
        self.perder_resposta = False  # cria o post mas a resposta "se perde" (tempo esgotado)
        if self.arquivo and self.arquivo.exists():
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
            self.posts, self._seq = dados.get("posts", {}), dados.get("seq", 0)

    def _guardar(self) -> None:
        if self.arquivo:
            self.arquivo.write_text(json.dumps({"posts": self.posts, "seq": self._seq}, ensure_ascii=False, indent=2),
                                    encoding="utf-8")

    def _chamada(self) -> None:
        self.chamadas += 1
        if self.falhar_tudo:
            raise self.falhar_tudo

    def situacao(self) -> tuple[bool, str]:
        return True, "Modo simulação: nada é postado de verdade"

    def canal_id(self, rede: str) -> str:
        if rede in self.sem_canal:
            self._chamada()  # o Buffer de verdade pergunta os canais de novo
            raise SemCanal(f"Nenhum canal de {rede} conectado no Buffer.")
        return f"canal-{rede}"

    def enviar_video(self, caminho: Path) -> str:
        if Path(caminho).stat().st_size > LIMITE_BYTES:
            raise ErroBuffer("Vídeo maior que 100 MB: o Buffer não aceita. Exporte com tamanho menor.")
        return "asset-falso"

    def criar_post(self, canal: str, texto: str, video: Path, metadata: dict,
                   quando: datetime | None = None) -> dict:
        self.enviar_video(video)
        self._chamada()
        msg = self.falhar.get(canal.removeprefix("canal-"))
        if isinstance(msg, Exception):
            raise msg
        if msg:
            raise ErroBuffer(msg)
        quando = quando or self.relogio() + timedelta(minutes=2)
        self._seq += 1
        post_id = f"falso-{self._seq}"
        self.posts[post_id] = {"id": post_id, "canal": canal, "texto": texto, "metadata": metadata,
                               "dueAt": quando.astimezone(timezone.utc).isoformat(), "video": str(video)}
        self._guardar()
        if self.perder_resposta:
            raise ErroConexao("Sem conexão com o Buffer (ReadTimeout).")
        return {"id": post_id, "dueAt": self.posts[post_id]["dueAt"]}

    def _status(self, post: dict) -> str:
        return "sent" if datetime.fromisoformat(post["dueAt"]) <= self.relogio() else "scheduled"

    def ver_post(self, post_id: str) -> dict:
        self._chamada()
        if self.falhar_ver:
            raise self.falhar_ver
        if post_id not in self.posts:
            raise PostSumiu("O post não está mais no Buffer.")
        p = self.posts[post_id]
        enviado = self._status(p) == "sent"
        return {"id": post_id, "status": self._status(p), "dueAt": p["dueAt"],
                "sentAt": p["dueAt"] if enviado else None,
                "externalLink": f"https://exemplo/post/{post_id}" if enviado else None, "erro": None}

    def apagar_post(self, post_id: str) -> None:
        self._chamada()
        if self.falhar_apagar:
            raise self.falhar_apagar
        if post_id not in self.posts:
            raise PostSumiu("O post não está mais no Buffer.")
        del self.posts[post_id]
        self._guardar()

    def posts_do_canal(self, canal: str, desde: datetime | None = None) -> list[dict]:
        self._chamada()
        desde = desde or self.relogio().replace(hour=0, minute=0, second=0, microsecond=0)
        achados = [p for p in self.posts.values()
                   if p["canal"] == canal and datetime.fromisoformat(p["dueAt"]) >= desde]
        return [{"id": p["id"], "status": self._status(p), "dueAt": p["dueAt"], "text": p["texto"],
                 "externalLink": f"https://exemplo/post/{p['id']}" if self._status(p) == "sent" else None, "erro": None}
                for p in sorted(achados, key=lambda p: p["dueAt"])]
