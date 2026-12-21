# VnZ Edits Postador — plano de construção

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** App local que recebe os edits do VnZ Edits (upload na interface ou pasta), escreve legenda e hashtags com o Claude Code e agenda Reels e Shorts pelo Buffer, mostrando tudo numa tela única.

**Architecture:** Pacote Python `vnz_edits` com módulos pequenos e puros (config, edits, texto, agenda, redes) e um `Motor` que orquestra tudo com dependências injetadas (Buffer, escritor, relógio), pra testar sem rede. FastAPI serve a API e o front (HTML/CSS/JS puro, sem build); um laço em segundo plano roda `Motor.ciclo()` a cada 60 s enquanto o app está aberto. Um `BufferFalso` serve aos testes e a um modo de simulação.

**Tech Stack:** Python 3.12, FastAPI + uvicorn, python-multipart, requests, python-dotenv, pyyaml; testes com pytest + httpx (TestClient).

**Spec:** `docs/superpowers/specs/2026-12-21-vnz-edits-postador-design.md`

## Global Constraints

- Raiz do projeto: `C:\Users\vinic\OneDrive\Documentos\VnZ Edits\vnz-edits-postador`. Python 3.12 (`py -3.12`). Ambiente em `.venv`.
- Dependências: `fastapi`, `uvicorn[standard]`, `python-multipart`, `requests`, `python-dotenv`, `pyyaml` (`requirements.txt`); `pytest`, `httpx` (`requirements-dev.txt`). Nada além disso.
- Código, nomes, mensagens, interface e README em português do Brasil.
- Fuso fixo: horário de Brasília, `UTC−3` (`config.FUSO`). Todo `datetime` é com fuso.
- Nenhum teste fala com o Buffer nem com o Claude Code de verdade.
- Segredos só no `.env` (modelo `.env.example`). Nunca commitar `.env`, `config.yaml`, vídeos, `simulacao.json`, `.superpowers/`, `.venv/`.
- Não alterar nada em `C:\Users\vinic\OneDrive\Documentos\VnZ Cortes\` (só ler, pra adaptar).
- Não fazer `git push` nem criar repositório no GitHub sem o Vini aprovar.
- O app escuta só em `127.0.0.1`, porta `8766`.
- O título é sempre o do Vini: nada no código reescreve `Edit.titulo` além da ação "Salvar texto".
- Limites: legenda 1–150 caracteres; 4 ou 5 hashtags; título do YouTube ≤ 100; texto do Instagram ≤ 2200; descrição do YouTube ≤ 5000; vídeo ≤ 100 MB; só `.mp4`.
- Toda mensagem de commit termina com a linha `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Testes: `.venv\Scripts\python -m pytest -q` na raiz.

## Review Focus

1. **Título com caractere proibido no Windows** (`: ? " / \ | * < >`, emoji): o arquivo ganha nome seguro e o título original fica guardado intacto — teste na Task 2.
2. **Arquivo ainda sendo exportado ou sincronizado pelo OneDrive** quando a pasta é varrida: só entra depois de 20 s sem mudar — teste na Task 2.
3. **Claude Code responde fora do formato** (texto solto, cercas de código, 3 ou 6 hashtags, legenda vazia) ou demora/falha: cai na legenda-modelo sem travar — teste na Task 3.
4. **App fechado por dias e reaberto:** nada é agendado no passado ou em cima da hora; posts publicados enquanto estava fechado passam a "publicado" — testes nas Tasks 4 e 6.
5. **Texto editado depois de agendado:** o post no Buffer é recriado com o texto novo no mesmo horário, senão sai o texto velho — teste na Task 6.

---

## Mapa de arquivos

```
vnz-edits-postador/
  abrir.cmd                 # 2 cliques: cria .venv na 1ª vez, abre o navegador, liga o servidor
  requirements.txt / requirements-dev.txt / pyproject.toml (só config do pytest)
  config.example.yaml       # modelo versionado; config.yaml (pessoal) fica fora do Git
  .env.example / .gitignore / README.md / CLAUDE.md
  vnz_edits/
    __init__.py
    __main__.py             # python -m vnz_edits: carrega .env, monta Motor e sobe o uvicorn
    config.py               # FUSO, PADRAO, ler(), salvar_regras(), agora()
    edits.py                # Edit, PostRede, Pasta (fichas .json ao lado do .mp4), nome_seguro(), situacao()
    texto.py                # legenda/hashtags: Claude Code (claude -p) ou modelo
    agenda.py               # escolha do horário (puro) e montagem da semana
    buffer.py               # cliente da API do Buffer + do_ambiente()
    simulacao.py            # BufferFalso (testes e MODO_SIMULACAO)
    redes.py                # texto e metadados de Instagram e YouTube; postar()
    motor.py                # Motor: ciclo e ações da interface
    app.py                  # criar_app(): rotas /api/*, /midia, front, laço em segundo plano
  web/
    index.html  estilo.css  app.js  logo.png
  tests/
    test_config.py test_edits.py test_texto.py test_agenda.py test_buffer.py test_redes.py test_motor.py test_app.py
```

Referências pra adaptar (só leitura): `C:\Users\vinic\OneDrive\Documentos\VnZ Cortes\vnz-clipper\postador\vnz_postador\buffer.py`, `...\redes\*.py`, `...\app\backend\escolha_ia.py`, `...\app\abrir.cmd`.

---

### Task 1: Esqueleto do projeto e configuração

