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
