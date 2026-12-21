import json
import subprocess

import pytest

from vnz_edits import config
from vnz_edits.texto import Texto, escrever, ler_resposta, montar_pedido, texto_modelo

BOA = '{"legenda": "boa", "hashtags": ["#a", "#b", "#c", "#d"]}'


def test_ler_resposta_aceita_json_com_cercas():
    saida = ('Aqui:\n```json\n{"legenda": " a resenha mais caótica do ano 😂 ", '
             '"hashtags": ["#Resenha", "#dg", "#batidao", "#edit"]}\n```')
    assert ler_resposta(saida) == Texto("a resenha mais caótica do ano 😂", ["#resenha", "#dg", "#batidao", "#edit"],
                                        "claude")


def test_ler_resposta_tira_hashtag_repetida_e_aceita_acento():
    saida = '{"legenda": "x", "hashtags": ["#Japão", "#japão", "#a", "#b", "#c"]}'
    assert ler_resposta(saida).hashtags == ["#japão", "#a", "#b", "#c"]


@pytest.mark.parametrize("saida", [
    "não sei",
    '{"legenda": "", "hashtags": ["#a","#b","#c","#d"]}',
    '{"legenda": "x", "hashtags": ["#a","#b","#c"]}',
    '{"legenda": "x", "hashtags": ["#a","#b","#c","#d","#e","#f"]}',
    '{"legenda": "x", "hashtags": ["a","#b","#c","#d"]}',
    '{"legenda": "x", "hashtags": ["#com espaço","#b","#c","#d"]}',
    json.dumps({"legenda": "x" * 151, "hashtags": ["#a", "#b", "#c", "#d"]}),
    '{"legenda": 5, "hashtags": ["#a","#b","#c","#d"]}',
    '{"legenda": "x", "hashtags": "#a #b #c #d"}',
    '["#a"]',
])
def test_ler_resposta_recusa_fora_do_formato(saida):
    with pytest.raises(ValueError):
        ler_resposta(saida)


def test_texto_modelo():
    t = texto_modelo("Resenha 011", config.PADRAO)
    assert t == Texto("Resenha 011 🔥 qual parte você mais curtiu?", config.PADRAO["hashtags_padrao"], "modelo")


def test_montar_pedido_leva_titulo_e_canal():
    p = montar_pedido("Coringa no Japão", "Canal de edits")
    assert "Coringa no Japão" in p and "Canal de edits" in p and "JSON" in p


def test_escrever_usa_claude_quando_responde():
    chamadas = []

    def rodar(args, **kw):
        chamadas.append((args, kw))
        return subprocess.CompletedProcess(args, 0, stdout=BOA, stderr="")

    t = escrever("Coringa no Japão", config.PADRAO, rodar=rodar, claude="claude.exe")
    assert t == Texto("boa", ["#a", "#b", "#c", "#d"], "claude")
    args, kw = chamadas[0]
    assert args[:2] == ["claude.exe", "-p"]
    assert args[3:] == ["--output-format", "text", "--tools", "", "--strict-mcp-config"]
    assert "Coringa no Japão" in args[2] and config.PADRAO["descricao_canal"] in args[2]
    assert kw["timeout"] == 120


def _rodar_que(comportamento):
    def rodar(args, **kw):
        if comportamento == "timeout":
            raise subprocess.TimeoutExpired(args, 120)
        if comportamento == "codigo_1":
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="Not logged in")
        if comportamento == "sem_arquivo":
            raise FileNotFoundError(args[0])
        return subprocess.CompletedProcess(args, 0, stdout="não consegui", stderr="")
    return rodar


@pytest.mark.parametrize("caso", ["timeout", "codigo_1", "sem_arquivo", "lixo"])
def test_escrever_cai_no_modelo_quando_claude_falha(caso):
    t = escrever("Resenha 011", config.PADRAO, rodar=_rodar_que(caso), claude="claude.exe")
    assert t.origem == "modelo" and t.legenda.startswith("Resenha 011")


def test_escrever_sem_claude_instalado_usa_modelo():
    def rodar(*a, **kw):
        raise AssertionError("não devia chamar")
    assert escrever("X", config.PADRAO, rodar=rodar, claude=None).origem == "modelo"
