# VnZ Edits Postador — desenho

Data: 2026-12-21 · Dono: Vini (estudante de Ciência da Computação) · Idioma do projeto: português do Brasil

## 1. Intenção e porquê

O Vini tem dois canais: **VnZ Cortes** (cortes automáticos de lives, já com projeto próprio que agenda pelo Buffer)
e **VnZ Edits** (edits que ele monta à mão no CapCut). Hoje ele agenda cada edit na mão pelo site do Buffer.

Ele quer:
- parar de agendar edit por edit: mandou o edit, ele sai sozinho num horário bom no Instagram e no YouTube;
- **ver** o que está acontecendo numa interface (o que está pronto, o que sai quando, se deu certo);
- ter um projeto organizado pra **publicar no GitHub** (portfólio).

Sucesso: ele envia um edit pela interface, dá o título, e não precisa fazer mais nada pra ele sair nas duas redes;
de relance ele vê a semana e sabe se faltam edits pros próximos dias.

## 2. Objetivos, não-objetivos e anti-objetivos

**Objetivos**
- Receber o edit (pela interface ou por uma pasta) com o título que o Vini deu.
- Escrever legenda e hashtags sozinho (Claude Code), com reserva se falhar.
- Agendar Reels (Instagram) e Shorts (YouTube) pelo Buffer, seguindo regras de ritmo.
- Mostrar tudo numa tela única e deixar o Vini mudar texto, horário, postar na hora ou descartar.
- Projeto público no GitHub, com README e testes.

**Não-objetivos (fora desta versão)**
- TikTok. A estrutura por rede deve deixar fácil ligar depois, mas não entra agora.
- Métricas e views dos posts.
- Editar vídeo, cortar, pôr legenda no vídeo.
- Rodar num servidor na internet: é um app local, só no PC dele.
- O Claude assistir ao vídeo: ele escreve a partir do título (e do que o canal é).

**Anti-objetivos (se acontecer, falhou mesmo funcionando)**
- Um edit sair sem o Vini ter tido chance de conferir o texto (por isso a espera de 30 min).
- O mesmo edit postado duas vezes na mesma rede.
- A postagem travar porque o Claude Code falhou.
- A chave do Buffer, os vídeos ou o `.env` irem pro GitHub.
- Mexer no projeto do VnZ Cortes ou quebrar algo dele.
- Cara de robô/spam: horário cravado todo dia, vários posts colados.

## 3. Restrições

- **Buffer grátis: 3 canais por conta** (e no máximo 8 canais diferentes na vida da conta); o VnZ Cortes já usa os 3
  da conta dele. Os edits usam uma **segunda conta grátis do Buffer**, com chave de API própria. Fonte:
  https://support.buffer.com/articles/buffer-pricing-and-features-6pJrOPuzIt
- Buffer grátis guarda no máximo ~10 posts agendados por canal: a fila não pode passar disso.
- Instagram só publica sozinho com conta **Profissional** (Criador ou Empresa).
- O upload simples usado no projeto dos cortes recusa vídeo acima de 100 MB (`enviar_video` em `buffer.py`).
- PC Windows 10, Python 3.12 (já instalado), Claude Code de linha de comando instalado e com login.
- O Buffer publica no horário mesmo com o PC desligado; mas **pegar edit novo, chamar o Claude e agendar só acontece
  com o app aberto**.
- Repositório público: segredos só no `.env` (fora do Git), com modelo `.env.example`.
- Pasta do projeto: `C:\Users\vinic\OneDrive\Documentos\VnZ Edits\vnz-edits-postador` (ainda sem Git).
- **Passo manual do Vini antes de testar de verdade:** ter a conta do Buffer dos edits com o Instagram (Profissional)
  e o YouTube do VnZ Edits conectados e criar a chave de API dela. Enquanto isso não existir, tudo é construído e
  testado com redes falsas.

## 4. Abordagens consideradas

**Quem escreve legenda e hashtags** — o Vini escolheu a 1, com a 3 de reserva.
1. *Claude Code no PC* (`claude -p`, como o app do VnZ Cortes já faz em `app/backend/escolha_ia.py`): usa a
   assinatura dele, sem custo extra nem chave nova. Só funciona onde o Claude Code está instalado e logado.
   **Escolhida.**
2. *API do Claude (SDK oficial)*: roda em qualquer lugar, mas exige conta no Console da Anthropic com crédito,
   separada da assinatura. Descartada por isso.
