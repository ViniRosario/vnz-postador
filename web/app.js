"use strict";
// Interface do VnZ Edits: fala só com o servidor local (rotas /api/...). Sem biblioteca e sem build.

const CABECALHO = { "X-VnZ-Edits": "1" };
const REDES = {
  instagram: { sigla: "IG", nome: "Instagram", formato: "Reels" },
  youtube: { sigla: "YT", nome: "YouTube", formato: "Shorts" },
  tiktok: { sigla: "TT", nome: "TikTok", formato: "" },
};
const DIAS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
const ORIGEM = {
  claude: "escrita pelo Claude",
  modelo: "legenda-modelo (o Claude não respondeu)",
  manual: "escrita por você",
};

const $ = (id) => document.getElementById(id);
const st = {
  edits: [],
  aberto: null,     // id do edit aberto no meio
  formDe: null,     // id cujo texto está nos campos
  sujo: false,      // o Vini mexeu no texto e não salvou
  mudando: null,    // rede com o campo de horário aberto
  mudandoValor: "",
  regras: null,
  arquivo: null,
  miniaturas: new Map(),
};

// --- apoio ---------------------------------------------------------------------------------------------------
function el(tag, attrs = {}, ...filhos) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const f of filhos) if (f != null && f !== false) n.append(f);
  return n;
}

async function api(metodo, url, corpo) {
  const op = { method: metodo, headers: { ...CABECALHO } };
  if (corpo !== undefined) {
    op.headers["Content-Type"] = "application/json";
    op.body = JSON.stringify(corpo);
  }
  let r;
  try {
    r = await fetch(url, op);
  } catch {
    throw new Error("O app não respondeu. Ele ainda está aberto (janela do abrir.cmd)?");
  }
  let dados = null;
  try { dados = await r.json(); } catch { /* resposta sem corpo */ }
  if (!r.ok) throw new Error(dados && typeof dados.detail === "string" ? dados.detail : `Erro ${r.status}.`);
  return dados;
}

const p2 = (n) => String(n).padStart(2, "0");
function brasilia(iso) {
  // Horário de Brasília é sempre UTC-3 (sem horário de verão desde 2019).
  const d = new Date(new Date(iso).getTime() - 3 * 3600e3);
  const hora = `${p2(d.getUTCHours())}:${p2(d.getUTCMinutes())}`;
  return {
    hora,
    texto: `${DIAS[d.getUTCDay()]} ${p2(d.getUTCDate())}/${p2(d.getUTCMonth() + 1)} às ${hora}`,
    local: `${d.getUTCFullYear()}-${p2(d.getUTCMonth() + 1)}-${p2(d.getUTCDate())}T${hora}`,
  };
}

let avisoTimer;
function aviso(texto, ruim = false) {
  const a = $("aviso");
  a.textContent = texto;
  a.classList.toggle("ruim", ruim);
  a.hidden = false;
  clearTimeout(avisoTimer);
  avisoTimer = setTimeout(() => { a.hidden = true; }, ruim ? 7000 : 4000);
}

async function acao(botao, fn, rotuloOcupado) {
  const original = botao.textContent;
  botao.disabled = true;
  if (rotuloOcupado) botao.textContent = rotuloOcupado;
  try {
    await fn();
  } catch (e) {
    aviso(e.message, true);
  } finally {
    botao.disabled = false;
    botao.textContent = original;
  }
}

// --- topo ----------------------------------------------------------------------------------------------------
async function carregarEstado() {
  try {
    const e = await api("GET", "/api/estado");
    const pasta = e.pasta.split(/[\\/]/).slice(-2).join("\\");
    $("conexoes").replaceChildren(
      el("span", { class: e.buffer.ok ? "ok" : "falha", title: e.buffer.texto, text: e.buffer.ok ? "Buffer" : e.buffer.texto }),
      el("span", { class: e.claude.ok ? "ok" : "falha", title: e.claude.texto, text: e.claude.ok ? "Claude Code" : e.claude.texto }),
      el("span", { title: e.pasta, text: `pasta: ${pasta}` }),
    );
    $("simulacao").hidden = !e.simulacao;
    $("erro-ciclo").hidden = !e.erro_ciclo;
    $("erro-ciclo").textContent = e.erro_ciclo ? `Última rodada falhou: ${e.erro_ciclo}` : "";
  } catch (err) {
    $("erro-ciclo").hidden = false;
    $("erro-ciclo").textContent = err.message;
  }
}

