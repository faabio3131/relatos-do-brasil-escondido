#!/usr/bin/env python3
"""
Gerador de Projeto HyperFrames (Motion Graphics 2D + Edge TTS + Legendas Cineticas)
para o canal Relatos do Brasil Escondido (custo R$ 0 no GitHub Actions).

Converte roteiros no padrao `*-roteiro-final.md` (secao `## Narração completa`
com blocos `**N. Titulo**`) em um projeto HyperFrames pronto para renderizacao
em MP4 (16:9 YouTube Longo ou 9:16 Shorts/Reels/TikTok) via `npx hyperframes render`.
"""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple


@dataclass
class WordTiming:
    text: str
    start: float
    duration: float


@dataclass
class Segment:
    index: int
    title: str
    text: str
    audio_path: Optional[Path] = None
    start: float = 0.0
    duration: float = 0.0
    words: List[WordTiming] = field(default_factory=list)
    image_rel_path: Optional[str] = None
    callout_number: Optional[str] = None
    callout_label: Optional[str] = None


THEMES = {
    "editorial-dark": {
        "bg_primary": "#0B0F19",
        "bg_secondary": "#131B2E",
        "accent": "#F59E0B",
        "accent_2": "#EF4444",
        "text_main": "#F8FAFC",
        "text_muted": "#94A3B8",
        "card_bg": "rgba(15, 23, 42, 0.82)",
        "card_border": "rgba(245, 158, 11, 0.35)",
        "caption_bg": "rgba(9, 13, 24, 0.88)",
        "caption_hi": "#FBBF24",
    },
    "aquarela-pro": {
        "bg_primary": "#1C1612",
        "bg_secondary": "#2B211A",
        "accent": "#D97706",
        "accent_2": "#C2410C",
        "text_main": "#FEF3C7",
        "text_muted": "#D6C5B3",
        "card_bg": "rgba(38, 28, 21, 0.84)",
        "card_border": "rgba(217, 119, 6, 0.45)",
        "caption_bg": "rgba(20, 15, 11, 0.90)",
        "caption_hi": "#F59E0B",
    },
    "investigativo": {
        "bg_primary": "#09090B",
        "bg_secondary": "#18181B",
        "accent": "#DC2626",
        "accent_2": "#F97316",
        "text_main": "#FAFAFA",
        "text_muted": "#A1A1AA",
        "card_bg": "rgba(24, 24, 27, 0.86)",
        "card_border": "rgba(220, 38, 38, 0.45)",
        "caption_bg": "rgba(9, 9, 11, 0.92)",
        "caption_hi": "#F87171",
    },
}