3. *Legenda-modelo + hashtags fixas, sem IA*: custo zero, nunca falha, mas os posts ficam repetitivos.
   **Fica como reserva** quando a 1 falhar.

**Como o código se organiza** — decisão minha (Claude), o Vini não contestou.
1. *Projeto separado, adaptando o código do postador dos cortes* (cliente do Buffer, regras de ritmo): independente,
   limpo pra mostrar no GitHub, não arrisca o que já funciona. **Escolhida.**
2. *Biblioteca compartilhada pelos dois projetos*: menos código repetido, mas obriga a mexer no VnZ Cortes e prende
   um projeto ao outro.
3. *Um "perfil edits" dentro do vnz-clipper*: mistura canais e contas num projeto que não é dele, e não dá um
   repositório próprio.

**Arrumação da interface** — o Vini escolheu a B (comparou nos rascunhos).
- A: abas, como o app dos cortes. B: **tudo numa tela só**. **Escolhida.**

## 5. O que foi decidido

### 5.1 Entrada do edit
- **Pela interface (principal):** área "Enviar edit" no topo da lista: soltar o vídeo (arrastar) ou "Escolher no PC";
  aparece o arquivo com barra de envio e um campo **Título** (vem preenchido com o nome do arquivo, o Vini corrige);
  botão **Enviar**. O vídeo é gravado na pasta de prontos.
- **Pela pasta (alternativa):** exportar do CapCut direto pra `C:\Users\vinic\OneDrive\Documentos\VnZ Edits\Prontos`.
  O título é o nome do arquivo sem extensão. *(Pasta e caminho: proposta minha.)* A pasta ainda não existe: o app
  cria na primeira vez.
- **Mesmo arquivo de novo** *(decisão minha)*: se chegar um vídeo com o mesmo título de um edit que ainda não foi
  publicado, o vídeo novo substitui o antigo (o texto fica). Se o edit já foi publicado, o arquivo novo é ignorado e
  a interface avisa: nada é postado de novo.
- **O título é sempre do Vini.** Nada no sistema reescreve o título.

### 5.2 Texto do post
- Assim que o edit entra, o Claude Code escreve **legenda** e **hashtags (4 ou 5)** a partir do título e de uma
  descrição do canal VnZ Edits (edits de streamer/Coringa/LOUD, funk, resenha). Resposta em formato estruturado
  (JSON) pra o código ler sem adivinhar.
- Se o Claude Code não estiver instalado, sem login, estourar o tempo ou devolver lixo: usa a **legenda-modelo** do
  canal + hashtags fixas (configuráveis). A interface mostra de onde veio o texto (Claude ou modelo).
- O texto fica salvo ao lado do vídeo e pode ser editado na interface. **"Escrever de novo"** pede outra versão ao
  Claude.
- YouTube: título do Short = título do Vini (cortado em 100 caracteres); descrição = legenda + hashtags.
  Instagram: legenda + hashtags.

### 5.3 Ciclo de vida de um edit
`escrevendo` (Claude trabalhando) → `esperando você` (carência de 30 min, dá pra mudar o texto ou descartar) →
`agendado` (por rede, com horário) → `publicado` (por rede, com link) — ou `erro` (por rede, com mensagem e
"Tentar de novo"). `descartado`: sai da lista, o vídeo vai pra `Prontos\descartados` (não apaga) e, se já estava
agendado, o post é tirado do Buffer.
- Cada rede anda sozinha: erro no YouTube não segura o Instagram, e só a rede que falhou é tentada de novo.
- Nunca duplica: o que já foi mandado pro Buffer fica registrado e não é mandado de novo.

### 5.4 Regras de ritmo (proposta minha; o Vini viu nos rascunhos e não contestou; editáveis em "Regras")
| regra | padrão |
|---|---|
| redes | Instagram (Reels) e YouTube (Shorts) |
| posts por dia em cada rede | 1 |
| horário-base | 19:00 |
| variação | ±20 min, sorteada por rede (as duas redes não saem no mesmo minuto) |
| carência de edit novo | 30 min |
| ordem da fila | o edit mais antigo sai primeiro; cada edit vai pro próximo dia livre |
| limite à frente | não passar de ~10 posts agendados por canal (limite do Buffer grátis) |

Regras ficam num arquivo de configuração fora do Git, com modelo versionado.

**O que conta como dia ocupado** *(decisão minha)*: tudo que está agendado no canal do Buffer, não só o que o app
mandou. Se o Vini agendar algo na mão no site do Buffer, o app enxerga e não põe outro edit no mesmo dia. Por isso o
app lê a fila de cada canal no Buffer (consulta `posts`) antes de escolher o dia, e a semana na interface mostra
também os posts feitos na mão. Fuso: horário de Brasília (UTC−3), igual ao projeto dos cortes.

