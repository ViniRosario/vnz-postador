"""Cliente da API do Buffer (GraphQL em api.buffer.com + upload de vídeo em uploads.buffer.com).

Referência: https://developers.buffer.com/reference.html (chave: publish.buffer.com → Settings → API).
Adaptado do postador do VnZ Cortes. Existe também a mutation editPost (id, dueAt, assets…), ainda não usada:
pra mudar texto ou horário o app apaga o post e cria de novo.
"""
from __future__ import annotations

import base64
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import config
from .edits import NOMES

API = "https://api.buffer.com"
UPLOAD = "https://uploads.buffer.com/uploads"
LIMITE_BYTES = 100 * 1024 * 1024
SEM_CHAVE = "Falta BUFFER_ACCESS_TOKEN no .env (Buffer → Settings → API → Create a new API key)."
CHAVE_RECUSADA = "O Buffer recusou a chave (401). Confira o BUFFER_ACCESS_TOKEN no .env."
POR_PAGINA = 100


class ErroBuffer(RuntimeError):
    pass


class ErroLimite(ErroBuffer):
    """O Buffer pediu pra esperar (429). Nenhuma chamada sai até a pausa acabar."""


class ErroConexao(ErroBuffer):
    """Sem resposta do Buffer (internet, tempo esgotado, erro 5xx): não dá pra saber se o pedido foi feito."""


class SemCanal(ErroBuffer):
    """A rede não está conectada no Buffer. As outras redes seguem normais."""


class PostSumiu(ErroBuffer):
    """O post não existe mais no Buffer."""


STATUS_TODOS = ("draft", "error", "needs_approval", "scheduled", "sending", "sent")


def _nao_achou(msg: str | None) -> bool:
    return "not found" in str(msg or "").lower()


class Enum(str):
    """Valor de enum do GraphQL: vai sem aspas na consulta (ex.: customScheduled)."""


def _literal(v) -> str:
    """Converte dict/list/str/bool/número/Enum em literal de input GraphQL."""
    if isinstance(v, Enum):
        return str(v)
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {_literal(x)}" for k, x in v.items() if x is not None) + "}"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_literal(x) for x in v) + "]"
    raise TypeError(f"tipo não suportado: {type(v)}")


