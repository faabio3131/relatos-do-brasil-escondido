#!/usr/bin/env python3
"""
Montador automático de vídeos longos 16:9 (1080p) para o canal Relatos do Brasil Escondido.
Lê um roteiro Markdown (`*-roteiro-final.md`), gera narração pt-BR com Edge TTS por segmento,
aplica efeito Ken Burns suave (1 cena por vez — baixo uso de RAM) com FFmpeg e exporta:
  - <episodio_id>-1080p.mp4
  - <episodio_id>.srt
  - <episodio_id>-capitulos.txt

Uso:
  python3 pipeline/montar_video.py \
    --roteiro 05-calor-brasil-roteiro-final.md \
    --imagens pipeline/producao/05-calor-brasil/imagens \
    --saida pipeline/producao/05-calor-brasil/output \
    --episodio 05-calor-brasil
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import edge_tts


@dataclass
class Segmento:
    numero: int
    titulo: str
    texto: str


def extrair_segmentos(caminho_md: Path) -> list[Segmento]:
    """Extrai os segmentos da seção '## Narração completa' no formato **N. Título**."""
    conteudo = caminho_md.read_text(encoding="utf-8")

    # Isola o bloco entre '## Narração completa' e a próxima seção '## '
    match_secao = re.search(
        r"^##\s+Narra[çc][ãa]o\s+completa\s*$([\s\S]*?)(?=^##\s+|\Z)",
        conteudo,
        flags=re.MULTILINE | re.IGNORECASE,
    )
    bloco = match_secao.group(1) if match_secao else conteudo

    padrao = re.compile(
        r"^\*\*(\d+)\.\s+(.+?)\*\*\s*\n+([\s\S]*?)(?=^\*\*\d+\.\s+|\Z)",
        flags=re.MULTILINE,
    )

    segmentos: list[Segmento] = []
    for m in padrao.finditer(bloco):
        numero = int(m.group(1))
        titulo = m.group(2).strip()
        texto = re.sub(r"\s+", " ", m.group(3)).strip()
        if texto:
            segmentos.append(Segmento(numero=numero, titulo=titulo, texto=texto))

    if not segmentos:
        raise ValueError(
            f"Nenhum segmento encontrado em {caminho_md}. "
            "Verifique se o roteiro contém '## Narração completa' e blocos '**1. Título**'."
        )
    return segmentos


async def gerar_audio_tts(texto: str, destino_mp3: Path, voz: str, rate: str) -> None:
    """Gera áudio MP3 via Edge TTS."""
    comunicador = edge_tts.Communicate(text=texto, voice=voz, rate=rate)
    await comunicador.save(str(destino_mp3))


def medir_duracao_segundos(caminho_media: Path) -> float:
    """Retorna a duração exata de um arquivo de áudio/vídeo em segundos via ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(caminho_media),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def encontrar_imagem(imagens_dir: Path, numero: int) -> Path | None:
    """Procura seg_01.png / seg_01.jpg / seg_01.webp (ou 01.png)."""
    candidatos = [
        f"seg_{numero:02d}.png",
        f"seg_{numero:02d}.jpg",
        f"seg_{numero:02d}.jpeg",
        f"seg_{numero:02d}.webp",
        f"{numero:02d}.png",
        f"{numero:02d}.jpg",
    ]
    for nome in candidatos:
        p = imagens_dir / nome
        if p.is_file():
            return p
    return None


