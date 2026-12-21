from datetime import date, datetime, timedelta

from vnz_edits import config
from vnz_edits.agenda import proximo_horario, semana, variacao
from vnz_edits.config import FUSO

AGORA = datetime(2026, 12, 21, 15, 0, tzinfo=FUSO)
REGRAS = {k: config.PADRAO[k] for k in config.CHAVES_REGRAS}


def test_variacao_estavel_e_no_limite():
    assert variacao(date(2026, 12, 21), "instagram", 20) == variacao(date(2026, 12, 21), "instagram", 20)
    dias = [date(2026, 12, 21) + timedelta(d) for d in range(60)]
    assert all(abs(variacao(d, r, 20)) <= timedelta(minutes=20) for d in dias for r in ("instagram", "youtube"))
    assert any(variacao(d, "instagram", 20) != variacao(d, "youtube", 20) for d in dias)
    assert variacao(date(2026, 12, 21), "instagram", 0) == timedelta(0)


def test_hoje_por_volta_das_19h_se_livre():
    t = proximo_horario("instagram", [], AGORA, REGRAS)
    assert t.date() == AGORA.date() and abs(t - AGORA.replace(hour=19)) <= timedelta(minutes=20)
    assert t.utcoffset() == timedelta(hours=-3) and t.second == 0


def test_horario_base_configuravel():
    t = proximo_horario("instagram", [], AGORA, {**REGRAS, "horario_base": "21:30", "variacao_min": 0})
    assert t == AGORA.replace(hour=21, minute=30)


def test_dia_ocupado_vai_pro_seguinte():
    assert proximo_horario("instagram", [AGORA.replace(hour=12)], AGORA, REGRAS).date() == date(2026, 12, 22)


def test_nunca_no_passado_nem_em_cima_da_hora():
    t_hoje = proximo_horario("instagram", [], AGORA, REGRAS)
    assert proximo_horario("instagram", [], t_hoje - timedelta(minutes=10), REGRAS).date() == date(2026, 12, 22)
    assert proximo_horario("instagram", [], AGORA.replace(hour=23), REGRAS).date() == date(2026, 12, 22)


def test_app_fechado_por_dias_agenda_a_partir_de_agora():
    depois = AGORA + timedelta(days=3)
    assert proximo_horario("youtube", [AGORA.replace(hour=19)], depois, REGRAS).date() == depois.date()


def test_redes_nao_saem_no_mesmo_minuto():
    t0 = proximo_horario("youtube", [], AGORA, REGRAS)
    assert abs(proximo_horario("youtube", [], AGORA, REGRAS, outros=[t0]) - t0) >= timedelta(minutes=5)


def test_limite_de_agendados_do_buffer():
    cheios = [AGORA + timedelta(days=d) for d in range(1, 11)]
    assert proximo_horario("instagram", cheios, AGORA, REGRAS) is None
    assert proximo_horario("instagram", cheios[:9], AGORA, REGRAS) is not None


def test_posts_passados_nao_contam_no_limite():
    antigos = [AGORA - timedelta(days=d) for d in range(1, 30)]
    assert proximo_horario("instagram", antigos, AGORA, REGRAS).date() == AGORA.date()


def test_dois_por_dia_usa_o_horario_de_tres_horas_antes():
    t = proximo_horario("instagram", [AGORA.replace(hour=19, minute=5)], AGORA, {**REGRAS, "posts_por_dia": 2})
    assert t.date() == AGORA.date() and abs(t - AGORA.replace(hour=16)) <= timedelta(minutes=20)


def test_semana():
    s = semana(AGORA, [
        {"rede": "youtube", "quando": datetime(2026, 12, 22, 19, 9, tzinfo=FUSO), "titulo": "Resenha 011", "status": "agendado"},
        {"rede": "instagram", "quando": datetime(2026, 12, 22, 18, 51, tzinfo=FUSO), "titulo": "Resenha 011", "status": "agendado"},
        {"rede": "instagram", "quando": datetime(2027, 1, 5, 19, 0, tzinfo=FUSO), "titulo": "longe", "status": "agendado"},
        {"rede": "instagram", "quando": datetime(2026, 12, 20, 19, 0, tzinfo=FUSO), "titulo": "ontem", "status": "publicado"},
    ])
    assert len(s) == 7
    assert [d["rotulo"] for d in s[:3]] == ["Hoje · seg 21/12", "Amanhã · ter 22/12", "qua 23/12"]
    assert s[0]["data"] == "2026-12-21" and s[0]["slots"] == []
    assert [i["rede"] for i in s[1]["slots"]] == ["instagram", "youtube"]
    assert all(i["titulo"] not in ("longe", "ontem") for d in s for i in d["slots"])


def test_redes_ficam_a_5_min_mesmo_com_o_empurrao():
    t0 = proximo_horario("youtube", [], AGORA, REGRAS)
    for minutos in (-4, -1, 0, 1, 4):
        outro = t0 + timedelta(minutes=minutos)
        t = proximo_horario("youtube", [], AGORA, REGRAS, outros=[outro])
        assert abs(t - outro) >= timedelta(minutes=5), minutos


def test_empurrao_nao_cai_em_cima_da_terceira_rede():
    agora = datetime(2026, 12, 21, 10, 0, tzinfo=FUSO)
    regras = {**REGRAS, "variacao_min": 0}
    outros = [datetime(2026, 12, 21, 19, 0, tzinfo=FUSO), datetime(2026, 12, 21, 19, 8, tzinfo=FUSO)]
    t = proximo_horario("tiktok", [], agora, regras, outros)
    assert all(abs(t - o) >= timedelta(minutes=5) for o in outros)
