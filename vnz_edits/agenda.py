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

# Quantos posts o Buffer deixa sair por canal a cada 24 h corridas (não é por dia do calendário). No plano grátis
# o YouTube aceita 1 Short (no pago, 3). Instagram (50) e TikTok (15) nunca chegam perto com as regras do app.
LIMITE_24H = {"youtube": 1}
JANELA_LIMITE = timedelta(hours=24, minutes=5)  # 5 min de folga: o Buffer conta a partir de quando o post sai


def variacao(dia: date, rede: str, minutos: int) -> timedelta:
    """Minutos sorteados pra mais ou pra menos, sempre os mesmos pro mesmo dia e rede."""
    return timedelta(minutes=random.Random(f"{dia.isoformat()}-{rede}").randint(-minutos, minutos))


def _horarios_do_dia(regras: dict) -> list[time]:
    h, m = map(int, regras["horario_base"].split(":"))
    base = datetime.combine(date(2000, 1, 1), time(h, m))
    return sorted((base - ENTRE_HORARIOS * k).time() for k in range(regras["posts_por_dia"]))


def _minuto_cheio(t: datetime) -> datetime:
    return t if not (t.second or t.microsecond) else t.replace(second=0, microsecond=0) + timedelta(minutes=1)


def cabe_no_limite(rede: str, ocupados: Iterable[datetime], t: datetime) -> bool:
    """O Buffer aceita mais um post da rede em t sem passar do limite de 24 h (olha pra trás e pra frente)?"""
    limite = LIMITE_24H.get(rede)
    if limite is None:
        return True
    pontos = sorted([*ocupados, t])
    # basta olhar as janelas que começam num post e contêm t
    return all(sum(1 for q in pontos if p <= q < p + JANELA_LIMITE) <= limite
               for p in pontos if p <= t < p + JANELA_LIMITE)


def primeiro_no_limite(rede: str, ocupados: Iterable[datetime], desde: datetime) -> datetime:
    """Primeiro horário a partir de `desde` em que o Buffer aceita mais um post da rede."""
    ocupados = list(ocupados)
    candidatos = sorted({desde, *(_minuto_cheio(o + JANELA_LIMITE) for o in ocupados if o + JANELA_LIMITE > desde)})
    return next(c for c in candidatos if cabe_no_limite(rede, ocupados, c))  # o último sempre cabe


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
            t = primeiro_no_limite(rede, ocupados, t)  # o post anterior saiu há menos de 24 h: um pouco mais tarde
            if t.astimezone(FUSO).date() != dia:
                continue
            if any(abs(o - t) < DISTANCIA_POSTS for o in ocupados):
                continue
            while perto := [x for x in outros if abs(x - t) < DISTANCIA_REDES]:
                t = max(perto) + EMPURRAO_REDES  # de novo até não cair em cima de nenhuma outra rede
            if not cabe_no_limite(rede, ocupados, t):
                continue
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
