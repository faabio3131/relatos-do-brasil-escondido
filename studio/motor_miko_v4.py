#!/usr/bin/env python3
"""
Motor Miko V4 — Studio 2D Híbrido de Alta Retenção (Custo R$ 0)
Canais suportados: @DilemaReal2D, @KetVersoOficial, @RelatosDoBrasilEscondido

Arquitetura:
- Narração neural gratuita via Edge TTS com WordBoundary timestamps (_words.json)
- Geração automática de capitulos_youtube.txt (começando em 00:00) e legendas.srt
- Mixagem automática de voz + trilha de suspense suave + SFX cravados nos cortes
- Render 1080p via HTML5 + SVG + Chromium CDP + FFmpeg (parallax, partículas,
  personagem transparente com respiração, overlays SVG animados e cortes rápidos)
- Suporte híbrido a clipes MP4 reais (abertura/clímax) e modo --preview-35s
"""

import argparse
import asyncio
import base64
import json
import math
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np

try:
    import websockets
except ImportError:
    websockets = None


def find_chromium_binary() -> str:
    candidates = [
        os.environ.get("CHROMIUM_BIN", ""),
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
        shutil.which("google-chrome") or "",
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            return cand
    raise FileNotFoundError(
        "Chromium/Chrome não encontrado. Instale chromium ou defina CHROMIUM_BIN."
    )


def format_mmss(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    m, s = divmod(total, 60)
    return f"{m:02d}:{s:02d}"


def format_srt_time(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms_part = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms_part:03d}"


def run_cmd(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def get_audio_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


async def generate_edge_tts_chapter(
    text: str, voice: str, rate: str, mp3_path: Path, words_path: Path
) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    words = []
    with open(mp3_path, "wb") as f_audio:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f_audio.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append(
                    {
                        "text": chunk["text"],
                        "start": chunk["offset"] / 10_000_000.0,
                        "duration": chunk["duration"] / 10_000_000.0,
                    }
                )
    words_path.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")


def prepare_audio_and_timings(
    spec: dict,
    work_dir: Path,
    audio_override_dir: Path | None,
    preview_limit: float | None,
) -> tuple[list[dict], Path, float]:
    """Gera ou reutiliza áudios por capítulo, concatena e calcula timestamps exatos."""
    audio_dir = work_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    perfil = spec.get("perfil_estudio", {})
    voice = perfil.get("tts_voice", "pt-BR-FabioNeural")
    legenda_inicio = float(perfil.get("legenda_inicio_segundos", 32.0))

    chapters_out = []
    wav_list = []
    cursor = 0.0

    for idx, cap in enumerate(spec.get("capitulos", []), start=1):
        cap_num = int(cap.get("capitulo", idx))
        wav_path = audio_dir / f"cap_{cap_num:02d}.wav"
        mp3_path = audio_dir / f"cap_{cap_num:02d}.mp3"
        words_path = audio_dir / f"cap_{cap_num:02d}_words.json"

        reused = False
        if audio_override_dir:
            for ext in (".wav", ".mp3"):
                cand = audio_override_dir / f"cap_{cap_num:02d}{ext}"
                if cand.is_file():
                    run_cmd(
                        [
                            "ffmpeg",
                            "-y",
                            "-i",
                            str(cand),
                            "-ar",
                            "48000",
                            "-ac",
                            "1",
                            str(wav_path),
                        ]
                    )
                    reused = True
                    break

        if not reused:
            rate = cap.get("tts_rate", "+4%")
            asyncio.run(
                generate_edge_tts_chapter(
                    cap.get("narracao", "").strip(), voice, rate, mp3_path, words_path
                )
            )
            run_cmd(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(mp3_path),
                    "-ar",
                    "48000",
                    "-ac",
                    "1",
                    str(wav_path),
                ]
            )

        dur = get_audio_duration(wav_path)
        words = []
        if words_path.is_file():
            raw_words = json.loads(words_path.read_text(encoding="utf-8"))
            for w in raw_words:
                words.append(
                    {
                        "text": w["text"],
                        "start": cursor + w["start"],
                        "end": cursor + w["start"] + max(0.08, w["duration"]),
                    }
                )

        cap_info = {
            **cap,
            "capitulo": cap_num,
            "start_sec": cursor,
            "end_sec": cursor + dur,
            "duration_sec": dur,
            "legenda_ativa": bool(cap.get("legenda_ativa", cursor >= legenda_inicio)),
            "words": words,
        }
        chapters_out.append(cap_info)
        wav_list.append(wav_path)
        cursor += dur

        if preview_limit and cursor >= preview_limit:
            break

    concat_txt = audio_dir / "concat.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in wav_list) + "\n", encoding="utf-8"
    )
    narr_full = audio_dir / "narracao_completa.wav"
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_txt),
            "-ar",
            "48000",
            "-ac",
            "1",
            str(narr_full),
        ]
    )

    total_dur = min(cursor, preview_limit) if preview_limit else cursor
    return chapters_out, narr_full, total_dur


