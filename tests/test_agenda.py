from datetime import date, datetime, timedelta

from vnz_edits import config
from vnz_edits.agenda import JANELA_LIMITE, cabe_no_limite, primeiro_no_limite, proximo_horario, semana, variacao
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


# --- limite de 24 h do Buffer (grátis: 1 Short no YouTube a cada 24 h corridas, não por dia do calendário) ---

def test_youtube_espera_24h_do_short_anterior_no_mesmo_dia():
    # 23/12: o Short de ontem saiu às 19:08 e o das 11:46 foi recusado pelo Buffer
    ontem = datetime(2026, 12, 22, 19, 8, tzinfo=FUSO)
    agora = datetime(2026, 12, 23, 11, 44, tzinfo=FUSO)
    t = proximo_horario("youtube", [ontem], agora, {**REGRAS, "posts_por_dia": 3})
    assert t - ontem >= timedelta(hours=24) and t.date() == agora.date()


def test_youtube_nao_pula_o_dia_por_causa_da_variacao():
    ontem = datetime(2026, 12, 20, 19, 20, tzinfo=FUSO)
    regras = {**REGRAS, "variacao_min": 0}
    assert proximo_horario("youtube", [ontem], AGORA, regras) == ontem + JANELA_LIMITE
    assert proximo_horario("instagram", [ontem], AGORA, regras) == AGORA.replace(hour=19)


def test_limite_de_24h_olha_pra_frente_tambem():
    amanha = datetime(2026, 12, 22, 19, 0, tzinfo=FUSO)
    assert not cabe_no_limite("youtube", [amanha], AGORA.replace(hour=20))
    assert cabe_no_limite("youtube", [amanha], AGORA.replace(hour=18, minute=50))
    assert cabe_no_limite("instagram", [amanha], AGORA.replace(hour=20))


def test_posts_antigos_colados_nao_travam_horario_longe_deles():
    assert cabe_no_limite("youtube", [AGORA - timedelta(hours=40), AGORA - timedelta(hours=39)], AGORA)


def test_primeiro_horario_que_o_buffer_aceita():
    ontem = datetime(2026, 12, 22, 19, 8, 30, tzinfo=FUSO)
    agora = datetime(2026, 12, 23, 11, 46, tzinfo=FUSO)
    t = primeiro_no_limite("youtube", [ontem], agora)
    assert t >= ontem + timedelta(hours=24) and t.second == 0 and t - ontem < timedelta(hours=24, minutes=10)
    assert primeiro_no_limite("instagram", [ontem], agora) == agora
    assert primeiro_no_limite("youtube", [], agora) == agora
