import logging
import sys

from vnz_edits.__main__ import SemConexaoFechada


def _registro(erro):
    try:
        raise erro
    except Exception:
        return logging.LogRecord("asyncio", logging.ERROR, __file__, 1, "Exception in callback", None, sys.exc_info())


def test_filtro_tira_o_ruido_do_windows_quando_o_navegador_fecha_o_video():
    filtro = SemConexaoFechada()
    assert filtro.filter(_registro(ConnectionResetError(10054, "fechada pelo host remoto"))) is False
    assert filtro.filter(_registro(RuntimeError("erro de verdade"))) is True
    assert filtro.filter(logging.LogRecord("asyncio", logging.WARNING, __file__, 1, "aviso", None, None)) is True


def test_porta_ocupada_quer_dizer_que_o_app_ja_esta_aberto():
    import socket
    from vnz_edits.__main__ import porta_ocupada
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    porta = s.getsockname()[1]
    try:
        assert porta_ocupada(porta) is True
    finally:
        s.close()
    assert porta_ocupada(porta) is False


def test_segunda_janela_avisa_e_nao_roda_o_ciclo(monkeypatch, capsys):
    from vnz_edits import __main__ as principal
    monkeypatch.setattr(principal, "porta_ocupada", lambda porta: True)
    monkeypatch.setattr(principal, "Motor", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não devia criar o motor")))
    monkeypatch.setattr(principal.uvicorn, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não devia subir")))
    principal.main()
    assert "já está aberto" in capsys.readouterr().out
