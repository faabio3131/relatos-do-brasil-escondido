#!/usr/bin/env python3
"""
Motor HyperFrames v2 — Videos Cinematograficos e Animacoes 2D Virais (Custo R$ 0)
Canal: Relatos do Brasil Escondido

Evolucao v2:
- Zero paragrafos de texto na tela (apenas visual animado + manchete curta + KPI + legenda viral).
- Quebra automatica por frases em micro-cenas (beats) de 3 a 5 segundos para alta retencao.
- 10 cenas vetoriais animadas 2D (SVG + GSAP) escolhidas automaticamente pelo tema da frase:
  fatura-choque, medidor-relogio, casa-calor-verao, ar-condicionado-clima, grafico-barras,
  termometro-extremo, radar-brasil, agua-chuva-apagao, alerta-mitos, revelacao-solucao.
- Contadores numericos animados (0 -> valor real), stroke-draw SVG, parallax e camera viva.
- Modo hibrido cinematografico quando existem ilustracoes `seg_NN.jpg/png` no episodio.
- Legendas cineticas estilo viral (Hormozi/Reels) sincronizadas palavra a palavra via Edge TTS.
"""

from __future__ import annotations

import argparse
import asyncio
import html
import json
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


@dataclass
class BeatScene:
    beat_id: str
    seg_index: int
    seg_title: str
    start: float
    duration: float
    text: str
    headline: str
    template: str
    image_rel_path: Optional[str] = None
    kpi_raw: Optional[str] = None
    kpi_num: Optional[float] = None
    kpi_prefix: str = ""
    kpi_suffix: str = ""
    kpi_label: str = ""
    direction: int = 1


THEMES = {
    "animacao-viral": {
        "bg_primary": "#0F172A",
        "bg_secondary": "#1E293B",
        "sky_top": "#1D4ED8",
        "sky_bottom": "#38BDF8",
        "accent": "#FACC15",
        "accent_2": "#FB7185",
        "accent_3": "#34D399",
        "text_main": "#FFFFFF",
        "text_muted": "#CBD5E1",
        "card_bg": "rgba(15, 23, 42, 0.78)",
        "card_border": "rgba(250, 204, 21, 0.45)",
        "caption_hi": "#FACC15",
        "caption_stroke": "#020617",
    },
    "editorial-dark": {
        "bg_primary": "#070B14",
        "bg_secondary": "#111827",
        "sky_top": "#0F172A",
        "sky_bottom": "#1E3A5F",
        "accent": "#F59E0B",
        "accent_2": "#EF4444",
        "accent_3": "#10B981",
        "text_main": "#F8FAFC",
        "text_muted": "#94A3B8",
        "card_bg": "rgba(15, 23, 42, 0.85)",
        "card_border": "rgba(245, 158, 11, 0.42)",
        "caption_hi": "#FBBF24",
        "caption_stroke": "#030712",
    },
    "aquarela-pro": {
        "bg_primary": "#1A1410",
        "bg_secondary": "#2B2119",
        "sky_top": "#7C2D12",
        "sky_bottom": "#D97706",
        "accent": "#F59E0B",
        "accent_2": "#EA580C",
        "accent_3": "#65A30D",
        "text_main": "#FEF3C7",
        "text_muted": "#D6C5B3",
        "card_bg": "rgba(28, 20, 14, 0.86)",
        "card_border": "rgba(245, 158, 11, 0.45)",
        "caption_hi": "#FBBF24",
        "caption_stroke": "#120C08",
    },
    "investigativo": {
        "bg_primary": "#09090B",
        "bg_secondary": "#18181B",
        "sky_top": "#18181B",
        "sky_bottom": "#450A0A",
        "accent": "#EF4444",
        "accent_2": "#F97316",
        "accent_3": "#22C55E",
        "text_main": "#FAFAFA",
        "text_muted": "#A1A1AA",
        "card_bg": "rgba(24, 24, 27, 0.88)",
        "card_border": "rgba(239, 68, 68, 0.50)",
        "caption_hi": "#F87171",
        "caption_stroke": "#000000",
    },
}

STOPWORDS_PT = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "do", "da", "dos", "das",
    "em", "no", "na", "nos", "nas", "por", "para", "pra", "com", "sem", "sob", "sobre",
    "que", "e", "ou", "mas", "se", "como", "quando", "onde", "porque", "pois", "isso",
    "esse", "essa", "este", "esta", "aquele", "aquela", "ele", "ela", "eles", "elas",
    "voce", "você", "seu", "sua", "seus", "suas", "meu", "minha", "nosso", "nossa",
    "muito", "muita", "mais", "menos", "tambem", "também", "ja", "já", "so", "só",
    "ate", "até", "ao", "aos", "a", "à", "às", "pelo", "pela", "pelos", "pelas",
    "tem", "têm", "ter", "ser", "esta", "está", "estao", "estão", "foi", "vai", "vão",
    "faz", "fazer", "pode", "podem", "aqui", "ali", "la", "lá", "entao", "então",
    "ainda", "tudo", "nada", "cada", "todo", "toda", "todos", "todas", "mesmo", "mesma",
}

TEMPLATE_KEYWORDS = [
    ("fatura-choque", ["conta", "fatura", "luz", "boleto", "valor", "rodapé", "rodape", "r$", "reais", "pagar", "caro", "bolso", "tarifa", "bandeira"]),
    ("medidor-relogio", ["relógio", "relogio", "medidor", "disparou", "consumo", "kwh", "energia", "pico", "gasto", "dispara", "watts", "potência"]),
    ("ar-condicionado-clima", ["ar-condicionado", "ar condicionado", "compressor", "geladeira", "chuveiro", "ventilador", "aparelho", "gela", "motor", "filtro"]),
    ("termometro-extremo", ["°c", "graus", "calor", "quente", "temperatura", "abafado", "sensação", "recorde", "suor", "verão", "verao"]),
    ("casa-calor-verao", ["casa", "casas", "telhado", "parede", "janela", "sol", "dezembro", "janeiro", "brasileiras", "quarto", "sala"]),
    ("grafico-barras", ["%", "dobro", "triplo", "sobe", "subir", "aumenta", "aumento", "maioria", "metade", "compar", "ranking", "vilão", "vilao"]),
    ("agua-chuva-apagao", ["chuva", "água", "agua", "apagão", "apagao", "tempestade", "alag", "reservatório", "seca", "enchente", "raio"]),
    ("radar-brasil", ["brasil", "são paulo", "rio", "nordeste", "amazônia", "amazonia", "cidade", "região", "mapa", "país", "estado"]),
    ("alerta-mitos", ["erro", "mito", "armadilha", "cuidado", "engano", "achando", "nunca", "perigo", "pior", "mentira", "silencioso"]),
    ("revelacao-solucao", ["segredo", "solução", "solucao", "economia", "economizar", "regra", "dica", "resolver", "simples", "jeito", "verdade", "funciona"]),
]