def export_chapters_and_srt(
    chapters: list[dict], out_dir: Path, legenda_inicio: float
) -> tuple[Path, Path]:
    """Salva capitulos_youtube.txt (00:00...) e legendas.srt sincronizadas."""
    cap_lines = [f"{format_mmss(c['start_sec'])} {c['titulo']}" for c in chapters]
    cap_path = out_dir / "capitulos_youtube.txt"
    cap_path.write_text("\n".join(cap_lines) + "\n", encoding="utf-8")

    srt_blocks = []
    srt_idx = 1
    for c in chapters:
        if c["end_sec"] <= legenda_inicio:
            continue
        words = [w for w in c.get("words", []) if w["start"] >= legenda_inicio]
        if words:
            chunk = []
            for w in words:
                chunk.append(w)
                if len(chunk) >= 6 or w["text"].endswith((".", "!", "?", ":")):
                    t0 = chunk[0]["start"]
                    t1 = max(t0 + 0.35, chunk[-1]["end"])
                    text = " ".join(x["text"] for x in chunk)
                    srt_blocks.append(
                        f"{srt_idx}\n{format_srt_time(t0)} --> {format_srt_time(t1)}\n{text}\n"
                    )
                    srt_idx += 1
                    chunk = []
            if chunk:
                t0 = chunk[0]["start"]
                t1 = max(t0 + 0.35, chunk[-1]["end"])
                text = " ".join(x["text"] for x in chunk)
                srt_blocks.append(
                    f"{srt_idx}\n{format_srt_time(t0)} --> {format_srt_time(t1)}\n{text}\n"
                )
                srt_idx += 1
        else:
            t0 = max(c["start_sec"], legenda_inicio)
            t1 = c["end_sec"]
            if t1 > t0 + 0.2:
                srt_blocks.append(
                    f"{srt_idx}\n{format_srt_time(t0)} --> {format_srt_time(t1)}\n{c.get('narracao', '').strip()}\n"
                )
                srt_idx += 1

    srt_path = out_dir / "legendas.srt"
    srt_path.write_text("\n".join(srt_blocks), encoding="utf-8")
    return cap_path, srt_path