// --- lista de edits ------------------------------------------------------------------------------------------
function miniatura(e) {
  // Reaproveita o <video> de cada edit pra não recarregar a miniatura a cada atualização.
  let v = st.miniaturas.get(e.id);
  if (!v) {
    v = el("video", { class: "miniatura", src: `${e.video_url}#t=0.5`, preload: "metadata", muted: true, "aria-hidden": "true" });
    st.miniaturas.set(e.id, v);
  }
  return v;
}

function desenharLista() {
  const lista = $("lista");
  lista.replaceChildren(...st.edits.map((e) => {
    const erros = Object.entries(e.redes).filter(([, p]) => p.status === "erro");
    return el("li", {},
      el("button", { type: "button", class: `item${e.id === st.aberto ? " sel" : ""}`, onclick: () => abrir(e.id) },
        miniatura(e),
        el("span", {},
          el("span", { class: "item-titulo", text: e.titulo }), el("br"),
          el("span", { class: `chip ${e.situacao.codigo}`, text: e.situacao.texto }),
        ),
      ),
      erros.length ? el("div", { class: "item-acoes" }, ...erros.map(([rede]) =>
        el("button", { type: "button", class: "btn mini", onclick: (ev) => tentar(ev.currentTarget, e.id, rede),
          text: `Tentar de novo no ${REDES[rede]?.nome ?? rede}` }))) : null,
    );
  }));
  $("lista-vazia").hidden = st.edits.length > 0;
}

function abrir(id) {
  if (id !== st.aberto && st.sujo && !confirm("Você mudou o texto e não salvou. Abrir outro edit e perder a mudança?")) return;
  if (id !== st.aberto) {
    st.sujo = false;
    st.mudando = null;
  }
  st.aberto = id;
  desenharLista();
  desenharAberto();
  desenharSemana();
}

// --- edit aberto ---------------------------------------------------------------------------------------------
function editAberto() {
  return st.edits.find((e) => e.id === st.aberto) || null;
}

function textoDaRede(e, p) {
  if (p.status === "publicado") return p.quando ? `Publicado ${brasilia(p.quando).texto}` : "Publicado";
  if (p.status === "agendado") return `Sai ${brasilia(p.quando).texto}`;
  if (p.status === "enviando") return `Agendando no Buffer pra ${brasilia(p.quando).texto}…`;
  if (p.status === "erro") return `Erro: ${p.erro || "o Buffer recusou"}`;
  if (p.sem_canal) return `${p.sem_canal} Depois clique em Atualizar agora.`;
  if (e.situacao.codigo === "escrevendo") return "Espera a legenda ficar pronta";
  if (e.situacao.codigo === "esperando") return "Entra na fila quando a espera acabar";
  return "Na fila, esperando um dia livre";
}

function horarioPadrao(p) {
  if (p.quando) return brasilia(p.quando).local;
  const amanha = brasilia(new Date(Date.now() + 864e5).toISOString()).local.slice(0, 10);
  return `${amanha}T${st.regras?.horario_base ?? "19:00"}`;
}