ALL_TEMPLATES = [name for name, _ in TEMPLATE_KEYWORDS]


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


def extract_kpi(text: str) -> Tuple[Optional[str], Optional[float], str, str, str]:
    """Extrai dado numerico para contador animado (prefixo, valor float, sufixo, rotulo)."""
    checks = [
        (r"R\$\s?([\d.]+(?:,\d+)?)", "R$ ", "", "CUSTO REAL"),
        (r"(\d+(?:[.,]\d+)?)\s?%", "", "%", "VARIAÇÃO"),
        (r"(\d+(?:[.,]\d+)?)\s?°C", "", "°C", "TEMPERATURA"),
        (r"(\d+(?:[.,]\d+)?)\s?(kWh|watts|W|horas|dias|anos|milhões|mil)", "", " ", "ESCALA"),
        (r"\b(19\d{2}|20\d{2})\b", "", "", "ANO"),
    ]
    for pat, prefix, suffix, label in checks:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            raw_num = m.group(1)
            unit = m.group(2) if m.lastindex and m.lastindex >= 2 else ""
            norm = raw_num.replace(".", "").replace(",", ".") if "," in raw_num else raw_num
            try:
                val = float(norm)
            except ValueError:
                val = None
            final_suffix = f" {unit}" if suffix == " " and unit else suffix
            return m.group(0).strip(), val, prefix, final_suffix, label
    return None, None, "", "", ""


def make_punchy_headline(text: str, fallback: str) -> str:
    """Extrai 2 a 4 palavras de impacto (sem jamais exibir paragrafo)."""
    words = re.findall(r"[A-Za-zÀ-ÿ0-9%°$-]+", text)
    strong = [w for w in words if len(w) > 3 and w.lower() not in STOPWORDS_PT]
    if len(strong) >= 2:
        picked = strong[:3]
        return " ".join(picked).upper()
    fb = fallback.strip()
    return " ".join(fb.split()[:4]).upper()


def pick_template(text: str, prev_template: Optional[str], beat_idx: int) -> str:
    lower = text.lower()
    best_name = None
    best_score = 0
    for name, kws in TEMPLATE_KEYWORDS:
        score = sum(1 for kw in kws if kw in lower)
        if name == prev_template:
            score = max(0, score - 2)
        if score > best_score:
            best_score = score
            best_name = name
    if best_name and best_score > 0:
        return best_name
    cand = ALL_TEMPLATES[beat_idx % len(ALL_TEMPLATES)]
    if cand == prev_template:
        cand = ALL_TEMPLATES[(beat_idx + 1) % len(ALL_TEMPLATES)]
    return cand


