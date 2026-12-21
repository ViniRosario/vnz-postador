"""Configuração do app: valores padrão, leitura do config.yaml e validação das regras de postagem."""
from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

FUSO = timezone(timedelta(hours=-3))  # horário de Brasília (sem horário de verão desde 2019)
RAIZ = Path(__file__).resolve().parents[1]
ARQ_CONFIG = RAIZ / "config.yaml"

PADRAO: dict = {
    "pasta_prontos": str(RAIZ.parent / "Prontos"),  # VnZ Edits\Prontos, ao lado da pasta do projeto
    "redes": ["instagram", "youtube", "tiktok"],
    "posts_por_dia": 1,
    "horario_base": "19:00",
    "variacao_min": 20,
    "carencia_min": 30,
    "max_agendados_por_canal": 10,
    "descricao_canal": "Canal VnZ Edits: edits curtos e verticais de streamers, principalmente o Coringa (LOUD), "
                       "com funk e momentos de resenha.",
    "legenda_modelo": "{titulo} 🔥 qual parte você mais curtiu?",
    "hashtags_padrao": ["#edit", "#edits", "#coringa", "#loudcoringa", "#vnzedits"],
    "youtube_categoria": "24",
    "porta": 8766,
}

CHAVES_REGRAS = ("redes", "posts_por_dia", "horario_base", "variacao_min", "carencia_min", "max_agendados_por_canal")
REDES_CONHECIDAS = ("instagram", "youtube", "tiktok")


def agora() -> datetime:
    return datetime.now(FUSO)


def _ler_arquivo(arq: Path) -> dict:
    if not arq.exists():
        return {}
    dados = yaml.safe_load(arq.read_text(encoding="utf-8")) or {}
    if not isinstance(dados, dict):
        raise ValueError(f"{arq.name} não está no formato certo (chave: valor).")
    return dados


def ler(arq: Path = ARQ_CONFIG) -> dict:
    """PADRAO atualizado com o que estiver no config.yaml (o arquivo pode ter só algumas chaves)."""
    cfg = copy.deepcopy(PADRAO)
    cfg.update(_ler_arquivo(arq))
    return cfg


def _inteiro(nome: str, valor, minimo: int, maximo: int) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or not minimo <= valor <= maximo:
        raise ValueError(f"{nome} precisa ser um número inteiro de {minimo} a {maximo}.")
    return valor


def _validar(regras: dict) -> dict:
    ok = {}
    for chave, valor in regras.items():
        if chave == "redes":
            if not isinstance(valor, list) or not valor or any(r not in REDES_CONHECIDAS for r in valor):
                raise ValueError("Escolha pelo menos uma rede: instagram, youtube ou tiktok.")
            ok[chave] = list(dict.fromkeys(valor))
        elif chave == "horario_base":
            m = re.fullmatch(r"(\d{2}):(\d{2})", str(valor))
            if not m or int(m[1]) > 23 or int(m[2]) > 59:
                raise ValueError("O horário precisa ser no formato HH:MM, por exemplo 19:00.")
            ok[chave] = str(valor)
        elif chave == "posts_por_dia":
            ok[chave] = _inteiro("Posts por dia", valor, 1, 3)
        elif chave == "variacao_min":
            ok[chave] = _inteiro("A variação", valor, 0, 60)
        elif chave == "carencia_min":
            ok[chave] = _inteiro("A espera do edit novo", valor, 0, 240)
        elif chave == "max_agendados_por_canal":
            ok[chave] = _inteiro("O máximo de agendados por canal", valor, 1, 10)
    return ok


def salvar_regras(novas: dict, arq: Path = ARQ_CONFIG) -> dict:
    """Valida e grava só as regras de postagem (o resto do config.yaml fica como está). Devolve a config completa."""
    regras = _validar({k: v for k, v in novas.items() if k in CHAVES_REGRAS})
    dados = _ler_arquivo(arq)
    dados.update(regras)
    arq.write_text(yaml.safe_dump(dados, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return ler(arq)