function linhaRede(e, rede, p) {
  const info = REDES[rede] ?? { sigla: rede, nome: rede, formato: "" };
  const status = el("span", { class: `rede-status${p.status === "erro" ? " erro" : ""}`, text: textoDaRede(e, p) });
  if (p.status === "publicado" && p.link) {
    status.append(" ", el("a", { href: p.link, target: "_blank", rel: "noopener", text: "Ver post" }));
  }
  const botoes = el("div", { class: "linha-botoes" });
  if (p.status === "erro") {
    botoes.append(el("button", { type: "button", class: "btn mini", text: "Tentar de novo",
      onclick: (ev) => tentar(ev.currentTarget, e.id, rede) }));
  }
  if (p.status !== "publicado" && p.status !== "enviando" && e.origem_texto) {
    botoes.append(el("button", { type: "button", class: "btn mini", text: "Mudar horário",
      "aria-expanded": String(st.mudando === rede),
      onclick: () => {
        st.mudando = st.mudando === rede ? null : rede;
        st.mudandoValor = horarioPadrao(p);
        desenharRedes(editAberto());
      } }));
  }
  const li = el("li", { class: "rede" },
    el("span", { class: "sigla", title: info.nome, text: info.sigla }),
    el("span", { class: "rede-info" }, el("span", { text: `${info.nome} ${info.formato}`.trim() }), el("br"), status),
    botoes,
  );
  if (st.mudando === rede) {
    const campo = el("input", { type: "datetime-local", value: st.mudandoValor, required: true,
      oninput: (ev) => { st.mudandoValor = ev.target.value; } });
    li.append(el("div", { class: "mudar" },
      el("label", { class: "campo" }, el("span", { text: "Novo horário (Brasília)" }), campo),
      el("button", { type: "button", class: "btn pri", text: "Salvar horário",
        onclick: (ev) => acao(ev.currentTarget, async () => {
          await api("PUT", `/api/edits/${encodeURIComponent(e.id)}/horario`, { rede, quando: campo.value });
          st.mudando = null;
          aviso(`Horário do ${info.nome} mudado.`);
          await atualizarTela();
        }) }),
      el("button", { type: "button", class: "btn", text: "Cancelar",
        onclick: () => { st.mudando = null; desenharRedes(editAberto()); } }),
    ));
  }
  return li;
}

function preencherTexto(e) {
  $("campo-titulo").value = e.titulo;
  $("campo-legenda").value = e.legenda;
  $("campo-hashtags").value = e.hashtags.join(" ");
  st.formDe = e.id;
  st.textoMostrado = JSON.stringify([e.titulo, e.legenda, e.hashtags]);
  st.sujo = false;
  contar();
}

function desenharAberto() {
  const e = editAberto();
  $("nada-aberto").hidden = !!e;
  $("aberto").hidden = !e;
  if (!e) {
    st.aberto = null;
    return;
  }
  const player = $("player");
  if (player.dataset.id !== e.id) {
    player.dataset.id = e.id;
    player.src = e.video_url;
  }
  const textoServidor = JSON.stringify([e.titulo, e.legenda, e.hashtags]);
  if (st.formDe !== e.id || (!st.sujo && textoServidor !== st.textoMostrado)) preencherTexto(e);

  const escrevendo = e.origem_texto === null;
  $("origem").textContent = escrevendo ? "o Claude está escrevendo…" : ORIGEM[e.origem_texto] ?? "";
  for (const id of ["campo-titulo", "campo-legenda", "campo-hashtags", "btn-salvar", "btn-reescrever"]) {
    $(id).disabled = escrevendo;
  }
  const todasSairam = Object.values(e.redes).every((p) => p.status === "publicado");
  $("btn-postar-agora").disabled = escrevendo || todasSairam || !!e.aviso;
  // Com o campo de horário aberto, a atualização automática (a cada 15 s) não redesenha as redes:
  // redesenhar recria o campo e fecha a escolha no meio. Salvar, Cancelar ou abrir outro edit redesenham.
  if (!st.mudando || !$("redes").querySelector(".mudar")) desenharRedes(e);
}

function desenharRedes(e) {
  if (!e) return;
  $("redes").replaceChildren(...Object.entries(e.redes).map(([rede, p]) => linhaRede(e, rede, p)));
}

function contar() {
  $("contador").textContent = `${$("campo-legenda").value.length}/150`;
}