### 5.5 Interface (tela única)
Rascunhos aprovados: `.superpowers/brainstorm/1790-1797872501/content/tela-unica-v2.html` (tela inteira) e
`tela-unica-v3-enviar.html` (área de envio).
- **Topo:** nome/logo VnZ Edits (logo em `VnZ Edits\Identidade Visual\vnzedits.png`), status ✓/✗ do Buffer e do
  Claude Code, botão **Regras**.
- **Esquerda:** "Enviar edit" (5.1) e a lista de edits com o estado de cada um (5.3).
- **Meio:** o edit aberto: player do vídeo, título (editável), legenda (editável, com "Escrever de novo"), hashtags,
  horário em cada rede, botões **Salvar texto**, **Postar agora** (sai em ~2 min nas redes ligadas, ignora o ritmo),
  **Mudar horário** e **Descartar**.
- **Direita:** a semana (hoje + 6 dias), o que sai em cada rede e quando; dias sem post aparecem como "livre".
- O status dos posts no Buffer é atualizado sozinho de tempos em tempos enquanto o app está aberto.

### 5.6 Como roda
- App local: servidor em `127.0.0.1` (porta diferente da 8765 do app dos cortes) + página no navegador, aberto por
  dois cliques num `abrir.cmd` que na 1ª vez cria o ambiente e instala as dependências (mesmo esquema de
  `vnz-clipper\app\abrir.cmd`).
- Mesma base técnica do app dos cortes, que o Vini já conhece: Python 3.12, FastAPI + uvicorn, front em HTML/CSS/JS
  puro sem build, `requests` pro Buffer, `python-dotenv`, `pyyaml`.
- Enquanto aberto: olha a pasta de prontos, chama o Claude, respeita a carência, agenda e atualiza status sozinho.

### 5.7 GitHub
- O Git é preparado no PC; **subir pro GitHub só quando o Vini aprovar** *(decisão minha)*.
- Repositório público próprio. README em português: o que é, como instalar (Python, Claude Code com login, 2ª conta
  do Buffer com Instagram Profissional e YouTube conectados, chave de API no `.env`), como usar, e prints da tela.
- `.gitignore` cobre `.env`, configuração pessoal, vídeos (`*.mp4`, `*.mov`…), `.venv`, `.superpowers/`.
- Testes automatizados que **nunca** falam com o Buffer nem com o Claude de verdade (usar falsos, como em
  `vnz-clipper\tests\test_postagem.py`).

## 6. Referências no projeto dos cortes (pra adaptar, não importar)
Raiz: `C:\Users\vinic\OneDrive\Documentos\VnZ Cortes\vnz-clipper`
- `postador/vnz_postador/buffer.py`: cliente GraphQL do Buffer (organização, canais, upload do vídeo, `createPost`
  agendado, `ver_post`).
- `postador/vnz_postador/redes/instagram_buffer.py` e `youtube_buffer.py`: metadados de Reel/Short; interface
  `postar(item, agendar_para) -> id do post`.
- `postador/vnz_postador/auto.py`: fila e horários com regras anti-spam (variação, intervalo, ocupação).
- `app/backend/escolha_ia.py`: como achar e chamar o Claude Code (`claude -p`, erros de login/instalação).
- `app/`: estrutura do app local (rotas `/api/*`, tarefas em segundo plano, `abrir.cmd`).

## 7. Deixado pra quem for construir
- Formato exato de onde guardar o estado de cada edit (ficha `.json` ao lado do vídeo, como nos cortes, ou banco
  SQLite) e como nomear o arquivo quando o título tem caractere proibido no Windows.
- Texto do pedido ao Claude (prompt) e da legenda-modelo; limites de tamanho da legenda.
- Como mudar horário ou tirar um post já agendado no Buffer. A referência pública da API tem `deletePost` e a
  consulta `posts`, então apagar e criar de novo funciona; se der pra editar no lugar, melhor — conferir.
- O que fazer com vídeo acima de 100 MB (avisar pra exportar menor, ou upload em partes se o Buffer aceitar).
- Intervalo de atualização do status e de checagem da pasta.
- Categoria do YouTube.
- Estilo visual, desde que siga a arrumação aprovada e use o logo.
- Estrutura de pastas do código e ferramenta de testes.