**Files:**
- Create: `.gitignore`, `requirements.txt`, `requirements-dev.txt`, `pyproject.toml`, `.env.example`, `config.example.yaml`, `vnz_edits/__init__.py`, `vnz_edits/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces:
  - `FUSO: timezone` (= `timezone(timedelta(hours=-3))`), `RAIZ: Path` (raiz do projeto), `ARQ_CONFIG = RAIZ / "config.yaml"`
  - `PADRAO: dict` com exatamente estas chaves e valores:
    `pasta_prontos: "C:\\Users\\vinic\\OneDrive\\Documentos\\VnZ Edits\\Prontos"`, `redes: ["instagram", "youtube"]`, `posts_por_dia: 1`, `horario_base: "19:00"`, `variacao_min: 20`, `carencia_min: 30`, `max_agendados_por_canal: 10`, `descricao_canal: "Canal VnZ Edits: edits curtos e verticais de streamers, principalmente o Coringa (LOUD), com funk e momentos de resenha."`, `legenda_modelo: "{titulo} 🔥 qual parte você mais curtiu?"`, `hashtags_padrao: ["#edit", "#edits", "#coringa", "#loudcoringa", "#vnzedits"]`, `youtube_categoria: "24"`, `porta: 8766`
  - `CHAVES_REGRAS = ("redes", "posts_por_dia", "horario_base", "variacao_min", "carencia_min", "max_agendados_por_canal")`
  - `ler(arq: Path = ARQ_CONFIG) -> dict` — cópia de `PADRAO` atualizada com o que houver no YAML
  - `salvar_regras(novas: dict, arq: Path = ARQ_CONFIG) -> dict` — valida, grava só chaves de `CHAVES_REGRAS` (ignora as outras), devolve a config completa; `ValueError` com mensagem em português se inválido
  - `agora() -> datetime` — `datetime.now(FUSO)`

- [ ] **Step 1: Preparar o repositório**

`git init` na raiz; `.gitignore` com `.env`, `*.env`, `!.env.example`, `config.yaml`, `simulacao.json`, `*.mp4`, `*.mov`, `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.superpowers/`, `.claude/settings.local.json`. `requirements*.txt` conforme Global Constraints; `pyproject.toml` só com `[tool.pytest.ini_options] testpaths = ["tests"]` e `pythonpath = ["."]`. Criar `.venv` com `py -3.12 -m venv .venv` e instalar os dois `requirements`. `.env.example` com `BUFFER_ACCESS_TOKEN=`, `BUFFER_ORGANIZATION_ID=`, `BUFFER_CANAL_INSTAGRAM=`, `BUFFER_CANAL_YOUTUBE=`, `MODO_SIMULACAO=nao`, cada um com uma linha de comentário. `config.example.yaml` com as chaves de `PADRAO`, uma linha de comentário por chave.

- [ ] **Step 2: Escrever os testes que falham** (`tests/test_config.py`)

```python
def test_modelo_tem_as_mesmas_chaves_do_padrao():
    exemplo = yaml.safe_load((config.RAIZ / "config.example.yaml").read_text(encoding="utf-8"))
    assert set(exemplo) == set(config.PADRAO)

def test_ler_sem_arquivo_devolve_padrao(tmp_path):
    assert config.ler(tmp_path / "config.yaml") == config.PADRAO

def test_ler_mistura_arquivo_com_padrao(tmp_path):
    arq = tmp_path / "config.yaml"; arq.write_text("posts_por_dia: 2\n", encoding="utf-8")
    cfg = config.ler(arq)
    assert cfg["posts_por_dia"] == 2 and cfg["horario_base"] == "19:00"

def test_salvar_regras_grava_so_regras(tmp_path):
    arq = tmp_path / "config.yaml"
    cfg = config.salvar_regras({"horario_base": "20:30", "pasta_prontos": "X"}, arq)
    assert cfg["horario_base"] == "20:30"
    assert config.ler(arq)["pasta_prontos"] == config.PADRAO["pasta_prontos"]

@pytest.mark.parametrize("ruim", [{"horario_base": "25:00"}, {"redes": []}, {"redes": ["tiktok"]},
                                  {"posts_por_dia": 0}, {"posts_por_dia": 4}, {"variacao_min": 61},
                                  {"carencia_min": -1}, {"max_agendados_por_canal": 11}])
def test_salvar_regras_recusa_invalido(tmp_path, ruim):
    with pytest.raises(ValueError):
        config.salvar_regras(ruim, tmp_path / "config.yaml")

def test_agora_usa_horario_de_brasilia():
    assert config.agora().utcoffset() == timedelta(hours=-3)
```

Faixas válidas: `redes` subconjunto não vazio de `{"instagram","youtube"}`; `posts_por_dia` 1–3; `horario_base` `HH:MM` válido; `variacao_min` 0–60; `carencia_min` 0–240; `max_agendados_por_canal` 1–10.

- [ ] **Step 3: Rodar e ver falhar** — `.venv\Scripts\python -m pytest tests/test_config.py -q` → FAIL (`ModuleNotFoundError: vnz_edits.config`).
- [ ] **Step 4: Implementar `vnz_edits/config.py`** com as interfaces acima (YAML com `allow_unicode=True`, UTF-8).
- [ ] **Step 5: Rodar** — mesmo comando → todos PASS.
- [ ] **Step 6: Commit** — `git add .gitignore requirements*.txt pyproject.toml .env.example config.example.yaml vnz_edits tests` e `git commit -m "Esqueleto do projeto e configuração"`.

---

### Task 2: Edits na pasta (fichas, importação, varredura, situação)

**Files:**
- Create: `vnz_edits/edits.py`
- Test: `tests/test_edits.py`

**Interfaces:**
- Consumes: `config.FUSO`
- Produces:
  - `LIMITE_BYTES = 100 * 1024 * 1024`; `ESPERA_ESTAVEL_S = 20`
  - `class JaPublicado(Exception)`
  - `@dataclass PostRede`: `post_id: str | None = None`, `quando: str | None = None` (ISO com fuso), `status: str = "pendente"` (`pendente|agendado|publicado|erro`), `link: str | None = None`, `erro: str | None = None`
  - `@dataclass Edit`: `id: str` (nome do arquivo sem `.mp4`), `titulo: str`, `criado_em: str` (ISO), `video_mtime: float`, `legenda: str = ""`, `hashtags: list[str]`, `origem_texto: str | None = None` (`"claude"|"modelo"`; `None` = escrevendo), `redes: dict[str, PostRede]`, `aviso: str | None = None`, `video_trocado: bool = False`
  - `nome_seguro(titulo: str) -> str` — remove `<>:"/\|?*` e caracteres de controle, junta espaços, tira pontos/espaços das pontas, corta em 80; vazio vira `"edit"`
  - `class Pasta(raiz: Path)` — cria `raiz` e `raiz / "descartados"`. Ficha = `raiz / f"{id}.json"` ao lado de `raiz / f"{id}.mp4"`.
    - `video(id) -> Path`, `listar() -> list[Edit]` (por `criado_em`), `carregar(id) -> Edit` (`KeyError` se não existe), `salvar(edit) -> None`
    - `importar(dados: BinaryIO, titulo: str, agora: datetime) -> Edit` — grava o vídeo; título vazio → `ValueError`. Mesmo `id` já existente: se alguma rede `publicado` → `JaPublicado` sem tocar no vídeo; senão troca o vídeo, mantém texto e marca `video_trocado=True`.
    - `varrer(agora: datetime) -> list[Edit]` — só `*.mp4`, ignora nomes começando com `~` ou `.`; ignora arquivo com `agora.timestamp() - mtime < ESPERA_ESTAVEL_S`; `.mp4` sem ficha → `Edit` novo com `titulo = stem`; `.mp4` com ficha e `mtime` diferente → mesma regra de troca do `importar` (se publicado: não troca, grava `aviso = "Esse edit já foi publicado: o arquivo novo foi ignorado."` e atualiza `video_mtime`). Vídeo maior que `LIMITE_BYTES` → `aviso = "Vídeo maior que 100 MB: exporte com tamanho menor."`. Devolve os edits novos ou trocados.
    - `descartar(id) -> None` — move `.mp4` e `.json` pra `descartados/`
  - `situacao(edit: Edit, agora: datetime, carencia_min: int) -> tuple[str, str]` — `(codigo, texto)`, nesta ordem de prioridade: `aviso` → `("erro", aviso)`; sem texto → `("escrevendo", "Claude escrevendo a legenda…")`; dentro da carência → `("esperando", f"esperando você · fila em {n} min")` (n arredondado pra cima); alguma rede `erro` → `("erro", "erro no YouTube")` (nome da 1ª rede com erro: `Instagram`/`YouTube`); todas as redes do edit `publicado` → `("publicado", "publicado · IG e YT")` (só as siglas presentes, juntadas com " e "); alguma `agendado`/`publicado` → `("agendado", "agendado · IG ter 18:51 · YT ter 19:09")` (dia da semana `seg ter qua qui sex sáb dom`); senão `("na_fila", "na fila · esperando dia livre")`.

