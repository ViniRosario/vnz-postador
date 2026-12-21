"""Servidor local da interface (só em 127.0.0.1). As rotas chamam o Motor; um laço de fundo roda o ciclo a cada minuto."""
from __future__ import annotations

import logging
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import requests
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, texto
from .agenda import semana
from .buffer import ErroBuffer
from .config import FUSO
from .edits import Edit, JaPublicado, PostRede, situacao
from .simulacao import BufferFalso

WEB = config.RAIZ / "web"
CABECALHO = "X-VnZ-Edits"
HOSTS = ("127.0.0.1", "localhost")
NAO_ACHEI = "Edit não encontrado."
SEM_INTERNET = "Sem conexão com o Buffer. Confira a internet."
log = logging.getLogger("vnz_edits")


class TextoIn(BaseModel):
    titulo: str
    legenda: str
    hashtags: list[str]


class HorarioIn(BaseModel):
    rede: str
    quando: str


class RedeIn(BaseModel):
    rede: str


def _mensagem(e: Exception) -> str:
    if isinstance(e, ErroBuffer):
        return str(e)
    if isinstance(e, requests.RequestException):
        return SEM_INTERNET
    return f"Erro inesperado ({type(e).__name__}): veja o vnz-edits.log."


def _chamar(fn, *args):
    """Roda uma ação do motor e traduz o erro pra resposta da interface."""
    try:
        return fn(*args)
    except KeyError:
        raise HTTPException(404, NAO_ACHEI)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (ErroBuffer, requests.RequestException) as e:
        raise HTTPException(502, _mensagem(e))


def edit_json(e: Edit, cfg: dict, agora: datetime, sem_canal: dict[str, str] | None = None) -> dict:
    codigo, chip = situacao(e, agora, cfg["carencia_min"])
    redes = {}
    for rede in dict.fromkeys([*cfg["redes"], *e.redes]):
        p = e.redes.get(rede) or PostRede()
        redes[rede] = {"status": p.status, "quando": p.quando, "link": p.link, "erro": p.erro,
                       "sem_canal": (sem_canal or {}).get(rede)}
    return {"id": e.id, "titulo": e.titulo, "legenda": e.legenda, "hashtags": e.hashtags,
            "origem_texto": e.origem_texto, "aviso": e.aviso, "situacao": {"codigo": codigo, "texto": chip},
            "redes": redes, "video_url": f"/midia/{quote(e.id, safe='')}"}


