---
name: relatos-producao-viral-aquarela
description: Padrão oficial (SOP) de produção do canal Relatos do Brasil Escondido — cobre roteiro, 24–31 ilustrações unificadas em aquarela 16:9, renderização 1080p na nuvem (FFmpeg + Edge TTS), cortes verticais 9:16 com legendas (Shorts/Reels/TikTok), SEO/Thumbnails A/B e checklist de qualidade antes da publicação.
---

# SOP Oficial de Produção — Relatos do Brasil Escondido

Este documento é a **fonte única de verdade** para qualquer agente (Gemini, Muse, Codex) ou pessoa operando no repositório `faabio3131/relatos-do-brasil-escondido`.

---

## 1. Princípios Invioláveis
1. **Zero API paga de vídeo por segundo:** nunca usar geradores de vídeo por segundo (Muse Video 2 ou similares). Render determinístico no GitHub Actions (custo R$ 0). Clipes curtos já gerados no plano do Fábio (Gemini/Vids, sem custo por segundo) entram como fundo em vídeo no padrão 20+10+10 (ver item 7).
2. **Identidade visual unificada por episódio:** nunca misturar estilos/personagens sem intenção. Episódio ilustrado usa o mesmo **Prompt Visual Mestre** com `seg_01` de referência. **Exceção lugar real (aprovada 31/12/2026):** lugar/história real pode usar fotos reais licenciadas como fundo `seg_NN` + Caramelo/anotações HQ por cima, com créditos e declaração de IA para recriações.
3. **Zero texto borrado em imagem:** 100% das ilustrações (`seg_01..seg_NN`) e bases de capa (`thumb_A`, `thumb_B`) devem sair **sem texto, sem números e sem marcas d'água**. Títulos e legendas são aplicados por código (FFmpeg) ou editor com fonte limpa.
4. **Fatos reais e segurança verificada:** citar apenas dados e fontes verificáveis (INMET, OMS, ONS, ANEEL, INPE, Fiocruz, Sabesp, SGB). Revisar sempre orientações de saúde/segurança (ex.: nunca orientar mexer em tomadas durante tempestade de raios).
5. **Governança Git:** nunca fazer push direto na `main`. Toda entrega entra por branch dedicada (`feat/...` ou `fix/...`) + Pull Request revisado. Arquivos pesados (`.mp4`, `.mp3`, `.wav`) e `.env` permanecem bloqueados no `.gitignore`.
6. **Aprovação humana obrigatória:** nenhuma publicação no YouTube ou redes sociais acontece sem aprovação explícita do Fábio.
7. **Padrão de clipes 20+10+10 (regra 31/12/2026):** todo longo tem abertura em vídeo de 20s (2 clipes de 10s) + clipe de meio de 10s + encerramento em vídeo de 10s, imagens sincronizadas com a fala. Convenção: `pipeline/producao/<episodio>/clipes/{abertura-1,abertura-2,meio,encerramento}.mp4` + `clipes.json` declarando janela (`inicio_seg`, ou `segmento`+`offset_seg`, ou `fim: true`). O motor HyperFrames usa `<video>` como fundo nos beats da janela, com legenda/Caramelo por cima; clipe ausente = fallback imagem com aviso, nunca substituto silencioso apresentado como padrão. Cortes verticais sincronizados por segmentos inteiros (40–60s), nunca cortes curtos sem sincronia.

---

## 2. Estrutura Oficial de Pastas e Arquivos

Cada episódio segue exatamente este contrato de nomes (ex.: `episodio_id = 05-calor-brasil`):

```text
<NN>-<tema>-roteiro-final.md                    # Roteiro oficial na raiz (## Narração completa + Tabela de Produção)
pipeline/
  SKILL.md                                      # Este SOP oficial
  montar_video.py                               # Renderizador 16:9 (1080p + .srt + capítulos)
  cortar_shorts.py                              # Gerador de cortes 9:16 (1080x1920 + legendas queimadas)
  producao/
    <episodio_id>/
      imagens/
        seg_01.jpg ... seg_NN.jpg               # 16:9 (ou .png), 2 dígitos, sem texto
      capas/
        thumb_A.jpg                             # Arte-base Thumbnail A (16:9, sem texto, espaço negativo p/ título)
        thumb_B.jpg                             # Arte-base Thumbnail B (16:9, sem texto, contraste A/B)
      seo.md                                    # Títulos A/B (<62 chars), descrição c/ capítulos e fontes, tags, comentário fixado
      clipes/                                   # abertura-1/2, meio, encerramento (.mp4 10s) + clipes.json (padrao 20+10+10)
      output/                                   # Gerado apenas no Actions (ignorado no .gitignore)
      shorts/                                   # Gerado apenas no Actions (ignorado no .gitignore)
.github/workflows/
  render-video.yml                              # Workflow nuvem — Vídeo Longo 16:9
  render-shorts.yml                             # Workflow nuvem — Cortes Verticais 9:16
```

---

## 3. Linha de Produção Padronizada (6 Etapas)

### Etapa 1 — Roteiro Longo (9 a 13 min | 24 a 31 segmentos)
- **Título principal e alternativo (A/B):** máximo **62 caracteres** (não corta no celular). Padrão: `[Dor/Extremo + Número]? [Erro oculto ou contraste]`.
- **Segmento 1 — Gancho (0–25s):** zero saudação; abre na dor imediata + erro comum + 1 loop de retenção fechado apenas no final.
- **Miolo (Segmentos 2 a N-3):** alternar solução prática de custo zero/baixo + recordes/fatos reais do Brasil com fonte nomeada. Formato obrigatório no Markdown para o parser do Python:
  - Seção `## Narração completa`
  - Blocos `**1. Título do segmento**` seguidos do texto falado.
