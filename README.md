# VnZ Edits Postador

App local que agenda e posta os edits do canal **VnZ Edits** no Instagram (Reels), no YouTube (Shorts) e no TikTok, pelo
[Buffer](https://buffer.com). Você exporta o edit do CapCut e dá o título; o Claude Code do PC escreve a legenda e as
hashtags; o app escolhe um horário livre na semana e agenda nas três redes. Tudo numa tela só, no navegador.

![A tela do app: lista de edits à esquerda, o edit aberto no meio e a semana à direita](docs/tela.jpg)

## O que ele faz

- **Recebe o edit** de dois jeitos: soltando o `.mp4` na tela (com o título que você quiser) ou exportando direto
  pra pasta `Prontos` (o nome do arquivo vira o título).
- **Escreve o texto** com o Claude Code do seu PC (`claude -p`): legenda curta no tom do canal e 4 ou 5 hashtags. Se o
  Claude não responder, usa uma legenda-modelo. O título é sempre o seu; o app nunca reescreve.
- **Espera 30 minutos** antes de agendar, pra você conferir e mudar o texto se quiser.
- **Agenda sem cara de robô:** 1 post por dia em cada rede, por volta das 19h, com uns minutos sorteados pra mais ou
  pra menos, e as redes nunca no mesmo minuto. Respeita o que você agendou à mão no Buffer.
- **Limite do YouTube:** no plano grátis o Buffer só deixa sair 1 Short a cada 24 horas corridas. O app agenda o
  YouTube só depois disso (o **Postar agora** deixa o YouTube pra quando puder, e o **Mudar horário** avisa o
  primeiro horário livre). Com mais de 1 post por dia, o YouTube vai ficando pra trás das outras redes.
- **Acompanha até sair:** confere no Buffer logo depois do horário e marca "publicado" com o link do post.
- **Cabe no plano grátis do Buffer:** o app guarda o que leu do Buffer e só pergunta de novo quando precisa
  (edit novo pra agendar, post que passou da hora, semana com mais de 3 horas). Com um edit por dia e a tela aberta
  o dia todo, são umas 30 requisições por dia; o limite com 3 canais é de 3.000 a cada 30 dias. Se o Buffer pedir
  pra esperar, o app espera, e nada fica marcado como erro por isso.
- **Falta conectar uma rede?** O app avisa no edit e segue postando nas outras.
- Texto mudado depois de agendado? O post no Buffer é recriado no mesmo horário com o texto novo. Vídeo reexportado
  com o mesmo título antes de sair? Troca o vídeo e agenda de novo.

## O que precisa

- Windows com **Python 3.12** (`py -3.12`).
- **Claude Code** instalado e com login feito (o app chama `claude -p`). Sem ele, o app usa a legenda-modelo.
- Uma **conta do Buffer** com o **Instagram Profissional**, o **YouTube** e o **TikTok** dos edits conectados, e uma
  **chave de API** (publish.buffer.com → Settings → API → Create a new API key). O plano grátis do Buffer tem 3 canais
  e guarda até 10 posts agendados por canal.

## Instalar e abrir

Dê dois cliques no **`abrir.cmd`**. Na primeira vez ele cria o ambiente (`.venv`), instala o que precisa e cria o
`.env` a partir do `.env.example`. Depois ele liga o app e abre `http://127.0.0.1:8766` no navegador.
Pra desligar, feche a janela preta.

O app só escuta no próprio PC (`127.0.0.1`) e recusa pedidos que venham de outros sites abertos no navegador.

## Configurar

- **`.env`** (segredos, nunca vai pro Git): coloque a chave em `BUFFER_ACCESS_TOKEN`. Os outros campos são opcionais;
  o `.env.example` explica cada um.
- **`config.yaml`** (opcional, também fora do Git): copie o `config.example.yaml` se quiser mudar a pasta dos edits, a
  descrição do canal que o Claude usa, a legenda-modelo ou as hashtags de reserva. As regras de horário também
  mudam pela tela, no botão **Regras**.
- **Modo simulação:** com `MODO_SIMULACAO=sim` no `.env`, o app usa um Buffer de mentira e nada é postado de verdade.
  Serve pra testar a tela. Os posts de mentira ficam em `simulacao.json`.

## Como usar

1. Solte o `.mp4` na área **Enviar edit** e confira o título, ou exporte do CapCut direto pra pasta `Prontos`.
2. O edit aparece na lista com **Claude escrevendo a legenda…** e depois **esperando você · fila em N min**.
3. Clique nele pra assistir e conferir o texto. Mude o que quiser e clique em **Salvar texto**, ou peça
   **Escrever de novo**.
4. Quando a espera acaba, o app agenda. A semana à direita mostra o que sai em cada dia, inclusive o que você
   agendou à mão no Buffer.

Botões do edit aberto: **Postar agora** (sai em uns 2 minutos), **Mudar horário** (por rede), **Descartar** (tira da
fila do Buffer e move o vídeo pra `Prontos\descartados`, sem apagar).

| Na lista | Quer dizer |
|---|---|
| Claude escrevendo a legenda… | o Claude Code está escrevendo o texto |
| esperando você · fila em N min | o texto está pronto; dá tempo de conferir antes de agendar |
| na fila · esperando dia livre | a semana está cheia ou o Buffer já tem 10 posts agendados nesse canal |
| agendado · IG ter 18:51 · YT ter 19:09 | está no Buffer, com o horário de cada rede |
| publicado · IG e YT | saiu nas redes |
| erro no YouTube | o Buffer recusou; o motivo aparece no edit, e **Tentar de novo** agenda outra vez |

O botão **Atualizar agora** lê o Buffer na hora: use depois de mexer em algo direto no site do Buffer.

## Como funciona por dentro

| Arquivo | O que faz |
|---|---|
| `vnz_edits/config.py` | Lê o `config.yaml` com os valores padrão, valida e salva as regras; horário de Brasília (UTC−3). |
| `vnz_edits/edits.py` | A pasta `Prontos`: cada `.mp4` tem uma ficha `.json` ao lado; varre arquivos novos e diz a situação de cada edit. |
| `vnz_edits/texto.py` | Pede legenda e hashtags ao Claude Code e confere a resposta; senão, usa a legenda-modelo. |
| `vnz_edits/agenda.py` | Escolhe o próximo horário livre por rede e monta a semana. |
| `vnz_edits/buffer.py` | Cliente da API GraphQL do Buffer: canais, envio do vídeo, criar, ver, listar e apagar posts. |
| `vnz_edits/simulacao.py` | O Buffer de mentira, usado nos testes e no modo simulação. |
| `vnz_edits/redes.py` | Texto e detalhes de cada rede (Reels no Instagram; Shorts no YouTube, com título até 100 caracteres; TikTok). |
| `vnz_edits/motor.py` | Junta tudo: o ciclo de cada minuto (varrer, escrever, agendar, conferir) e as ações da tela. |
| `vnz_edits/app.py` | Servidor local (FastAPI) com as rotas da tela e o laço de fundo. |
| `web/` | A tela: HTML, CSS e JavaScript puros, sem biblioteca e sem build. |

## Testes

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

Nenhum teste fala com o Buffer ou com o Claude Code de verdade: o Buffer é o de mentira e o Claude é trocado por uma
função falsa.
