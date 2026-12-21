"""Liga o app: python -m vnz_edits (o abrir.cmd faz isso e abre o navegador)."""
import logging

import uvicorn
from dotenv import load_dotenv

from . import buffer, config
from .app import criar_app
from .motor import Motor


class SemConexaoFechada(logging.Filter):
    """No Windows, o asyncio registra um erro toda vez que o navegador fecha a conexão do vídeo. Não é erro do app."""

    def filter(self, registro: logging.LogRecord) -> bool:
        return not (registro.exc_info and isinstance(registro.exc_info[1], ConnectionResetError))


def main() -> None:
    load_dotenv(config.RAIZ / ".env")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.FileHandler(config.RAIZ / "vnz-edits.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    logging.getLogger("asyncio").addFilter(SemConexaoFechada())
    cfg = config.ler()
    motor = Motor(config.ler, buffer.do_ambiente())
    print(f"VnZ Edits rodando em http://127.0.0.1:{cfg['porta']}  (feche esta janela pra desligar)")
    uvicorn.run(criar_app(motor), host="127.0.0.1", port=cfg["porta"], log_level="warning")


if __name__ == "__main__":
    main()
