"""O motor: pega os edits da pasta, escreve o texto, agenda no Buffer e acompanha até sair.

A interface só chama os métodos daqui. Todo método público usa a mesma trava, então o laço de fundo
e os cliques na interface nunca mexem no mesmo edit ao mesmo tempo. A única coisa feita fora da trava
é esperar o Claude Code escrever (pode levar até 2 min), pra interface não congelar.

O plano grátis do Buffer dá ~66 requisições por dia (2.000 a cada 30 dias com 2 canais). Por isso o motor
guarda os posts lidos do Buffer e só lê de novo quando tem motivo: edit novo pra agendar, post que já devia
ter saído, ou a semana da tela velha demais. Uma leitura são 2 requisições (uma por rede).
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from typing import BinaryIO, Callable

from . import config, redes, texto
from .agenda import JANELA_LIMITE, LIMITE_24H, cabe_no_limite, primeiro_no_limite, proximo_horario
from .buffer import ErroBuffer, ErroConexao, ErroLimite, PostSumiu, SemCanal
from .config import FUSO
from .edits import DIAS, NOMES, Edit, Pasta, PostRede
from .texto import HASHTAG, MAX_LEGENDA, Texto

INTERVALO_AGENDAR = timedelta(minutes=10)   # edit novo pronto: lê o Buffer de novo se a última leitura tem 10 min
INTERVALO_CONFERIR = timedelta(hours=1)     # post que passou da hora e ainda não saiu: confere de hora em hora
INTERVALO_SEMANA = timedelta(hours=3)       # a semana da tela se renova sozinha a cada 3 h
MINIMO_FORCAR = timedelta(minutes=1)        # "Atualizar agora" lê o Buffer no máximo 1 vez por minuto
ESPERA_APOS_FALHA = timedelta(minutes=5)    # Buffer falhou: espera 5 min antes de tentar ler de novo
FOLGA_SAIR = timedelta(minutes=5)           # dá tempo do Buffer publicar antes de conferir
TOLERANCIA_ENVIO = timedelta(minutes=1)
MINIMO_MUDAR = timedelta(minutes=5)
FOLGA_RECRIAR = timedelta(minutes=2)
SUMIU_DEPOIS = timedelta(hours=1)
ESPERE_LEGENDA = "Espere o Claude terminar a legenda."
VIDEO_SUMIU = "O vídeo não está mais na pasta Prontos. Coloque de volta e clique em Tentar de novo."

log = logging.getLogger(__name__)


def _quando(iso: str) -> datetime:
    return datetime.fromisoformat(iso).astimezone(FUSO)


def _hashtags(lista: list[str]) -> list[str]:
    tags: list[str] = []
    for h in lista:
        h = (h or "").strip()
        if not h:
            continue
        if not h.startswith("#"):
            h = "#" + h
        if not HASHTAG.match(h):
            raise ValueError(f"Hashtag inválida: {h} (sem espaço nem símbolo).")
        if h.lower() in (t.lower() for t in tags):
            raise ValueError(f"Hashtag repetida: {h}.")
        tags.append(h)
    if not 4 <= len(tags) <= 5:
        raise ValueError("Use de 4 a 5 hashtags.")
    return tags


def _confirmando(rede: str) -> ValueError:
    return ValueError(f"Ainda estou confirmando o post do {NOMES[rede]} com o Buffer. Tente de novo daqui a pouco.")


class Motor:
    def __init__(self, cfg_fn: Callable[[], dict], buf, escritor: Callable[[str, dict], Texto] = texto.escrever,
                 relogio: Callable[[], datetime] = config.agora):
        self.cfg_fn, self.buf, self.escritor, self.relogio = cfg_fn, buf, escritor, relogio
        self.pasta = Pasta(cfg_fn()["pasta_prontos"])
        self.trava = threading.RLock()
        self._posts: dict[str, list[dict]] | None = None  # última leitura do Buffer, por rede
        self._lido_em: datetime | None = None
        self._falhou_em: datetime | None = None
        self._cheios: set[str] = set()  # redes que bateram no máximo de agendados desde a última leitura
        self.sem_canal: dict[str, str] = {}  # redes que não estão conectadas no Buffer, com o motivo

    # --- laço de fundo ------------------------------------------------------------------------------------------
    def ciclo(self) -> None:
        with self.trava:
            self.pasta.varrer(self.relogio())
            sem_texto = [e.id for e in self.pasta.listar() if e.origem_texto is None]
        for id in sem_texto:
            try:
                self._escrever(id, forcar=False)
            except KeyError:
                pass  # descartado no meio do caminho
        with self.trava:
            try:
                self.sincronizar()
            except ErroBuffer as e:
                log.warning("Não consegui ler o Buffer: %s", e)
            self._tratar_trocados()
            self.agendar()

    def _escrever(self, id: str, forcar: bool) -> Edit | None:
        cfg = self.cfg_fn()
        with self.trava:
            titulo = self.pasta.carregar(id).titulo
        t = self.escritor(titulo, cfg)  # fora da trava: pode demorar
        with self.trava:
            try:
                edit = self.pasta.carregar(id)
            except KeyError:
                return None  # descartado enquanto o Claude escrevia
            if not forcar and edit.origem_texto is not None:
                return edit  # o Vini escreveu à mão nesse meio tempo: vale o dele
            edit.legenda, edit.hashtags, edit.origem_texto = t.legenda, list(t.hashtags), t.origem
            self.pasta.salvar(edit)
            self._recriar_agendados(edit, cfg)
            return edit

    # --- leitura do Buffer --------------------------------------------------------------------------------------
    def _prontas(self, edits: list[Edit], cfg: dict, agora: datetime) -> list[str]:
        """Redes com edit pronto pra agendar (texto escrito, espera acabou, sem aviso)."""
        prontas = []
        for edit in edits:
            if edit.aviso or edit.origem_texto is None:
                continue
            if datetime.fromisoformat(edit.criado_em) + timedelta(minutes=cfg["carencia_min"]) > agora:
                continue
            prontas += [r for r in cfg["redes"] if edit.redes.get(r, PostRede()).status == "pendente"]
        return prontas

    def _precisa_ler(self, cfg: dict, agora: datetime) -> bool:
        edits = self.pasta.listar()
        vivos = [p for e in edits for r, p in e.redes.items() if r not in self.sem_canal]
        if any(p.status == "enviando" for p in vivos):
            return True  # um envio ficou sem resposta: só a leitura diz se o post foi criado
        todas = self._prontas(edits, cfg, agora)
        prontas = [r for r in todas if r not in self._cheios and r not in self.sem_canal]
        venceu = [_quando(p.quando) + FOLGA_SAIR for p in vivos
                  if p.status == "agendado" and p.quando and _quando(p.quando) + FOLGA_SAIR <= agora]
        if self._lido_em is None:
            return bool(prontas or venceu)
        if self._posts is not None and any(r not in self._posts for r in prontas):
            return True  # rede ligada nas regras depois da última leitura
        idade = agora - self._lido_em
        if self.sem_canal and idade >= INTERVALO_SEMANA:
            return True  # vê de vez em quando se a rede que faltava foi conectada
        if prontas and idade >= INTERVALO_AGENDAR:
            return True
        if any(self._lido_em < v for v in venceu):
            return True  # passou da hora depois da última leitura: confere já
        return bool(venceu) and idade >= INTERVALO_CONFERIR

    def sincronizar(self, forcar: bool = False) -> None:
        """Lê os posts de cada rede no Buffer (uma requisição por rede) e atualiza o que já saiu."""
        with self.trava:
            cfg, agora = self.cfg_fn(), self.relogio()
            if not forcar:
                if self._falhou_em and agora - self._falhou_em < ESPERA_APOS_FALHA:
                    return
                if not self._precisa_ler(cfg, agora):
                    return
            edits = self.pasta.listar()
            desde = agora - JANELA_LIMITE  # o limite de 24 h do Buffer precisa do que saiu desde ontem
            for e in edits:
                for p in e.redes.values():
                    if p.status in ("agendado", "enviando") and p.quando:
                        desde = min(desde, _quando(p.quando) - TOLERANCIA_ENVIO)
            posts, sem_canal = {}, {}
            try:
                for r in cfg["redes"]:
                    try:
                        posts[r] = self.buf.posts_do_canal(self.buf.canal_id(r), desde)
                    except SemCanal as e:  # essa rede fica de fora; as outras seguem
                        sem_canal[r] = str(e)
            except ErroBuffer:
                self._falhou_em = agora
                raise
            self._posts, self._lido_em, self._falhou_em, self._cheios = posts, agora, None, set()
            self.sem_canal = sem_canal
            self._aplicar_leitura(edits, agora)
            if not posts:
                raise SemCanal(" ".join(sem_canal.values()))

    def _aplicar_leitura(self, edits: list[Edit], agora: datetime) -> None:
        donos = {p.post_id for e in edits for p in e.redes.values() if p.post_id}
        for edit in edits:
            mudou = False
            for rede, p in list(edit.redes.items()):
                if rede not in self._posts:
                    continue
                lista = self._posts[rede]
                if p.status == "agendado" and p.post_id:
                    post = next((x for x in lista if x["id"] == p.post_id), None)
                    if post is None:
                        if p.quando and agora - _quando(p.quando) > SUMIU_DEPOIS:
                            p.status, p.erro, mudou = "erro", "O post não está mais no Buffer.", True
                    elif post["status"] == "sent":
                        p.status, p.link, mudou = "publicado", post.get("externalLink"), True
                    elif post["status"] == "error":
                        p.status, p.erro, mudou = "erro", post.get("erro") or "O Buffer não conseguiu publicar.", True
                elif p.status == "enviando":
                    alvo = _quando(p.quando)
                    post = next((x for x in lista if x["id"] not in donos and x.get("dueAt")
                                 and abs(_quando(x["dueAt"]) - alvo) <= TOLERANCIA_ENVIO
                                 and edit.legenda in (x.get("text") or "")), None)
                    if post:  # o Buffer criou, só a resposta se perdeu
                        edit.redes[rede] = PostRede(post_id=post["id"], quando=p.quando, status="agendado")
                        donos.add(post["id"])
                    else:  # não chegou lá: volta pra fila
                        edit.redes[rede] = PostRede()
                    mudou = True
            if mudou:
                self.pasta.salvar(edit)

    def _ocupados(self, rede: str, menos: str | None = None) -> list[datetime]:
        """Horários dos posts da rede na última leitura do Buffer (os que deram erro não contam)."""
        return [_quando(x["dueAt"]) for x in (self._posts or {}).get(rede, [])
                if x["status"] != "error" and x.get("dueAt") and x["id"] != menos]

    def _no_cache(self, rede: str, post: dict | None = None, tirar: str | None = None) -> None:
        if self._posts is None or rede not in self._posts:
            return
        if tirar:
            self._posts[rede] = [x for x in self._posts[rede] if x["id"] != tirar]
        if post:
            self._posts[rede].append(post)

    # --- agendar ------------------------------------------------------------------------------------------------
    def _criar(self, edit: Edit, rede: str, quando: datetime, cfg: dict) -> None:
        """Cria o post. Antes, marca "enviando": se a resposta se perder, a próxima leitura acha o post."""
        edit.redes[rede] = PostRede(quando=quando.isoformat(), status="enviando")
        self.pasta.salvar(edit)
        try:
            r = redes.postar(self.buf, rede, edit, self.pasta.video(edit.id), quando, cfg)
        except ErroLimite:
            edit.redes[rede] = PostRede()  # não chegou no Buffer: volta pra fila
            self.pasta.salvar(edit)
            raise
        except ErroConexao:
            raise  # fica "enviando" até a próxima leitura dizer se o post existe
        except ErroBuffer as e:
            edit.redes[rede] = PostRede(status="erro", erro=str(e))
            self.pasta.salvar(edit)
            return
        edit.redes[rede] = PostRede(post_id=r["id"], quando=quando.isoformat(), status="agendado")
        self.pasta.salvar(edit)
        self._no_cache(rede, {"id": r["id"], "status": "scheduled", "dueAt": r.get("dueAt") or quando.isoformat(),
                              "text": "", "externalLink": None, "erro": None})

    def agendar(self) -> None:
        with self.trava:
            if self._posts is None:
                return  # ainda não deu pra ler o Buffer: sem isso não dá pra saber os dias livres
            cfg, agora = self.cfg_fn(), self.relogio()
            for edit in self.pasta.listar():
                if edit.aviso or edit.origem_texto is None:
                    continue
                if datetime.fromisoformat(edit.criado_em) + timedelta(minutes=cfg["carencia_min"]) > agora:
                    continue
                try:
                    self._agendar_edit(edit, cfg, agora)
                except (ErroLimite, ErroConexao) as e:
                    log.warning("Agendamento parado até a próxima tentativa: %s", e)
                    return
                except Exception:
                    log.exception("Erro ao agendar %s", edit.id)  # um edit com problema não segura os outros

    def _agendar_edit(self, edit: Edit, cfg: dict, agora: datetime) -> None:
        for rede in cfg["redes"]:
            if edit.redes.get(rede, PostRede()).status != "pendente" or rede not in self._posts:
                continue  # já agendado, publicado, com erro (esse só volta com "tentar de novo") ou sem leitura
            if not self.pasta.video(edit.id).exists():
                edit.redes[rede] = PostRede(status="erro", erro=VIDEO_SUMIU)
                self.pasta.salvar(edit)
                continue
            ocupados = self._ocupados(rede)
            outros = [_quando(q.quando) for r, q in edit.redes.items()
                      if r != rede and q.quando and q.status in ("agendado", "publicado", "enviando")]
            quando = proximo_horario(rede, ocupados, agora, cfg, outros)
            if quando is None:
                self._cheios.add(rede)  # canal cheio: espera abrir vaga
                if rede not in edit.redes:
                    edit.redes[rede] = PostRede()
                    self.pasta.salvar(edit)
                continue
            self._criar(edit, rede, quando, cfg)

    # --- ações da interface -------------------------------------------------------------------------------------
    def atualizar_status(self) -> None:
        """"Atualizar agora": lê o Buffer já (no máximo 1 vez por minuto)."""
        with self.trava:
            if self._lido_em is None or self.relogio() - self._lido_em >= MINIMO_FORCAR:
                self.sincronizar(forcar=True)

    def importar(self, dados: BinaryIO, titulo: str) -> Edit:
        with self.trava:
            return self.pasta.importar(dados, titulo, self.relogio())

    def salvar_texto(self, id: str, titulo: str, legenda: str, hashtags: list[str]) -> Edit:
        titulo, legenda = (titulo or "").strip(), (legenda or "").strip()
        if not titulo:
            raise ValueError("O título não pode ficar vazio.")
        if not 1 <= len(legenda) <= MAX_LEGENDA:
            raise ValueError(f"A legenda precisa ter de 1 a {MAX_LEGENDA} caracteres.")
        tags = _hashtags(hashtags)
        with self.trava:
            edit = self.pasta.carregar(id)
            edit.titulo, edit.legenda, edit.hashtags, edit.origem_texto = titulo, legenda, tags, "manual"
            self.pasta.salvar(edit)
            self._recriar_agendados(edit, self.cfg_fn())
            return edit

    def reescrever(self, id: str) -> Edit:
        with self.trava:
            self.pasta.carregar(id)  # KeyError antes de chamar o Claude
        edit = self._escrever(id, forcar=True)
        if edit is None:
            raise KeyError(id)
        return edit

    def postar_agora(self, id: str) -> Edit:
        with self.trava:
            cfg, edit = self.cfg_fn(), self.pasta.carregar(id)
            if edit.origem_texto is None:
                raise ValueError(ESPERE_LEGENDA)
            if edit.aviso:
                raise ValueError(edit.aviso)
            for rede in cfg["redes"]:
                p = edit.redes.get(rede)
                if not (p and p.status == "publicado"):
                    # sai em ~2 min; o YouTube espera, se o último Short saiu há menos de 24 h
                    ocupados = self._ocupados(rede, menos=p.post_id if p else None)
                    quando = primeiro_no_limite(rede, ocupados, self.relogio() + FOLGA_RECRIAR)
                    self._trocar_post(edit, rede, quando, cfg)
            return edit

    def mudar_horario(self, id: str, rede: str, quando: datetime) -> Edit:
        with self.trava:
            cfg, edit = self.cfg_fn(), self.pasta.carregar(id)
            if rede not in NOMES:
                raise ValueError(f"Rede desconhecida: {rede}.")
            if quando.tzinfo is None:
                quando = quando.replace(tzinfo=FUSO)
            if quando < self.relogio() + MINIMO_MUDAR:
                raise ValueError("Escolha um horário daqui a pelo menos 5 minutos.")
            ja_saiu = ValueError(f"Esse post já saiu no {NOMES[rede]}: não dá pra mudar o horário.")
            p = edit.redes.get(rede)
            if p and p.status == "publicado":
                raise ja_saiu
            if edit.origem_texto is None:
                raise ValueError(ESPERE_LEGENDA)
            ocupados = self._ocupados(rede, menos=p.post_id if p else None)
            if not cabe_no_limite(rede, ocupados, quando):
                livre = primeiro_no_limite(rede, ocupados, quando).astimezone(FUSO)
                limite = LIMITE_24H[rede]
                raise ValueError(f"O Buffer só deixa sair {limite} post{'s' if limite > 1 else ''} do {NOMES[rede]} "
                                 f"a cada 24 h. A partir desse horário, o primeiro livre é "
                                 f"{DIAS[livre.weekday()]} {livre:%d/%m} às {livre:%H:%M}.")
            if self._trocar_post(edit, rede, quando.astimezone(FUSO), cfg) == "publicado":
                raise ja_saiu
            return edit

    def descartar(self, id: str) -> None:
        with self.trava:
            edit = self.pasta.carregar(id)
            for rede, p in list(edit.redes.items()):
                if p.status == "enviando":
                    raise _confirmando(rede)
                if p.status == "agendado" and p.post_id:
                    try:
                        self.buf.apagar_post(p.post_id)  # se falhar, não descarta: melhor que deixar o post sair
                    except PostSumiu:
                        pass
                    self._no_cache(rede, tirar=p.post_id)
                    edit.redes[rede] = PostRede()
                    self.pasta.salvar(edit)
            self.pasta.descartar(id)

    def tentar_de_novo(self, id: str, rede: str) -> Edit:
        with self.trava:
            edit = self.pasta.carregar(id)
            p = edit.redes.get(rede)
            if p and p.status == "erro":
                edit.redes[rede] = PostRede()
                self.pasta.salvar(edit)
            try:
                self.sincronizar()
            except ErroBuffer:
                if self._posts is None:
                    raise
            self.agendar()
            return self.pasta.carregar(id)

    def itens_semana(self) -> list[dict]:
        """Tudo que está no Buffer das redes ligadas (inclusive o que o Vini agendou à mão), pra agenda.semana."""
        with self.trava:
            cfg, agora = self.cfg_fn(), self.relogio()
            velha = self._lido_em is None or agora - self._lido_em >= INTERVALO_SEMANA
            falhou_agora = self._falhou_em and agora - self._falhou_em < ESPERA_APOS_FALHA
            if velha and not falhou_agora:
                try:
                    self.sincronizar(forcar=True)
                except ErroBuffer:
                    if self._posts is None:
                        raise
            if self._posts is None:
                raise ErroBuffer("Ainda não consegui ler o Buffer. Tente de novo em alguns minutos.")
            donos = {p.post_id: e for e in self.pasta.listar() for p in e.redes.values() if p.post_id}
            itens = []
            for rede in cfg["redes"]:
                for post in self._posts.get(rede, []):
                    if post["status"] == "error" or not post.get("dueAt"):
                        continue
                    dono = donos.get(post["id"])
                    if dono:
                        titulo = dono.titulo
                    else:
                        linhas = (post.get("text") or "").strip().splitlines()
                        titulo = linhas[0][:40] if linhas else "(post sem texto)"
                    itens.append({"rede": rede, "quando": _quando(post["dueAt"]), "titulo": titulo,
                                  "status": "publicado" if post["status"] == "sent" else "agendado",
                                  "edit_id": dono.id if dono else None})
            return itens

    # --- apoio --------------------------------------------------------------------------------------------------
    def _tirar_post(self, edit: Edit, rede: str) -> str:
        """Tira do Buffer o post agendado da rede, conferindo antes se ele já não saiu.

        Devolve "publicado" (já tinha saído: não mexe), "saindo" (a hora já passou e o Buffer ainda está
        publicando: mexer agora poderia postar duas vezes) ou "tirado". Se o Buffer falhar, a exceção sobe
        e nada muda: o post antigo continua valendo.
        """
        p = edit.redes[rede]
        try:
            visto = self.buf.ver_post(p.post_id)
        except PostSumiu:
            visto = None
        if visto and visto["status"] == "sent":
            edit.redes[rede] = PostRede(post_id=p.post_id, quando=p.quando, status="publicado",
                                        link=visto.get("externalLink"))
            self.pasta.salvar(edit)
            return "publicado"
        if visto and visto["status"] != "error" and p.quando and _quando(p.quando) <= self.relogio():
            return "saindo"
        if visto:
            try:
                self.buf.apagar_post(p.post_id)
            except PostSumiu:
                pass
        self._no_cache(rede, tirar=p.post_id)
        edit.redes[rede] = PostRede()
        self.pasta.salvar(edit)
        return "tirado"

    def _tratar_trocados(self) -> None:
        """Vídeo novo com o mesmo título: tira do Buffer o que ainda não saiu, pra agendar de novo com o vídeo novo."""
        for edit in self.pasta.listar():
            if not edit.video_trocado or any(p.status == "enviando" for p in edit.redes.values()):
                continue
            try:
                for rede, p in list(edit.redes.items()):
                    if p.status == "agendado" and p.post_id:
                        self._tirar_post(edit, rede)
                    elif p.status == "erro":
                        edit.redes[rede] = PostRede()
            except ErroBuffer as e:
                log.warning("Vídeo trocado de %s fica pro próximo ciclo: %s", edit.id, e)
                continue
            edit.video_trocado = False
            self.pasta.salvar(edit)

    def _recriar_agendados(self, edit: Edit, cfg: dict) -> None:
        """Texto mudou: o Buffer guarda o texto velho, então apaga e cria de novo no mesmo horário."""
        agora = self.relogio()
        for rede, p in list(edit.redes.items()):
            if p.status == "agendado" and p.post_id:
                try:
                    self._trocar_post(edit, rede, max(_quando(p.quando), agora + FOLGA_RECRIAR), cfg)
                except ErroBuffer as e:
                    raise ErroBuffer(f"O texto foi salvo, mas o post do {NOMES[rede]} no Buffer continua com o "
                                     f"texto antigo ({e}). Salve de novo daqui a pouco.") from e

    def _trocar_post(self, edit: Edit, rede: str, quando: datetime | None, cfg: dict) -> str:
        """Troca o post da rede por um novo (quando=None: sai em ~2 min). Devolve o que aconteceu."""
        p = edit.redes.get(rede)
        if p and p.status == "enviando":
            raise _confirmando(rede)
        if p and p.status == "agendado" and p.post_id:
            situacao = self._tirar_post(edit, rede)
            if situacao != "tirado":
                return situacao
        self._criar(edit, rede, quando or self.relogio() + FOLGA_RECRIAR, cfg)
        return "criado"
