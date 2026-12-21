# VnZ Edits Postador

App local (FastAPI + HTML/JS puros) que agenda os edits do canal VnZ Edits no Instagram, no YouTube e no TikTok pelo Buffer.
O dono é o Vini; fale com ele em português do Brasil, simples e direto.

## Mapa

- `vnz_edits/config.py`: config.yaml + padrões, regras validadas, `agora()` em UTC−3.
- `vnz_edits/edits.py`: pasta Prontos (vídeo + ficha .json), varredura, `situacao()`.
- `vnz_edits/texto.py`: legenda e hashtags pelo `claude -p`, com legenda-modelo de reserva.
- `vnz_edits/agenda.py`: próximo horário livre por rede, semana.
- `vnz_edits/buffer.py` / `simulacao.py`: cliente GraphQL do Buffer e o Buffer de mentira.
- `vnz_edits/redes.py`: texto e metadados por rede.
- `vnz_edits/motor.py`: ciclo e ações (tudo sob uma trava; o Claude roda fora dela).
- `vnz_edits/app.py`, `__main__.py`, `abrir.cmd`: servidor em 127.0.0.1:8766 e laço de 60 s.
- `web/`: a tela única.

## Testes

`.venv\Scripts\python -m pytest -q`. Mudança de comportamento começa por um teste que falha.

## Regras que não podem quebrar

- O título é do Vini: o app nunca reescreve o título.
- Nenhum teste fala com o Buffer ou com o Claude Code de verdade (use `BufferFalso` e escritor falso).
- Segredos só no `.env`. Nunca commitar `.env`, `config.yaml`, vídeos, `simulacao.json`, `*.log`, `.superpowers/`, `.venv/`.
- Não alterar nada na pasta `VnZ Cortes` (ao lado de `VnZ Edits`; outro projeto, só ler).
- Nunca mexer nos vídeos originais em `VnZ Edits\Projetos`; pra testar, use uma cópia.
- O plano grátis do Buffer dá ~100 requisições por dia com os 3 canais (~66 com 2): nada de chamar o Buffer em laço ou a cada pedido da tela.
  Use a leitura guardada no motor (`sincronizar`), e antes de apagar ou trocar um post confira se ele já saiu.
- O app escuta só em `127.0.0.1`; pedidos que mudam algo precisam do cabeçalho `X-VnZ-Edits: 1`.
- Os commits são do Vini: não fazer commit nem push sem ele pedir.