- [ ] **Step 1: Escrever os testes que falham** (`tests/test_edits.py`; `AGORA = datetime(2026, 12, 21, 15, 0, tzinfo=FUSO)`, fixture `pasta = Pasta(tmp_path / "Prontos")`)

```python
def test_nome_seguro_tira_caracteres_proibidos():
    assert nome_seguro('Coringa: "o rei" do X1?') == "Coringa o rei do X1"
    assert nome_seguro("???") == "edit"

def test_importar_guarda_titulo_original(pasta):
    e = pasta.importar(io.BytesIO(b"v1"), 'Coringa: X1?', AGORA)
    assert pasta.video(e.id).read_bytes() == b"v1"
    assert pasta.carregar(e.id).titulo == 'Coringa: X1?' and e.origem_texto is None

def test_importar_mesmo_titulo_troca_video_e_mantem_texto(pasta):
    e = pasta.importar(io.BytesIO(b"v1"), "Resenha 011", AGORA); e.legenda = "oi"; pasta.salvar(e)
    e2 = pasta.importar(io.BytesIO(b"v2"), "Resenha 011", AGORA)
    assert e2.id == e.id and e2.video_trocado and e2.legenda == "oi"
    assert pasta.video(e.id).read_bytes() == b"v2"

def test_importar_mesmo_titulo_ja_publicado_recusa(pasta):
    e = pasta.importar(io.BytesIO(b"v1"), "Resenha 011", AGORA)
    e.redes["instagram"] = PostRede(status="publicado"); pasta.salvar(e)
    with pytest.raises(JaPublicado):
        pasta.importar(io.BytesIO(b"v2"), "Resenha 011", AGORA)
    assert pasta.video(e.id).read_bytes() == b"v1"

def test_varrer_espera_o_arquivo_parar_de_mudar(pasta):
    arq = pasta.raiz / "Coringa no Japão.mp4"; arq.write_bytes(b"v")
    os.utime(arq, (AGORA.timestamp() - 5,) * 2)
    assert pasta.varrer(AGORA) == []
    os.utime(arq, (AGORA.timestamp() - 60,) * 2)
    [e] = pasta.varrer(AGORA)
    assert e.titulo == "Coringa no Japão"

def test_varrer_ignora_o_que_nao_e_edit(pasta):
    for nome in ("a.mov", "desktop.ini", "~tmp.mp4", ".oculto.mp4"):
        p = pasta.raiz / nome; p.write_bytes(b"x"); os.utime(p, (AGORA.timestamp() - 60,) * 2)
    assert pasta.varrer(AGORA) == [] and pasta.listar() == []

def test_varrer_reexportado_marca_troca_ou_avisa_se_publicado(pasta): ...
    # 1º: sem publicar → video_trocado True; 2º: com instagram publicado → aviso "já foi publicado", video_trocado False

def test_video_grande_fica_com_aviso(pasta, monkeypatch):
    monkeypatch.setattr(edits, "LIMITE_BYTES", 10)
    e = pasta.importar(io.BytesIO(b"x" * 11), "Grande", AGORA)
    assert "100 MB" in e.aviso

def test_descartar_move_pra_descartados(pasta):
    e = pasta.importar(io.BytesIO(b"v"), "X", AGORA); pasta.descartar(e.id)
    assert pasta.listar() == [] and (pasta.raiz / "descartados" / f"{e.id}.mp4").exists()

@pytest.mark.parametrize("ajuste, esperado", [...])
def test_situacao(ajuste, esperado): ...
```

Casos de `test_situacao` (carência 30): sem texto → `("escrevendo", …)`; texto e `criado_em = AGORA - 8 min` → `("esperando", "esperando você · fila em 22 min")`; passou da carência sem redes → `"na_fila"`; IG agendado `2026-12-22T18:51-03:00` e YT `19:09` → `("agendado", "agendado · IG ter 18:51 · YT ter 19:09")`; YT `erro` → `("erro", "erro no YouTube")`; as duas publicadas → `("publicado", "publicado · IG e YT")`; com `aviso` → `("erro", aviso)`.

- [ ] **Step 2: Rodar e ver falhar** — `.venv\Scripts\python -m pytest tests/test_edits.py -q` → FAIL (módulo não existe).
- [ ] **Step 3: Implementar `vnz_edits/edits.py`** (ficha em JSON UTF-8 com `ensure_ascii=False`; `PostRede` serializada como dict).
- [ ] **Step 4: Rodar** → PASS.
- [ ] **Step 5: Commit** — `git commit -m "Edits na pasta: fichas, importação, varredura e situação"`.