def synth_sfx_and_mix(
    narr_wav: Path, chapters: list[dict], duration: float, out_wav: Path
) -> None:
    """Mixa narração + cama sonora suave com ducking + SFX cravados nos cortes."""
    with wave.open(str(narr_wav), "rb") as w:
        sr = w.getframerate()
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0

    total_samples = max(1, int(sr * duration))
    mix = np.zeros(total_samples, dtype=np.float32)
    n_copy = min(len(raw), total_samples)
    mix[:n_copy] += raw[:n_copy] * 0.94

    rng = np.random.default_rng(2027)
    t_all = np.linspace(0.0, duration, total_samples, endpoint=False)
    drone = (
        np.sin(2 * np.pi * 55.0 * t_all) * 0.018
        + np.sin(2 * np.pi * 82.4 * t_all) * 0.012
        + np.sin(2 * np.pi * 110.0 * t_all) * (0.007 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.22 * t_all)))
    )
    fade = np.ones(total_samples, dtype=np.float32)
    fi = min(total_samples // 4, int(sr * 1.0))
    if fi > 0:
        fade[:fi] = np.linspace(0.0, 1.0, fi)
        fade[-fi:] = np.linspace(1.0, 0.0, fi)
    mix += drone * fade

    def add_whoosh(t0: float, dur: float = 0.20, amp: float = 0.13) -> None:
        i0 = int(t0 * sr)
        n_s = int(dur * sr)
        if i0 < 0 or i0 + n_s > total_samples:
            return
        t = np.linspace(0.0, dur, n_s, endpoint=False)
        noise = np.convolve(rng.normal(0, 1, n_s), np.ones(14) / 14.0, mode="same")
        env = np.sin(np.pi * t / dur) ** 1.5
        sweep = np.sin(2 * np.pi * (170 + 480 * (t / dur)) * t) * 0.20
        mix[i0 : i0 + n_s] += (noise * 0.78 + sweep) * env * amp

    def add_ping(t0: float, freq: float = 1120.0, amp: float = 0.13) -> None:
        i0 = int(t0 * sr)
        dur = 0.28
        n_s = int(dur * sr)
        if i0 < 0 or i0 + n_s > total_samples:
            return
        t = np.linspace(0.0, dur, n_s, endpoint=False)
        sig = np.sin(2 * np.pi * freq * t) * np.exp(-t * 11.0)
        mix[i0 : i0 + n_s] += sig * amp

    def add_impact(t0: float, amp: float = 0.28) -> None:
        i0 = int(t0 * sr)
        dur = 0.42
        n_s = int(dur * sr)
        if i0 < 0 or i0 + n_s > total_samples:
            return
        t = np.linspace(0.0, dur, n_s, endpoint=False)
        thud = np.sin(2 * np.pi * (130 * np.exp(-t * 13.0)) * t) * np.exp(-t * 14.0)
        mix[i0 : i0 + n_s] += thud * amp

    for c in chapters:
        t0 = c["start_sec"]
        if t0 > 0.2:
            add_whoosh(max(0.0, t0 - 0.08))
        sfx = c.get("sfx", "")
        if sfx == "impact":
            add_impact(t0 + 0.15)
        elif sfx == "ping":
            add_ping(t0 + 0.15)
        elif c["start_sec"] < 32.0:
            # Cortes rápidos da abertura com pings sutis a cada 3s
            t_mark = t0 + 3.0
            while t_mark < min(c["end_sec"], 32.0):
                add_whoosh(t_mark - 0.06, dur=0.16, amp=0.09)
                t_mark += 3.0

    peak = float(np.max(np.abs(mix))) if len(mix) else 1.0
    if peak > 0.95:
        mix = mix / peak * 0.95
    pcm = (mix * 32767.0).astype(np.int16)
    with wave.open(str(out_wav), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(sr)
        out.writeframes(pcm.tobytes())


def resolve_asset_uri(assets_dir: Path, rel_name: str | None) -> str:
    if not rel_name:
        return ""
    direct = assets_dir / rel_name
    if direct.is_file():
        return f"file://{direct.resolve()}"
    base = Path(rel_name).name
    for match in assets_dir.rglob(base):
        if match.is_file():
            return f"file://{match.resolve()}"
    return ""


def build_stage_html(
    chapters: list[dict],
    assets_dir: Path,
    profile: dict,
    legenda_inicio: float,
    burn_subtitles: bool,
    html_path: Path,
) -> None:
    """Gera o palco HTML5/SVG 1920x1080 com window.renderFrame(t)."""
    accent = profile.get("accent_color", "#f59e0b")
    bg_fallback = profile.get("bg_color", "#0b1120")

    timeline = []
    for c in chapters:
        timeline.append(
            {
                "capitulo": c["capitulo"],
                "start": round(c["start_sec"], 4),
                "end": round(c["end_sec"], 4),
                "bg": resolve_asset_uri(assets_dir, c.get("asset_fundo")),
                "sprite": resolve_asset_uri(assets_dir, c.get("ket_ou_protagonista_sprite")),
                "overlay": c.get("overlay_svg", ""),
                "overlay_value": c.get("overlay_value", ""),
                "legenda_ativa": bool(c.get("legenda_ativa", False)),
                "words": c.get("words", []),
            }
        )

    payload_json = json.dumps(
        {
            "timeline": timeline,
            "accent": accent,
            "bg_fallback": bg_fallback,
            "legenda_inicio": legenda_inicio,
            "burn_subtitles": burn_subtitles,
        },
        ensure_ascii=False,
    )

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1920px; height: 1080px; overflow: hidden; background: {bg_fallback}; font-family: 'Segoe UI', Arial, sans-serif; }}
  #stage {{ position: relative; width: 1920px; height: 1080px; overflow: hidden; background: {bg_fallback}; }}
  #bg-layer {{ position: absolute; inset: -60px; background-size: cover; background-position: center; will-change: transform, filter; }}
  #vignette {{ position: absolute; inset: 0; background: radial-gradient(circle at center, rgba(0,0,0,0.06) 45%, rgba(0,0,0,0.68) 100%); pointer-events: none; }}
  #particles {{ position: absolute; inset: 0; pointer-events: none; }}
  #sprite {{ position: absolute; bottom: -16px; right: 70px; height: 780px; max-width: 780px; object-fit: contain; filter: drop-shadow(0 18px 28px rgba(0,0,0,0.55)); display: none; transform-origin: bottom center; }}
  #hud {{ position: absolute; top: 54px; left: 64px; display: none; align-items: center; gap: 16px; padding: 18px 30px; border-radius: 18px; background: rgba(9, 14, 26, 0.84); border: 2px solid {accent}; box-shadow: 0 12px 32px rgba(0,0,0,0.45); }}
  #hud-dot {{ width: 16px; height: 16px; border-radius: 50%; background: {accent}; }}
  #hud-val {{ font-size: 46px; font-weight: 800; color: #ffffff; letter-spacing: 1px; font-variant-numeric: tabular-nums; }}
  #subtitle-bar {{ position: absolute; left: 160px; right: 160px; bottom: 56px; text-align: center; display: none; }}
  #subtitle-pill {{ display: inline-block; padding: 14px 28px; border-radius: 14px; background: rgba(8, 12, 22, 0.82); color: #fff; font-size: 42px; font-weight: 800; line-height: 1.2; text-shadow: 0 3px 10px rgba(0,0,0,0.7); border-bottom: 4px solid {accent}; }}
