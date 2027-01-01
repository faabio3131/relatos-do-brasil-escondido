# Studio Motor Miko V4 — Relatos do Brasil Escondido (@RelatosDoBrasilEscondido)

Motor unificado de produção 2D híbrida de alta retenção a **custo R$ 0** (HTML5 + SVG + Chromium CDP + FFmpeg + Edge TTS + SFX), coexistindo sem quebrar o `pipeline/montar_video.py` atual.

## O que mudou nesta estrutura nova
- **Cortes rápidos automáticos:** enquadramento dinâmico a cada 2,6 s nos primeiros 32 s (sem legenda poluindo o centro da tela) e a cada 5 s no corpo do episódio.
- **Camadas reais em movimento:** fundo 16:9 em parallax + partículas atmosféricas + sprite transparente do mascote (Caramelo) com respiração e entrada suave + HUD numérico universal (`overlay_value`) compatível com dublagem automática em EN e ES.
- **Áudio com presença:** Edge TTS (`pt-BR-AntonioNeural`) com `WordBoundary`, cama de suspense suave e SFX sintetizados automaticamente nos cortes.
- **Sincronização automática de SEO:** gera `capitulos_youtube.txt` (começando em `00:00`) e `legendas.srt` (começando após `32.0s`) com os segundos exatos do render final.
- **Validação rápida (`--preview-35s`):** sempre valide os primeiros 35 s em 1080p antes de renderizar o episódio completo.

## Como rodar localmente
```bash
pip install -r studio/requirements.txt
python3 studio/motor_miko_v4.py \
  --json pipeline/producao/10-depressao-challenger/producao.json \
  --assets-dir pipeline/producao/10-depressao-challenger/imagens \
  --out-dir output/ep10 \
  --preview-35s
```

## Ativação no GitHub Actions
Copie `studio/render-miko-v4.workflow.yml` para `.github/workflows/render-miko-v4.yml` pela interface web do GitHub (mantido em `studio/` para compatibilidade com tokens OAuth sem escopo `workflow`).