async function tentar(botao, id, rede) {
  await acao(botao, async () => {
    const e = await api("POST", `/api/edits/${encodeURIComponent(id)}/tentar`, { rede });
    const p = e.redes[rede];
    aviso(p.status === "erro" ? `Falhou de novo: ${p.erro}` : `${REDES[rede]?.nome ?? rede} de volta na fila.`, p.status === "erro");
    await atualizarTela();
  });
}

// --- semana --------------------------------------------------------------------------------------------------
let ultimaSemana = [];
async function carregarSemana() {
  try {
    ultimaSemana = await api("GET", "/api/semana");
    desenharSemana();
  } catch (err) {
    $("semana").replaceChildren(el("li", { class: "vazio", text: `Não deu pra ler a fila do Buffer: ${err.message}` }));
  }
}

function desenharSemana() {
  $("semana").replaceChildren(...ultimaSemana.map((d, i) => el("li", { class: `dia${i === 0 ? " hoje" : ""}` },
    el("h3", { text: d.rotulo }),
    ...(d.slots.length ? d.slots.map(slot) : [el("div", { class: "slot livre", text: "livre" })]),
  )));
}

function slot(s) {
  const classes = ["slot"];
  if (s.status === "publicado") classes.push("publicado");
  if (s.edit_id && s.edit_id === st.aberto) classes.push("do-aberto");
  const partes = [
    el("span", { class: "sigla", text: REDES[s.rede]?.sigla ?? s.rede }),
    el("span", { class: "slot-hora", text: brasilia(s.quando).hora }),
    el("span", { class: "slot-titulo", text: s.titulo }),
  ];
  if (s.edit_id) {
    return el("button", { type: "button", class: classes.join(" "), title: s.titulo, onclick: () => abrir(s.edit_id) }, ...partes);
  }
  return el("div", { class: classes.join(" "), title: "Agendado à mão no Buffer" }, ...partes);
}

// --- regras --------------------------------------------------------------------------------------------------
async function carregarRegras() {
  try {
    st.regras = await api("GET", "/api/regras");
  } catch {
    return;
  }
  const r = st.regras;
  const redes = r.redes.map((x) => `no ${REDES[x]?.nome ?? x}`).join(", ").replace(/, ([^,]*)$/, " e $1");
  const porDia = r.posts_por_dia === 1 ? "1 post por dia" : `${r.posts_por_dia} posts por dia`;
  $("resumo-regras").textContent =
    `Regras: ${porDia} em cada rede, por volta das ${r.horario_base} (±${r.variacao_min} min sorteados), ` +
    `${redes}. Edit novo espera ${r.carencia_min} min antes de entrar na fila.`;
}

function abrirRegras() {
  const f = $("form-regras");
  const r = st.regras;
  if (!r) return;
  for (const c of f.querySelectorAll('input[name="redes"]')) c.checked = r.redes.includes(c.value);
  for (const k of ["posts_por_dia", "horario_base", "variacao_min", "carencia_min", "max_agendados_por_canal"]) {
    f.elements[k].value = r[k];
  }
  $("erro-regras").hidden = true;
  $("dialogo-regras").showModal();
}

async function salvarRegras(ev) {
  ev.preventDefault();
  const f = $("form-regras");
  const corpo = {
    redes: [...f.querySelectorAll('input[name="redes"]:checked')].map((c) => c.value),
    horario_base: f.elements.horario_base.value,
  };
  for (const k of ["posts_por_dia", "variacao_min", "carencia_min", "max_agendados_por_canal"]) {
    corpo[k] = Number(f.elements[k].value);
  }
  await acao($("btn-salvar-regras"), async () => {
    try {
      await api("PUT", "/api/regras", corpo);
    } catch (err) {
      $("erro-regras").textContent = err.message;
      $("erro-regras").hidden = false;
      return;
    }
    $("dialogo-regras").close();
    aviso("Regras salvas. Valem pros próximos agendamentos.");
    await carregarRegras();
    await atualizarTela();
  });
}