def split_segment_into_beats(
    seg: Segment,
    prev_template: Optional[str],
    beat_counter: int,
    target_beat_sec: float = 4.2,
) -> Tuple[List[BeatScene], Optional[str], int]:
    """Divide cada segmento em micro-cenas de 3 a 5 segundos alinhadas as palavras faladas."""
    words = seg.words
    if not words:
        tpl = pick_template(seg.text, prev_template, beat_counter)
        kpi_raw, kpi_num, kpi_pre, kpi_suf, kpi_lbl = extract_kpi(seg.text)
        beat = BeatScene(
            beat_id=f"beat-{beat_counter + 1:03d}",
            seg_index=seg.index,
            seg_title=seg.title,
            start=seg.start,
            duration=seg.duration,
            text=seg.text,
            headline=make_punchy_headline(seg.text, seg.title),
            template=tpl,
            image_rel_path=seg.image_rel_path,
            kpi_raw=kpi_raw,
            kpi_num=kpi_num,
            kpi_prefix=kpi_pre,
            kpi_suffix=kpi_suf,
            kpi_label=kpi_lbl,
            direction=1 if beat_counter % 2 == 0 else -1,
        )
        return [beat], tpl, beat_counter + 1

    beats: List[BeatScene] = []
    chunk: List[WordTiming] = []
    chunk_start_rel = words[0].start

    for idx, w in enumerate(words):
        chunk.append(w)
        elapsed = (w.start + w.duration) - chunk_start_rel
        is_last = idx == len(words) - 1
        ends_sentence = bool(re.search(r"[.!?]$", w.text))
        ends_clause = bool(re.search(r"[,;:]$", w.text))

        should_cut = False
        if is_last:
            should_cut = True
        elif ends_sentence and elapsed >= 2.4:
            should_cut = True
        elif ends_clause and elapsed >= target_beat_sec:
            should_cut = True
        elif elapsed >= target_beat_sec + 1.4:
            should_cut = True

        if should_cut and chunk:
            b_start = seg.start + chunk_start_rel
            if is_last:
                b_end = seg.start + seg.duration
            else:
                next_w = words[idx + 1]
                b_end = seg.start + next_w.start
            b_dur = max(b_end - b_start, 0.8)
            chunk_text = " ".join(x.text for x in chunk)

            tpl = pick_template(chunk_text, prev_template, beat_counter)
            kpi_raw, kpi_num, kpi_pre, kpi_suf, kpi_lbl = extract_kpi(chunk_text)
            beats.append(
                BeatScene(
                    beat_id=f"beat-{beat_counter + 1:03d}",
                    seg_index=seg.index,
                    seg_title=seg.title,
                    start=b_start,
                    duration=b_dur,
                    text=chunk_text,
                    headline=make_punchy_headline(chunk_text, seg.title),
                    template=tpl,
                    image_rel_path=seg.image_rel_path,
                    kpi_raw=kpi_raw,
                    kpi_num=kpi_num,
                    kpi_prefix=kpi_pre,
                    kpi_suffix=kpi_suf,
                    kpi_label=kpi_lbl,
                    direction=1 if beat_counter % 2 == 0 else -1,
                )
            )
            prev_template = tpl
            beat_counter += 1
            chunk = []
            if not is_last:
                chunk_start_rel = words[idx + 1].start

    if beats:
        beats[0].start = seg.start
        for i in range(len(beats) - 1):
            beats[i].duration = max(beats[i + 1].start - beats[i].start, 0.4)
        beats[-1].duration = max((seg.start + seg.duration) - beats[-1].start, 0.4)

    return beats, prev_template, beat_counter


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
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-t", f"{duration:.3f}", "-q:a", "4", "-acodec", "libmp3lame", str(out_path),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def concat_audios(audio_paths: List[Path], out_mp3: Path, tmp_dir: Path) -> None:
    list_file = tmp_dir / "concat.txt"
    lines = [f"file '{p.resolve().as_posix()}'" for p in audio_paths]
    list_file.write_text("\n".join(lines), encoding="utf-8")
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-ar", "44100", "-ac", "1", "-b:a", "192k", str(out_mp3),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def format_srt_time(seconds: float) -> str:
    ms = int(round(max(seconds, 0.0) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_yt_chapter(seconds: float) -> str:
    total = int(max(seconds, 0))
    m, s = divmod(total, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def build_caption_groups(segments: List[Segment], max_words: int = 3) -> List[dict]:
    groups: List[dict] = []
    for seg in segments:
        words = seg.words
        i = 0
        while i < len(words):
            chunk = words[i : i + max_words]
            for k in range(1, len(chunk)):
                if re.search(r"[.!?;:]$", chunk[k - 1].text):
                    chunk = chunk[:k]
                    break
            g_start = seg.start + chunk[0].start
            g_end = min(seg.start + chunk[-1].start + chunk[-1].duration, seg.start + seg.duration - 0.02)
            if g_end <= g_start + 0.05:
                g_end = g_start + 0.15
            groups.append({
                "start": round(g_start, 3),
                "end": round(g_end, 3),
                "words": [
                    {
                        "text": w.text,
                        "start": round(seg.start + w.start, 3),
                        "end": round(seg.start + w.start + w.duration, 3),
                    }
                    for w in chunk
                ],
            })
            i += len(chunk)
    return groups


def export_srt_and_chapters(segments: List[Segment], caption_groups: List[dict], out_dir: Path, episodio: str) -> None:
    srt_lines = []
    for idx, g in enumerate(caption_groups, start=1):
        txt = " ".join(w["text"] for w in g["words"])
        srt_lines.append(f"{idx}\n{format_srt_time(g['start'])} --> {format_srt_time(g['end'])}\n{txt}\n")
    (out_dir / f"{episodio}.srt").write_text("\n".join(srt_lines), encoding="utf-8")
    chap_lines = [f"{format_yt_chapter(s.start)} {s.title}" for s in segments]
    (out_dir / f"{episodio}-capitulos.txt").write_text("\n".join(chap_lines) + "\n", encoding="utf-8")


def find_segment_image(imagens_dir: Path, seg_index: int) -> Optional[Path]:
    for ext in ("jpg", "jpeg", "png", "webp"):
        cand = imagens_dir / f"seg_{seg_index:02d}.{ext}"
        if cand.exists():
            return cand
    return None


def render_svg_scene(beat: BeatScene, t: dict) -> str:
    """Retorna uma cena 2D vetorial animada rica (estilo animacao viral / documentario pro)."""
    tpl = beat.template
    acc = t["accent"]
    acc2 = t["accent_2"]
    acc3 = t["accent_3"]
    sky1 = t["sky_top"]
    sky2 = t["sky_bottom"]
    uid = beat.beat_id

    if tpl == "fatura-choque":
        kpi_txt = html.escape(beat.kpi_raw or "R$ 490")
        return f"""
        <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
          <defs>
            <linearGradient id="bg-{uid}" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#1E1B4B"/><stop offset="100%" stop-color="#090D16"/>
            </linearGradient>
          </defs>
          <rect width="800" height="800" fill="url(#bg-{uid})"/>
          <circle class="pulse-ring" cx="400" cy="400" r="250" fill="none" stroke="{acc2}" stroke-width="4" stroke-opacity="0.35"/>
          <g class="bill-paper" transform="translate(210, 140)">
            <rect x="0" y="0" width="380" height="500" rx="22" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="4"/>
            <rect x="0" y="0" width="380" height="92" rx="22" fill="{acc2}"/>
            <rect x="0" y="60" width="380" height="32" fill="{acc2}"/>
            <text x="190" y="58" text-anchor="middle" fill="#FFFFFF" font-size="30" font-weight="900" letter-spacing="2">CONTA DE LUZ</text>
            <rect class="bill-bar-1" x="40" y="135" width="210" height="18" rx="9" fill="#CBD5E1"/>
            <rect class="bill-bar-2" x="40" y="175" width="280" height="18" rx="9" fill="#CBD5E1"/>
            <rect class="bill-bar-3" x="40" y="215" width="160" height="18" rx="9" fill="#CBD5E1"/>
            <rect x="40" y="270" width="300" height="110" rx="16" fill="#FEE2E2" stroke="{acc2}" stroke-width="3"/>
            <text x="190" y="305" text-anchor="middle" fill="#991B1B" font-size="20" font-weight="800">TOTAL A PAGAR</text>
            <text class="kpi-counter" x="190" y="358" text-anchor="middle" fill="#DC2626" font-size="52" font-weight="900">{kpi_txt}</text>
            <path class="spark-line" d="M 45 450 L 120 435 L 185 442 L 250 405 L 335 385" fill="none" stroke="{acc2}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
          </g>
          <g class="alert-stamp" transform="translate(470, 230) rotate(-14)">
            <rect x="-95" y="-34" width="190" height="68" rx="12" fill="rgba(220,38,38,0.16)" stroke="#EF4444" stroke-width="6"/>
            <text x="0" y="12" text-anchor="middle" fill="#EF4444" font-size="34" font-weight="900" letter-spacing="3">ALTA!</text>
          </g>
        </svg>"""

    if tpl == "medidor-relogio":
        return f"""
        <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
          <rect width="800" height="800" fill="#0B1120"/>
          <circle cx="400" cy="410" r="270" fill="#111827" stroke="#334155" stroke-width="14"/>
          <path d="M 190 480 A 220 220 0 1 1 610 480" fill="none" stroke="#1E293B" stroke-width="34" stroke-linecap="round"/>
          <path class="gauge-arc" d="M 190 480 A 220 220 0 1 1 610 480" fill="none" stroke="{acc2}" stroke-width="34" stroke-linecap="round" stroke-dasharray="920" stroke-dashoffset="920"/>
          <g class="gauge-needle" style="transform-origin: 400px 410px;">
            <polygon points="392,410 408,410 402,210 398,210" fill="{acc}"/>
            <circle cx="400" cy="410" r="28" fill="{acc}" stroke="#0F172A" stroke-width="8"/>
          </g>
          <rect x="275" y="510" width="250" height="72" rx="14" fill="#020617" stroke="{acc}" stroke-width="3"/>
          <text class="meter-readout" x="400" y="558" text-anchor="middle" fill="{acc}" font-size="38" font-weight="900" font-family="monospace">9842 kWh</text>
          <polygon class="bolt-icon" points="415,105 365,185 402,185 385,255 442,165 404,165" fill="{acc}"/>
        </svg>"""

    if tpl == "casa-calor-verao":
        return f"""
        <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
          <defs>
            <linearGradient id="sky-{uid}" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="{sky1}"/><stop offset="100%" stop-color="{sky2}"/>
            </linearGradient>
          </defs>
          <rect width="800" height="800" fill="url(#sky-{uid})"/>
          <g class="sun-group" style="transform-origin: 620px 175px;">
            <circle cx="620" cy="175" r="78" fill="#FACC15"/>
            <circle cx="620" cy="175" r="105" fill="#FACC15" fill-opacity="0.24"/>
            <g stroke="#FDE047" stroke-width="10" stroke-linecap="round">
              <line x1="620" y1="45" x2="620" y2="75"/><line x1="620" y1="275" x2="620" y2="305"/>
              <line x1="490" y1="175" x2="520" y2="175"/><line x1="720" y1="175" x2="750" y2="175"/>
              <line x1="528" y1="83" x2="550" y2="105"/><line x1="690" y1="245" x2="712" y2="267"/>
              <line x1="712" y1="83" x2="690" y2="105"/><line x1="550" y1="245" x2="528" y2="267"/>
            </g>
          </g>
          <g class="cloud-1" opacity="0.92">
            <ellipse cx="180" cy="170" rx="72" ry="34" fill="#FFFFFF"/>
            <ellipse cx="230" cy="155" rx="58" ry="36" fill="#FFFFFF"/>
            <ellipse cx="135" cy="165" rx="45" ry="26" fill="#FFFFFF"/>
          </g>
          <path d="M 0 600 Q 220 530 440 585 T 800 560 L 800 800 L 0 800 Z" fill="#15803D"/>
          <path d="M 0 650 Q 320 590 600 645 T 800 620 L 800 800 L 0 800 Z" fill="#166534"/>
          <g class="house-group" transform="translate(205, 345)">
            <rect x="45" y="130" width="300" height="190" rx="8" fill="#FEF3C7" stroke="#78350F" stroke-width="6"/>
            <polygon points="15,138 195,12 375,138" fill="#DC2626" stroke="#7F1D1D" stroke-width="6" stroke-linejoin="round"/>
            <rect x="160" y="210" width="70" height="110" rx="6" fill="#92400E"/>
            <rect x="75" y="168" width="60" height="58" rx="6" fill="#38BDF8" stroke="#78350F" stroke-width="5"/>
            <rect x="255" y="168" width="60" height="58" rx="6" fill="#38BDF8" stroke="#78350F" stroke-width="5"/>
          </g>
          <g class="heat-waves" fill="none" stroke="#FB923C" stroke-width="8" stroke-linecap="round">
            <path d="M 270 325 Q 250 285 270 245 T 270 170"/>
            <path d="M 395 310 Q 375 270 395 230 T 395 155"/>
            <path d="M 520 325 Q 500 285 520 245 T 520 170"/>
          </g>
        </svg>"""

    if tpl == "ar-condicionado-clima":
        return f"""
        <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
          <rect width="800" height="800" fill="#0C192C"/>
          <g class="ac-unit" transform="translate(115, 175)">
            <rect x="0" y="0" width="570" height="190" rx="28" fill="#F1F5F9" stroke="#94A3B8" stroke-width="6"/>
            <rect x="42" y="132" width="486" height="28" rx="10" fill="#1E293B"/>
            <rect class="ac-flap" x="48" y="142" width="474" height="10" rx="5" fill="#38BDF8"/>
            <rect x="415" y="34" width="115" height="54" rx="12" fill="#0F172A"/>
            <text class="ac-temp" x="472" y="72" text-anchor="middle" fill="#38BDF8" font-size="34" font-weight="900" font-family="monospace">18°C</text>
            <circle cx="76" cy="56" r="10" fill="{acc3}"/>
          </g>
          <g class="wind-lines" fill="none" stroke="#38BDF8" stroke-width="10" stroke-linecap="round">
            <path class="wind-1" d="M 220 395 Q 190 475 235 555 T 210 685"/>
            <path class="wind-2" d="M 400 395 Q 370 485 415 570 T 395 700"/>
            <path class="wind-3" d="M 580 395 Q 550 475 595 555 T 570 685"/>
          </g>
          <g class="warning-pill" transform="translate(220, 625)">
            <rect x="0" y="0" width="360" height="72" rx="36" fill="rgba(239,68,68,0.22)" stroke="#EF4444" stroke-width="4"/>
            <text x="180" y="46" text-anchor="middle" fill="#FCA5A5" font-size="28" font-weight="900">COMPRESSOR NO MÁXIMO</text>
          </g>
        </svg>"""

    if tpl == "grafico-barras":
        return f"""
        <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
          <rect width="800" height="800" fill="#0B1120"/>
          <g stroke="#334155" stroke-width="2" stroke-dasharray="8 8">
            <line x1="100" y1="220" x2="700" y2="220"/><line x1="100" y1="350" x2="700" y2="350"/>
            <line x1="100" y1="480" x2="700" y2="480"/><line x1="100" y1="610" x2="700" y2="610"/>
          </g>
          <rect class="bar-item bar-1" x="145" y="450" width="105" height="160" rx="14" fill="#38BDF8"/>
          <rect class="bar-item bar-2" x="285" y="365" width="105" height="245" rx="14" fill="#818CF8"/>
          <rect class="bar-item bar-3" x="425" y="290" width="105" height="320" rx="14" fill="{acc}"/>
          <rect class="bar-item bar-4" x="565" y="185" width="105" height="425" rx="14" fill="{acc2}"/>
          <path class="trend-line" d="M 195 430 L 335 345 L 475 268 L 615 162" fill="none" stroke="#FFFFFF" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="700" stroke-dashoffset="700"/>
          <circle class="trend-dot" cx="615" cy="162" r="18" fill="{acc}" stroke="#FFFFFF" stroke-width="5"/>
          <line x1="90" y1="612" x2="710" y2="612" stroke="#94A3B8" stroke-width="6" stroke-linecap="round"/>
        </svg>"""

    if tpl == "termometro-extremo":
        return f"""
        <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
          <rect width="800" height="800" fill="#1C0F0A"/>
          <circle class="heat-halo" cx="400" cy="560" r="180" fill="{acc2}" fill-opacity="0.22"/>
          <rect x="355" y="130" width="90" height="410" rx="45" fill="#1E293B" stroke="#F8FAFC" stroke-width="10"/>
          <circle cx="400" cy="565" r="88" fill="#1E293B" stroke="#F8FAFC" stroke-width="10"/>
          <rect class="mercury-col" x="378" y="195" width="44" height="365" rx="22" fill="{acc2}"/>
          <circle cx="400" cy="565" r="64" fill="{acc2}"/>
          <g stroke="#CBD5E1" stroke-width="6" stroke-linecap="round">
            <line x1="468" y1="200" x2="515" y2="200"/><line x1="468" y1="280" x2="500" y2="280"/>
            <line x1="468" y1="360" x2="515" y2="360"/><line x1="468" y1="440" x2="500" y2="440"/>
          </g>
          <text x="540" y="212" fill="{acc}" font-size="38" font-weight="900">40°C+</text>
        </svg>"""

    if tpl == "agua-chuva-apagao":
        return f"""
        <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
          <rect width="800" height="800" fill="#091221"/>
          <g class="storm-cloud">
            <ellipse cx="400" cy="245" rx="195" ry="72" fill="#334155"/>
            <ellipse cx="305" cy="220" rx="115" ry="68" fill="#475569"/>
            <ellipse cx="485" cy="225" rx="120" ry="65" fill="#475569"/>
          </g>
          <polygon class="storm-bolt" points="420,300 355,445 415,445 385,595 480,415 418,415" fill="#FACC15"/>
          <g class="rain-group" stroke="#38BDF8" stroke-width="8" stroke-linecap="round">
            <line x1="220" y1="350" x2="200" y2="430"/><line x1="300" y1="370" x2="280" y2="450"/>
            <line x1="510" y1="360" x2="490" y2="440"/><line x1="585" y1="345" x2="565" y2="425"/>
            <line x1="260" y1="490" x2="240" y2="570"/><line x1="540" y1="485" x2="520" y2="565"/>
          </g>
        </svg>"""

    if tpl == "radar-brasil":
        return f"""
        <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
          <rect width="800" height="800" fill="#06121E"/>
          <circle cx="400" cy="400" r="290" fill="none" stroke="#1E3A5F" stroke-width="3"/>
          <circle cx="400" cy="400" r="200" fill="none" stroke="#1E3A5F" stroke-width="3"/>
          <circle cx="400" cy="400" r="110" fill="none" stroke="#1E3A5F" stroke-width="3"/>
          <circle class="radar-wave" cx="400" cy="400" r="90" fill="none" stroke="{acc}" stroke-width="6"/>
          <line x1="100" y1="400" x2="700" y2="400" stroke="#1E3A5F" stroke-width="2"/>
          <line x1="400" y1="100" x2="400" y2="700" stroke="#1E3A5F" stroke-width="2"/>
          <path class="radar-sweep" d="M 400 400 L 400 110 A 290 290 0 0 1 650 255 Z" fill="{acc}" fill-opacity="0.22" style="transform-origin: 400px 400px;"/>
          <circle class="map-pin" cx="485" cy="320" r="18" fill="{acc2}" stroke="#FFFFFF" stroke-width="5"/>
          <circle class="map-pin" cx="325" cy="470" r="15" fill="{acc}" stroke="#FFFFFF" stroke-width="4"/>
          <circle class="map-pin" cx="535" cy="495" r="15" fill="{acc3}" stroke="#FFFFFF" stroke-width="4"/>
        </svg>"""

    if tpl == "alerta-mitos":
        return f"""
        <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
          <rect width="800" height="800" fill="#18090B"/>
          <circle class="pulse-ring" cx="400" cy="410" r="250" fill="{acc2}" fill-opacity="0.16"/>
          <g class="alert-tri" style="transform-origin: 400px 410px;">
            <polygon points="400,155 645,585 155,585" fill="rgba(239,68,68,0.22)" stroke="#EF4444" stroke-width="18" stroke-linejoin="round"/>
            <rect x="383" y="295" width="34" height="150" rx="17" fill="#FFFFFF"/>
            <circle cx="400" cy="508" r="22" fill="#FFFFFF"/>
          </g>
        </svg>"""

    return f"""
    <svg class="anim-svg" viewBox="0 0 800 800" preserveAspectRatio="xMidYMid meet">
      <rect width="800" height="800" fill="#071915"/>
      <circle class="sol-halo" cx="400" cy="400" r="230" fill="{acc3}" fill-opacity="0.18"/>
      <circle cx="400" cy="400" r="165" fill="#064E3B" stroke="{acc3}" stroke-width="14"/>
      <path class="check-draw" d="M 320 405 L 378 462 L 490 342" fill="none" stroke="#FFFFFF" stroke-width="26" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="320" stroke-dashoffset="320"/>
    </svg>"""


def build_hyperframes_html(
    beats: List[BeatScene],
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

    scenes_html_parts: List[str] = []
    scenes_meta = []

    for idx, b in enumerate(beats):
        safe_headline = html.escape(b.headline)
        safe_title = html.escape(b.seg_title)

        if b.image_rel_path:
            visual_html = f"""
            <div class="cinema-bg">
              <img class="cinema-img" src="{b.image_rel_path}" alt="{safe_title}" />
              <div class="cinema-vignette"></div>
            </div>"""
        else:
            visual_html = f"""
            <div class="svg-stage">
              {render_svg_scene(b, t)}
              <div class="cinema-vignette"></div>
            </div>"""

        kpi_html = ""
        if b.kpi_raw:
            kpi_html = f"""
            <div class="kpi-floating">
              <div class="kpi-lbl">{html.escape(b.kpi_label or 'DESTAQUE')}</div>
              <div class="kpi-val">{html.escape(b.kpi_raw)}</div>
            </div>"""

        scenes_html_parts.append(
            f"""
    <div id="{b.beat_id}" class="clip beat-clip" data-start="{b.start:.3f}" data-duration="{b.duration:.3f}" data-track-index="1">
      <div class="beat-inner">
        {visual_html}
        <div class="top-hud">
          <div class="topic-badge">
            <span class="topic-dot"></span>
            <span>{safe_headline}</span>
          </div>
          <div class="brand-tag">{html.escape(canal_nome)}</div>
        </div>
        {kpi_html}
      </div>
    </div>"""
        )

        scenes_meta.append({
            "id": b.beat_id,
            "start": round(b.start, 3),
            "duration": round(b.duration, 3),
            "template": b.template,
            "hasImage": bool(b.image_rel_path),
            "hasKpi": bool(b.kpi_raw),
            "direction": b.direction,
            "beatIndex": idx,
        })

    captions_html_parts: List[str] = []
    captions_meta = []
    for idx, g in enumerate(caption_groups):
        cap_id = f"cap-{idx + 1:04d}"
        word_spans = [
            f'<span class="cap-word" data-w="{w_idx}">{html.escape(w["text"])}</span>'
            for w_idx, w in enumerate(g["words"])
        ]
        captions_html_parts.append(
            f"""      <div id="{cap_id}" class="cap-group">
        <div class="cap-line">{' '.join(word_spans)}</div>
      </div>"""
        )
        captions_meta.append({
            "id": cap_id,
            "start": g["start"],
            "end": g["end"],
            "words": [{"start": w["start"], "end": w["end"]} for w in g["words"]],
        })

    cap_bottom = "14%" if is_vertical else "8%"
    cap_font_size = "72px" if is_vertical else "60px"
    hud_top = "78px" if is_vertical else "38px"
    hud_pad = "48px" if is_vertical else "64px"

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(canal_nome)} — HyperFrames v2</title>
  <script src="{gsap_src}"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: {t['bg_primary']};
      font-family: "Inter", "DejaVu Sans", "Liberation Sans", system-ui, sans-serif;
      color: {t['text_main']};
    }}
    #root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: {t['bg_primary']};
    }}
    .beat-clip {{
      position: absolute;
      inset: 0;
      z-index: 10;
    }}
    .beat-inner {{
      position: relative;
      width: 100%;
      height: 100%;
      overflow: hidden;
    }}
    .cinema-bg, .svg-stage {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .cinema-img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      will-change: transform;
    }}
    .anim-svg {{
      width: 100%;
      height: 100%;
      object-fit: cover;
    }}
    .cinema-vignette {{
      position: absolute;
      inset: 0;
      background: linear-gradient(
        180deg,
        rgba(0, 0, 0, 0.52) 0%,
        rgba(0, 0, 0, 0.06) 24%,
        rgba(0, 0, 0, 0.08) 64%,
        rgba(0, 0, 0, 0.78) 100%
      );
      pointer-events: none;
    }}
    .top-hud {{
      position: absolute;
      top: {hud_top};
      left: {hud_pad};
      right: {hud_pad};
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      z-index: 25;
    }}
    .topic-badge {{
      display: inline-flex;
      align-items: center;
      gap: 14px;
      background: {t['card_bg']};
      border: 2px solid {t['card_border']};
      border-radius: 999px;
      padding: 14px 28px;
      font-size: {'30px' if is_vertical else '26px'};
      font-weight: 900;
      letter-spacing: 0.04em;
      color: {t['text_main']};
      box-shadow: 0 12px 32px rgba(0,0,0,0.45);
    }}
    .topic-dot {{
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: {t['accent']};
      flex-shrink: 0;
    }}
    .brand-tag {{
      font-size: 18px;
      font-weight: 800;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: {t['text_muted']};
      background: rgba(0, 0, 0, 0.45);
      padding: 10px 18px;
      border-radius: 12px;
      border: 1px solid rgba(255,255,255,0.12);
    }}
    .kpi-floating {{
      position: absolute;
      right: {hud_pad};
      top: {'210px' if is_vertical else '128px'};
      z-index: 30;
      background: {t['card_bg']};
      border: 3px solid {t['accent']};
      border-radius: 22px;
      padding: 16px 28px;
      box-shadow: 0 20px 50px rgba(0,0,0,0.6);
      text-align: right;
    }}
    .kpi-lbl {{
      font-size: 16px;
      font-weight: 900;
      letter-spacing: 0.14em;
      color: {t['accent']};
      margin-bottom: 4px;
    }}
    .kpi-val {{
      font-size: {'64px' if is_vertical else '56px'};
      font-weight: 900;
      line-height: 1.0;
      color: #FFFFFF;
    }}
    .captions-layer {{
      position: absolute;
      left: 7%;
      right: 7%;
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
    .cap-line {{
      text-align: center;
      font-size: {cap_font_size};
      font-weight: 900;
      line-height: 1.12;
      text-transform: uppercase;
      letter-spacing: -0.01em;
      text-shadow:
        -4px -4px 0 {t['caption_stroke']},
         4px -4px 0 {t['caption_stroke']},
        -4px  4px 0 {t['caption_stroke']},
         4px  4px 0 {t['caption_stroke']},
         0px 10px 24px rgba(0, 0, 0, 0.85);
    }}
    .cap-word {{
      display: inline-block;
      margin: 0 9px;
      color: #FFFFFF;
    }}
    .progress-track {{
      position: absolute;
      left: 0;
      right: 0;
      bottom: 0;
      height: 10px;
      background: rgba(255, 255, 255, 0.14);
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
    const BEATS = {json.dumps(scenes_meta, ensure_ascii=False)};
    const CAPTIONS = {json.dumps(captions_meta, ensure_ascii=False)};
    const TOTAL_DURATION = {total_duration:.3f};
    const CAP_HI = {json.dumps(t['caption_hi'])};

    const tl = gsap.timeline({{ paused: true }});
    tl.to(".progress-fill", {{ scaleX: 1, duration: TOTAL_DURATION, ease: "none" }}, 0);

    BEATS.forEach((b) => {{
      const s = "#" + b.id;
      const t0 = b.start;
      const dur = b.duration;

      tl.fromTo(s + " .topic-badge", {{ opacity: 0, y: -28, scale: 0.92 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.36, ease: "back.out(1.6)" }}, t0 + 0.04);

      if (b.hasKpi) {{
        tl.fromTo(s + " .kpi-floating", {{ opacity: 0, x: 40, scale: 0.8 }}, {{ opacity: 1, x: 0, scale: 1, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.18);
      }}

      if (b.hasImage) {{
        const mode = b.beatIndex % 3;
        if (mode === 0) {{
          tl.fromTo(s + " .cinema-img", {{ scale: 1.02, x: -18 }}, {{ scale: 1.16, x: 18, duration: dur, ease: "none" }}, t0);
        }} else if (mode === 1) {{
          tl.fromTo(s + " .cinema-img", {{ scale: 1.18, y: -16 }}, {{ scale: 1.04, y: 16, duration: dur, ease: "none" }}, t0);
        }} else {{
          tl.fromTo(s + " .cinema-img", {{ scale: 1.06, x: 24 }}, {{ scale: 1.18, x: -24, duration: dur, ease: "none" }}, t0);
        }}
      }} else {{
        tl.fromTo(s + " .anim-svg", {{ scale: 0.96 }}, {{ scale: 1.05, duration: dur, ease: "none" }}, t0);

        if (b.template === "fatura-choque") {{
          tl.fromTo(s + " .bill-paper", {{ y: 90, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }}, t0);
          tl.fromTo(s + " .alert-stamp", {{ scale: 2.4, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.35, ease: "back.out(2)" }}, t0 + 0.45);
          tl.fromTo(s + " .pulse-ring", {{ scale: 0.85, opacity: 0.15 }}, {{ scale: 1.18, opacity: 0.55, duration: dur, ease: "sine.inOut" }}, t0);
        }} else if (b.template === "medidor-relogio") {{
          tl.to(s + " .gauge-arc", {{ strokeDashoffset: 110, duration: Math.min(dur * 0.75, 2.6), ease: "power2.out" }}, t0 + 0.1);
          tl.fromTo(s + " .gauge-needle", {{ rotation: -125 }}, {{ rotation: 115, duration: Math.min(dur * 0.75, 2.6), ease: "power2.out" }}, t0 + 0.1);
          tl.fromTo(s + " .bolt-icon", {{ y: -12, scale: 0.9 }}, {{ y: 6, scale: 1.14, duration: dur, ease: "sine.inOut" }}, t0);
        }} else if (b.template === "casa-calor-verao") {{
          tl.to(s + " .sun-group", {{ rotation: 65, duration: dur, ease: "none" }}, t0);
          tl.fromTo(s + " .cloud-1", {{ x: -45 }}, {{ x: 95, duration: dur, ease: "none" }}, t0);
          tl.fromTo(s + " .house-group", {{ y: 38, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "back.out(1.4)" }}, t0);
          tl.fromTo(s + " .heat-waves", {{ y: 26, opacity: 0.25 }}, {{ y: -28, opacity: 0.95, duration: dur, ease: "sine.inOut" }}, t0);
        }} else if (b.template === "ar-condicionado-clima") {{
          tl.fromTo(s + " .ac-unit", {{ y: -40, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.45, ease: "power3.out" }}, t0);
          tl.fromTo(s + " .wind-lines", {{ y: -25, opacity: 0.2 }}, {{ y: 45, opacity: 1, duration: dur, ease: "sine.inOut" }}, t0);
          tl.fromTo(s + " .warning-pill", {{ scale: 0.85, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.4, ease: "back.out(1.6)" }}, t0 + 0.35);
        }} else if (b.template === "grafico-barras") {{
          tl.fromTo(s + " .bar-item", {{ scaleY: 0, transformOrigin: "bottom center" }}, {{ scaleY: 1, duration: 0.65, stagger: 0.14, ease: "power3.out" }}, t0 + 0.1);
          tl.to(s + " .trend-line", {{ strokeDashoffset: 0, duration: Math.min(dur * 0.65, 1.8), ease: "power2.out" }}, t0 + 0.4);
          tl.fromTo(s + " .trend-dot", {{ scale: 0 }}, {{ scale: 1.2, duration: 0.35, ease: "back.out(2)" }}, t0 + 1.1);
        }} else if (b.template === "termometro-extremo") {{
          tl.fromTo(s + " .mercury-col", {{ scaleY: 0.18, transformOrigin: "bottom center" }}, {{ scaleY: 1, duration: Math.min(dur * 0.78, 2.5), ease: "power2.out" }}, t0 + 0.1);
          tl.fromTo(s + " .heat-halo", {{ scale: 0.8 }}, {{ scale: 1.25, duration: dur, ease: "sine.inOut" }}, t0);
        }} else if (b.template === "agua-chuva-apagao") {{
          tl.fromTo(s + " .storm-cloud", {{ x: -35 }}, {{ x: 35, duration: dur, ease: "none" }}, t0);
          tl.fromTo(s + " .rain-group", {{ y: -30 }}, {{ y: 75, duration: dur, ease: "none" }}, t0);
          tl.fromTo(s + " .storm-bolt", {{ opacity: 0, scale: 0.8 }}, {{ opacity: 1, scale: 1.08, duration: 0.25, ease: "power4.out" }}, t0 + 0.35);
        }} else if (b.template === "radar-brasil") {{
          tl.to(s + " .radar-sweep", {{ rotation: 220, duration: dur, ease: "none" }}, t0);
          tl.fromTo(s + " .radar-wave", {{ scale: 0.5, opacity: 0.9, transformOrigin: "400px 400px" }}, {{ scale: 3.1, opacity: 0, duration: dur, ease: "power1.out" }}, t0);
          tl.fromTo(s + " .map-pin", {{ scale: 0 }}, {{ scale: 1, duration: 0.4, stagger: 0.22, ease: "back.out(2)" }}, t0 + 0.2);
        }} else if (b.template === "alerta-mitos") {{
          tl.fromTo(s + " .alert-tri", {{ scale: 0.55, opacity: 0 }}, {{ scale: 1.04, opacity: 1, duration: 0.42, ease: "back.out(1.8)" }}, t0);
          tl.fromTo(s + " .pulse-ring", {{ scale: 0.85 }}, {{ scale: 1.22, duration: dur, ease: "sine.inOut" }}, t0);
        }} else {{
          tl.to(s + " .check-draw", {{ strokeDashoffset: 0, duration: 0.75, ease: "power2.out" }}, t0 + 0.15);
          tl.fromTo(s + " .sol-halo", {{ scale: 0.8 }}, {{ scale: 1.22, duration: dur, ease: "sine.inOut" }}, t0);
        }}
      }}
    }});

    CAPTIONS.forEach((c) => {{
      const el = document.getElementById(c.id);
      if (!el) return;
      tl.set(el, {{ opacity: 1, visibility: "visible" }}, c.start);
      tl.fromTo(el.querySelector(".cap-line"), {{ y: 18, scale: 0.92 }}, {{ y: 0, scale: 1, duration: 0.12, ease: "back.out(1.8)" }}, c.start);
      const wordEls = el.querySelectorAll(".cap-word");
      c.words.forEach((w, idx) => {{
        const wEl = wordEls[idx];
        if (!wEl) return;
        tl.set(wEl, {{ color: CAP_HI, scale: 1.14 }}, w.start);
        tl.set(wEl, {{ color: "#FFFFFF", scale: 1.0 }}, w.end);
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
    parser = argparse.ArgumentParser(description="Motor HyperFrames v2 (Cinematografico + Animacao 2D Viral).")
    parser.add_argument("--roteiro", required=True)
    parser.add_argument("--episodio", required=True)
    parser.add_argument("--formato", choices=["16x9", "9x16"], default="9x16")
    parser.add_argument("--voz", default="pt-BR-AntonioNeural")
    parser.add_argument("--velocidade", default="+6%")
    parser.add_argument("--segmentos", default="all")
    parser.add_argument("--tema", choices=list(THEMES.keys()), default="animacao-viral")
    parser.add_argument("--canal", default="Relatos do Brasil Escondido")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--pausa", type=float, default=0.28)
    parser.add_argument("--beat-segundos", type=float, default=4.0, help="Duracao alvo de cada corte visual (3 a 5s)")
    parser.add_argument("--forcar-animacao", action="store_true", help="Usa animacoes 2D vetoriais mesmo se existirem imagens")
    parser.add_argument("--output-dir", default="")
    parser.add_argument("--gsap-path", default="")
    parser.add_argument("--dry-run-audio", action="store_true")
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
            est_dur = max(6.0, min(22.0, len(seg.text.split()) / 2.6))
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

        if not args.forcar_animacao:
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

    if segments and total_duration > segments[-1].start + 0.2:
        segments[-1].duration = total_duration - segments[-1].start

    all_beats: List[BeatScene] = []
    prev_tpl: Optional[str] = None
    beat_counter = 0
    for seg in segments:
        seg_beats, prev_tpl, beat_counter = split_segment_into_beats(
            seg, prev_tpl, beat_counter, target_beat_sec=args.beat_segundos
        )
        all_beats.extend(seg_beats)

    max_words = 3 if args.formato == "9x16" else 4
    caption_groups = build_caption_groups(segments, max_words=max_words)
    width, height = (1080, 1920) if args.formato == "9x16" else (1920, 1080)

    html_content = build_hyperframes_html(
        beats=all_beats,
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
    export_srt_and_chapters(segments, caption_groups, base_out, args.episodio)
    shutil.rmtree(tmp_dir, ignore_errors=True)

    tpls_used = ", ".join(b.template for b in all_beats)
    print(f"OK v2: Projeto HyperFrames gerado em {base_out}")
    print(f"Segmentos: {len(segments)} -> Micro-cenas (beats): {len(all_beats)} | Duracao: {total_duration:.2f}s | {width}x{height}@{args.fps}fps")
    print(f"Cenas escolhidas: {tpls_used}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