def clean_markdown(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"_([^_]+)_", r"\1", text)
    text = re.sub(r"^\s*[-*•]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_roteiro(roteiro_path: Path) -> List[Segment]:
    content = roteiro_path.read_text(encoding="utf-8")

    # Localiza secao "## Narração completa" (ou variacao sem acento)
    match = re.search(
        r"^##\s+Narra[çc][ãa]o\s+completa.*$",
        content,
        flags=re.IGNORECASE | re.MULTILINE,
    )
    if match:
        section = content[match.end() :]
        next_h2 = re.search(r"^##\s+", section, flags=re.MULTILINE)
        if next_h2:
            section = section[: next_h2.start()]
    else:
        section = content

    # Quebra por blocos "**1. Titulo**" ou "### 1. Titulo"
    pattern = re.compile(
        r"(?:^|\n)(?:\*\*|###\s*)(\d+)\.\s*([^*\n]+?)(?:\*\*)?\s*\n",
        flags=re.MULTILINE,
    )
    matches = list(pattern.finditer(section))
    segments: List[Segment] = []

    for i, m in enumerate(matches):
        seg_num = int(m.group(1))
        seg_title = clean_markdown(m.group(2)).strip(" .:-")
        start_pos = m.end()
        end_pos = matches[i + 1].start() if i + 1 < len(matches) else len(section)
        raw_body = section[start_pos:end_pos].strip()
        # Remove notas entre colchetes como [PAUSA] ou [CENA ...]
        raw_body = re.sub(r"\[[^\]]{1,80}\]", "", raw_body)
        body = clean_markdown(raw_body)
        if body:
            segments.append(Segment(index=seg_num, title=seg_title, text=body))

    if not segments:
        raise ValueError(
            f"Nenhum segmento encontrado em {roteiro_path}. "
            "Verifique se o arquivo possui '## Narração completa' e blocos '**1. Titulo**'."
        )
    return segments


def extract_callout(text: str) -> Tuple[Optional[str], Optional[str]]:
    """Extrai o dado numerico mais impactante do segmento para virar KPI animado."""
    patterns = [
        (r"(R\$\s?[\d.,]+(?:\s?(?:mil|milh[õo]es|bilh[õo]es))?)", "IMPACTO FINANCEIRO"),
        (r"(\d+(?:[.,]\d+)?\s?%)", "DADO-CHAVE"),
        (r"(\d+(?:[.,]\d+)?\s?°C)", "TEMPERATURA"),
        (r"(\d+(?:[.,]\d+)?\s?(?:milh[õo]es|mil|bilh[õo]es|horas|dias|anos|metros|km|litros|watts|kWh))", "ESCALA REAL"),
        (r"\b(19\d{2}|20\d{2})\b", "MARCO HISTÓRICO"),
    ]
    for pat, label in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip(), label
    return None, None


def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


async def synth_segment_edge_tts(
    seg: Segment,
    out_mp3: Path,
    voice: str,
    rate: str,
) -> List[WordTiming]:
    import edge_tts

    communicate = edge_tts.Communicate(seg.text, voice=voice, rate=rate)
    words: List[WordTiming] = []
    with out_mp3.open("wb") as f:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                offset_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                word_txt = str(chunk.get("text", "")).strip()
                if word_txt:
                    words.append(WordTiming(text=word_txt, start=offset_s, duration=max(dur_s, 0.08)))
    return words


def fallback_word_timings(text: str, total_duration: float) -> List[WordTiming]:
    tokens = [t for t in text.split() if t.strip()]
    if not tokens:
        return []
    weights = [max(len(re.sub(r"\W+", "", t)), 2) for t in tokens]
    total_w = sum(weights)
    cursor = 0.0
    result: List[WordTiming] = []
    for tok, w in zip(tokens, weights):
        dur = (w / total_w) * total_duration
        result.append(WordTiming(text=tok, start=cursor, duration=max(dur, 0.08)))
        cursor += dur
    return result


def generate_silence_mp3(out_path: Path, duration: float) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=mono",
            "-t",
            f"{duration:.3f}",
            "-q:a",
            "4",
            "-acodec",
            "libmp3lame",
            str(out_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def concat_audios(audio_paths: List[Path], out_mp3: Path, tmp_dir: Path) -> None:
    list_file = tmp_dir / "concat.txt"
    lines = [f"file '{p.resolve().as_posix()}'" for p in audio_paths]
    list_file.write_text("\n".join(lines), encoding="utf-8")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-ar",
            "44100",
            "-ac",
            "1",
            "-b:a",
            "192k",
            str(out_mp3),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def format_srt_time(seconds: float) -> str:
    ms = int(round(max(seconds, 0.0) * 1000))
    h = ms // 3_600_000
    ms %= 3_600_000
    m = ms // 60_000
    ms %= 60_000
    s = ms // 1000
    ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_yt_chapter(seconds: float) -> str:
    total = int(max(seconds, 0))
    m, s = divmod(total, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def build_caption_groups(
    segments: List[Segment],
    max_words: int = 4,
) -> List[dict]:
    """Agrupa palavras em blocos curtos (3-4 palavras) para legendas cineticas de alta retencao."""
    groups: List[dict] = []
    for seg in segments:
        words = seg.words
        if not words:
            continue
        i = 0
        while i < len(words):
            chunk = words[i : i + max_words]
            # Quebra antes se houver pontuacao forte no meio
            for k in range(1, len(chunk)):
                if re.search(r"[.!?;:]$", chunk[k - 1].text):
                    chunk = chunk[:k]
                    break
            g_start = seg.start + chunk[0].start
            g_end = seg.start + chunk[-1].start + chunk[-1].duration
            # Limita ao fim do segmento
            g_end = min(g_end, seg.start + seg.duration - 0.02)
            if g_end <= g_start + 0.05:
                g_end = g_start + 0.15
            groups.append(
                {
                    "start": round(g_start, 3),
                    "end": round(g_end, 3),
                    "duration": round(g_end - g_start, 3),
                    "words": [
                        {
                            "text": w.text,
                            "start": round(seg.start + w.start, 3),
                            "end": round(seg.start + w.start + w.duration, 3),
                        }
                        for w in chunk
                    ],
                }
            )
            i += len(chunk)
    return groups


def export_srt_and_chapters(
    segments: List[Segment],
    caption_groups: List[dict],
    out_dir: Path,
    episodio: str,
) -> None:
    srt_lines: List[str] = []
    for idx, g in enumerate(caption_groups, start=1):
        txt = " ".join(w["text"] for w in g["words"])
        srt_lines.append(
            f"{idx}\n{format_srt_time(g['start'])} --> {format_srt_time(g['end'])}\n{txt}\n"
        )
    (out_dir / f"{episodio}.srt").write_text("\n".join(srt_lines), encoding="utf-8")

    chap_lines = [f"{format_yt_chapter(s.start)} {s.title}" for s in segments]
    (out_dir / f"{episodio}-capitulos.txt").write_text(
        "\n".join(chap_lines) + "\n", encoding="utf-8"
    )


def find_segment_image(imagens_dir: Path, seg_index: int) -> Optional[Path]:
    for ext in ("jpg", "jpeg", "png", "webp"):
        cand = imagens_dir / f"seg_{seg_index:02d}.{ext}"
        if cand.exists():
            return cand
    return None


def build_hyperframes_html(
    segments: List[Segment],
    caption_groups: List[dict],
    total_duration: float,
    width: int,
    height: int,
    fps: int,
    theme_name: str,
    canal_nome: str,
    use_local_gsap: bool,
) -> str:
    t = THEMES[theme_name]
    is_vertical = height > width
    gsap_src = (
        "assets/gsap.min.js"
        if use_local_gsap
        else "https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"
    )

    # Monta HTML das cenas
    scenes_html_parts: List[str] = []
    scenes_meta = []

    for idx, seg in enumerate(segments):
        safe_title = html.escape(seg.title)
        safe_excerpt = html.escape(seg.text[:165] + ("..." if len(seg.text) > 165 else ""))
        seg_id = f"scene-{idx + 1:02d}"
        direction = 1 if idx % 2 == 0 else -1

        if seg.image_rel_path:
            visual_block = f"""
            <div class="stage-frame">
              <img class="stage-img" src="{seg.image_rel_path}" alt="{safe_title}" />
              <div class="stage-vignette"></div>
            </div>
            """
        else:
            # Cena puramente em Motion Graphics SVG + KPI animado (quando nao ha imagem)
            visual_block = f"""
            <div class="stage-motion">
              <svg class="motion-svg" viewBox="0 0 800 450" preserveAspectRatio="xMidYMid slice">
                <defs>
                  <linearGradient id="grad-{idx}" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="{t['accent']}" stop-opacity="0.32" />
                    <stop offset="100%" stop-color="{t['accent_2']}" stop-opacity="0.08" />
                  </linearGradient>
                </defs>
                <circle class="orb orb-a" cx="220" cy="210" r="145" fill="url(#grad-{idx})" />
                <circle class="orb orb-b" cx="610" cy="260" r="115" fill="{t['accent']}" fill-opacity="0.14" />
                <g class="grid-lines" stroke="{t['text_main']}" stroke-opacity="0.08" stroke-width="1">
                  <line x1="0" y1="90" x2="800" y2="90" />
                  <line x1="0" y1="180" x2="800" y2="180" />
                  <line x1="0" y1="270" x2="800" y2="270" />
                  <line x1="0" y1="360" x2="800" y2="360" />
                  <line x1="160" y1="0" x2="160" y2="450" />
                  <line x1="320" y1="0" x2="320" y2="450" />
                  <line x1="480" y1="0" x2="480" y2="450" />
                  <line x1="640" y1="0" x2="640" y2="450" />
                </g>
                <path class="wave-path" d="M 40 340 Q 220 250 400 310 T 760 220" fill="none" stroke="{t['accent']}" stroke-width="4" stroke-linecap="round" />
              </svg>
              <div class="motion-card">
                <div class="motion-tag">CAPÍTULO {seg.index:02d}</div>
                <div class="motion-headline">{safe_title}</div>
                <div class="motion-sub">{safe_excerpt}</div>
              </div>
            </div>
            """

        callout_html = ""
        if seg.callout_number:
            safe_num = html.escape(seg.callout_number)
            safe_lbl = html.escape(seg.callout_label or "DESTAQUE")
            callout_html = f"""
            <div class="kpi-badge">
              <div class="kpi-label">{safe_lbl}</div>
              <div class="kpi-value">{safe_num}</div>
            </div>
            """

        scenes_html_parts.append(
            f"""
    <div id="{seg_id}" class="clip scene-clip" data-start="{seg.start:.3f}" data-duration="{seg.duration:.3f}" data-track-index="1">
      <div class="scene-inner">
        <div class="scene-top-bar">
          <div class="chapter-pill">
            <span class="chapter-dot"></span>
            <span class="chapter-num">{seg.index:02d}</span>
            <span class="chapter-title">{safe_title}</span>
          </div>
          <div class="brand-pill">{html.escape(canal_nome)}</div>
        </div>
        <div class="scene-stage">
          {visual_block}
          {callout_html}
        </div>
      </div>
    </div>"""
        )

        scenes_meta.append(
            {
                "id": seg_id,
                "start": round(seg.start, 3),
                "duration": round(seg.duration, 3),
                "hasImage": bool(seg.image_rel_path),
                "hasKpi": bool(seg.callout_number),
                "direction": direction,
            }
        )

    # Monta HTML das legendas cineticas (track 2)
    captions_html_parts: List[str] = []
    captions_meta = []
    for idx, g in enumerate(caption_groups):
        cap_id = f"cap-{idx + 1:04d}"
        word_spans = []
        for w_idx, w in enumerate(g["words"]):
            word_spans.append(
                f'<span class="cap-word" data-w="{w_idx}">{html.escape(w["text"])}</span>'
            )
        captions_html_parts.append(
            f"""      <div id="{cap_id}" class="cap-group">
        <div class="cap-box">{' '.join(word_spans)}</div>
      </div>"""
        )
        captions_meta.append(
            {
                "id": cap_id,
                "start": g["start"],
                "end": g["end"],
                "words": [
                    {"start": w["start"], "end": w["end"]} for w in g["words"]
                ],
            }
        )

    stage_height = "58%" if is_vertical else "72%"
    cap_bottom = "16%" if is_vertical else "7.5%"
    cap_font_size = "54px" if is_vertical else "46px"
    title_font_size = "30px" if is_vertical else "28px"
    kpi_font_size = "58px" if is_vertical else "54px"

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(canal_nome)} — HyperFrames Motion</title>
  <script src="{gsap_src}"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: {t['bg_primary']};
      font-family: "Inter", "DejaVu Sans", "Liberation Sans", system-ui, -apple-system, sans-serif;
      color: {t['text_main']};
    }}
    #root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: radial-gradient(circle at 20% 20%, {t['bg_secondary']} 0%, {t['bg_primary']} 70%);
    }}
    .bg-ambient {{
      position: absolute;
      inset: 0;
      z-index: 1;
      pointer-events: none;
    }}
    .bg-glow {{
      position: absolute;
      width: 680px;
      height: 680px;
      border-radius: 50%;
      background: radial-gradient(circle, {t['accent']}22 0%, transparent 70%);
      top: -160px;
      left: -120px;
    }}
    .bg-glow-2 {{
      position: absolute;
      width: 620px;
      height: 620px;
      border-radius: 50%;
      background: radial-gradient(circle, {t['accent_2']}1D 0%, transparent 70%);
      bottom: -180px;
      right: -120px;
    }}
    .scene-clip {{
      position: absolute;
      inset: 0;
      z-index: 10;
    }}
    .scene-inner {{
      position: relative;
      width: 100%;
      height: 100%;
      padding: {'96px 64px' if is_vertical else '48px 72px'};
      display: flex;
      flex-direction: column;
      justify-content: flex-start;
      gap: {'32px' if is_vertical else '22px'};
    }}
    .scene-top-bar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      z-index: 20;
    }}
    .chapter-pill {{
      display: inline-flex;
      align-items: center;
      gap: 14px;
      background: {t['card_bg']};
      border: 1.5px solid {t['card_border']};
      border-radius: 999px;
      padding: 12px 24px;
      max-width: {'74%' if is_vertical else '72%'};
    }}
    .chapter-dot {{
      width: 12px;
      height: 12px;
      border-radius: 50%;
      background: {t['accent']};
      flex-shrink: 0;
    }}
    .chapter-num {{
      font-weight: 800;
      font-size: {title_font_size};
      color: {t['accent']};
      letter-spacing: 0.04em;
    }}
    .chapter-title {{
      font-weight: 700;
      font-size: {title_font_size};
      color: {t['text_main']};
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}
    .brand-pill {{
      font-size: 20px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: {t['text_muted']};
      padding: 10px 18px;
      border-radius: 12px;
      background: {t['card_bg']};
      border: 1px solid rgba(255,255,255,0.08);
    }}
    .scene-stage {{
      position: relative;
      width: 100%;
      height: {stage_height};
      border-radius: 28px;
      overflow: hidden;
      border: 2px solid {t['card_border']};
      background: {t['bg_secondary']};
      box-shadow: 0 28px 80px rgba(0, 0, 0, 0.55);
    }}
    .stage-frame, .stage-motion {{
      position: relative;
      width: 100%;
      height: 100%;
      overflow: hidden;
    }}
    .stage-img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      will-change: transform;
    }}
    .stage-vignette {{
      position: absolute;
      inset: 0;
      background: linear-gradient(180deg, rgba(0,0,0,0.05) 55%, rgba(0,0,0,0.68) 100%);
      pointer-events: none;
    }}
    .motion-svg {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
    }}
    .motion-card {{
      position: relative;
      z-index: 5;
      height: 100%;
      padding: {'64px 52px' if is_vertical else '64px 80px'};
      display: flex;
      flex-direction: column;
      justify-content: center;
      gap: 24px;
    }}
    .motion-tag {{
      display: inline-block;
      align-self: flex-start;
      font-size: 22px;
      font-weight: 800;
      letter-spacing: 0.14em;
      color: {t['bg_primary']};
      background: {t['accent']};
      padding: 8px 18px;
      border-radius: 8px;
    }}
    .motion-headline {{
      font-size: {'64px' if is_vertical else '68px'};
      font-weight: 900;
      line-height: 1.08;
      color: {t['text_main']};
      letter-spacing: -0.02em;
    }}
    .motion-sub {{
      font-size: {'32px' if is_vertical else '30px'};
      line-height: 1.45;
      color: {t['text_muted']};
      max-width: 92%;
    }}
    .kpi-badge {{
      position: absolute;
      right: 36px;
      bottom: 36px;
      z-index: 25;
      background: {t['caption_bg']};
      border: 2px solid {t['accent']};
      border-radius: 20px;
      padding: 18px 28px;
      box-shadow: 0 18px 40px rgba(0, 0, 0, 0.55);
    }}
    .kpi-label {{
      font-size: 16px;
      font-weight: 800;
      letter-spacing: 0.14em;
      color: {t['accent']};
      margin-bottom: 4px;
    }}
    .kpi-value {{
      font-size: {kpi_font_size};
      font-weight: 900;
      color: {t['text_main']};
      line-height: 1.0;
    }}
    .captions-layer {{
      position: absolute;
      left: 10%;
      right: 10%;
      bottom: {cap_bottom};
      z-index: 50;
      display: flex;
      justify-content: center;
      pointer-events: none;
    }}
    .cap-group {{
      position: absolute;
      bottom: 0;
      opacity: 0;
      visibility: hidden;
      width: 100%;
      display: flex;
      justify-content: center;
    }}
    .cap-box {{
      background: {t['caption_bg']};
      border: 2px solid rgba(255, 255, 255, 0.14);
      border-radius: 20px;
      padding: 18px 34px;
      text-align: center;
      font-size: {cap_font_size};
      font-weight: 900;
      line-height: 1.2;
      letter-spacing: -0.01em;
      box-shadow: 0 16px 42px rgba(0, 0, 0, 0.65);
    }}
    .cap-word {{
      display: inline-block;
      margin: 0 6px;
      color: {t['text_main']};
      transition: none;
    }}
    .progress-track {{
      position: absolute;
      left: 0;
      right: 0;
      bottom: 0;
      height: 10px;
      background: rgba(255, 255, 255, 0.1);
      z-index: 60;
    }}
    .progress-fill {{
      width: 100%;
      height: 100%;
      background: linear-gradient(90deg, {t['accent']}, {t['accent_2']});
      transform-origin: left center;
      transform: scaleX(0);
    }}
  </style>
