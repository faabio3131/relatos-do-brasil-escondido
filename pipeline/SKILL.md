## name: relatos-producao-viral-aquarela
description: Produz pacotes completos de vídeos longos (9–13 min, 16:9) e Shorts linkados (1m–2m15s, 9:16) para o canal Relatos do Brasil Escondido usando ilustrações editoriais unificadas em aquarela, narração pt-BR, legendas .srt e montagem determinística via FFmpeg sem API paga de vídeo.

# Skill: Produção Editorial Viral — Relatos do Brasil Escondido

Use esta skill sempre que for criar, revisar, preparar assets ou renderizar um episódio do repositório `faabio3131/relatos-do-brasil-escondido`.

## 1. Princípios invioláveis

* **Zero API paga de vídeo por segundo** (não usar geradores de vídeo por segundo como Muse Video 2 ou similares para renderizar vídeos longos). Todo movimento é gerado via código (**FFmpeg Ken Burns**).

* **Identidade visual 100% unificada:** nunca misturar fotos de banco de imagem com ilustrações de IA no mesmo vídeo. Todas as cenas de um episódio usam o mesmo **Prompt Visual Mestre** abaixo.

* **Conteúdo original e verificável:** citar apenas números, datas e fontes reais (INMET, OMS, ONS, ANEEL, INPE, Fiocruz, Sabesp, SGB). Nunca inventar estatísticas. Sempre marcar uso de conteúdo sintético/IA conforme política do YouTube.

* **Aprovação humana antes de publicar:** nunca publicar automaticamente sem confirmação explícita do Fábio.

## 2. Contrato de arquivos por episódio

Entrada: `*-roteiro-final.md` (na raiz ou em `roteiros/`).
Saída por episódio em `pipeline/producao/<episodio_id>/`:

* `cenas.json` — lista estruturada de cenas extraída do roteiro (texto da narração, prompt visual completo, tipo de movimento Ken Burns, duração alvo).

* `imagens/seg_01.png` ... `imagens/seg_NN.png` — imagens 16:9 (`1920x1080` ou proporção exata 16:9) geradas com o Prompt Visual Mestre.

* `audio/narracao.mp3` — narração limpa em pt-BR (tom documental, grave e acolhedor; sem pausas mortas longas).

* `legendas/episodio.srt` — legendas sincronizadas.

* `seo.md` — 2 títulos (< 62 caracteres), descrição com capítulos e fontes reais, comentário fixado com pergunta binária e 2 conceitos de thumbnail (Teste A/B).

* `short-roteiro.md` — roteiro do Short de funil (1m30–2m) na cadeia **"Problema → Solução → Só que..."** linkado ao vídeo longo.

* `output/<episodio_id>-longo-1080p.mp4` — vídeo final renderizado (ignorado no `.gitignore`).

## 3. Padrão de roteiro (Fórmulas travadas)

### 3.1 Vídeo longo (9 a 13 minutos, 24 a 31 segmentos)

1. **Título:** máximo **62 caracteres** (nunca cortar no celular). Padrão: `[Dor/Extremo + Número]? [Erro oculto ou contraste]`.

2. **Segmento 1 — Gancho (0–25s):**

   * Zero saudação ("olá pessoal", "bem-vindos").

   * Abrir direto na dor real ou no extremo brasileiro.

   * Apontar o erro comum + abrir 1 loop de retenção genuíno que **só é entregue no final** (nunca entregar a resposta do loop no segmento 2 ou 3).

3. **Miolo (Segmentos 2 a N-3):**

   * Alternar **solução prática de custo zero/baixo** + **fatos/recordes reais do Brasil** com fontes nomeadas.

   * Frases curtas, ritmo conversacional, uma ideia central por segmento (\~20–26 segundos de fala por segmento).

4. **Fechamento (Últimos 2 segmentos):**

   * Fechar o loop aberto no Segmento 1 com um resumo acionável (checklist de 24h ou 5 passos).

   * Terminar com **pergunta direta para comentários** + convite breve de inscrição.