def criar_app(motor, iniciar_laco: bool = True, arq_config: Path = config.ARQ_CONFIG,
              intervalo: float = 60) -> FastAPI:
    app = FastAPI(title="VnZ Edits Postador", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.acordar = threading.Event()
    app.state.parar = threading.Event()
    app.state.erro_ciclo = None

    @app.middleware("http")
    async def so_deste_pc(request: Request, call_next):
        # Host estranho = outra página tentando falar com o app (DNS rebinding); sem o cabeçalho = pedido de outro site.
        if request.headers.get("host", "").rsplit(":", 1)[0] not in HOSTS:
            return JSONResponse({"detail": "Pedido recusado."}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get(CABECALHO) != "1":
            return JSONResponse({"detail": "Pedido recusado."}, status_code=403)
        resposta = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/web/"):
            resposta.headers["Cache-Control"] = "no-cache"  # senão a tela antiga continua depois de atualizar o app
        return resposta

    def _edit(e: Edit) -> dict:
        return edit_json(e, motor.cfg_fn(), motor.relogio(), motor.sem_canal)

    # --- páginas e vídeo ----------------------------------------------------------------------------------------
    app.mount("/web", StaticFiles(directory=WEB), name="web")

    @app.get("/", include_in_schema=False)
    def inicio():
        return FileResponse(WEB / "index.html")

    @app.get("/midia/{id}")
    def midia(id: str):
        try:
            video = motor.pasta.video(id)
        except KeyError:
            raise HTTPException(404, NAO_ACHEI)
        if not video.exists():
            raise HTTPException(404, NAO_ACHEI)
        return FileResponse(video, media_type="video/mp4")

    # --- estado -------------------------------------------------------------------------------------------------
    @app.get("/api/estado")
    def estado():
        ok, txt = motor.buf.situacao()
        claude = texto.achar_claude()
        return {"buffer": {"ok": ok, "texto": txt},
                "claude": {"ok": bool(claude),
                           "texto": "Claude Code pronto pra escrever as legendas" if claude
                           else "Claude Code não encontrado: vou usar a legenda-modelo"},
                "pasta": str(motor.pasta.raiz), "simulacao": isinstance(motor.buf, BufferFalso),
                "erro_ciclo": app.state.erro_ciclo}

    @app.get("/api/edits")
    def listar():
        cfg, agora = motor.cfg_fn(), motor.relogio()
        return [edit_json(e, cfg, agora, motor.sem_canal) for e in reversed(motor.pasta.listar())]

    @app.get("/api/semana")
    def ver_semana():
        return semana(motor.relogio(), _chamar(motor.itens_semana))

    @app.post("/api/atualizar")
    def atualizar():
        _chamar(motor.ciclo)
        _chamar(motor.atualizar_status)
        return {"ok": True}

    # --- edits --------------------------------------------------------------------------------------------------
    @app.post("/api/edits")
    def enviar(arquivo: UploadFile = File(...), titulo: str = Form("")):
        nome = Path(arquivo.filename or "")
        if nome.suffix.lower() != ".mp4":
            raise HTTPException(400, "Envie um vídeo .mp4.")
        try:
            e = motor.importar(arquivo.file, titulo.strip() or nome.stem)
        except JaPublicado as erro:
            raise HTTPException(409, str(erro))
        except ValueError as erro:
            raise HTTPException(400, str(erro))
        app.state.acordar.set()  # o laço já começa a escrever a legenda
        return _edit(e)

    @app.put("/api/edits/{id}/texto")
    def salvar_texto(id: str, corpo: TextoIn):
        return _edit(_chamar(motor.salvar_texto, id, corpo.titulo, corpo.legenda, corpo.hashtags))

    @app.post("/api/edits/{id}/reescrever")
    def reescrever(id: str):
        return _edit(_chamar(motor.reescrever, id))

    @app.post("/api/edits/{id}/postar-agora")
    def postar_agora(id: str):
        return _edit(_chamar(motor.postar_agora, id))

    @app.put("/api/edits/{id}/horario")
    def mudar_horario(id: str, corpo: HorarioIn):
        try:
            quando = datetime.fromisoformat(corpo.quando)
        except ValueError:
            raise HTTPException(400, "Horário inválido.")
        if quando.tzinfo is None:
            quando = quando.replace(tzinfo=FUSO)
        return _edit(_chamar(motor.mudar_horario, id, corpo.rede, quando))

    @app.post("/api/edits/{id}/tentar")
    def tentar(id: str, corpo: RedeIn):
        return _edit(_chamar(motor.tentar_de_novo, id, corpo.rede))

    @app.post("/api/edits/{id}/descartar")
    def descartar(id: str):
        _chamar(motor.descartar, id)
        return {"ok": True}

    # --- regras -------------------------------------------------------------------------------------------------
    @app.get("/api/regras")
    def ler_regras():
        cfg = motor.cfg_fn()
        return {k: cfg[k] for k in config.CHAVES_REGRAS}

    @app.put("/api/regras")
    def salvar_regras(novas: dict = Body(...)):
        try:
            cfg = config.salvar_regras(novas, arq_config)
        except ValueError as e:
            raise HTTPException(400, str(e))
        app.state.acordar.set()
        return {k: cfg[k] for k in config.CHAVES_REGRAS}

    # --- laço de fundo ------------------------------------------------------------------------------------------
    def laco():
        while not app.state.parar.is_set():
            try:
                motor.ciclo()
                app.state.erro_ciclo = None
            except Exception as e:  # o laço nunca morre: tenta de novo no próximo minuto
                log.exception("O ciclo falhou")
                app.state.erro_ciclo = _mensagem(e)
            app.state.acordar.wait(intervalo)
            app.state.acordar.clear()

    if iniciar_laco:
        threading.Thread(target=laco, name="ciclo", daemon=True).start()
    return app