// --- enviar edit ---------------------------------------------------------------------------------------------
function erroEnvio(texto) {
  $("erro-envio").textContent = texto;
  $("erro-envio").hidden = !texto;
}

function escolher(arquivo) {
  erroEnvio("");
  if (!arquivo) return;
  if (!arquivo.name.toLowerCase().endsWith(".mp4")) {
    erroEnvio("Envie um vídeo .mp4.");
    return;
  }
  st.arquivo = arquivo;
  $("nome-arquivo").textContent = `${arquivo.name} · ${(arquivo.size / 1048576).toFixed(1)} MB`;
  $("titulo-novo").value = arquivo.name.replace(/\.mp4$/i, "");
  $("escolhido").hidden = false;
  $("titulo-novo").focus();
}

function limparEnvio() {
  st.arquivo = null;
  $("arquivo").value = "";
  $("escolhido").hidden = true;
  $("progresso").hidden = true;
  $("progresso").value = 0;
  $("btn-enviar").disabled = false;
}

function enviar(ev) {
  ev.preventDefault();
  if (!st.arquivo) return;
  const dados = new FormData();
  dados.append("arquivo", st.arquivo);
  dados.append("titulo", $("titulo-novo").value.trim());
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/edits");
  xhr.setRequestHeader("X-VnZ-Edits", "1");
  $("progresso").hidden = false;
  $("btn-enviar").disabled = true;
  erroEnvio("");
  xhr.upload.onprogress = (p) => {
    if (p.lengthComputable) $("progresso").value = (p.loaded / p.total) * 100;
  };
  xhr.onload = async () => {
    let resposta = null;
    try { resposta = JSON.parse(xhr.responseText); } catch { /* sem corpo */ }
    if (xhr.status === 200) {
      limparEnvio();
      aviso("Edit enviado. O Claude já está escrevendo a legenda.");
      await carregarEdits();
      abrir(resposta.id);
    } else {
      $("btn-enviar").disabled = false;
      $("progresso").hidden = true;
      erroEnvio(resposta && typeof resposta.detail === "string" ? resposta.detail : `Erro ${xhr.status} ao enviar.`);
    }
  };
  xhr.onerror = () => {
    $("btn-enviar").disabled = false;
    erroEnvio("Não deu pra enviar: o app ainda está aberto?");
  };
  xhr.send(dados);
}

// --- atualizar -----------------------------------------------------------------------------------------------
async function carregarEdits() {
  st.edits = await api("GET", "/api/edits");
  for (const id of st.miniaturas.keys()) if (!st.edits.some((e) => e.id === id)) st.miniaturas.delete(id);
  desenharLista();
  desenharAberto();
}

async function atualizarTela() {
  try {
    await carregarEdits();
  } catch (err) {
    aviso(err.message, true);
  }
  await carregarSemana();
}