---

### Task 3: Legenda e hashtags (Claude Code ou modelo)

**Files:**
- Create: `vnz_edits/texto.py`
- Test: `tests/test_texto.py`

**Interfaces:**
- Consumes: `config.PADRAO` (chaves `descricao_canal`, `legenda_modelo`, `hashtags_padrao`)
- Produces:
  - `@dataclass Texto`: `legenda: str`, `hashtags: list[str]`, `origem: str` (`"claude"|"modelo"`)
  - `achar_claude() -> str | None` — mesma busca de `escolha_ia.achar_claude` dos cortes (`shutil.which("claude")`, `~/.local/bin/claude.exe`, `%APPDATA%/npm/claude.cmd`)
  - `montar_pedido(titulo: str, descricao_canal: str) -> str` — pede em português só um objeto JSON `{"legenda": ..., "hashtags": [...]}`: legenda curta (até 150 caracteres), no máximo uma pergunta, 4 ou 5 hashtags; avisa que o título é do autor e não deve ser repetido igual
  - `ler_resposta(saida: str) -> Texto` — tira cercas ```` ``` ````, pega do 1º `{` ao último `}`, `json.loads`; valida legenda 1–150 após `strip()`, 4–5 hashtags casando `^#\w+$`, em minúsculas e sem repetição; senão `ValueError`. Origem `"claude"`.
  - `texto_modelo(titulo: str, cfg: dict) -> Texto` — `cfg["legenda_modelo"].format(titulo=titulo)` e `cfg["hashtags_padrao"]`, origem `"modelo"`
  - `escrever(titulo: str, cfg: dict, rodar=subprocess.run, claude: str | None = <achar_claude()>) -> Texto` — roda `[claude, "-p", pedido, "--output-format", "text", "--tools", "", "--strict-mcp-config"]` com `capture_output=True, text=True, encoding="utf-8", timeout=120` e `creationflags=CREATE_NO_WINDOW` no Windows; sem Claude, código ≠ 0, `TimeoutExpired`, `OSError` ou `ValueError` → `texto_modelo`

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_ler_resposta_aceita_json_com_cercas():
    saida = 'Aqui:\n```json\n{"legenda": " a resenha mais caótica do ano 😂 ", "hashtags": ["#Resenha", "#dg", "#batidao", "#edit"]}\n```'
    assert ler_resposta(saida) == Texto("a resenha mais caótica do ano 😂", ["#resenha", "#dg", "#batidao", "#edit"], "claude")

@pytest.mark.parametrize("saida", ["não sei", '{"legenda": "", "hashtags": ["#a","#b","#c","#d"]}',
    '{"legenda": "x", "hashtags": ["#a","#b","#c"]}', '{"legenda": "x", "hashtags": ["#a","#b","#c","#d","#e","#f"]}',
    '{"legenda": "x", "hashtags": ["a","#b","#c","#d"]}', json.dumps({"legenda": "x" * 151, "hashtags": ["#a","#b","#c","#d"]})])
def test_ler_resposta_recusa_fora_do_formato(saida):
    with pytest.raises(ValueError):
        ler_resposta(saida)

def test_texto_modelo():
    t = texto_modelo("Resenha 011", config.PADRAO)
    assert t == Texto("Resenha 011 🔥 qual parte você mais curtiu?", config.PADRAO["hashtags_padrao"], "modelo")

def test_escrever_usa_claude_quando_responde():
    chamadas = []
    def rodar(args, **kw):
        chamadas.append(args)
        return subprocess.CompletedProcess(args, 0, stdout='{"legenda": "boa", "hashtags": ["#a","#b","#c","#d"]}', stderr="")
    t = escrever("Coringa no Japão", config.PADRAO, rodar=rodar, claude="claude.exe")
    assert t.origem == "claude" and chamadas[0][:2] == ["claude.exe", "-p"]
    assert "Coringa no Japão" in chamadas[0][2] and config.PADRAO["descricao_canal"] in chamadas[0][2]

@pytest.mark.parametrize("caso", ["sem_claude", "codigo_1", "timeout", "lixo"])
def test_escrever_cai_no_modelo(caso): ...   # cada caso → t.origem == "modelo"
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv\Scripts\python -m pytest tests/test_texto.py -q` → FAIL.
- [ ] **Step 3: Implementar `vnz_edits/texto.py`.**
- [ ] **Step 4: Rodar** → PASS.
- [ ] **Step 5: Commit** — `git commit -m "Legenda e hashtags pelo Claude Code, com modelo de reserva"`.

---

### Task 4: Agenda (horário e semana)

**Files:**
- Create: `vnz_edits/agenda.py`
- Test: `tests/test_agenda.py`

**Interfaces:**
- Consumes: regras com as chaves de `config.CHAVES_REGRAS`
- Produces:
  - `variacao(dia: date, rede: str, minutos: int) -> timedelta` — `random.Random(f"{dia.isoformat()}-{rede}").randint(-minutos, minutos)` minutos (estável)
  - `proximo_horario(rede: str, ocupados: list[datetime], agora: datetime, regras: dict, outros: Iterable[datetime] = ()) -> datetime | None`
  - `semana(agora: datetime, itens: list[dict]) -> list[dict]` — `itens`: `{"rede", "quando": datetime, "titulo", "status"}`; devolve 7 dias a partir de hoje: `{"data": "2026-12-21", "rotulo": str, "slots": [itens do dia ordenados por quando]}`; rótulos `"Hoje · seg 21/12"`, `"Amanhã · ter 22/12"`, depois `"qua 23/12"`; itens fora dos 7 dias são ignorados

Regra de `proximo_horario` (não é óbvia pela assinatura):
```
se quantos ocupados > agora >= regras["max_agendados_por_canal"]: devolve None
horários do dia: base, base-3h, base-6h ... (posts_por_dia horários; base = horario_base), em ordem crescente
pra cada dia de hoje até hoje+30:
    se quantos ocupados caem nesse dia >= posts_por_dia: pula o dia
    pra cada horário h do dia:
        t = dia+h + variacao(dia, rede, variacao_min)
        se t < agora + 15 min: pula
        se algum ocupado está a menos de 2 h de t: pula
        se algum de `outros` está a menos de 5 min de t: t += 7 min
        devolve t