</style>
</head>
<body>
<div id="stage">
  <div id="bg-layer"></div>
  <svg id="particles" viewBox="0 0 1920 1080" width="1920" height="1080"></svg>
  <div id="vignette"></div>
  <img id="sprite" alt="" />
  <div id="hud"><div id="hud-dot"></div><div id="hud-val"></div></div>
  <div id="subtitle-bar"><span id="subtitle-pill"></span></div>
</div>
<script>
const CFG = {payload_json};
const bgEl = document.getElementById('bg-layer');
const spriteEl = document.getElementById('sprite');
const hudEl = document.getElementById('hud');
const hudVal = document.getElementById('hud-val');
const hudDot = document.getElementById('hud-dot');
const subBar = document.getElementById('subtitle-bar');
const subPill = document.getElementById('subtitle-pill');
const particlesSvg = document.getElementById('particles');

// Partículas determinísticas para profundidade atmosférica
const DOTS = Array.from({{length: 26}}, (_, i) => ({{
  x: (i * 197 + 83) % 1920,
  y: (i * 131 + 41) % 1080,
  r: 2.2 + (i % 4) * 1.4,
  vx: ((i % 5) - 2) * 8,
  vy: -12 - (i % 4) * 7,
  op: 0.16 + (i % 3) * 0.08
}}));
DOTS.forEach((d, idx) => {{
  const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  c.setAttribute('id', 'p_' + idx);
  c.setAttribute('r', d.r);
  c.setAttribute('fill', CFG.accent);
  c.setAttribute('opacity', d.op);
  particlesSvg.appendChild(c);
}});

