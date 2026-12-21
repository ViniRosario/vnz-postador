"""Legenda e hashtags do post: escritas pelo Claude Code do PC (claude -p) ou, se ele falhar, pela legenda-modelo."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

MAX_LEGENDA = 150
HASHTAG = re.compile(r"^#\w+$")
_NAO_INFORMADO = object()


@dataclass
class Texto:
    legenda: str
    hashtags: list[str]
    origem: str  # "claude" | "modelo"


def achar_claude() -> str | None:
    """Caminho do Claude Code de linha de comando (o instalador nativo põe em ~/.local/bin)."""
    for c in (shutil.which("claude"), Path.home() / ".local" / "bin" / "claude.exe",
              Path(os.getenv("APPDATA", "")) / "npm" / "claude.cmd"):
        if c and Path(c).exists():
            return str(c)
    return None


def montar_pedido(titulo: str, descricao_canal: str) -> str:
    return (
        f"{descricao_canal}\n\n"
        f"Escreva a legenda e as hashtags de um post (Reels no Instagram, Shorts no YouTube e TikTok) de um edit com o "
        f"título: “{titulo}”.\n"
        "Regras:\n"
        f"- legenda curta, em português do Brasil, com até {MAX_LEGENDA} caracteres, no tom do canal;\n"
        "- no máximo uma pergunta pra puxar comentário;\n"
        "- o título é do autor e já aparece no post: não repita o título igual na legenda;\n"
        "- de 4 a 5 hashtags, sem espaço, começando com #.\n"
        'Responda só com um objeto JSON, sem mais nada: {"legenda": "...", "hashtags": ["#...", "#..."]}'
    )


def ler_resposta(saida: str) -> Texto:
    """Lê o JSON que o Claude devolveu. Qualquer coisa fora do combinado vira ValueError."""
    texto = re.sub(r"```(?:json)?", "", saida)
    ini, fim = texto.find("{"), texto.rfind("}")
    if ini < 0 or fim < ini:
        raise ValueError("o Claude não devolveu um objeto JSON")
    try:
        dados = json.loads(texto[ini:fim + 1])
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON inválido: {e}") from e
    legenda, hashtags = dados.get("legenda"), dados.get("hashtags")
    if not isinstance(legenda, str) or not 1 <= len(legenda.strip()) <= MAX_LEGENDA:
        raise ValueError(f"a legenda precisa ter de 1 a {MAX_LEGENDA} caracteres")
    if not isinstance(hashtags, list) or not all(isinstance(h, str) and HASHTAG.match(h) for h in hashtags):
        raise ValueError("hashtags fora do formato")
    unicas = list(dict.fromkeys(h.lower() for h in hashtags))
    if not 4 <= len(unicas) <= 5:
        raise ValueError("são 4 ou 5 hashtags")
    return Texto(legenda.strip(), unicas, "claude")


def texto_modelo(titulo: str, cfg: dict) -> Texto:
    return Texto(cfg["legenda_modelo"].format(titulo=titulo), list(cfg["hashtags_padrao"]), "modelo")


def escrever(titulo: str, cfg: dict, rodar=subprocess.run, claude=_NAO_INFORMADO) -> Texto:
    """Pede o texto ao Claude Code; sem Claude, com erro, demora ou resposta estranha, usa a legenda-modelo."""
    if claude is _NAO_INFORMADO:
        claude = achar_claude()
    if not claude:
        return texto_modelo(titulo, cfg)
    pedido = montar_pedido(titulo, cfg["descricao_canal"])
    try:
        r = rodar([claude, "-p", pedido, "--output-format", "text", "--tools", "", "--strict-mcp-config"],
                  capture_output=True, text=True, encoding="utf-8", timeout=120,
                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            return texto_modelo(titulo, cfg)
        return ler_resposta(r.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return texto_modelo(titulo, cfg)