devolve None
```

- [ ] **Step 1: Escrever os testes que falham** (`AGORA = 2026-12-21 15:00 FUSO`; `REGRAS` = regras de `config.PADRAO`)

```python
def test_variacao_estavel_e_no_limite():
    assert variacao(date(2026,12,21), "instagram", 20) == variacao(date(2026,12,21), "instagram", 20)
    dias = [date(2026,12,21) + timedelta(d) for d in range(60)]
    assert all(abs(variacao(d, r, 20)) <= timedelta(minutes=20) for d in dias for r in ("instagram", "youtube"))
    assert any(variacao(d, "instagram", 20) != variacao(d, "youtube", 20) for d in dias)

def test_hoje_por_volta_das_19h_se_livre():
    t = proximo_horario("instagram", [], AGORA, REGRAS)
    assert t.date() == AGORA.date() and abs(t - AGORA.replace(hour=19)) <= timedelta(minutes=20)

def test_dia_ocupado_vai_pro_seguinte():
    assert proximo_horario("instagram", [AGORA.replace(hour=12)], AGORA, REGRAS).date() == date(2026,12,22)

def test_nunca_no_passado_nem_em_cima_da_hora():
    t_hoje = proximo_horario("instagram", [], AGORA, REGRAS)
    assert proximo_horario("instagram", [], t_hoje - timedelta(minutes=10), REGRAS).date() == date(2026,12,22)
    assert proximo_horario("instagram", [], AGORA.replace(hour=23), REGRAS).date() == date(2026,12,22)

def test_redes_nao_saem_no_mesmo_minuto():
    t0 = proximo_horario("youtube", [], AGORA, REGRAS)
    assert abs(proximo_horario("youtube", [], AGORA, REGRAS, outros=[t0]) - t0) >= timedelta(minutes=5)

def test_limite_de_agendados_do_buffer():
    cheios = [AGORA + timedelta(days=d) for d in range(1, 11)]
    assert proximo_horario("instagram", cheios, AGORA, REGRAS) is None

def test_dois_por_dia_usa_o_horario_de_tres_horas_antes():
    t = proximo_horario("instagram", [AGORA.replace(hour=19, minute=5)], AGORA, {**REGRAS, "posts_por_dia": 2})
    assert t.date() == AGORA.date() and abs(t - AGORA.replace(hour=16)) <= timedelta(minutes=20)

def test_semana():
    s = semana(AGORA, [{"rede": "instagram", "quando": datetime(2026,12,22,18,51,tzinfo=FUSO), "titulo": "Resenha 011", "status": "agendado"},
                       {"rede": "instagram", "quando": datetime(2027,1,5,19,0,tzinfo=FUSO), "titulo": "longe", "status": "agendado"}])
    assert [d["rotulo"] for d in s[:3]] == ["Hoje · seg 21/12", "Amanhã · ter 22/12", "qua 23/12"] and len(s) == 7
    assert s[0]["slots"] == [] and s[1]["slots"][0]["titulo"] == "Resenha 011"
    assert all(i["titulo"] != "longe" for d in s for i in d["slots"])
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv\Scripts\python -m pytest tests/test_agenda.py -q` → FAIL.
- [ ] **Step 3: Implementar `vnz_edits/agenda.py`.**
- [ ] **Step 4: Rodar** → PASS.
- [ ] **Step 5: Commit** — `git commit -m "Agenda: próximo horário livre e semana"`.

---

### Task 5: Buffer, Buffer falso e redes

**Files:**
- Create: `vnz_edits/buffer.py`, `vnz_edits/simulacao.py`, `vnz_edits/redes.py`
- Test: `tests/test_buffer.py`, `tests/test_redes.py`

**Interfaces:**
- Consumes: `config.FUSO`, `config.RAIZ`, `edits.Edit`
- Produces (as duas classes têm os mesmos métodos; o `Motor` só usa estes):
  - `class ErroBuffer(RuntimeError)`
  - `class Buffer(token: str, organizacao_id: str | None = None, canais_fixos: dict[str, str] | None = None, sessao=requests)`:
    - `gql(consulta: str) -> dict` (401 → `ErroBuffer` falando da chave; 429 → `ErroBuffer` com o tempo de espera; `errors` → `ErroBuffer`)
    - `situacao() -> tuple[bool, str]` — `(True, "Buffer conectado")` ou `(False, motivo)`, sem lançar
    - `canal_id(rede: str) -> str` — `canais_fixos[rede]` ou o canal da conta com `service == rede`; nenhum → `ErroBuffer("Nenhum canal de {rede} conectado…")`; desconectado → `ErroBuffer("…desconectado…")`
    - `enviar_video(caminho: Path) -> str` — id do asset; > 100 MB → `ErroBuffer`; sobe uma vez por `(caminho, mtime)`
    - `criar_post(canal: str, texto: str, video: Path, metadata: dict, quando: datetime | None) -> dict` — `{"id", "dueAt"}`; sem `quando` = agora + 2 min; `dueAt` em UTC `"%Y-%m-%dT%H:%M:%S.000Z"`; tenta de novo enquanto o Buffer disser que o vídeo está processando (como em `criar_post` dos cortes)
    - `ver_post(post_id: str) -> dict` — `{"id", "status", "dueAt", "sentAt", "externalLink"}`
    - `apagar_post(post_id: str) -> None`
    - `posts_do_canal(canal: str) -> list[dict]` — posts agendados e enviados do canal, cada um `{"id", "status", "dueAt", "text"}`
  - `do_ambiente() -> Buffer | BufferFalso` — `MODO_SIMULACAO=sim` → `BufferFalso(arquivo=RAIZ / "simulacao.json")`; senão `Buffer` com `BUFFER_ACCESS_TOKEN`, `BUFFER_ORGANIZATION_ID`, `BUFFER_CANAL_INSTAGRAM`, `BUFFER_CANAL_YOUTUBE`
  - `class BufferFalso(arquivo: Path | None = None, relogio=config.agora, falhar: dict[str, str] | None = None)` — mesmos métodos, em memória (e no `arquivo`, se dado); canais `"canal-instagram"`/`"canal-youtube"`; `falhar[rede] = msg` faz `criar_post` naquele canal lançar `ErroBuffer(msg)`; `ver_post` devolve `status "sent"` e `externalLink "https://exemplo/post/{id}"` quando `dueAt` já passou no `relogio`; guarda `posts: dict[str, dict]` com `canal`, `texto`, `metadata`, `dueAt` pros testes olharem
  - `redes.NOMES = {"instagram": "Instagram", "youtube": "YouTube"}`, `redes.SIGLAS = {"instagram": "IG", "youtube": "YT"}`
  - `redes.texto_instagram(edit) -> str` — `legenda + "\n\n" + " ".join(hashtags)`, cortado em 2200
  - `redes.texto_youtube(edit) -> str` — o mesmo + `" #shorts"`, cortado em 5000
  - `redes.postar(buf, rede: str, edit: Edit, video: Path, quando: datetime | None, cfg: dict) -> dict` — Instagram: metadata `{"instagram": {"type": Enum("reel"), "shouldShareToFeed": True}}`; YouTube: `{"youtube": {"title": edit.titulo[:100], "categoryId": cfg["youtube_categoria"], "type": Enum("short"), "madeForKids": False, "notifySubscribers": True}}`. `Enum` é o marcador de enum GraphQL de `buffer.py` (adaptado dos cortes).

- [ ] **Step 1: Conferir a API do Buffer** pras duas operações que os cortes não usam: na referência em https://developers.buffer.com, ver o formato da consulta `posts` (filtro por canal e status) e da mutation `deletePost`. Usar exatamente o que a referência mostrar; se existir mutation pra editar post no lugar, anotar num comentário (não usar agora). Ver também os valores de `status` de um post: `ver_post` e `posts_do_canal` devolvem o status já normalizado em `"scheduled"`, `"sent"` ou `"error"` (o `BufferFalso` usa os mesmos três).
- [ ] **Step 2: Escrever os testes que falham** — `Buffer` com `sessao` falsa (objeto com `post(url, **kw)` que devolve respostas prontas e guarda as chamadas):

```python
def test_gql_manda_a_chave_e_devolve_data(): ...          # header Authorization "Bearer tok"; devolve corpo["data"]
def test_gql_401_fala_da_chave(): ...                     # ErroBuffer, "chave" na mensagem
def test_gql_errors_vira_ErroBuffer(): ...
def test_canal_id_fixo_achado_e_desconectado(): ...       # fixo "yt1"; instagram achado pela conta; isDisconnected → "desconectado"
def test_enviar_video_maior_que_100mb(monkeypatch, tmp_path): ...   # ErroBuffer, nenhuma chamada à sessão
def test_enviar_video_sobe_uma_vez_por_arquivo(tmp_path): ...       # 2 chamadas → 1 POST de upload
def test_criar_post_manda_horario_em_utc(tmp_path):
    ...  # quando 2026-12-22 18:51 FUSO → consulta contém 'dueAt: "2026-12-22T21:51:00.000Z"'