def gerar_imagem_placeholder(destino_png: Path, numero: int, titulo: str) -> None:
    """Gera imagem creme 1920x1080 apenas para teste técnico de pipeline."""
    titulo_limpo = re.sub(r"[^a-zA-Z0-9 áéíóúâêôãõçÁÉÍÓÚÂÊÔÃÕÇ?!.-]", "", titulo)[:48]
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=#F4EFE6:s=1920x1080:d=1",
        "-vf",
        (
            f"drawtext=text='SEG {numero:02d} - {titulo_limpo}':"
            "fontcolor=#2E2A25:fontsize=54:x=(w-text_w)/2:y=(h-text_h)/2"
        ),
        "-frames:v",
        "1",
        str(destino_png),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def renderizar_cena(
    imagem: Path,
    audio_mp3: Path,
    destino_mp4: Path,
    duracao: float,
    indice_paridade: int,
    pausa_final: float = 0.25,
    fps: int = 30,
) -> float:
    """
    Renderiza 1 única cena em 1920x1080 com efeito Ken Burns suave (baixo uso de RAM).
    Alterna zoom-in (cenas ímpares) e zoom-out (cenas pares).
    """
    duracao_total = duracao + pausa_final
    total_frames = max(1, int(round(duracao_total * fps)))

    if indice_paridade % 2 == 1:
        # Zoom-in suave: 1.00 -> 1.07
        zoom_expr = f"1.0+0.07*(on/{total_frames})"
    else:
        # Zoom-out suave: 1.07 -> 1.00
        zoom_expr = f"1.07-0.07*(on/{total_frames})"

    filtro_video = (
        "scale=2560:1440:force_original_aspect_ratio=increase,"
        "crop=2560:1440,"
        f"zoompan=z='{zoom_expr}':d={total_frames}:"
        "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"s=1920x1080:fps={fps},"
        f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.0, duracao_total - 0.25):.3f}:d=0.25,"
        "format=yuv420p"
    )

    filtro_audio = (
        f"apad=pad_dur={pausa_final:.2f},"
        f"atrim=0:{duracao_total:.3f},"
        "loudnorm=I=-14:TP=-1.5:LRA=11"
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-i",
        str(imagem),
        "-i",
        str(audio_mp3),
        "-vf",
        filtro_video,
        "-af",
        filtro_audio,
        "-t",
        f"{duracao_total:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-r",
        str(fps),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        str(destino_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return medir_duracao_segundos(destino_mp4)


def formatar_tempo_srt(segundos: float) -> str:
    ms = int(round(segundos * 1000))
    horas = ms // 3_600_000
    ms %= 3_600_000
    minutos = ms // 60_000
    ms %= 60_000
    segs = ms // 1000
    ms %= 1000
    return f"{horas:02d}:{minutos:02d}:{segs:02d},{ms:03d}"


def formatar_tempo_capitulo(segundos: float) -> str:
    total = int(segundos)
    minutos = total // 60
    segs = total % 60
    return f"{minutos:02d}:{segs:02d}"


def quebrar_legendas_segmento(
    texto: str, inicio: float, duracao: float, max_chars: int = 84
) -> list[tuple[float, float, str]]:
    """Divide a narração de um segmento em blocos legíveis de legenda proporcionais ao texto."""
    palavras = texto.split()
    linhas: list[str] = []
    atual: list[str] = []
    for p in palavras:
        if atual and len(" ".join(atual + [p])) > max_chars:
            linhas.append(" ".join(atual))
            atual = [p]
        else:
            atual.append(p)
    if atual:
        linhas.append(" ".join(atual))

    total_chars = max(1, sum(len(l) for l in linhas))
    blocos: list[tuple[float, float, str]] = []
    cursor = inicio
    for linha in linhas:
        fatia = duracao * (len(linha) / total_chars)
        blocos.append((cursor, cursor + fatia, linha))
        cursor += fatia
    return blocos


def concatenar_cenas(lista_mp4s: list[Path], destino_final: Path, temp_dir: Path) -> None:
    """Concatena todos os clipes sem re-encodar (rápido e com uso mínimo de RAM)."""
    arquivo_lista = temp_dir / "concat_list.txt"
    linhas = [f"file '{p.resolve().as_posix()}'" for p in lista_mp4s]
    arquivo_lista.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(arquivo_lista),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(destino_final),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


async def executar_pipeline(args: argparse.Namespace) -> None:
    roteiro = Path(args.roteiro)
    imagens_dir = Path(args.imagens)
    saida_dir = Path(args.saida)
    saida_dir.mkdir(parents=True, exist_ok=True)

    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise RuntimeError("FFmpeg/FFprobe não encontrados no PATH.")

    segmentos = extrair_segmentos(roteiro)
    if args.limite_cenas and args.limite_cenas > 0:
        segmentos = segmentos[: args.limite_cenas]

    print(f"[INFO] {len(segmentos)} segmentos carregados de {roteiro.name}")

    with tempfile.TemporaryDirectory(prefix="relatos_render_") as tmp:
        temp_dir = Path(tmp)
        clipes_renderizados: list[Path] = []
        blocos_srt: list[tuple[float, float, str]] = []
        capitulos: list[str] = []
        tempo_acumulado = 0.0

        for seg in segmentos:
            print(f"[SEG {seg.numero:02d}/{len(segmentos):02d}] {seg.titulo}")

            img = encontrar_imagem(imagens_dir, seg.numero)
            if img is None:
                if args.allow_placeholders:
                    img = temp_dir / f"placeholder_{seg.numero:02d}.png"
                    gerar_imagem_placeholder(img, seg.numero, seg.titulo)
                    print(f"  -> Placeholder criado para seg_{seg.numero:02d}")
                else:
                    raise FileNotFoundError(
                        f"Imagem seg_{seg.numero:02d}.png/.jpg não encontrada em {imagens_dir}. "
                        "Use --allow-placeholders apenas para teste técnico."
                    )

            audio_mp3 = temp_dir / f"seg_{seg.numero:02d}.mp3"
            await gerar_audio_tts(seg.texto, audio_mp3, args.voz, args.velocidade)
            dur_audio = medir_duracao_segundos(audio_mp3)

            clipe_mp4 = temp_dir / f"seg_{seg.numero:02d}.mp4"
            dur_clipe = renderizar_cena(
                imagem=img,
                audio_mp3=audio_mp3,
                destino_mp4=clipe_mp4,
                duracao=dur_audio,
                indice_paridade=seg.numero,
            )

            capitulos.append(f"{formatar_tempo_capitulo(tempo_acumulado)} {seg.titulo}")
            blocos_srt.extend(
                quebrar_legendas_segmento(seg.texto, tempo_acumulado, dur_audio)
            )
            tempo_acumulado += dur_clipe
            clipes_renderizados.append(clipe_mp4)

        video_final = saida_dir / f"{args.episodio}-1080p.mp4"
        print(f"[INFO] Concatenando {len(clipes_renderizados)} cenas -> {video_final}")
        concatenar_cenas(clipes_renderizados, video_final, temp_dir)

        # Salva legendas .srt
        srt_path = saida_dir / f"{args.episodio}.srt"
        srt_linhas: list[str] = []
        for idx, (ini, fim, txt) in enumerate(blocos_srt, start=1):
            srt_linhas.append(
                f"{idx}\n{formatar_tempo_srt(ini)} --> {formatar_tempo_srt(fim)}\n{txt}\n"
            )
        srt_path.write_text("\n".join(srt_linhas), encoding="utf-8")

        # Salva capítulos YouTube
        cap_path = saida_dir / f"{args.episodio}-capitulos.txt"
        cap_path.write_text("\n".join(capitulos) + "\n", encoding="utf-8")

        print(f"[OK] Vídeo pronto: {video_final} ({tempo_acumulado/60:.1f} min)")
        print(f"[OK] Legendas: {srt_path}")
        print(f"[OK] Capítulos: {cap_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Montador 1080p Relatos do Brasil Escondido")
    parser.add_argument("--roteiro", required=True, help="Caminho para o arquivo *-roteiro-final.md")
    parser.add_argument("--imagens", required=True, help="Pasta com seg_01.png ... seg_NN.png")
    parser.add_argument("--saida", required=True, help="Pasta de saída para MP4, SRT e capítulos")
    parser.add_argument("--episodio", required=True, help="ID do episódio (ex.: 05-calor-brasil)")
    parser.add_argument(
        "--voz",
        default="pt-BR-AntonioNeural",
        help="Voz Edge TTS (padrão: pt-BR-AntonioNeural)",
    )
    parser.add_argument(
        "--velocidade",
        default="+4%",
        help="Velocidade da narração Edge TTS (padrão: +4%)",
    )
    parser.add_argument(
        "--allow-placeholders",
        action="store_true",
        help="Permite gerar imagens placeholder se faltarem arquivos (apenas para teste)",
    )
    parser.add_argument(
        "--limite-cenas",
        type=int,
        default=0,
        help="Limita a quantidade de cenas (0 = todas; útil para teste rápido)",
    )
    args = parser.parse_args()
    asyncio.run(executar_pipeline(args))


if __name__ == "__main__":
    main()