window.preloadAssets = () => {{
  const urls = new Set();
  CFG.timeline.forEach(s => {{ if (s.bg) urls.add(s.bg); if (s.sprite) urls.add(s.sprite); }});
  const list = Array.from(urls);
  if (!list.length) return Promise.resolve(true);
  return new Promise(resolve => {{
    let left = list.length;
    list.forEach(u => {{
      const img = new Image();
      img.onload = img.onerror = () => {{ if (--left === 0) resolve(true); }};
      img.src = u;
    }});
  }});
}};

let lastBg = '';
let lastSprite = '';

window.renderFrame = (t) => {{
  const seg = CFG.timeline.find(s => t >= s.start && t < s.end) || CFG.timeline[CFG.timeline.length - 1];
  const localT = Math.max(0, t - seg.start);
  const segDur = Math.max(0.1, seg.end - seg.start);
  const p = Math.min(1, localT / segDur);

  // Cortes rápidos de enquadramento (2.5s nos primeiros 32s; 5s no corpo)
  const beatDur = t < 32.0 ? 2.6 : 5.0;
  const beatIdx = Math.floor(localT / beatDur);
  const beatP = (localT % beatDur) / beatDur;
  const zooms = [
    [1.04, 1.12, -16, 12],
    [1.13, 1.05, 18, -10],
    [1.06, 1.15, -10, -14],
    [1.11, 1.04, 14, 14]
  ];
  const z = zooms[(seg.capitulo + beatIdx) % zooms.length];
  const scale = z[0] + (z[1] - z[0]) * beatP;
  const tx = z[2] * (beatP - 0.5) * 2;
  const ty = z[3] * (beatP - 0.5) * 2;

  if (seg.bg !== lastBg) {{
    bgEl.style.backgroundImage = seg.bg ? `url("${{seg.bg}}")` : 'none';
    lastBg = seg.bg;
  }}
  bgEl.style.transform = `translate3d(${{tx.toFixed(1)}}px, ${{ty.toFixed(1)}}px, 0) scale(${{scale.toFixed(4)}})`;

  // Partículas
  DOTS.forEach((d, idx) => {{
    const cx = ((d.x + d.vx * t) % 1920 + 1920) % 1920;
    const cy = ((d.y + d.vy * t) % 1080 + 1080) % 1080;
    const el = document.getElementById('p_' + idx);
    el.setAttribute('cx', cx.toFixed(1));
    el.setAttribute('cy', cy.toFixed(1));
  }});

  // Sprite transparente com respiração + entrada suave
  if (seg.sprite) {{
    if (seg.sprite !== lastSprite) {{
      spriteEl.src = seg.sprite;
      lastSprite = seg.sprite;
    }}
    spriteEl.style.display = 'block';
    const enter = Math.min(1, localT / 0.35);
    const ease = 1 - Math.pow(1 - enter, 3);
    const breath = Math.sin(t * 2.8) * 5.0;
    const slideX = (1 - ease) * 90;
    spriteEl.style.transform = `translate3d(${{slideX.toFixed(1)}}px, ${{breath.toFixed(1)}}px, 0) scale(${{(0.97 + 0.03 * ease).toFixed(4)}})`;
  }} else {{
    spriteEl.style.display = 'none';
  }}

  // Overlay SVG/HUD universal (apenas números/símbolos)
  if (seg.overlay_value) {{
    hudEl.style.display = 'flex';
    hudVal.textContent = seg.overlay_value;
    hudDot.style.opacity = (0.45 + 0.55 * Math.abs(Math.sin(t * 4.5))).toFixed(2);
  }} else {{
    hudEl.style.display = 'none';
  }}

  // Legendas queimadas (sempre desligadas antes de legenda_inicio)
  if (CFG.burn_subtitles && t >= CFG.legenda_inicio && seg.legenda_ativa && seg.words && seg.words.length) {{
    const activeIdx = seg.words.findIndex(w => t >= w.start && t <= w.end + 0.15);
    if (activeIdx >= 0) {{
      const winStart = Math.floor(activeIdx / 5) * 5;
      const chunk = seg.words.slice(winStart, winStart + 5).map(w => w.text).join(' ');
      subPill.textContent = chunk;
      subBar.style.display = 'block';
    }} else {{
      subBar.style.display = 'none';
    }}
  }} else {{
    subBar.style.display = 'none';
  }}
}};
</script>
</body>
</html>
"""
    html_path.write_text(html, encoding="utf-8")


async def capture_frames_cdp(
    html_path: Path, frames_dir: Path, fps: int, duration: float
) -> None:
    if websockets is None:
        raise RuntimeError("Biblioteca 'websockets' não instalada. Rode: pip install websockets")

    chromium = find_chromium_binary()
    frames_dir.mkdir(parents=True, exist_ok=True)
    total_frames = max(1, int(math.ceil(fps * duration)))
    port = 9244

    proc = subprocess.Popen(
        [
            chromium,
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--hide-scrollbars",
            f"--remote-debugging-port={port}",
            "--window-size=1920,1080",
            f"file://{html_path.resolve()}",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        ws_url = None
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=1) as r:
                    for tab in json.loads(r.read().decode()):
                        if tab.get("type") == "page" and tab.get("webSocketDebuggerUrl"):
                            ws_url = tab["webSocketDebuggerUrl"]
                            break
                if ws_url:
                    break
            except Exception:
                time.sleep(0.15)
        if not ws_url:
            raise RuntimeError("Falha ao conectar ao Chromium CDP.")

        async with websockets.connect(ws_url, max_size=30 * 1024 * 1024) as ws:
            msg_id = 0

            async def cdp(method: str, params: dict | None = None) -> dict:
                nonlocal msg_id
                msg_id += 1
                await ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
                while True:
                    data = json.loads(await ws.recv())
                    if data.get("id") == msg_id:
                        return data.get("result", {})

            await cdp(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1920, "height": 1080, "deviceScaleFactor": 1, "mobile": False},
            )
            await cdp("Runtime.evaluate", {"expression": "window.preloadAssets()", "awaitPromise": True})

            for f in range(total_frames):
                t = f / float(fps)
                await cdp("Runtime.evaluate", {"expression": f"window.renderFrame({t:.5f})"})
                res = await cdp("Page.captureScreenshot", {"format": "jpeg", "quality": 88})
                (frames_dir / f"frame_{f:05d}.jpg").write_bytes(base64.b64decode(res["data"]))
                if f % (fps * 5) == 0:
                    print(f"[Motor Miko V4] Frame {f}/{total_frames} (t={t:.2f}s)")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except Exception:
            proc.kill()



def resolve_clip_path(assets_dir: Path, rel_name: str | None) -> Path | None:
    if not rel_name:
        return None
    direct = assets_dir / rel_name
    if direct.is_file():
        return direct.resolve()
    base = Path(rel_name).name
    for match in assets_dir.rglob(base):
        if match.is_file():
            return match.resolve()
    return None


def stitch_veo_clips(base_mp4: Path, mixed_wav: Path, chapters: list[dict], assets_dir: Path, fps: int, out_mp4: Path) -> None:
    """Costura clipes Veo MP4 reais sobre os capítulos que possuem clip_mp4 presente."""
    active_clips = []
    for c in chapters:
        cp = resolve_clip_path(assets_dir, c.get("clip_mp4"))
        if cp:
            active_clips.append((cp, float(c["start_sec"]), float(c["end_sec"])))

    if not active_clips:
        if base_mp4 != out_mp4:
            shutil.move(str(base_mp4), str(out_mp4))
        return

    cmd = ["ffmpeg", "-y", "-i", str(base_mp4), "-i", str(mixed_wav)]
    filter_parts = []
    prev_label = "[0:v]"
    for idx, (clip_path, t0, t1) in enumerate(active_clips, start=2):
        cmd.extend(["-stream_loop", "-1", "-i", str(clip_path)])
        scaled = f"[vclip{idx}]"
        out_label = f"[vout{idx}]"
        filter_parts.append(
            f"[{idx}:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps={fps},setpts=PTS-STARTPTS+{t0:.3f}/TB{scaled}"
        )
        filter_parts.append(
            f"{prev_label}{scaled}overlay=0:0:shortest=0:enable='between(t,{t0:.3f},{t1:.3f})'{out_label}"
        )
        prev_label = out_label

    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", prev_label,
        "-map", "1:a",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "19",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ])
    run_cmd(cmd)


def main() -> None:
    parser = argparse.ArgumentParser(description="Motor Miko V4 — Render 2D Híbrido 1080p (R$ 0)")
    parser.add_argument("--json", required=True, help="Caminho do arquivo epXX_producao.json")
    parser.add_argument("--assets-dir", required=True, help="Pasta com cenas 16:9 e sprites RGBA")
    parser.add_argument("--out-dir", default="output_miko_v4", help="Pasta de saída")
    parser.add_argument("--audio-dir", default="", help="Pasta opcional com cap_01.wav.. pré-gerados")
    parser.add_argument("--profile", default="studio/channel_profile.json", help="Perfil visual do canal")
    parser.add_argument("--fps", type=int, default=24, help="FPS do vídeo (padrão 24)")
    parser.add_argument("--preview-35s", action="store_true", help="Renderiza só a abertura de 35s para QA")
    parser.add_argument(
        "--sem-legenda-queimada",
        action="store_true",
        help="Mantém vídeo limpo sem legenda queimada (padrão global; gera .srt externo)",
    )
    args = parser.parse_args()

    spec_path = Path(args.json).resolve()
    assets_dir = Path(args.assets_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    work_dir = out_dir / "_work"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    profile = {}
    if Path(args.profile).is_file():
        profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))

    preview_limit = 36.0 if args.preview_35s else None
    audio_override = Path(args.audio_dir).resolve() if args.audio_dir else None

    chapters, narr_full, total_dur = prepare_audio_and_timings(
        spec, work_dir, audio_override, preview_limit
    )
    legenda_inicio = float(spec.get("perfil_estudio", {}).get("legenda_inicio_segundos", 32.0))
    cap_path, srt_path = export_chapters_and_srt(chapters, out_dir, legenda_inicio)

    mixed_wav = work_dir / "audio_mixado.wav"
    synth_sfx_and_mix(narr_full, chapters, total_dur, mixed_wav)

    html_path = work_dir / "stage_miko_v4.html"
    build_stage_html(
        chapters,
        assets_dir,
        profile,
        legenda_inicio,
        burn_subtitles=not args.sem_legenda_queimada,
        html_path=html_path,
    )

    frames_dir = work_dir / "frames"
    asyncio.run(capture_frames_cdp(html_path, frames_dir, args.fps, total_dur))

    suffix = "_preview35s" if args.preview_35s else "_1080p"
    base_mp4 = work_dir / f"{spec_path.stem}{suffix}_2d_base.mp4"
    out_mp4 = out_dir / f"{spec_path.stem}{suffix}.mp4"
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-framerate",
            str(args.fps),
            "-i",
            str(frames_dir / "frame_%05d.jpg"),
            "-i",
            str(mixed_wav),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "medium",
            "-crf",
            "19",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(base_mp4),
        ]
    )
    stitch_veo_clips(base_mp4, mixed_wav, chapters, assets_dir, args.fps, out_mp4)
    print(f"[OK] Vídeo: {out_mp4}")
    print(f"[OK] Capítulos: {cap_path}")
    print(f"[OK] Legendas: {srt_path}")


if __name__ == "__main__":
    main()