### 3.2 Short linkado (60s a 135s, formato 9:16)

1. **0–5s:** gancho visual + frase cômica/absurda de impacto imediato.

2. **Escada "Só que...":** encadear 4 a 6 passos no formato **Problema → Solução real → "Só que..." (novo problema)** usando analogias populares brasileiras.

3. **Final:** virada bem-humorada + pergunta binária de comentário + menção ao vídeo longo linkado no rodapé.

4. **YouTube Studio:** ativar **dublagem automática** e vincular o vídeo longo correspondente no campo *Vídeo relacionado*.

## 4. Prompt Visual Mestre (Aquarela Editorial Unificada)

Prefixo obrigatório em **100% dos prompts de imagem** do episódio:

```
Warm editorial watercolor and fine black ink illustration on textured cream paper, clean minimalist Brazilian everyday character wearing a light tank top and flip-flops, cohesive soft warm palette (ochre, terracotta, pale sky blue, charcoal ink), gentle hand-drawn shadows, 16:9 widescreen composition, clean composition, text-free, no labels, no watermarks

```

**Regras visuais:**

* **Zero texto embutido na imagem** (qualquer rótulo curto de 2–4 palavras é aplicado via FFmpeg/editor em fonte limpa para nunca gerar letras borradas).

* **1 imagem única por segmento** (nunca repetir a mesma imagem em segmentos diferentes).

* **Thumbnails (Teste A/B):** sempre criar 2 opções contrastantes (ex.: *Dor/Erro* vs. *Número/Choque*), máximo de **3 a 4 palavras grandes** na capa.

## 5. Especificação determinística de renderização (FFmpeg)

Para cada cena `i` com duração `D` segundos (calculada automaticamente a partir da duração do áudio do segmento `i` para sincronia exata):

* **Resolução de saída (longo):** `1920x1080`, `30 fps`, codec `libx264`, `-pix_fmt yuv420p`, `-crf 18`, áudio `aac 192k`.

* **Movimento Ken Burns contínuo (alternar por cena para nunca parecer slide parado):**

  * Cenas ímpares (zoom-in suave):

    ```
    scale=3840:-1,zoompan=z='min(zoom+0.0005,1.08)':d=30*D:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=30
    
    ```

  * Cenas pares (zoom-out suave ou pan horizontal lento):

    ```
    scale=3840:-1,zoompan=z='if(lte(zoom,1.0),1.08,max(1.001,zoom-0.0005))':d=30*D:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=30
    
    ```

* **Transições entre cenas:** `xfade=transition=fade:duration=0.35`.

* **Áudio:** normalizar narração para `-14 LUFS` (`loudnorm=I=-14:TP=-1.5:LRA=11`); se usar trilha ambiente instrumental, manter em `-28 dB` a `-32 dB` abaixo da voz.

## 6. Checklist de validação antes da entrega

* \[ \] Título tem menos de 62 caracteres?

* \[ \] Gancho entrega tensão nos primeiros 5 segundos sem saudação?

* \[ \] Loop aberto no Segmento 1 é fechado de verdade no final (sem repetição precoce)?

* \[ \] Todas as imagens seguem o Prompt Visual Mestre sem texto borrado e sem repetição?

* \[ \] Áudio está sincronizado com cada cena e sem cortes bruscos?

* \[ \] Descrição contém capítulos (`00:00`), fontes reais e aviso de conteúdo ilustrativo/IA?

* \[ \] Short de funil está pronto com dublagem automática planejada e link para o vídeo longo?

* \[ \] Arquivos pesados (`.mp4`, `.wav`, `.mp3`) estão bloqueados no `.gitignore`?

## 7. Regras pós-publicação (24h a 48h)

* **CTR < 5% em 24h:** trocar imediatamente para a Thumbnail B e Título alternativo.

* **Retenção aos 30s < 55%:** anotar no log do episódio para encurtar o gancho no próximo roteiro.

* **Passou de 20k–50k views rápido:** priorizar sequência direta no mesmo subtema em até 24h.
