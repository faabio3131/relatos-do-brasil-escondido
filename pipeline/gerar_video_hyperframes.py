#!/usr/bin/env python3
"""
Motor HyperFrames v3 — Estilo Animacao 2D com Mascote (Padrao Patosmo, Custo R$ 0)
Canal: Relatos do Brasil Escondido

Camadas de animacao sincronizadas a narracao Edge TTS (WordBoundary):
1. Cenario ilustrado 16:9 / 9:16 em tela cheia com respiracao suave de camera.
2. Mascote Caramelo em PNG/WebP transparente trocando de pose (explicando, assustado,
   apontando, pensativo) com pulo elastico e respiracao continua a cada beat (3 a 5s).
3. Props recortados (ex.: conta de luz cartoon) entrando e interagindo com a cena.
4. Anotacoes estilo HQ desenhadas ao vivo via SVG + GSAP:
   - Plaquinhas brancas com borda preta grossa e sombra solida (pop elastico)
   - Circulo vermelho desenhado a mao (stroke-dashoffset) destacando o alvo
   - Seta vermelha curva desenhada a mao ligando a plaquinha ao alvo
   - Bolinhas amarelas numeradas (1) (2) (3) e interrogacoes (? ? ?)
5. Legenda cinetica limpa sincronizada palavra por palavra.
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
from typing import Dict, List, Optional, Tuple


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
class PatosmoBeat:
    beat_id: str
    seg_index: int
    start: float
    duration: float
    text: str
    pose: str
    mascot_pos: str
    hq_labels: List[str]
    annotation: str
    show_bill_prop: bool
    kpi_raw: Optional[str] = None
    bg_rel_path: Optional[str] = None
    clip_rel_path: Optional[str] = None
    clip_offset: float = 0.0


THEMES = {
    "patosmo": {
        "bg": "#1B1612",
        "hq_bg": "#FFFFFF",
        "hq_fg": "#111111",
        "hq_border": "#111111",
        "red": "#E11D48",
        "yellow": "#FACC15",
        "accent": "#F59E0B",
    },
    "animacao-viral": {
        "bg": "#0F172A",
        "hq_bg": "#FFFFFF",
        "hq_fg": "#0F172A",
        "hq_border": "#0F172A",
        "red": "#EF4444",
        "yellow": "#FACC15",
        "accent": "#FACC15",
    },
    "editorial-dark": {
        "bg": "#0B0F19",
        "hq_bg": "#FFFFFF",
        "hq_fg": "#111827",
        "hq_border": "#111827",
        "red": "#EF4444",
        "yellow": "#FBBF24",
        "accent": "#F59E0B",
    },
    "aquarela-pro": {
        "bg": "#1C1612",
        "hq_bg": "#FFFBEB",
        "hq_fg": "#1C1917",
        "hq_border": "#1C1917",
        "red": "#DC2626",
        "yellow": "#F59E0B",
        "accent": "#D97706",
    },
    "investigativo": {
        "bg": "#09090B",
        "hq_bg": "#FFFFFF",
        "hq_fg": "#09090B",
        "hq_border": "#09090B",
        "red": "#DC2626",
        "yellow": "#FACC15",
        "accent": "#EF4444",
    },
}

STOPWORDS_PT = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "do", "da", "dos", "das",
    "em", "no", "na", "nos", "nas", "por", "para", "pra", "com", "sem", "sob", "sobre",
    "que", "e", "ou", "mas", "se", "como", "quando", "onde", "porque", "pois", "isso",
    "esse", "essa", "este", "esta", "aquele", "aquela", "ele", "ela", "eles", "elas",
    "voce", "você", "seu", "sua", "seus", "suas", "meu", "minha", "nosso", "nossa",
    "muito", "muita", "mais", "menos", "tambem", "também", "ja", "já", "so", "só",
    "ate", "até", "ao", "aos", "pelo", "pela", "tem", "têm", "ter", "ser", "esta",
    "está", "estao", "estão", "foi", "vai", "vão", "faz", "fazer", "pode", "podem",
    "aqui", "ali", "entao", "então", "ainda", "tudo", "nada", "cada", "todo", "toda",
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
    match = re.search(r"^##\s+Narra[çc][ãa]o\s+completa.*$", content, flags=re.IGNORECASE | re.MULTILINE)
    if match:
        section = content[match.end() :]
        next_h2 = re.search(r"^##\s+", section, flags=re.MULTILINE)
        if next_h2:
            section = section[: next_h2.start()]
    else:
        section = content

    pattern = re.compile(r"(?:^|\n)(?:\*\*|###\s*)(\d+)\.\s*([^*\n]+?)(?:\*\*)?\s*\n", flags=re.MULTILINE)
    matches = list(pattern.finditer(section))
    segments: List[Segment] = []

    for i, m in enumerate(matches):
        seg_num = int(m.group(1))
        seg_title = clean_markdown(m.group(2)).strip(" .:-")
        start_pos = m.end()
        end_pos = matches[i + 1].start() if i + 1 < len(matches) else len(section)
        raw_body = re.sub(r"\[[^\]]{1,80}\]", "", section[start_pos:end_pos].strip())
        body = clean_markdown(raw_body)
        if body:
            segments.append(Segment(index=seg_num, title=seg_title, text=body))

    if not segments:
        raise ValueError(f"Nenhum segmento encontrado em {roteiro_path}.")
    return segments


def extract_kpi(text: str) -> Optional[str]:
    for pat in (
        r"R\$\s?[\d.,]+(?:\s?(?:mil|milh[õo]es))?",
        r"\d+(?:[.,]\d+)?\s?%",
        r"\d+(?:[.,]\d+)?\s?°C",
        r"\d+(?:[.,]\d+)?\s?(?:kWh|watts|horas|dias)",
    ):
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            return m.group(0).strip()
    return None


def build_hq_labels(text: str, kpi: Optional[str]) -> List[str]:
    labels: List[str] = []
    if kpi:
        labels.append(kpi)

    tokens = re.findall(r"[A-Za-zÀ-ÿ0-9°%-]+", text)
    strong = [w for w in tokens if len(w) > 3 and w.lower() not in STOPWORDS_PT]
    if len(strong) >= 2:
        phrase = " ".join(strong[:2]).lower()
        if not kpi or phrase.lower() != kpi.lower():
            labels.insert(0, phrase)
    if len(strong) >= 4 and len(labels) < 2:
        labels.append(" ".join(strong[2:4]).lower())

    if not labels:
        labels = ["olha só isso"]
    return labels[:2]


def classify_beat(text: str, idx: int, prev_pose: str) -> Tuple[str, str, bool]:
    low = text.lower()
    show_bill = any(k in low for k in ("conta", "fatura", "valor", "rodapé", "rodape", "r$", "boleto", "reais", "caro", "pagar", "tarifa"))

    if any(k in low for k in ("susto", "disparou", "choque", "absurdo", "dobro", "triplo", "explod", "42%", "caro", "pior", "r$")):
        pose = "assustado"
    elif any(k in low for k in ("ar-condicionado", "ar condicionado", "aparelho", "compressor", "olha", "veja", "aqui", "vilão", "vilao", "acima", "18")):
        pose = "apontando"
    elif any(k in low for k in ("?", "achando", "mas", "só que", "so que", "erro", "mito", "silencioso", "certeza", "por que")):
        pose = "pensativo"
    else:
        pose = "explicando"

    if pose == prev_pose and idx % 2 == 1:
        cycle = ["explicando", "apontando", "pensativo", "assustado"]
        pose = cycle[(cycle.index(pose) + 1) % len(cycle)]

    if any(k in low for k in ("ar-condicionado", "ar condicionado", "aparelho", "compressor", "18", "23", "vilão")):
        ann = "circle_ac"
    elif show_bill:
        ann = "arrow_bill"
    elif "?" in text or any(k in low for k in ("por que", "será", "achando", "mito", "erro")):
        ann = "question_marks"
    elif idx % 3 == 1:
        ann = "numbered_dots"
    else:
        ann = "sparkles"

    return pose, ann, show_bill


def split_segment_into_beats(
    seg: Segment,
    prev_pose: str,
    beat_counter: int,
    default_bg: Optional[str],
    target_beat_sec: float = 3.8,
) -> Tuple[List[PatosmoBeat], str, int]:
    words = seg.words
    bg_path = seg.image_rel_path or default_bg

    if not words:
        pose, ann, bill = classify_beat(seg.text, beat_counter, prev_pose)
        kpi = extract_kpi(seg.text)
        b = PatosmoBeat(
            beat_id=f"beat-{beat_counter + 1:03d}",
            seg_index=seg.index,
            start=seg.start,
            duration=seg.duration,
            text=seg.text,
            pose=pose,
            mascot_pos="left",
            hq_labels=build_hq_labels(seg.text, kpi),
            annotation=ann,
            show_bill_prop=bill,
            kpi_raw=kpi,
            bg_rel_path=bg_path,
        )
        return [b], pose, beat_counter + 1

    beats: List[PatosmoBeat] = []
    chunk: List[WordTiming] = []
    chunk_start_rel = words[0].start

    for idx, w in enumerate(words):
        chunk.append(w)
        elapsed = (w.start + w.duration) - chunk_start_rel
        is_last = idx == len(words) - 1
        ends_sent = bool(re.search(r"[.!?]$", w.text))
        ends_clause = bool(re.search(r"[,;:]$", w.text))

        should_cut = (
            is_last
            or (ends_sent and elapsed >= 2.2)
            or (ends_clause and elapsed >= target_beat_sec)
            or (elapsed >= target_beat_sec + 1.2)
        )

        if should_cut and chunk:
            b_start = seg.start + chunk_start_rel
            b_end = (seg.start + seg.duration) if is_last else (seg.start + words[idx + 1].start)
            b_dur = max(b_end - b_start, 0.8)
            chunk_text = " ".join(x.text for x in chunk)

            pose, ann, bill = classify_beat(chunk_text, beat_counter, prev_pose)
            kpi = extract_kpi(chunk_text)
            pos_options = ["left", "left", "left-center", "left"]
            m_pos = pos_options[beat_counter % len(pos_options)]

            beats.append(
                PatosmoBeat(
                    beat_id=f"beat-{beat_counter + 1:03d}",
                    seg_index=seg.index,
                    start=b_start,
                    duration=b_dur,
                    text=chunk_text,
                    pose=pose,
                    mascot_pos=m_pos,
                    hq_labels=build_hq_labels(chunk_text, kpi),
                    annotation=ann,
                    show_bill_prop=bill,
                    kpi_raw=kpi,
                    bg_rel_path=bg_path,
                )
            )
            prev_pose = pose
            beat_counter += 1
            chunk = []
            if not is_last:
                chunk_start_rel = words[idx + 1].start

    if beats:
        beats[0].start = seg.start
        for i in range(len(beats) - 1):
            beats[i].duration = max(beats[i + 1].start - beats[i].start, 0.4)
        beats[-1].duration = max((seg.start + seg.duration) - beats[-1].start, 0.4)

    return beats, prev_pose, beat_counter


def get_audio_duration(audio_path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
        text=True,
    ).strip()
    return float(out)


async def synth_segment_edge_tts(seg: Segment, out_mp3: Path, voice: str, rate: str) -> List[WordTiming]:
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
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{duration:.3f}", "-q:a", "4", "-acodec", "libmp3lame", str(out_path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def concat_audios(audio_paths: List[Path], out_mp3: Path, tmp_dir: Path) -> None:
    list_file = tmp_dir / "concat.txt"
    list_file.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in audio_paths), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-ar", "44100", "-ac", "1", "-b:a", "192k", str(out_mp3)],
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
                "words": [{"text": w.text, "start": round(seg.start + w.start, 3), "end": round(seg.start + w.start + w.duration, 3)} for w in chunk],
            })
            i += len(chunk)
    return groups


def export_srt_and_chapters(segments: List[Segment], caption_groups: List[dict], out_dir: Path, episodio: str) -> None:
    srt_lines = [
        f"{idx}\n{format_srt_time(g['start'])} --> {format_srt_time(g['end'])}\n{' '.join(w['text'] for w in g['words'])}\n"
        for idx, g in enumerate(caption_groups, start=1)
    ]
    (out_dir / f"{episodio}.srt").write_text("\n".join(srt_lines), encoding="utf-8")
    (out_dir / f"{episodio}-capitulos.txt").write_text(
        "\n".join(f"{format_yt_chapter(s.start)} {s.title}" for s in segments) + "\n", encoding="utf-8"
    )


def find_asset(search_dirs: List[Path], stem: str) -> Optional[Path]:
    for d in search_dirs:
        if not d.exists():
            continue
        for ext in ("webp", "png", "jpg", "jpeg"):
            cand = d / f"{stem}.{ext}"
            if cand.exists():
                return cand
    return None


def probe_media_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        raise SystemExit(f"ERRO: ffprobe nao leu duracao de {path}: {out.stderr.strip()}")


def load_clipes(episodio_dir: Path, assets_dir: Path, segments: List[Segment], total_duration: float, partial: bool = False) -> List[dict]:
    """Le pipeline/producao/<ep>/clipes/clipes.json e resolve janelas absolutas.

    Formato: {"clipes": [{"arquivo": "abertura-1.mp4", "inicio_seg": 0, "duracao_seg": 10},
                           {"arquivo": "meio.mp4", "segmento": 12, "offset_seg": 0, "duracao_seg": 10},
                           {"arquivo": "encerramento.mp4", "fim": true, "duracao_seg": 10}]}
    Clipe declarado e ausente/curto FALHA ALTO (SystemExit): janela preta
    silenciosa ja custou um render inteiro. Sem clipes.json = sem clipes.
    """
    clipes_dir = episodio_dir / "clipes"
    manifest = clipes_dir / "clipes.json"
    if not manifest.exists():
        return []
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit(f"ERRO: clipes.json invalido ({manifest}): {exc}")
    seg_by_index = {seg.index: seg for seg in segments}
    windows: List[dict] = []
    for item in data.get("clipes", []):
        arquivo = str(item.get("arquivo", "")).strip()
        if not arquivo:
            continue
        src = clipes_dir / arquivo
        if not src.exists() or src.stat().st_size == 0:
            raise SystemExit(f"ERRO: clipe declarado nao encontrado/vazio: {src}")
        dur = float(item.get("duracao_seg", 10.0))
        if item.get("fim"):
            start = max(0.0, total_duration - dur)
        elif "segmento" in item:
            seg = seg_by_index.get(int(item["segmento"]))
            if seg is None:
                if partial:  # teste com --segmentos: janela fora do recorte
                    print(f"AVISO: clipe {arquivo} fora do recorte de segmentos; pulado no teste.", file=sys.stderr)
                    continue
                raise SystemExit(f"ERRO: clipe {arquivo} aponta segmento {item['segmento']} fora do render")
            start = seg.start + float(item.get("offset_seg", 0.0))
        else:
            start = float(item.get("inicio_seg", 0.0))
        real_dur = probe_media_duration(src)
        if real_dur < dur - 0.05:
            raise SystemExit(
                f"ERRO: clipe {arquivo} tem {real_dur:.2f}s < janela de {dur:.2f}s")
        dest = assets_dir / Path(arquivo).name
        shutil.copy2(src, dest)
        windows.append({"arquivo": arquivo, "rel": f"assets/{dest.name}", "start": start, "end": start + dur, "duracao": dur})
        print(f"Clipe de fundo: {arquivo} janela {start:.2f}-{start + dur:.2f}s")
    return windows


def apply_clipes_to_beats(beats: List[PatosmoBeat], windows: List[dict]) -> int:
    applied = 0
    for b in beats:
        mid = b.start + b.duration / 2.0
        for w in windows:
            if w["start"] <= mid < w["end"]:
                b.clip_rel_path = w["rel"]
                b.clip_offset = max(0.0, b.start - w["start"])
                applied += 1
                break
    return applied


def copy_patosmo_kit(assets_dir: Path, kit_dirs: List[Path]) -> Dict[str, str]:
    found: Dict[str, str] = {}
    for stem in (
        "caramelo_explicando",
        "caramelo_assustado",
        "caramelo_apontando",
        "caramelo_pensativo",
        "prop_fatura",
        "cenario_sala_verao",
    ):
        src = find_asset(kit_dirs, stem)
        if src:
            dest = assets_dir / src.name
            shutil.copy2(src, dest)
            found[stem] = f"assets/{src.name}"
    return found


def fallback_cartoon_bg_svg() -> str:
    return """
    <svg class="bg-svg" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice">
      <rect width="1920" height="1080" fill="#F5E6D3"/>
      <rect x="0" y="720" width="1920" height="360" fill="#C68B59"/>
      <rect x="0" y="610" width="1920" height="115" fill="#A66E43"/>
      <rect x="780" y="130" width="380" height="110" rx="18" fill="#FFFFFF" stroke="#475569" stroke-width="6"/>
      <rect x="815" y="205" width="310" height="16" rx="8" fill="#334155"/>
      <rect x="1380" y="130" width="420" height="520" rx="12" fill="#7DD3FC" stroke="#78350F" stroke-width="10"/>
      <circle cx="1680" cy="240" r="56" fill="#FACC15"/>
      <rect x="640" y="540" width="660" height="230" rx="28" fill="#E7D7C1" stroke="#78350F" stroke-width="6"/>
    </svg>"""


def fallback_mascot_svg(pose: str) -> str:
    mouth = '<ellipse cx="160" cy="175" rx="22" ry="26" fill="#7F1D1D" stroke="#111" stroke-width="6"/>' if pose == "assustado" else '<path d="M 135 170 Q 160 195 188 168" fill="none" stroke="#111" stroke-width="7" stroke-linecap="round"/>'
    return f"""
    <svg class="mascot-fallback" viewBox="0 0 320 420">
      <ellipse cx="160" cy="285" rx="72" ry="96" fill="#E69B42" stroke="#111" stroke-width="8"/>
      <ellipse cx="160" cy="295" rx="44" ry="70" fill="#F7D59C"/>
      <circle cx="160" cy="135" r="78" fill="#E69B42" stroke="#111" stroke-width="8"/>
      <ellipse cx="90" cy="112" rx="24" ry="48" transform="rotate(-18 90 112)" fill="#C97B24" stroke="#111" stroke-width="8"/>
      <ellipse cx="230" cy="112" rx="24" ry="48" transform="rotate(18 230 112)" fill="#C97B24" stroke="#111" stroke-width="8"/>
      <circle cx="132" cy="120" r="20" fill="#FFF" stroke="#111" stroke-width="6"/>
      <circle cx="188" cy="120" r="20" fill="#FFF" stroke="#111" stroke-width="6"/>
      <circle cx="136" cy="122" r="9" fill="#111"/>
      <circle cx="192" cy="122" r="9" fill="#111"/>
      <ellipse cx="160" cy="148" rx="18" ry="12" fill="#111"/>
      {mouth}
    </svg>"""


def build_patosmo_html(
    beats: List[PatosmoBeat],
    caption_groups: List[dict],
    kit: Dict[str, str],
    total_duration: float,
    width: int,
    height: int,
    fps: int,
    theme_name: str,
    canal_nome: str,
    use_local_gsap: bool,
    clip_windows: Optional[List[dict]] = None,
) -> str:
    t = THEMES[theme_name]
    is_vertical = height > width
    gsap_src = "assets/gsap.min.js" if use_local_gsap else "https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"

    bg_default = kit.get("cenario_sala_verao")
    bill_src = kit.get("prop_fatura")

    beats_html: List[str] = []
    beats_meta = []

    for idx, b in enumerate(beats):
        bg_src = b.bg_rel_path or bg_default
        if bg_src:
            bg_html = f'<img class="scene-bg-img" src="{bg_src}" alt="cenario" />'
        else:
            bg_html = fallback_cartoon_bg_svg()

        pose_key = f"caramelo_{b.pose}"
        mascot_src = kit.get(pose_key) or kit.get("caramelo_explicando")
        mascot_html = (
            f'<img class="mascot-img" src="{mascot_src}" alt="Caramelo {b.pose}" />'
            if mascot_src
            else fallback_mascot_svg(b.pose)
        )

        prop_html = ""
        if b.show_bill_prop and bill_src:
            prop_html = f'<img class="prop-bill" src="{bill_src}" alt="Conta de luz" />'

        label_1 = html.escape(b.hq_labels[0]) if len(b.hq_labels) >= 1 else ""
        label_2 = html.escape(b.hq_labels[1]) if len(b.hq_labels) >= 2 else ""
        hq_pills_html = f'<div class="hq-pill hq-pill-1">{label_1}</div>' if label_1 else ""
        if label_2:
            hq_pills_html += f'\n          <div class="hq-pill hq-pill-2">{label_2}</div>'

        if b.annotation == "circle_ac":
            ann_svg = f"""
            <svg class="hq-overlay-svg" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice">
              <ellipse class="red-circle" cx="1045" cy="245" rx="225" ry="96" fill="none" stroke="{t['red']}" stroke-width="11" stroke-linecap="round" stroke-dasharray="1100" stroke-dashoffset="1100"/>
              <path class="red-arrow" d="M 1360 390 Q 1275 305 1235 280" fill="none" stroke="{t['red']}" stroke-width="10" stroke-linecap="round" stroke-dasharray="300" stroke-dashoffset="300"/>
              <polygon class="red-arrow-head" points="1220,268 1255,274 1238,302" fill="{t['red']}"/>
            </svg>"""
        elif b.annotation == "arrow_bill":
            ann_svg = f"""
            <svg class="hq-overlay-svg" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice">
              <path class="red-arrow" d="M 1340 280 Q 1250 370 1190 420" fill="none" stroke="{t['red']}" stroke-width="11" stroke-linecap="round" stroke-dasharray="360" stroke-dashoffset="360"/>
              <polygon class="red-arrow-head" points="1172,434 1210,428 1190,398" fill="{t['red']}"/>
            </svg>"""
        elif b.annotation == "numbered_dots":
            ann_svg = f"""
            <svg class="hq-overlay-svg" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice">
              <g class="num-dot dot-1"><circle cx="880" cy="430" r="34" fill="{t['yellow']}" stroke="#111" stroke-width="6"/><text x="880" y="443" text-anchor="middle" fill="#111" font-size="38" font-weight="900">1</text></g>
              <g class="num-dot dot-2"><circle cx="1010" cy="430" r="34" fill="{t['yellow']}" stroke="#111" stroke-width="6"/><text x="1010" y="443" text-anchor="middle" fill="#111" font-size="38" font-weight="900">2</text></g>
              <g class="num-dot dot-3"><circle cx="1140" cy="430" r="34" fill="{t['yellow']}" stroke="#111" stroke-width="6"/><text x="1140" y="443" text-anchor="middle" fill="#111" font-size="38" font-weight="900">3</text></g>
            </svg>"""
        elif b.annotation == "question_marks":
            ann_svg = f"""
            <svg class="hq-overlay-svg" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice">
              <text class="q-mark q-1" x="890" y="460" fill="#FFFFFF" stroke="#111" stroke-width="8" paint-order="stroke" font-size="115" font-weight="900">?</text>
              <text class="q-mark q-2" x="1025" y="425" fill="{t['yellow']}" stroke="#111" stroke-width="8" paint-order="stroke" font-size="135" font-weight="900">?</text>
              <text class="q-mark q-3" x="1175" y="460" fill="#FFFFFF" stroke="#111" stroke-width="8" paint-order="stroke" font-size="115" font-weight="900">?</text>
            </svg>"""
        else:
            ann_svg = f"""
            <svg class="hq-overlay-svg" viewBox="0 0 1920 1080" preserveAspectRatio="xMidYMid slice">
              <path class="spark sp-1" d="M 900 320 L 912 348 L 940 360 L 912 372 L 900 400 L 888 372 L 860 360 L 888 348 Z" fill="{t['yellow']}" stroke="#111" stroke-width="3"/>
              <path class="spark sp-2" d="M 1180 280 L 1189 301 L 1210 310 L 1189 319 L 1180 340 L 1171 319 L 1150 310 L 1171 301 Z" fill="{t['yellow']}" stroke="#111" stroke-width="3"/>
            </svg>"""

        beats_html.append(
            f"""
    <div id="{b.beat_id}" class="clip beat-clip" data-start="{b.start:.3f}" data-duration="{b.duration:.3f}" data-track-index="0">
      <div class="beat-stage">
        <div class="bg-wrap">{bg_html}</div>
      </div>
    </div>
    <div id="{b.beat_id}-overlay" class="clip beat-overlay" data-start="{b.start:.3f}" data-duration="{b.duration:.3f}" data-track-index="2">
      <div class="beat-stage">
        {ann_svg}
        {prop_html}
        <div class="hq-layer">
          {hq_pills_html}
        </div>
        <div class="mascot-wrap pos-{b.mascot_pos}">
          {mascot_html}
        </div>
      </div>
    </div>"""
        )

        beats_meta.append({
            "id": b.beat_id,
            "start": round(b.start, 3),
            "duration": round(b.duration, 3),
            "annotation": b.annotation,
            "hasBill": bool(b.show_bill_prop and bill_src),
            "clipOffset": round(b.clip_offset, 3) if b.clip_rel_path else None,
            "idx": idx,
        })

    # Clipes: filhos DIRETOS da raiz, com timing proprio. <video> aninhado
    # dentro de beat/wrapper nao e registrado pelo HyperFrames: nunca e
    # buscado/decodificado e renderiza PRETO (bug Pedra 01/01/2027).
    videos_html_parts: List[str] = []
    for vi, w in enumerate(clip_windows or []):
        poster = ""
        for b in beats:
            if w["start"] <= b.start + b.duration / 2.0 < w["end"] and b.bg_rel_path:
                poster = f' poster="{b.bg_rel_path}"'
                break
        videos_html_parts.append(
            f'    <video id="clipe-{vi + 1}" class="scene-bg-video" src="{w["rel"]}"{poster} '
            f'muted playsinline preload="auto" data-start="{w["start"]:.3f}" '
            f'data-duration="{w["duracao"]:.3f}" data-media-start="0" '
            f'data-track-index="1" data-volume="0" '
            f'onerror="this.style.display=\'none\'"></video>'
        )

    captions_html_parts: List[str] = []
    captions_meta = []
    for idx, g in enumerate(caption_groups):
        cap_id = f"cap-{idx + 1:04d}"
        word_spans = [f'<span class="cap-word">{html.escape(w["text"])}</span>' for w in g["words"]]
        captions_html_parts.append(f'      <div id="{cap_id}" class="cap-group"><div class="cap-line">{" ".join(word_spans)}</div></div>')
        captions_meta.append({
            "id": cap_id,
            "start": g["start"],
            "end": g["end"],
            "words": [{"start": w["start"], "end": w["end"]} for w in g["words"]],
        })

    mascot_h = "46%" if is_vertical else "66%"
    mascot_left = "-2%" if is_vertical else "4%"
    mascot_bottom = "14%" if is_vertical else "-2%"
    hq1_top = "12%" if is_vertical else "14%"
    hq1_left = "10%" if is_vertical else "37%"
    hq2_top = "22%" if is_vertical else "35%"
    hq2_right = "8%" if is_vertical else "6%"
    prop_right = "6%" if is_vertical else "14%"
    prop_bottom = "32%" if is_vertical else "20%"
    prop_w = "360px" if is_vertical else "330px"
    cap_bottom = "5.5%" if is_vertical else "3.5%"
    cap_size = "62px" if is_vertical else "48px"

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(canal_nome)} — Estilo Animacao 2D</title>
  <script src="{gsap_src}"></script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: {t['bg']};
      font-family: "Inter", "DejaVu Sans", "Liberation Sans", system-ui, sans-serif;
    }}
    #root {{
      position: relative;
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: {t['bg']};
    }}
    .beat-clip {{ position: absolute; inset: 0; z-index: 10; }}
    .beat-overlay {{ position: absolute; inset: 0; z-index: 20; }}
    .scene-bg-video {{ position: absolute; inset: 0; z-index: 15; }}
    .beat-stage {{ position: relative; width: 100%; height: 100%; overflow: hidden; }}
    .bg-wrap {{ position: absolute; inset: 0; z-index: 1; }}
    .scene-bg-img, .scene-bg-video, .bg-svg {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      will-change: transform;
    }}
    .hq-overlay-svg {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      z-index: 12;
      pointer-events: none;
    }}
    .prop-bill {{
      position: absolute;
      right: {prop_right};
      bottom: {prop_bottom};
      width: {prop_w};
      height: auto;
      z-index: 16;
      filter: drop-shadow(0 18px 24px rgba(0,0,0,0.38));
      will-change: transform;
    }}
    .hq-layer {{
      position: absolute;
      inset: 0;
      z-index: 22;
      pointer-events: none;
    }}
    .hq-pill {{
      position: absolute;
      background: {t['hq_bg']};
      color: {t['hq_fg']};
      border: 5px solid {t['hq_border']};
      border-radius: 22px;
      padding: {'14px 28px' if is_vertical else '12px 30px'};
      font-size: {'42px' if is_vertical else '40px'};
      font-weight: 900;
      line-height: 1.1;
      box-shadow: 0 7px 0 {t['hq_border']};
      white-space: nowrap;
    }}
    .hq-pill-1 {{ top: {hq1_top}; left: {hq1_left}; }}
    .hq-pill-2 {{ top: {hq2_top}; right: {hq2_right}; background: {t['yellow']}; }}
    .mascot-wrap {{
      position: absolute;
      bottom: {mascot_bottom};
      left: {mascot_left};
      height: {mascot_h};
      z-index: 28;
      display: flex;
      align-items: flex-end;
      transform-origin: bottom center;
    }}
    .mascot-wrap.pos-left-center {{ left: {'4%' if is_vertical else '11%'}; }}
    .mascot-img, .mascot-fallback {{
      height: 100%;
      width: auto;
      object-fit: contain;
      filter: drop-shadow(0 14px 20px rgba(0,0,0,0.35));
    }}
    .captions-layer {{
      position: absolute;
      left: 6%;
      right: 6%;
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
      font-size: {cap_size};
      font-weight: 900;
      line-height: 1.15;
      color: #FFFFFF;
      text-shadow:
        -4px -4px 0 #111111,
         4px -4px 0 #111111,
        -4px  4px 0 #111111,
         4px  4px 0 #111111,
         0px 8px 18px rgba(0,0,0,0.75);
    }}
    .cap-word {{ display: inline-block; margin: 0 7px; color: #FFFFFF; }}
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

{''.join(beats_html)}
{chr(10).join(videos_html_parts)}

    <div id="captions-host" class="clip captions-layer" data-start="0" data-duration="{total_duration:.3f}" data-track-index="3" data-track-kind="captions">
{''.join(captions_html_parts)}
    </div>

    <audio id="narracao" class="clip" data-start="0" data-duration="{total_duration:.3f}" data-track-index="4" src="assets/narracao.mp3"></audio>
  </div>

  <script>
    const BEATS = {json.dumps(beats_meta, ensure_ascii=False)};
    const CAPTIONS = {json.dumps(captions_meta, ensure_ascii=False)};
    const HI_COLOR = {json.dumps(t['yellow'])};

    const tl = gsap.timeline({{ paused: true }});

    BEATS.forEach((b) => {{
      const s = "#" + b.id;
      const t0 = b.start;
      const dur = b.duration;

      const bgStart = b.idx % 2 === 0 ? 1.0 : 1.045;
      const bgEnd = b.idx % 2 === 0 ? 1.045 : 1.0;
      tl.fromTo(s + " .scene-bg-img, " + s + " .bg-svg", {{ scale: bgStart }}, {{ scale: bgEnd, duration: dur, ease: "none" }}, t0);

      tl.fromTo(s + "-overlay .mascot-wrap", {{ y: 26, scale: 0.94 }}, {{ y: 0, scale: 1.0, duration: 0.28, ease: "back.out(1.8)" }}, t0);
      tl.to(s + "-overlay .mascot-wrap", {{ scaleY: 1.022, y: -4, duration: Math.max(0.4, dur - 0.28), ease: "sine.inOut" }}, t0 + 0.28);

      tl.fromTo(s + "-overlay .hq-pill-1", {{ scale: 0, opacity: 0, rotation: -4 }}, {{ scale: 1, opacity: 1, rotation: -1.5, duration: 0.32, ease: "back.out(2.1)" }}, t0 + 0.14);
      tl.fromTo(s + "-overlay .hq-pill-2", {{ scale: 0, opacity: 0, rotation: 5 }}, {{ scale: 1, opacity: 1, rotation: 2, duration: 0.32, ease: "back.out(2.1)" }}, t0 + Math.min(0.85, dur * 0.35));

      if (b.hasBill) {{
        tl.fromTo(s + "-overlay .prop-bill", {{ y: 120, scale: 0.4, rotation: -18, opacity: 0 }}, {{ y: 0, scale: 1, rotation: -4, opacity: 1, duration: 0.45, ease: "back.out(1.7)" }}, t0 + 0.12);
        tl.to(s + "-overlay .prop-bill", {{ y: -14, rotation: 3, duration: Math.max(0.4, dur - 0.57), ease: "sine.inOut" }}, t0 + 0.57);
      }}

      if (b.annotation === "circle_ac") {{
        tl.to(s + "-overlay .red-circle", {{ strokeDashoffset: 0, duration: 0.65, ease: "power2.out" }}, t0 + 0.2);
        tl.to(s + "-overlay .red-arrow", {{ strokeDashoffset: 0, duration: 0.45, ease: "power2.out" }}, t0 + 0.55);
        tl.fromTo(s + "-overlay .red-arrow-head", {{ opacity: 0, scale: 0.4 }}, {{ opacity: 1, scale: 1, duration: 0.18 }}, t0 + 0.92);
      }} else if (b.annotation === "arrow_bill") {{
        tl.to(s + "-overlay .red-arrow", {{ strokeDashoffset: 0, duration: 0.45, ease: "power2.out" }}, t0 + 0.35);
        tl.fromTo(s + "-overlay .red-arrow-head", {{ opacity: 0, scale: 0.4 }}, {{ opacity: 1, scale: 1, duration: 0.18 }}, t0 + 0.72);
      }} else if (b.annotation === "numbered_dots") {{
        tl.fromTo(s + "-overlay .num-dot", {{ scale: 0, opacity: 0, transformOrigin: "center center" }}, {{ scale: 1, opacity: 1, duration: 0.3, stagger: 0.22, ease: "back.out(2.2)" }}, t0 + 0.18);
      }} else if (b.annotation === "question_marks") {{
        tl.fromTo(s + "-overlay .q-mark", {{ y: 24, opacity: 0, scale: 0.6 }}, {{ y: 0, opacity: 1, scale: 1, duration: 0.32, stagger: 0.16, ease: "back.out(2)" }}, t0 + 0.15);
      }} else {{
        tl.fromTo(s + "-overlay .spark", {{ scale: 0, opacity: 0, transformOrigin: "center center" }}, {{ scale: 1.15, opacity: 1, duration: 0.35, stagger: 0.2, ease: "back.out(2)" }}, t0 + 0.2);
      }}
    }});

    CAPTIONS.forEach((c) => {{
      const el = document.getElementById(c.id);
      if (!el) return;
      tl.set(el, {{ opacity: 1, visibility: "visible" }}, c.start);
      tl.fromTo(el.querySelector(".cap-line"), {{ y: 12, scale: 0.95 }}, {{ y: 0, scale: 1, duration: 0.1, ease: "back.out(1.7)" }}, c.start);
      const wordEls = el.querySelectorAll(".cap-word");
      c.words.forEach((w, idx) => {{
        const wEl = wordEls[idx];
        if (!wEl) return;
        tl.set(wEl, {{ color: HI_COLOR, scale: 1.12 }}, w.start);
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
    parser = argparse.ArgumentParser(description="Motor HyperFrames v3 — Estilo Animacao 2D com Mascote (Patosmo).")
    parser.add_argument("--roteiro", required=True)
    parser.add_argument("--episodio", required=True)
    parser.add_argument("--formato", choices=["16x9", "9x16"], default="16x9")
    parser.add_argument("--voz", default="pt-BR-AntonioNeural")
    parser.add_argument("--velocidade", default="+6%")
    parser.add_argument("--segmentos", default="all")
    parser.add_argument("--tema", choices=list(THEMES.keys()), default="patosmo")
    parser.add_argument("--canal", default="Relatos do Brasil Escondido")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--pausa", type=float, default=0.25)
    parser.add_argument("--beat-segundos", type=float, default=3.8)
    parser.add_argument("--kit-dir", default="pipeline/assets_patosmo")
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

    base_out = Path(args.output_dir) if args.output_dir else Path("pipeline/producao") / args.episodio / f"hyperframes_{args.formato}"
    assets_dir = base_out / "assets"
    tmp_dir = base_out / "_tmp"
    assets_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    imagens_dir = Path("pipeline/producao") / args.episodio / "imagens"
    kit_dirs = [Path(args.kit_dir), Path("pipeline/assets_patosmo"), Path("pipeline/producao") / args.episodio / "kit"]
    kit = copy_patosmo_kit(assets_dir, kit_dirs)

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
            est_dur = max(6.0, min(20.0, len(seg.text.split()) / 2.6))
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

        img_src = find_asset([imagens_dir], f"seg_{seg.index:02d}")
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

    all_beats: List[PatosmoBeat] = []
    prev_pose = ""
    beat_counter = 0
    for seg in segments:
        seg_beats, prev_pose, beat_counter = split_segment_into_beats(
            seg, prev_pose, beat_counter, kit.get("cenario_sala_verao"), target_beat_sec=args.beat_segundos
        )
        all_beats.extend(seg_beats)

    clip_windows = load_clipes(Path("pipeline/producao") / args.episodio, assets_dir, segments, total_duration, partial=seg_filter is not None)
    if clip_windows:
        n_clip_beats = apply_clipes_to_beats(all_beats, clip_windows)
        print(f"Clipes aplicados: {len(clip_windows)} janela(s), {n_clip_beats} beat(s) com <video> de fundo.")

    max_words = 3 if args.formato == "9x16" else 5
    caption_groups = build_caption_groups(segments, max_words=max_words)
    width, height = (1080, 1920) if args.formato == "9x16" else (1920, 1080)

    html_content = build_patosmo_html(
        beats=all_beats,
        caption_groups=caption_groups,
        kit=kit,
        total_duration=total_duration,
        width=width,
        height=height,
        fps=args.fps,
        theme_name=args.tema,
        canal_nome=args.canal,
        use_local_gsap=use_local_gsap,
        clip_windows=clip_windows,
    )
    (base_out / "index.html").write_text(html_content, encoding="utf-8")
    export_srt_and_chapters(segments, caption_groups, base_out, args.episodio)
    shutil.rmtree(tmp_dir, ignore_errors=True)

    print(f"OK v3 (Patosmo Engine): Projeto gerado em {base_out}")
    print(f"Kit encontrado: {list(kit.keys())} | Beats: {len(all_beats)} | Duracao: {total_duration:.2f}s | {width}x{height}@{args.fps}fps")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