</head>
<body>
  <div id="root"
       data-composition-id="root"
       data-start="0"
       data-duration="{total_duration:.3f}"
       data-width="{width}"
       data-height="{height}"
       data-fps="{fps}">

    <div id="bg-layer" class="clip bg-ambient" data-start="0" data-duration="{total_duration:.3f}" data-track-index="0" data-track-kind="graphics">
      <div class="bg-glow"></div>
      <div class="bg-glow-2"></div>
    </div>

{''.join(scenes_html_parts)}

    <div id="captions-host" class="clip captions-layer" data-start="0" data-duration="{total_duration:.3f}" data-track-index="2" data-track-kind="captions">
{''.join(captions_html_parts)}
    </div>

    <div id="progress-host" class="clip progress-track" data-start="0" data-duration="{total_duration:.3f}" data-track-index="3" data-track-kind="graphics">
      <div class="progress-fill"></div>
    </div>

    <audio id="narracao" class="clip" data-start="0" data-duration="{total_duration:.3f}" data-track-index="4" src="assets/narracao.mp3"></audio>
  </div>

  <script>
    const SCENES = {json.dumps(scenes_meta, ensure_ascii=False)};
    const CAPTIONS = {json.dumps(captions_meta, ensure_ascii=False)};
    const TOTAL_DURATION = {total_duration:.3f};
    const CAP_HI = {json.dumps(t['caption_hi'])};
    const CAP_BASE = {json.dumps(t['text_main'])};

    const tl = gsap.timeline({{ paused: true }});

    // Movimento continuo de fundo + barra de progresso
    tl.to(".bg-glow", {{ x: 180, y: 120, duration: TOTAL_DURATION, ease: "sine.inOut" }}, 0);
    tl.to(".bg-glow-2", {{ x: -160, y: -100, duration: TOTAL_DURATION, ease: "sine.inOut" }}, 0);
    tl.to(".progress-fill", {{ scaleX: 1, duration: TOTAL_DURATION, ease: "none" }}, 0);

    // Animacoes independentes por cena
    SCENES.forEach((s) => {{
      const rootSel = "#" + s.id;
      const t0 = s.start;
      const dur = s.duration;
      const enterDur = Math.min(0.55, dur * 0.2);
      const exitAt = Math.max(t0 + enterDur, t0 + dur - 0.35);

      tl.fromTo(
        rootSel + " .chapter-pill",
        {{ opacity: 0, x: -36 }},
        {{ opacity: 1, x: 0, duration: enterDur, ease: "power3.out" }},
        t0
      );
      tl.fromTo(
        rootSel + " .scene-stage",
        {{ opacity: 0, y: 24, scale: 0.97 }},
        {{ opacity: 1, y: 0, scale: 1, duration: enterDur, ease: "power3.out" }},
        t0
      );

      if (s.hasImage) {{
        const startScale = s.direction > 0 ? 1.0 : 1.12;
        const endScale = s.direction > 0 ? 1.12 : 1.0;
        const startX = s.direction > 0 ? -16 : 16;
        const endX = s.direction > 0 ? 16 : -16;
        tl.fromTo(
          rootSel + " .stage-img",
          {{ scale: startScale, x: startX }},
          {{ scale: endScale, x: endX, duration: dur, ease: "none" }},
          t0
        );
      }} else {{
        tl.fromTo(
          rootSel + " .motion-tag",
          {{ opacity: 0, y: 18 }},
          {{ opacity: 1, y: 0, duration: 0.4, ease: "power2.out" }},
          t0 + 0.08
        );
        tl.fromTo(
          rootSel + " .motion-headline",
          {{ opacity: 0, y: 28 }},
          {{ opacity: 1, y: 0, duration: 0.55, ease: "power3.out" }},
          t0 + 0.16
        );
        tl.fromTo(
          rootSel + " .motion-sub",
          {{ opacity: 0, y: 20 }},
          {{ opacity: 1, y: 0, duration: 0.55, ease: "power2.out" }},
          t0 + 0.28
        );
        tl.to(
          rootSel + " .orb-a",
          {{ attr: {{ cx: 220 + 70 * s.direction, cy: 190 }}, duration: dur, ease: "sine.inOut" }},
          t0
        );
        tl.to(
          rootSel + " .orb-b",
          {{ attr: {{ cx: 610 - 65 * s.direction, cy: 230 }}, duration: dur, ease: "sine.inOut" }},
          t0
        );
      }}

      if (s.hasKpi) {{
        tl.fromTo(
          rootSel + " .kpi-badge",
          {{ opacity: 0, y: 34, scale: 0.86 }},
          {{ opacity: 1, y: 0, scale: 1, duration: 0.5, ease: "back.out(1.6)" }},
          t0 + Math.min(0.45, dur * 0.15)
        );
      }}

      // Saida limpa antes do corte
      tl.to(
        rootSel + " .scene-inner",
        {{ opacity: 0, duration: 0.28, ease: "power2.in" }},
        exitAt
      );
    }});

    // Legendas cineticas com destaque palavra por palavra
    CAPTIONS.forEach((c) => {{
      const el = document.getElementById(c.id);
      if (!el) return;
      tl.set(el, {{ opacity: 1, visibility: "visible" }}, c.start);
      tl.fromTo(
        el.querySelector(".cap-box"),
        {{ y: 14, scale: 0.94 }},
        {{ y: 0, scale: 1, duration: 0.14, ease: "back.out(1.5)" }},
        c.start
      );
      const wordEls = el.querySelectorAll(".cap-word");
      c.words.forEach((w, idx) => {{
        const wEl = wordEls[idx];
        if (!wEl) return;
        tl.set(wEl, {{ color: CAP_HI, scale: 1.08 }}, w.start);
        tl.set(wEl, {{ color: CAP_BASE, scale: 1.0 }}, w.end);
      }});
      tl.set(el, {{ opacity: 0, visibility: "hidden" }}, c.end);
    }});

    window.__timelines = window.__timelines || {{}};
    window.__timelines["root"] = tl;
  </script>