- **Fechamento (Últimos 2 segmentos):** entrega do loop (checklist acionável) + pergunta direta para comentários + convite curto de inscrição.
- **Tabela de Produção:** 1 linha por segmento com descrição da cena em inglês para complementar o Prompt Visual Mestre.

### Etapa 2 — Ilustrações em Aquarela 16:9 (Muse / Gerador de Imagem)
- **Prompt Visual Mestre obrigatório (prefixo em 100% das cenas):**
  ```text
  Warm editorial watercolor and fine black ink illustration on textured cream paper, clean minimalist Brazilian everyday character wearing a light tank top and flip-flops, cohesive soft warm palette (ochre, terracotta, pale sky blue, charcoal ink), gentle hand-drawn shadows, 16:9 widescreen composition, clean composition, text-free, no labels, no watermarks
  ```
- **Trava de consistência:** usar `seg_01` como referência visual de personagem, paleta e traço para `seg_02` até `seg_NN`.
- **Entrega:** branch `feat/imagens-<episodio_id>` + PR com conferência de que todos os `seg_01`..`seg_NN` + `thumb_A` + `thumb_B` existem e não há texto embutido.

### Etapa 3 — Renderização do Vídeo Longo 16:9 (GitHub Actions)
- Rodar **Actions → Renderizar Vídeo Longo (FFmpeg + Edge TTS) → Run workflow** na `main`:
  - `voz_tts`: `pt-BR-AntonioNeural` (padrão aprovado do canal, velocidade `+4%`).
  - `allow_placeholders`: `false` (desmarcado para produção).
  - `limite_cenas`: `0` (episódio completo).
- **Saída automática em Artifacts (`video-<episodio_id>`):**
  - `<episodio_id>-1080p.mp4` (`1920×1080`, 30fps, `libx264 CRF 19`, Ken Burns alternado `1.00↔1.07`, áudio `-14 LUFS`)
  - `<episodio_id>.srt` (legendas sincronizadas)
  - `<episodio_id>-capitulos.txt` (timestamps exatos para descrição do YouTube)

### Etapa 4 — Cortes Verticais 9:16 (Shorts, Reels, TikTok)
- Rodar **Actions → Gerar Cortes Verticais 9:16 (Shorts / Reels / TikTok) → Run workflow** na `main`:
  - Selecionar 3 a 4 cortes de maior impacto do episódio no formato `1,3|TÍTULO TOPO//SEGUNDO GANCHO;12|TÍTULO 2//GANCHO 2;...` (o `//` separa o gancho da faixa vermelha inferior; sem ele, entra rodapé discreto do canal). Sem emoji nos títulos: glifo sem fonte vira `□` no render e é removido pelo template.
  - Velocidade padrão `+8%` (ritmo mais ágil para feed vertical).
- **Saída automática em Artifacts (`shorts-<episodio_id>`):**
  - Arquivos `*-9x16.mp4` (`1080×1920`, imagem cheia na vertical com Ken Burns suave — sem fundo creme nem espaço morto —, faixa preta superior com gancho em branco grande, faixa vermelha inferior com segundo gancho, legendas sincronizadas menores no terço inferior sobre faixa translúcida acima da UI) + `.srt`. O 1º frame já é a capa do corte.
- **Distribuição limpa:** subir o `.mp4` limpo diretamente em cada rede (YouTube Shorts, Instagram Reels, TikTok e Facebook Reels) — **nunca** repostar com marca d'água de outra plataforma.

### Etapa 5 — Pacote de Publicação & YouTube Studio
- **Capa (Teste A/B):** aplicar texto grande (3 a 4 palavras, alto contraste) sobre `thumb_A` e `thumb_B` e ativar *Testar e comparar* no YouTube Studio.
- **Descrição:** resumo de 2 linhas + timestamps copiados de `<episodio_id>-capitulos.txt` + lista de fontes oficiais + aviso de conteúdo ilustrativo/IA.
- **Configurações obrigatórias no YouTube Studio:**
  - Marcar uso de conteúdo alterado/sintético (política do YouTube).
  - Ativar **dublagem automática** (PT → EN / ES).
  - Fixar comentário com pergunta binária para estimular debate.
  - Em todos os Shorts do episódio: vincular o vídeo longo no campo **Vídeo relacionado**.

### Etapa 6 — Auditoria Pós-Publicação (24h–48h)
- **CTR < 5% em 24h:** trocar título para o Título B e verificar vencedor do teste A/B de thumbnail.
- **Retenção aos 30s < 55%:** encurtar gancho no próximo roteiro.
- **Vídeo acelerou acima de 20k–50k views:** priorizar episódio sequência no mesmo subtema em até 24h.

---

## 4. Checklist Obrigatório Antes de Publicar (Zero Erro)
- [ ] Título principal e alternativo têm menos de 62 caracteres?
- [ ] Gancho entrega tensão nos primeiros 5 segundos sem saudação?
- [ ] Todos os fatos, números e regras de segurança foram verificados (incluindo revisão do PR)?
- [ ] Todas as cenas (`seg_01`..`seg_NN`) seguem o mesmo personagem/estilo, sem texto borrado e sem repetição?
- [ ] Vídeo longo 1080p foi conferido (áudio, sincronia, transições e capítulos)?
- [ ] 3 a 4 cortes verticais 9:16 gerados sem marca d'água e com legenda legível fora dos botões da UI?
- [ ] Dublagem automática e campo *Vídeo relacionado* (nos Shorts) configurados no YouTube Studio?