// --- ligações ------------------------------------------------------------------------------------------------
function ligar() {
  // Fechar ou recarregar a aba com texto não salvo: o navegador pergunta antes.
  window.addEventListener("beforeunload", (ev) => {
    if (!st.sujo) return;
    ev.preventDefault();
    ev.returnValue = "";
  });
  const alvo = $("alvo");
  $("arquivo").addEventListener("change", (ev) => escolher(ev.target.files[0]));
  alvo.addEventListener("dragover", (ev) => { ev.preventDefault(); alvo.classList.add("por-cima"); });
  alvo.addEventListener("dragleave", () => alvo.classList.remove("por-cima"));
  alvo.addEventListener("drop", (ev) => {
    ev.preventDefault();
    alvo.classList.remove("por-cima");
    escolher(ev.dataTransfer.files[0]);
  });
  // Arquivo solto fora da área não abre no navegador.
  window.addEventListener("dragover", (ev) => ev.preventDefault());
  window.addEventListener("drop", (ev) => ev.preventDefault());
  $("form-enviar").addEventListener("submit", enviar);
  $("btn-cancelar-envio").addEventListener("click", limparEnvio);

  for (const id of ["campo-titulo", "campo-legenda", "campo-hashtags"]) {
    $(id).addEventListener("input", () => { st.sujo = true; contar(); });
  }
  $("form-texto").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const e = editAberto();
    if (!e) return;
    acao($("btn-salvar"), async () => {
      const novo = await api("PUT", `/api/edits/${encodeURIComponent(e.id)}/texto`, {
        titulo: $("campo-titulo").value,
        legenda: $("campo-legenda").value,
        hashtags: $("campo-hashtags").value.split(/\s+/).filter(Boolean),
      });
      st.sujo = false;
      const agendados = Object.values(novo.redes).some((p) => p.status === "agendado");
      aviso(agendados ? "Texto salvo. Os posts agendados já saem com o texto novo." : "Texto salvo.");
      st.formDe = null;
      await atualizarTela();
    });
  });
  $("btn-reescrever").addEventListener("click", (ev) => {
    const e = editAberto();
    if (!e) return;
    if (st.sujo && !confirm("Escrever de novo apaga o texto que você mudou. Continuar?")) return;
    acao(ev.currentTarget, async () => {
      await api("POST", `/api/edits/${encodeURIComponent(e.id)}/reescrever`);
      st.formDe = null;
      aviso("Legenda nova escrita.");
      await atualizarTela();
    }, "Escrevendo…");
  });
  $("btn-postar-agora").addEventListener("click", (ev) => {
    const e = editAberto();
    if (!e) return;
    if (st.sujo) {
      aviso("Salve o texto antes de postar.", true);
      return;
    }
    if (!confirm(`Postar “${e.titulo}” agora? Sai em uns 2 minutos nas redes que ainda não publicaram `
      + "(o YouTube espera, se o último Short saiu há menos de 24 h).")) return;
    acao(ev.currentTarget, async () => {
      const novo = await api("POST", `/api/edits/${encodeURIComponent(e.id)}/postar-agora`);
      // O Buffer grátis só deixa sair 1 Short a cada 24 h: o YouTube pode ter ficado pra mais tarde.
      const depois = Object.entries(novo.redes)
        .filter(([, p]) => p.status === "agendado" && p.quando && new Date(p.quando) - Date.now() > 10 * 60e3)
        .map(([r, p]) => `o ${REDES[r].nome} sai ${brasilia(p.quando).texto} (limite de 24 h do Buffer)`);
      aviso(depois.length ? `Agendado: ${depois.join("; ")}; o resto sai em uns 2 minutos.`
        : "Agendado pra sair em uns 2 minutos.");
      await atualizarTela();
    }, "Postando…");
  });
  $("btn-descartar").addEventListener("click", (ev) => {
    const e = editAberto();
    if (!e) return;
    if (!confirm(`Descartar “${e.titulo}”? Ele sai da lista e da fila do Buffer; o vídeo vai pra pasta descartados.`)) return;
    acao(ev.currentTarget, async () => {
      await api("POST", `/api/edits/${encodeURIComponent(e.id)}/descartar`);
      st.sujo = false;
      st.aberto = null;
      aviso("Edit descartado.");
      await atualizarTela();
    });
  });

  $("btn-regras").addEventListener("click", abrirRegras);
  $("btn-fechar-regras").addEventListener("click", () => $("dialogo-regras").close());
  $("form-regras").addEventListener("submit", salvarRegras);
  $("btn-atualizar").addEventListener("click", (ev) => acao(ev.currentTarget, async () => {
    await api("POST", "/api/atualizar");
    await atualizarTela();
    await carregarEstado();
    aviso("Tudo conferido com o Buffer.");
  }, "Atualizando…"));
}

async function iniciar() {
  ligar();
  await Promise.all([carregarEstado(), carregarRegras()]);
  await atualizarTela();
  setInterval(atualizarTela, 15000);
  setInterval(carregarEstado, 60000);
}

iniciar();