</body>
</html>
"""


def parse_segment_filter(spec: str) -> Optional[set[int]]:
    spec = spec.strip().lower()
    if not spec or spec == "all":
        return None
    selected: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            selected.update(range(int(a), int(b) + 1))
        else:
            selected.add(int(part))
    return selected


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Gera projeto HyperFrames (HTML+GSAP+Audio+Legendas) a partir de roteiro."
    )
    parser.add_argument("--roteiro", required=True, help="Caminho para *-roteiro-final.md")
    parser.add_argument("--episodio", required=True, help="ID do episodio (ex: ep06-conta-de-luz)")
    parser.add_argument("--formato", choices=["16x9", "9x16"], default="9x16")
    parser.add_argument("--voz", default="pt-BR-AntonioNeural")
    parser.add_argument("--velocidade", default="+6%")
    parser.add_argument("--segmentos", default="all", help="Ex: '1,2' ou '1-4' ou 'all'")
    parser.add_argument("--tema", choices=list(THEMES.keys()), default="editorial-dark")
    parser.add_argument("--canal", default="Relatos do Brasil Escondido")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--pausa", type=float, default=0.35, help="Pausa em segundos entre cenas")
    parser.add_argument("--output-dir", default="", help="Pasta de saida do projeto HyperFrames")
    parser.add_argument("--gsap-path", default="", help="Caminho local do gsap.min.js para uso offline")
    parser.add_argument("--dry-run-audio", action="store_true", help="Gera silencio de teste sem chamar Edge TTS")
    args = parser.parse_args()

    roteiro_path = Path(args.roteiro)
    if not roteiro_path.exists():
        print(f"ERRO: Roteiro nao encontrado: {roteiro_path}", file=sys.stderr)
        return 1

    segments = parse_roteiro(roteiro_path)
    seg_filter = parse_segment_filter(args.segmentos)
    if seg_filter is not None:
        segments = [s for s in segments if s.index in seg_filter]
        if not segments:
            print(f"ERRO: Nenhum segmento corresponde ao filtro '{args.segmentos}'.", file=sys.stderr)
            return 1

    base_out = (
        Path(args.output_dir)
        if args.output_dir
        else Path("pipeline/producao") / args.episodio / f"hyperframes_{args.formato}"
    )
    assets_dir = base_out / "assets"
    tmp_dir = base_out / "_tmp"
    assets_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    imagens_dir = Path("pipeline/producao") / args.episodio / "imagens"

    # Copia gsap.min.js local se disponivel
    use_local_gsap = False
    if args.gsap_path and Path(args.gsap_path).exists():
        shutil.copy2(args.gsap_path, assets_dir / "gsap.min.js")
        use_local_gsap = True

    pause_mp3 = tmp_dir / "pause.mp3"
    generate_silence_mp3(pause_mp3, args.pausa)

    concat_list: List[Path] = []
    cursor = 0.0

    for idx, seg in enumerate(segments):
        seg_mp3 = tmp_dir / f"seg_{seg.index:02d}.mp3"
        if args.dry_run_audio:
            est_dur = max(2.5, min(8.0, len(seg.text.split()) / 2.8))
            generate_silence_mp3(seg_mp3, est_dur)
            dur = get_audio_duration(seg_mp3)
            words = fallback_word_timings(seg.text, dur)
        else:
            words = asyncio.run(synth_segment_edge_tts(seg, seg_mp3, args.voz, args.velocidade))
            dur = get_audio_duration(seg_mp3)
            if not words:
                words = fallback_word_timings(seg.text, dur)

        seg.audio_path = seg_mp3
        seg.start = cursor
        seg.duration = dur
        seg.words = words
        seg.callout_number, seg.callout_label = extract_callout(seg.text)

        # Copia imagem do segmento se existir no episodio
        img_src = find_segment_image(imagens_dir, seg.index)
        if img_src:
            dest_name = f"seg_{seg.index:02d}{img_src.suffix.lower()}"
            shutil.copy2(img_src, assets_dir / dest_name)
            seg.image_rel_path = f"assets/{dest_name}"

        concat_list.append(seg_mp3)
        cursor += dur
        if idx < len(segments) - 1:
            concat_list.append(pause_mp3)
            cursor += args.pausa

    narracao_mp3 = assets_dir / "narracao.mp3"
    concat_audios(concat_list, narracao_mp3, tmp_dir)
    total_duration = get_audio_duration(narracao_mp3)

    # Ajusta duracao da ultima cena para bater com o audio concatenado
    if segments:
        last = segments[-1]
        if total_duration > last.start + 0.2:
            last.duration = total_duration - last.start

    max_words = 3 if args.formato == "9x16" else 5
    caption_groups = build_caption_groups(segments, max_words=max_words)

    width, height = (1080, 1920) if args.formato == "9x16" else (1920, 1080)
    html_content = build_hyperframes_html(
        segments=segments,
        caption_groups=caption_groups,
        total_duration=total_duration,
        width=width,
        height=height,
        fps=args.fps,
        theme_name=args.tema,
        canal_nome=args.canal,
        use_local_gsap=use_local_gsap,
    )
    (base_out / "index.html").write_text(html_content, encoding="utf-8")

    # Exporta SRT e capitulos
    export_srt_and_chapters(segments, caption_groups, base_out, args.episodio)

    # Limpa temporarios
    shutil.rmtree(tmp_dir, ignore_errors=True)

    print(f"OK: Projeto HyperFrames gerado em {base_out}")
    print(f"Cenas: {len(segments)} | Duracao total: {total_duration:.2f}s | Formato: {width}x{height}@{args.fps}fps")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