def test_apagar_post_usa_deletePost(): ...                # "deletePost" na consulta
def test_posts_do_canal_devolve_id_status_dueAt_text(): ...
def test_buffer_falso_agenda_publica_e_apaga(): ...       # criar → posts_do_canal lista; relógio passa → ver_post "sent" com link; apagar → some
def test_buffer_falso_falha_por_rede(): ...               # falhar={"youtube": "canal desconectado"} → ErroBuffer só no canal do YouTube
```

`tests/test_redes.py`:
```python
def test_instagram_reel_com_legenda_e_hashtags(): ...    # BufferFalso; metadata["instagram"]["type"] == "reel"; texto == "boa\n\n#a #b #c #d"
def test_youtube_short_titulo_cortado_e_shorts():        # título de 120 chars → title com 100; categoryId "24"; texto termina em "#shorts"
```

- [ ] **Step 3: Rodar e ver falhar** — `.venv\Scripts\python -m pytest tests/test_buffer.py tests/test_redes.py -q` → FAIL.
- [ ] **Step 4: Implementar** `buffer.py` (adaptando o `buffer.py` dos cortes pra classe), `simulacao.py` e `redes.py`.
- [ ] **Step 5: Rodar** → PASS.
- [ ] **Step 6: Commit** — `git commit -m "Cliente do Buffer, Buffer falso e redes"`.

---

### Task 6: Motor (ciclo e ações)

**Files:**
- Create: `vnz_edits/motor.py`
- Test: `tests/test_motor.py`

**Interfaces:**
- Consumes: `edits.Pasta/Edit/PostRede/situacao/JaPublicado`, `texto.escrever` e `Texto`, `agenda.proximo_horario/semana`, `redes.postar/SIGLAS`, `Buffer`/`BufferFalso`, `ErroBuffer`
- Produces: `class Motor(cfg_fn: Callable[[], dict], buf, escritor: Callable[[str, dict], Texto] = texto.escrever, relogio: Callable[[], datetime] = config.agora)`, com `pasta: Pasta` (de `cfg["pasta_prontos"]`) e `trava: threading.RLock` (todo método público usa a trava):
  - `ciclo() -> None` — `varrer` → escrever textos pendentes → tratar `video_trocado` (apaga os posts `agendado` no Buffer, volta essas redes pra `pendente`, limpa a marca) → `agendar()` → `atualizar_status()` se a última atualização tem 10 min ou mais
  - `agendar() -> None` — edits por `criado_em`, sem `aviso`, com texto e fora da carência; pra cada rede de `cfg["redes"]` sem post ou `pendente`: `ocupados` = `dueAt` de `buf.posts_do_canal(canal)` + horários já escolhidos nesta rodada; `proximo_horario(..., outros=horários das outras redes deste edit)`; `None` deixa `pendente`; sucesso → `agendado` com `post_id` e `quando`; `ErroBuffer` → `erro` com a mensagem. Rede em `erro` não é tentada de novo sozinha.
  - `atualizar_status() -> None` — `agendado` → `ver_post`: `sent` → `publicado` + `link`; `error` → `erro`
  - `importar(dados: BinaryIO, titulo: str) -> Edit` (repassa `JaPublicado`/`ValueError`)
  - `salvar_texto(id, titulo: str, legenda: str, hashtags: list[str]) -> Edit` — valida legenda 1–150 e 4–5 hashtags (`ValueError`); redes `agendado` são recriadas no mesmo `quando` com o texto novo
  - `reescrever(id) -> Edit` — `escritor(titulo, cfg)`; recria os agendados como em `salvar_texto`
  - `postar_agora(id) -> Edit` — pra cada rede de `cfg["redes"]` não publicada: apaga o agendado, se houver, e cria com `quando=None`
  - `mudar_horario(id, rede: str, quando: datetime) -> Edit` — `quando` < agora + 5 min ou rede publicada → `ValueError`; apaga o agendado e cria no horário novo
  - `descartar(id) -> None` — apaga posts `agendado` no Buffer e chama `pasta.descartar`
  - `tentar_de_novo(id, rede: str) -> Edit` — `erro` → `pendente` e chama `agendar()`
  - `itens_semana() -> list[dict]` — itens pra `agenda.semana`: todos os posts de `posts_do_canal` das redes ligadas; título do edit dono do `post_id`, ou 1ª linha do `text` (até 40 caracteres) se foi feito na mão; `status` `"publicado"` se enviado, senão `"agendado"`
  - `id` inexistente em qualquer ação → `KeyError`

- [ ] **Step 1: Escrever os testes que falham** — fixture com `BufferFalso(relogio=lambda: relogio.agora)`, `escritor` falso que devolve `Texto("legenda boa", ["#a","#b","#c","#d"], "claude")`, `relogio` controlável começando em `2026-12-21 15:00 FUSO`, `cfg` = `PADRAO` com `pasta_prontos = tmp_path`:

```python
def test_edit_novo_ate_agendado(): ...
    # importar; ciclo → origem "claude", nenhum post; relógio +31 min; ciclo → IG e YT "agendado", mesmo dia, ≥ 5 min de distância
