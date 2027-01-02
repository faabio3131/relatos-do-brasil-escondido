# Motor de Vídeo Animado Gratuito (HyperFrames + Edge TTS + FFmpeg)

Este motor evolui o pipeline do repositório `relatos-do-brasil-escondido` de slides estáticos (apenas zoom/pan) para **vídeos animados em camadas (motion graphics 2D + legendas cinéticas palavra por palavra + KPIs animados + transições GSAP)** renderizados em **MP4 a custo R$ 0** no GitHub Actions.

## O que este motor faz automaticamente

1. **Lê seus roteiros existentes** (`*-roteiro-final.md` com `## Narração completa` e `**1. Título**`) sem precisar reescrever nada.
2. **Grava a narração gratuita com Edge TTS** (`pt-BR-AntonioNeural`) e captura os **timestamps exatos palavra por palavra** (`WordBoundary`).
3. **Detecta números e dados fortes automaticamente** (ex.: `R$ 280`, `42%`, `40 °C`, anos, horas) e cria **badges de KPI animados** na tela.
4. **Anima em camadas via HyperFrames (HTML + CSS + GSAP):**
   - Se existirem ilustrações em `pipeline/producao/<episodio>/imagens/seg_NN.jpg`, combina a arte com palco animado, barra de capítulo, KPIs e legendas cinéticas.
   - Se **não** existirem imagens ainda, gera cenas inteiras em **motion graphics vetorial animado (SVG + tipografia cinética + gradientes em movimento)** — pronto para postar mesmo sem gerar nenhuma imagem.
5. **Suporta 9:16 (Shorts, Reels, TikTok) e 16:9 (YouTube Longo)** com exportação pronta de `.mp4`, `.srt` e `-capitulos.txt`.

---

## Como ativar no GitHub Actions (1 passo único)

Por limitação de permissão OAuth para criar arquivos direto em `.github/workflows/`, o workflow foi entregue em `pipeline/render-hyperframes.yml`.

1. **Faça merge do Pull Request** na `main`.
2. Na interface web do GitHub (com a **tradução automática do navegador desativada**), abra `pipeline/render-hyperframes.yml`, clique no ícone de lápis (**Edit**) e mude o caminho do arquivo para:
   ```text
   .github/workflows/render-hyperframes.yml
   ```
3. Faça commit na `main`. O workflow **"Renderizar Vídeo Animado (HyperFrames + Edge TTS)"** aparecerá na aba **Actions**.

---

## Como rodar o primeiro teste rápido (~40 segundos)

1. Vá em **Actions → Renderizar Vídeo Animado (HyperFrames + Edge TTS) → Run workflow**.
2. Use os valores padrão para validar em poucos minutos:
   - `roteiro`: `06-conta-de-luz-verao-roteiro-final.md`
   - `episodio`: `ep06-conta-de-luz`
   - `formato`: `9x16`
   - `segmentos`: `1,2` *(teste rápido dos 2 primeiros segmentos; depois use `all` para o episódio inteiro)*
   - `tema`: `editorial-dark` *(ou `aquarela-pro` / `investigativo`)*
   - `qualidade`: `draft` *(para preview rápido)* ou `looks` *(padrão final para publicação)*
3. Ao terminar, baixe o artifact **`hyperframes-ep06-conta-de-luz-9x16`** contendo o `.mp4` pronto, o `.srt` e o `-capitulos.txt`.

## Clipes de fundo em vídeo (padrão 20+10+10)

Coloque em `pipeline/producao/<episodio>/clipes/` os arquivos `abertura-1.mp4`, `abertura-2.mp4`, `meio.mp4`, `encerramento.mp4` e um `clipes.json`:

```json
{"clipes": [
  {"arquivo": "abertura-1.mp4", "inicio_seg": 0, "duracao_seg": 10},
  {"arquivo": "abertura-2.mp4", "inicio_seg": 10, "duracao_seg": 10},
  {"arquivo": "meio.mp4", "segmento": 12, "offset_seg": 0, "duracao_seg": 10},
  {"arquivo": "encerramento.mp4", "fim": true, "duracao_seg": 10}
]}
```

Nos beats dentro da janela o fundo vira `<video>` filho direto da raiz da composição, com `data-start`/`data-duration`/`data-media-start` próprios (track 1, entre fundo e overlay do Caramelo/legenda). `<video>` aninhado dentro de beat/wrapper NÃO é registrado pelo HyperFrames e renderiza preto — foi o bug da Pedra em 01/01/2027. Fora da janela volta a imagem `seg_NN` (que também fica embaixo do clipe como fallback, com poster). Clipe declarado ausente ou mais curto que a janela falha o build alto. O artifact inclui cópia leve 854x480 e frames de prova (5s, 15s, meio, fim-5s) para conferir as janelas sem baixar o master.
