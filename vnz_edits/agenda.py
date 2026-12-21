"""Quando cada edit sai: próximo horário livre por rede (sem cara de robô) e a semana pra interface."""
from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta
from typing import Iterable

from .config import FUSO
from .edits import DIAS

ANTECEDENCIA = timedelta(minutes=15)   # nunca agenda em cima da hora
DISTANCIA_POSTS = timedelta(hours=2)   # nem perto de outro post da mesma rede
DISTANCIA_REDES = timedelta(minutes=5)  # as redes do mesmo edit não saem no mesmo minuto
EMPURRAO_REDES = timedelta(minutes=7)
ENTRE_HORARIOS = timedelta(hours=3)
DIAS_A_PROCURAR = 30


def variacao(dia: date, rede: str, minutos: int) -> timedelta:
    """Minutos sorteados pra mais ou pra menos, sempre os mesmos pro mesmo dia e rede."""
    return timedelta(minutes=random.Random(f"{dia.isoformat()}-{rede}").randint(-minutos, minutos))


def _horarios_do_dia(regras: dict) -> list[time]:
    h, m = map(int, regras["horario_base"].split(":"))
    base = datetime.combine(date(2000, 1, 1), time(h, m))
    return sorted((base - ENTRE_HORARIOS * k).time() for k in range(regras["posts_por_dia"]))


def proximo_horario(rede: str, ocupados: list[datetime], agora: datetime, regras: dict,
                    outros: Iterable[datetime] = ()) -> datetime | None:
    """Próximo horário livre da rede, ou None se o canal já tem o máximo de posts agendados."""
    outros = list(outros)
    if sum(1 for o in ocupados if o > agora) >= regras["max_agendados_por_canal"]:
        return None
    hoje = agora.astimezone(FUSO).date()
    for d in range(DIAS_A_PROCURAR + 1):
        dia = hoje + timedelta(days=d)
        if sum(1 for o in ocupados if o.astimezone(FUSO).date() == dia) >= regras["posts_por_dia"]:
            continue
        for h in _horarios_do_dia(regras):
            t = datetime.combine(dia, h, tzinfo=FUSO) + variacao(dia, rede, regras["variacao_min"])
            if t < agora + ANTECEDENCIA:
                continue
            if any(abs(o - t) < DISTANCIA_POSTS for o in ocupados):
                continue
            while perto := [x for x in outros if abs(x - t) < DISTANCIA_REDES]:
                t = max(perto) + EMPURRAO_REDES  # de novo até não cair em cima de nenhuma outra rede
            return t
    return None


def _rotulo(dia: date, hoje: date) -> str:
    curto = f"{DIAS[dia.weekday()]} {dia:%d/%m}"
    if dia == hoje:
        return f"Hoje · {curto}"
    if dia == hoje + timedelta(days=1):
        return f"Amanhã · {curto}"
    return curto


def semana(agora: datetime, itens: list[dict]) -> list[dict]:
    """Hoje e os 6 dias seguintes, com o que sai em cada um (itens: rede, quando, titulo, status)."""
    hoje = agora.astimezone(FUSO).date()
    dias = []
    for d in range(7):
        dia = hoje + timedelta(days=d)
        slots = sorted((i for i in itens if i["quando"].astimezone(FUSO).date() == dia), key=lambda i: i["quando"])
        dias.append({"data": dia.isoformat(), "rotulo": _rotulo(dia, hoje), "slots": slots})
    return dias