def test_post_feito_na_mao_ocupa_o_dia(): ...
    # buf.criar_post no canal do IG hoje 19:00 antes; edit → IG dia 22, YT dia 21
def test_erro_numa_rede_nao_segura_a_outra(): ...
    # falhar={"youtube": "canal desconectado"} → IG agendado, YT erro "canal desconectado"; outro ciclo não tenta YT;
    # tira a falha, tentar_de_novo(id, "youtube") → agendado
def test_nao_duplica(): ...                               # 3 ciclos → exatamente 2 posts no BufferFalso
def test_texto_editado_recria_post_no_mesmo_horario(): ...
    # depois de agendado: salvar_texto(..., legenda="nova") → posts antigos sumiram; novos com mesmo dueAt e "nova" no texto
def test_postar_agora(): ...                              # dueAt ≈ agora + 2 min nas duas redes; agendados antigos apagados
def test_mudar_horario_recusa_passado_e_publicado(): ...
def test_video_trocado_reagenda(): ...                    # importar de novo mesmo título → ciclo → posts antigos apagados, novos criados
def test_descartar_tira_do_buffer_e_move(): ...
def test_publicado_enquanto_app_fechado(): ...            # relógio pula 3 dias; ciclo → "publicado" com link
def test_app_fechado_dias_nao_agenda_no_passado(): ...    # edit criado há 3 dias sem agendar; ciclo → quando > agora
def test_itens_semana_inclui_post_feito_na_mao(): ...     # post manual com text "Live hoje\n#x" → titulo "Live hoje"
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv\Scripts\python -m pytest tests/test_motor.py -q` → FAIL.
- [ ] **Step 3: Implementar `vnz_edits/motor.py`.**
- [ ] **Step 4: Rodar a suíte toda** — `.venv\Scripts\python -m pytest -q` → PASS.
- [ ] **Step 5: Commit** — `git commit -m "Motor: ciclo de postagem e ações da interface"`.

---

### Task 7: API do app e inicialização

**Files:**
- Create: `vnz_edits/app.py`, `vnz_edits/__main__.py`, `abrir.cmd`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `Motor`, `texto.achar_claude`, `agenda.semana`, `edits.situacao`, `config.ler/salvar_regras`, `buffer.do_ambiente`
- Produces: `criar_app(motor: Motor, iniciar_laco: bool = True) -> FastAPI`. Com `iniciar_laco`, uma thread daemon chama `motor.ciclo()` a cada 60 s (erros vão pro log, o laço continua). Rotas (erros com `{"detail": "<mensagem em português>"}`):

| rota | faz | erros |
|---|---|---|
| `GET /` | `web/index.html`; `/web/*` estáticos | |
| `GET /api/estado` | `{"buffer": {"ok", "texto"}, "claude": {"ok", "texto"}, "pasta", "simulacao": bool}` | |
| `GET /api/edits` | lista de edits (formato abaixo) | |
| `POST /api/edits` | multipart `arquivo` + `titulo` (vazio → nome do arquivo sem extensão) | não `.mp4` → 400 `"Envie um vídeo .mp4."`; `JaPublicado` → 409 |
| `GET /midia/{id}` | o `.mp4` | 404 |
| `PUT /api/edits/{id}/texto` | `{titulo, legenda, hashtags}` | 400 / 404 |
| `POST /api/edits/{id}/reescrever` · `/postar-agora` · `/descartar` | ações do motor | 404 |
| `PUT /api/edits/{id}/horario` | `{rede, quando}` (ISO; sem fuso = Brasília) | 400 / 404 |
| `POST /api/edits/{id}/tentar` | `{rede}` | 404 |
| `GET /api/semana` | `agenda.semana(agora, motor.itens_semana())` | |
| `GET /api/regras` · `PUT /api/regras` | regras de `CHAVES_REGRAS` | 400 |
| `POST /api/atualizar` | `motor.ciclo()` + `atualizar_status()` na hora | |

  Edit em JSON: `{"id", "titulo", "legenda", "hashtags", "origem_texto", "aviso", "situacao": {"codigo", "texto"}, "redes": {rede: {"status", "quando", "link", "erro"}}, "video_url": "/midia/{id}"}`.
- `__main__.py`: `load_dotenv(RAIZ / ".env")`, `cfg_fn = config.ler`, `Motor(cfg_fn, buffer.do_ambiente())`, `uvicorn.run(criar_app(motor), host="127.0.0.1", port=cfg["porta"])`.
- `abrir.cmd`: como o `abrir.cmd` dos cortes — cria `.venv` com `py -3.12` e instala `requirements.txt` na 1ª vez, abre `http://127.0.0.1:8766` depois de 3 s, roda `.venv\Scripts\python -m vnz_edits`; título da janela "VnZ Edits".

- [ ] **Step 1: Escrever os testes que falham** — `TestClient(criar_app(motor, iniciar_laco=False))` com o motor da Task 6 (BufferFalso, escritor falso):

```python
def test_enviar_edit(): ...                 # POST files={"arquivo": ("x.mp4", b"v", "video/mp4")}, data={"titulo": "Resenha 011"} → 200; GET /api/edits tem titulo "Resenha 011", situacao.codigo "escrevendo"
def test_enviar_nao_mp4_recusa(): ...       # ("x.mov") → 400 "Envie um vídeo .mp4."
def test_titulo_vazio_usa_nome_do_arquivo(): ...
def test_mesmo_titulo_ja_publicado_409(): ...
def test_midia_serve_o_video(): ...         # bytes iguais; id inexistente → 404
def test_acoes_do_edit(): ...               # texto, reescrever, postar-agora, horario, tentar, descartar → 200; id inexistente → 404; horario no passado → 400
def test_regras_ler_e_salvar(): ...         # PUT {"horario_base": "20:00"} → 200; PUT {"horario_base": "25:00"} → 400
def test_estado_e_semana(): ...             # /api/estado tem buffer.ok e claude.ok; /api/semana tem 7 dias
```

- [ ] **Step 2: Rodar e ver falhar** — `.venv\Scripts\python -m pytest tests/test_app.py -q` → FAIL.
- [ ] **Step 3: Implementar `app.py`, `__main__.py`, `abrir.cmd`** (o `index.html` pode ser um esqueleto vazio nesta task; a tela vem na Task 8).
- [ ] **Step 4: Rodar a suíte toda** → PASS.
- [ ] **Step 5: Commit** — `git commit -m "API do app, laço em segundo plano e abrir.cmd"`.

---

### Task 8: Interface (tela única)

**Files:**
- Create/Modify: `web/index.html`, `web/estilo.css`, `web/app.js`, `web/logo.png` (cópia de `C:\Users\vinic\OneDrive\Documentos\VnZ Edits\Identidade Visual\vnzedits.png`)

**Interfaces:**
- Consumes: rotas da Task 7.
- Produces: a tela dos rascunhos aprovados `.superpowers/brainstorm/1790-1797872501/content/tela-unica-v2.html` e `tela-unica-v3-enviar.html` (abrir e seguir a arrumação):
  - **Topo:** logo + "VnZ Edits", ✓/✗ Buffer e Claude Code (de `/api/estado`; "modo simulação" visível quando `simulacao`), botão **Regras** (abre um painel com os campos de `/api/regras`, salvar mostra o erro do 400 se houver).
  - **Esquerda:** área **Enviar edit** (soltar arquivo ou "Escolher no PC", só `.mp4`; campo Título preenchido com o nome do arquivo; barra de progresso com `XMLHttpRequest.upload.onprogress`; mostra o `detail` do 400/409) e a lista de edits com o chip de `situacao` (cores por `codigo`: escrevendo roxo, esperando amarelo, agendado azul, publicado verde, erro vermelho, na_fila cinza; "Tentar de novo" por rede em erro).
  - **Meio:** edit selecionado: `<video controls>` de `video_url`, título e legenda editáveis, hashtags (texto separado por espaço), origem do texto ("escrito pelo Claude" / "legenda-modelo"), linha por rede com horário, status, link quando publicado e "mudar" (`datetime-local`); botões **Salvar texto**, **Escrever de novo**, **Postar agora**, **Descartar** (este pede confirmação).
  - **Direita:** `/api/semana`; dias sem slot aparecem como "livre".
  - Atualiza `/api/edits` e `/api/semana` a cada 15 s e depois de cada ação; nada de biblioteca externa nem build.

- [ ] **Step 1: Montar o ambiente de simulação** — `.env` com `MODO_SIMULACAO=sim`; `config.yaml` com `pasta_prontos` = `%TEMP%\vnz-edits-sim\Prontos`; copiar `C:\Users\vinic\OneDrive\Documentos\VnZ Edits\Projetos\Coringa Tsuley Funk\coringa no japao - tsuley funk.mp4` pra uma pasta temporária fora do projeto (só cópia, nunca mexer no original).
- [ ] **Step 2: Implementar `web/*`.**
- [ ] **Step 3: Verificar no navegador do app** — `.venv\Scripts\python -m vnz_edits` em segundo plano, abrir `http://127.0.0.1:8766`. Conferir, com screenshot: enviar o vídeo copiado com título "Coringa no Japão - Tsuley Funk" → aparece "Claude escrevendo…" e depois "esperando você"; editar a legenda e salvar; "Postar agora" → as duas redes "agendado" e os slots aparecem na semana; `.mov` recusado com a mensagem; Regras salva e recusa `25:00`. Corrigir o que estiver quebrado. Parar o servidor no fim.
- [ ] **Step 4: Rodar a suíte toda** → PASS.
- [ ] **Step 5: Commit** — `git add web` e `git commit -m "Interface: tela única com envio, edit aberto e semana"`.

---

### Task 9: README, notas pro Claude Code e conferência final

**Files:**
- Create: `README.md`, `CLAUDE.md`

- [ ] **Step 1: README em português** — o que é (com print da tela da Task 8 em `docs/tela.png`); requisitos (Windows, Python 3.12, Claude Code com login, conta do Buffer com Instagram Profissional e YouTube conectados, chave de API); instalar e abrir (`abrir.cmd`); configurar (`.env`, `config.yaml`, modo simulação); como usar (enviar pela tela ou exportar pra `Prontos`, carência, regras, o que cada situação quer dizer); como funciona por dentro (mapa de módulos em 1 linha cada); rodar os testes.
- [ ] **Step 2: `CLAUDE.md`** curto: idioma, mapa de módulos, comando de testes, regras que não podem quebrar (título nunca reescrito, nenhum teste fala com Buffer/Claude, segredos só no `.env`, não mexer no projeto dos cortes).
- [ ] **Step 3: Conferência final** — `.venv\Scripts\python -m pytest -q` → tudo PASS; `git status` limpo depois do commit e sem `.env`, `config.yaml`, `*.mp4`, `simulacao.json`, `.superpowers/` rastreados (`git ls-files` confere).
- [ ] **Step 4: Commit** — `git commit -m "README e notas do projeto"`. **Não** dar push: perguntar ao Vini se pode criar o repositório no GitHub.
