from datetime import timedelta

import pytest
import yaml

from vnz_edits import config


# A pasta dos prontos depende de onde o projeto está em cada PC: no modelo ela só aparece comentada.
SO_NO_COMENTARIO = {"pasta_prontos"}


def test_modelo_tem_as_mesmas_chaves_do_padrao():
    texto = (config.RAIZ / "config.example.yaml").read_text(encoding="utf-8")
    assert set(yaml.safe_load(texto)) == set(config.PADRAO) - SO_NO_COMENTARIO
    assert all(f"# {k}:" in texto for k in SO_NO_COMENTARIO)


def test_modelo_tem_os_mesmos_valores_do_padrao():
    exemplo = yaml.safe_load((config.RAIZ / "config.example.yaml").read_text(encoding="utf-8"))
    assert exemplo == {k: v for k, v in config.PADRAO.items() if k not in SO_NO_COMENTARIO}


def test_ler_sem_arquivo_devolve_padrao(tmp_path):
    assert config.ler(tmp_path / "config.yaml") == config.PADRAO


def test_ler_mistura_arquivo_com_padrao(tmp_path):
    arq = tmp_path / "config.yaml"
    arq.write_text("posts_por_dia: 2\n", encoding="utf-8")
    cfg = config.ler(arq)
    assert cfg["posts_por_dia"] == 2 and cfg["horario_base"] == "19:00"


def test_ler_nao_altera_o_padrao(tmp_path):
    cfg = config.ler(tmp_path / "config.yaml")
    cfg["redes"].append("outra")
    assert config.PADRAO["redes"] == ["instagram", "youtube", "tiktok"]


def test_salvar_regras_grava_so_regras(tmp_path):
    arq = tmp_path / "config.yaml"
    cfg = config.salvar_regras({"horario_base": "20:30", "pasta_prontos": "X"}, arq)
    assert cfg["horario_base"] == "20:30"
    assert config.ler(arq)["horario_base"] == "20:30"
    assert config.ler(arq)["pasta_prontos"] == config.PADRAO["pasta_prontos"]


def test_salvar_regras_mantem_o_resto_do_arquivo(tmp_path):
    arq = tmp_path / "config.yaml"
    arq.write_text("pasta_prontos: D:\\edits\n", encoding="utf-8")
    config.salvar_regras({"carencia_min": 10}, arq)
    cfg = config.ler(arq)
    assert cfg["pasta_prontos"] == "D:\\edits" and cfg["carencia_min"] == 10


@pytest.mark.parametrize("ruim", [
    {"horario_base": "25:00"}, {"horario_base": "7h"}, {"redes": []}, {"redes": ["facebook"]},
    {"posts_por_dia": 0}, {"posts_por_dia": 4}, {"variacao_min": 61}, {"carencia_min": -1},
    {"max_agendados_por_canal": 11}, {"posts_por_dia": "dois"},
])
def test_salvar_regras_recusa_invalido(tmp_path, ruim):
    with pytest.raises(ValueError):
        config.salvar_regras(ruim, tmp_path / "config.yaml")


def test_agora_usa_horario_de_brasilia():
    assert config.agora().utcoffset() == timedelta(hours=-3)


def test_pasta_padrao_e_a_prontos_ao_lado_do_projeto_sem_caminho_pessoal():
    assert config.PADRAO["pasta_prontos"] == str(config.RAIZ.parent / "Prontos")
    for arq in ("vnz_edits/config.py", "config.example.yaml", "CLAUDE.md", "README.md"):
        assert "\\users\\" not in (config.RAIZ / arq).read_text(encoding="utf-8").lower(), arq