def _utc(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def normalizar_status(status: str | None) -> str:
    """sent e error ficam como estão; o resto (scheduled, sending, draft, needs_approval) conta como agendado."""
    return status if status in ("sent", "error") else "scheduled"


def inicio_de_hoje() -> datetime:
    return config.agora().replace(hour=0, minute=0, second=0, microsecond=0)


class Buffer:
    def __init__(self, token: str, organizacao_id: str | None = None, canais_fixos: dict[str, str] | None = None,
                 sessao=requests):
        self.token = (token or "").strip()
        self._org = organizacao_id or None
        self.canais_fixos = {k: v for k, v in (canais_fixos or {}).items() if v}
        self.sessao = sessao
        self._canais: list[dict] | None = None
        self._assets: dict[tuple[str, float], str] = {}
        self._pausa_ate = 0.0
        self._conferido = False         # o Buffer já respondeu alguma vez com esta chave
        self._queda: str | None = None  # o que deu errado na última chamada (some quando uma der certo)

    def _limite(self, r) -> ErroLimite:
        try:
            espera = max(1, int(float(r.headers.get("Retry-After", "60"))))
        except (TypeError, ValueError):
            espera = 60
        self._pausa_ate = time.time() + espera
        return ErroLimite(f"Buffer: limite de requisições atingido, tente de novo em {espera}s.")

    def _enviar(self, url: str, **kw):
        """Toda chamada passa aqui: respeita a pausa pedida pelo Buffer e traduz queda de conexão."""
        if time.time() < self._pausa_ate:
            falta = int(self._pausa_ate - time.time()) + 1
            raise ErroLimite(f"Buffer: limite de requisições atingido, tente de novo em {falta}s.")
        try:
            r = self.sessao.post(url, **kw)
        except requests.RequestException as e:
            self._queda = f"Sem conexão com o Buffer ({type(e).__name__})."
            raise ErroConexao(self._queda) from e
        if r.status_code == 429:
            erro = self._limite(r)
            self._queda = str(erro)
            raise erro
        if r.status_code >= 500:
            self._queda = f"O Buffer está fora do ar agora (erro {r.status_code})."
            raise ErroConexao(self._queda)
        if r.status_code == 401:
            self._queda = CHAVE_RECUSADA
        else:
            self._queda, self._conferido = None, True
        return r

    # --- base ---------------------------------------------------------------------------------------------------
    def _cabecalho(self) -> dict:
        if not self.token:
            raise ErroBuffer(SEM_CHAVE)
        return {"Authorization": f"Bearer {self.token}"}

    def gql(self, consulta: str) -> dict:
        r = self._enviar(API, json={"query": consulta}, timeout=60,
                         headers={**self._cabecalho(), "Content-Type": "application/json"})
        if r.status_code == 401:
            raise ErroBuffer(CHAVE_RECUSADA)
        r.raise_for_status()
        corpo = r.json()
        if corpo.get("errors"):
            raise ErroBuffer("Buffer: " + "; ".join(e.get("message", str(e)) for e in corpo["errors"]))
        return corpo["data"]

    def organizacao_id(self) -> str:
        if not self._org:
            orgs = self.gql("query { account { organizations { id name } } }")["account"]["organizations"]
            if not orgs:
                raise ErroBuffer("Nenhuma organização na conta do Buffer.")
            self._org = orgs[0]["id"]
        return self._org

    def situacao(self) -> tuple[bool, str]:
        """Pro topo da tela. Confere a chave uma vez; depois só repete o resultado da última chamada."""
        if not self.token:
            return False, SEM_CHAVE
        if not self._conferido and self._queda is None:
            try:
                orgs = self.gql("query { account { organizations { id name } } }")["account"]["organizations"]
                if not self._org and orgs:
                    self._org = orgs[0]["id"]
            except ErroBuffer as e:
                return False, str(e)
            except Exception as e:  # resposta estranha
                return False, f"Sem conexão com o Buffer ({type(e).__name__})."
        if self._queda:
            return False, self._queda
        return True, "Buffer conectado"

    # --- canais -------------------------------------------------------------------------------------------------
    def canal_id(self, rede: str) -> str:
        if rede in self.canais_fixos:
            return self.canais_fixos[rede]
        if self._canais is None:
            q = (f"query {{ channels(input: {{organizationId: {_literal(self.organizacao_id())}}}) "
                 "{ id name displayName service isQueuePaused isDisconnected } }")
            self._canais = self.gql(q)["channels"]
        achados = [c for c in self._canais if str(c.get("service", "")).lower() == rede]
        if not achados or achados[0].get("isDisconnected"):
            self._canais = None  # pergunta de novo da próxima vez: o Vini pode ter conectado
        if not achados:
            raise SemCanal(f"Nenhum canal de {NOMES[rede]} conectado no Buffer. Conecte em publish.buffer.com.")
        if achados[0].get("isDisconnected"):
            raise SemCanal(f"O canal de {NOMES[rede]} está desconectado no Buffer: reconecte em publish.buffer.com.")
        return achados[0]["id"]

    # --- vídeo e posts ------------------------------------------------------------------------------------------
    def enviar_video(self, caminho: Path) -> str:
        """Sobe o .mp4 pro Buffer uma vez por arquivo (mesmo postando em várias redes) e devolve o id do asset."""
        caminho = Path(caminho)
        st = caminho.stat()
        chave = (str(caminho), st.st_mtime)
        if chave in self._assets:
            return self._assets[chave]
        if st.st_size > LIMITE_BYTES:
            raise ErroBuffer("Vídeo maior que 100 MB: o Buffer não aceita. Exporte com tamanho menor.")
        b64 = lambda s: base64.b64encode(s.encode("utf-8")).decode()  # noqa: E731
        with open(caminho, "rb") as f:
            r = self._enviar(UPLOAD, data=f, timeout=600, headers={
                **self._cabecalho(),
                "Tus-Resumable": "1.0.0",
                "Content-Type": "application/offset+octet-stream",
                "Upload-Length": str(st.st_size),
                "Upload-Metadata": f"filename {b64(caminho.name)},organizationId {b64(self.organizacao_id())}",
            })
        if r.status_code not in (200, 201, 202):
            raise ErroBuffer(f"Upload do vídeo falhou ({r.status_code}): {r.text[:300]}")
        dados = r.json()
        if dados.get("status") == "failed":
            raise ErroBuffer("O Buffer não conseguiu processar o vídeo.")
        self._assets[chave] = dados["id"]
        return dados["id"]

    def criar_post(self, canal: str, texto: str, video: Path, metadata: dict,
                   quando: datetime | None = None) -> dict:
        """Agenda o vídeo no canal. Sem horário: sai daqui a ~2 min. Devolve {"id", "dueAt"}."""
        asset = self.enviar_video(Path(video))
        quando = quando or datetime.now(timezone.utc) + timedelta(minutes=2)
        entrada = {
            "channelId": canal,
            "text": texto,
            "schedulingType": Enum("automatic"),
            "mode": Enum("customScheduled"),
            "dueAt": _utc(quando),
            "assets": [{"video": {"id": asset, "metadata": {"thumbnailOffset": 1000}}}],
            "metadata": metadata,
        }
        q = (f"mutation {{ createPost(input: {_literal(entrada)}) {{ __typename "
             "... on PostActionSuccess { post { id status dueAt } } ... on MutationError { message } } }")
        for tentativa in range(6):
            res = self.gql(q)["createPost"]
            if "post" in res:
                return {"id": res["post"]["id"], "dueAt": res["post"]["dueAt"]}
            msg = res.get("message") or res.get("__typename")
            if "process" in str(msg).lower() and tentativa < 5:  # vídeo recém-enviado ainda processando
                time.sleep(15)
                continue
            raise ErroBuffer(f"O Buffer recusou o post: {msg}")
        raise ErroBuffer("Buffer: o vídeo não terminou de processar a tempo.")

    def ver_post(self, post_id: str) -> dict:
        q = (f"query {{ post(input: {{id: {_literal(post_id)}}}) "
             "{ id status dueAt sentAt externalLink error { message } } }")
        try:
            p = self.gql(q)["post"]
        except ErroBuffer as e:
            if type(e) is ErroBuffer and _nao_achou(e):
                raise PostSumiu("O post não está mais no Buffer.") from e
            raise
        if p is None:
            raise PostSumiu("O post não está mais no Buffer.")
        return {"id": p["id"], "status": normalizar_status(p.get("status")), "dueAt": p.get("dueAt"),
                "sentAt": p.get("sentAt"), "externalLink": p.get("externalLink"),
                "erro": (p.get("error") or {}).get("message")}

    def apagar_post(self, post_id: str) -> None:
        q = (f"mutation {{ deletePost(input: {{id: {_literal(post_id)}}}) {{ __typename "
             "... on DeletePostSuccess { id } ... on MutationError { message } } }")
        res = self.gql(q)["deletePost"]
        if res.get("__typename") != "DeletePostSuccess":
            if _nao_achou(res.get("message")) or res.get("__typename") == "NotFoundError":
                raise PostSumiu("O post não está mais no Buffer.")
            raise ErroBuffer(f"O Buffer não apagou o post: {res.get('message') or res.get('__typename')}")

    def posts_do_canal(self, canal: str, desde: datetime | None = None) -> list[dict]:
        """Posts do canal com data de hoje (ou de `desde`) em diante, inclusive os feitos à mão no site."""
        entrada = {"organizationId": self.organizacao_id(),
                   "filter": {"channelIds": [canal], "status": [Enum(s) for s in STATUS_TODOS],
                              "dueAt": {"start": _utc(desde or inicio_de_hoje())}}}
        posts, depois = [], None
        while True:
            pagina = f"first: {POR_PAGINA}" + (f", after: {_literal(depois)}" if depois else "")
            q = (f"query {{ posts({pagina}, input: {_literal(entrada)}) "
                 "{ edges { node { id status dueAt text externalLink error { message } } } "
                 "pageInfo { hasNextPage endCursor } } }")
            res = self.gql(q)["posts"]
            posts += [{"id": n["id"], "status": normalizar_status(n.get("status")), "dueAt": n.get("dueAt"),
                       "text": n.get("text") or "", "externalLink": n.get("externalLink"),
                       "erro": (n.get("error") or {}).get("message")} for n in (e["node"] for e in res["edges"])]
            if not res["pageInfo"]["hasNextPage"]:
                return posts
            depois = res["pageInfo"]["endCursor"]


def do_ambiente():
    """Buffer de verdade (chave do .env) ou o de mentira, com MODO_SIMULACAO=sim."""
    if os.getenv("MODO_SIMULACAO", "").strip().lower() in ("sim", "s", "1", "true"):
        from .simulacao import BufferFalso
        return BufferFalso(arquivo=config.RAIZ / "simulacao.json")
    return Buffer(os.getenv("BUFFER_ACCESS_TOKEN", ""), os.getenv("BUFFER_ORGANIZATION_ID", "").strip() or None,
                  {"instagram": os.getenv("BUFFER_CANAL_INSTAGRAM", "").strip(),
                   "youtube": os.getenv("BUFFER_CANAL_YOUTUBE", "").strip(),
                   "tiktok": os.getenv("BUFFER_CANAL_TIKTOK", "").strip()})
