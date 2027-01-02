#!/usr/bin/env python3
"""
Gerador automático de cortes verticais 9:16 (1080x1920) para YouTube Shorts, Reels e TikTok.
Reaproveita o mesmo roteiro (`*-roteiro-final.md`) e as ilustrações em aquarela (`seg_01..seg_NN`)
do vídeo longo, montando cada corte com:
  - Imagem cheia na vertical 1080x1920 (crop/preenchimento, Ken Burns suave), sem fundo creme
  - Faixa preta superior com gancho/título em branco grande (padrão das capas)
  - Faixa vermelha inferior com segundo gancho quando o spec traz 'TITULO//SEGUNDO GANCHO'
  - Legendas sincronizadas menores no terço inferior, sobre faixa translúcida,
    sem cobrir o centro da imagem e acima da UI de Shorts/Reels/TikTok
  - Rodapé discreto do canal na zona segura (quando não há segundo gancho)

Uso:
  python3 pipeline/cortar_shorts.py \
    --roteiro 05-calor-brasil-roteiro-final.md \
    --imagens pipeline/producao/05-calor-brasil/imagens \
    --saida pipeline/producao/05-calor-brasil/shorts \
    --episodio 05-calor-brasil \
    --cortes "1,3|NÃO ABRA A JANELA ÀS 14H;12|TOALHA MOLHADA VIRA SAUNA?;17,18|62,3°C DE SENSAÇÃO NO RIO;21,22,23|44,8°C: RECORDE NO BRASIL"
"""

from __future__ import annotations

import argparse
import asyncio
import re
import shutil
import subprocess
import tempfile
import textwrap
from dataclasses import dataclass
from pathlib import Path

import edge_tts


@dataclass
class Segmento:
    numero: int
    titulo: str
    texto: str


@dataclass
class DefinicaoCorte:
    indice: int
    segmentos: list[int]
    titulo_topo: str
    slug: str
    titulo_base: str = ""


def extrair_segmentos(caminho_md: Path) -> dict[int, Segmento]:
    """Extrai todos os segmentos de '## Narração completa' indexados por número."""
    conteudo = caminho_md.read_text(encoding="utf-8")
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
    mapa: dict[int, Segmento] = {}
    for m in padrao.finditer(bloco):
        num = int(m.group(1))
        titulo = m.group(2).strip()
        texto = re.sub(r"\s+", " ", m.group(3)).strip()
        if texto:
            mapa[num] = Segmento(numero=num, titulo=titulo, texto=texto)
    if not mapa:
        raise ValueError(f"Nenhum segmento encontrado em {caminho_md}.")
    return mapa


def gerar_slug(texto: str) -> str:
    limpo = texto.lower()
    mapa_acentos = str.maketrans("áàâãéêíóôõúç", "aaaaeeiooouc")
    limpo = limpo.translate(mapa_acentos)
    limpo = re.sub(r"[^a-z0-9]+", "-", limpo).strip("-")
    return limpo[:36] or "corte"


def limpar_texto_tela(texto: str) -> str:
    """Remove emoji/glifos sem fonte na tela (viravam '□' no render)."""
    texto = re.sub(r"[^\w\sÀ-ÖØ-öø-ÿ°.,!?%:\-–—/]", "", texto, flags=re.UNICODE)
    return re.sub(r"\s+", " ", texto).strip()


def parsear_cortes(spec: str) -> list[DefinicaoCorte]:
    """
    Formato: '1,3|TITULO 1;12|TITULO 2;17,18|TITULO 3'
    """
    cortes: list[DefinicaoCorte] = []
    for idx, bloco in enumerate(spec.split(";"), start=1):
        bloco = bloco.strip()
        if not bloco:
            continue
        if "|" in bloco:
            nums_str, titulo = bloco.split("|", 1)
        else:
            nums_str, titulo = bloco, f"Corte {idx}"
        nums = [int(x.strip()) for x in nums_str.split(",") if x.strip().isdigit()]
        if not nums:
            raise ValueError(f"Definição de corte inválida: '{bloco}'")
        titulo_limpo = limpar_texto_tela(titulo.strip())
        titulo_base = ""
        if "//" in titulo_limpo:
            titulo_limpo, titulo_base = [t.strip() for t in titulo_limpo.split("//", 1)]
        cortes.append(
            DefinicaoCorte(
                indice=idx,
                segmentos=nums,
                titulo_topo=titulo_limpo,
                slug=gerar_slug(titulo_limpo),
                titulo_base=titulo_base,
            )
        )
    if not cortes:
        raise ValueError("Nenhum corte válido informado em --cortes.")
    return cortes


def encontrar_imagem(imagens_dir: Path, numero: int) -> Path:
    for ext in ("png", "jpg", "jpeg", "webp"):
        for prefixo in (f"seg_{numero:02d}", f"{numero:02d}"):
            p = imagens_dir / f"{prefixo}.{ext}"
            if p.is_file():
                return p
    raise FileNotFoundError(
        f"Imagem seg_{numero:02d}.jpg/.png não encontrada em {imagens_dir}."
    )


async def gerar_audio_tts(texto: str, destino_mp3: Path, voz: str, rate: str) -> None:
    comunicador = edge_tts.Communicate(text=texto, voice=voz, rate=rate)
    await comunicador.save(str(destino_mp3))


def medir_duracao(caminho: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(caminho),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def formatar_tempo_srt(segundos: float) -> str:
    ms = int(round(segundos * 1000))
    horas = ms // 3_600_000
    ms %= 3_600_000
    minutos = ms // 60_000
    ms %= 60_000
    segs = ms // 1000
    ms %= 1000
    return f"{horas:02d}:{minutos:02d}:{segs:02d},{ms:03d}"


def quebrar_legendas_curtas(
    texto: str, inicio: float, duracao: float, max_chars: int = 34
) -> list[tuple[float, float, str]]:
    """Quebra em blocos curtos (estilo Shorts/Reels, ~4-6 palavras por bloco)."""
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


def escrever_srt(blocos: list[tuple[float, float, str]], destino: Path) -> None:
    linhas: list[str] = []
    for idx, (ini, fim, txt) in enumerate(blocos, start=1):
        linhas.append(
            f"{idx}\n{formatar_tempo_srt(ini)} --> {formatar_tempo_srt(fim)}\n{txt}\n"
        )
    destino.write_text("\n".join(linhas), encoding="utf-8")


def escapar_drawtext(texto: str) -> str:
    return (
        texto.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\u2019")
        .replace("%", "\\%")
    )


def drawtexts_linhas(linhas: list[str], fontsize: int, y_inicial: int, passo: int) -> str:
    """Um drawtext por linha: newline literal dentro de text='...' vira '□' no FFmpeg."""
    partes = []
    for i, linha in enumerate(linhas):
        esc = escapar_drawtext(linha)
        partes.append(
            f"drawtext=text='{esc}':fontcolor=white:fontsize={fontsize}:"
            f"x=(w-text_w)/2:y={y_inicial + i * passo}"
        )
    return ",".join(partes) + ("," if partes else "")


def escapar_caminho_ffmpeg(caminho: Path) -> str:
    """Escapa caminho para uso no filtro subtitles= do FFmpeg."""
    s = caminho.resolve().as_posix()
    return s.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def renderizar_segmento_vertical(
    imagem: Path,
    audio_mp3: Path,
    srt_seg: Path,
    titulo_topo: str,
    destino_mp4: Path,
    duracao: float,
    indice_paridade: int,
    pausa_final: float = 0.20,
    fps: int = 30,
    titulo_base: str = "",
) -> float:
    """
    Renderiza 1 segmento vertical 1080x1920:
      - Imagem cheia na vertical (crop 1080x1920, Ken Burns suave), sem espaço morto
      - Faixa preta superior com gancho em branco grande (capa no 1º frame)
      - Faixa vermelha inferior com segundo gancho, se houver; senão rodapé discreto
      - Legendas menores no terço inferior sobre faixa translúcida, acima da UI
    """
    duracao_total = duracao + pausa_final
    total_frames = max(1, int(round(duracao_total * fps)))

    if indice_paridade % 2 == 1:
        zoom_expr = f"1.0+0.08*(on/{total_frames})"
    else:
        zoom_expr = f"1.08-0.08*(on/{total_frames})"

    linhas_titulo = textwrap.wrap(limpar_texto_tela(titulo_topo).upper(), width=18)[:3]
    titulo_draw = drawtexts_linhas(linhas_titulo, fontsize=76, y_inicial=48, passo=88)
    altura_topo = 110 + 92 * len(linhas_titulo)
    rodape_esc = escapar_drawtext("Vídeo completo no canal • Relatos do Brasil Escondido")
    srt_esc = escapar_caminho_ffmpeg(srt_seg)

    estilo_ass = (
        "FontName=DejaVu Sans,FontSize=11,Bold=1,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H90000000,"
        "BorderStyle=3,Outline=1,Shadow=0,Alignment=2,MarginL=70,MarginR=70,MarginV=50"
    )

    faixa_base = ""
    if titulo_base:
        linhas_base = textwrap.wrap(limpar_texto_tela(titulo_base).upper(), width=20)[:2]
        altura_base = 70 + 80 * len(linhas_base)
        faixa_base = (
            f"drawbox=x=0:y={1920-altura_base}:w=1080:h={altura_base}:color=#C40000@1:t=fill,"
            + drawtexts_linhas(
                linhas_base, fontsize=68, y_inicial=1920 - altura_base + 28, passo=78
            )
        )
    else:
        faixa_base = (
            f"drawtext=text='{rodape_esc}':fontcolor=white:fontsize=30:"
            f"box=1:boxcolor=black@0.55:boxborderw=14:x=(w-text_w)/2:y=1760,"
        )

    filtro_complexo = (
        f"[0:v]scale=2160:3840:force_original_aspect_ratio=increase,"
        f"crop=2160:3840,"
        f"zoompan=z='{zoom_expr}':d={total_frames}:"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps}[full];"
        f"[full]"
        f"drawbox=x=0:y=0:w=1080:h={altura_topo}:color=black@1:t=fill,"
        f"{titulo_draw}"
        f"{faixa_base}"
        f"subtitles='{srt_esc}':force_style='{estilo_ass}',"
        f"fade=t=in:st=0:d=0.20,fade=t=out:st={max(0.0, duracao_total - 0.20):.3f}:d=0.20,"
        f"format=yuv420p[vout]"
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
        "-filter_complex",
        filtro_complexo,
        "-map",
        "[vout]",
        "-map",
        "1:a",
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
    return medir_duracao(destino_mp4)


def concatenar_clipes(clipes: list[Path], destino: Path, temp_dir: Path) -> None:
    lista = temp_dir / "concat.txt"
    lista.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in clipes) + "\n",
        encoding="utf-8",
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(lista),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(destino),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


async def executar(args: argparse.Namespace) -> None:
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise RuntimeError("FFmpeg/FFprobe não encontrados no PATH.")

    roteiro = Path(args.roteiro)
    imagens_dir = Path(args.imagens)
    saida_dir = Path(args.saida)
    saida_dir.mkdir(parents=True, exist_ok=True)

    mapa_segs = extrair_segmentos(roteiro)
    cortes = parsear_cortes(args.cortes)
    print(f"[INFO] {len(cortes)} cortes configurados a partir de {roteiro.name}")

    for corte in cortes:
        print(f"\n[CORTE {corte.indice:02d}] {corte.titulo_topo} (segs: {corte.segmentos})")
        with tempfile.TemporaryDirectory(prefix=f"short_{corte.indice:02d}_") as tmp:
            temp_dir = Path(tmp)
            clipes: list[Path] = []
            srt_total: list[tuple[float, float, str]] = []
            tempo_acum = 0.0

            for ordem, num_seg in enumerate(corte.segmentos, start=1):
                if num_seg not in mapa_segs:
                    raise KeyError(f"Segmento {num_seg} não existe em {roteiro.name}.")
                seg = mapa_segs[num_seg]
                img = encontrar_imagem(imagens_dir, seg.numero)

                audio_mp3 = temp_dir / f"seg_{seg.numero:02d}.mp3"
                await gerar_audio_tts(seg.texto, audio_mp3, args.voz, args.velocidade)
                dur_audio = medir_duracao(audio_mp3)

                blocos_seg = quebrar_legendas_curtas(seg.texto, 0.0, dur_audio)
                srt_seg = temp_dir / f"seg_{seg.numero:02d}.srt"
                escrever_srt(blocos_seg, srt_seg)

                clipe_mp4 = temp_dir / f"seg_{seg.numero:02d}.mp4"
                dur_clipe = renderizar_segmento_vertical(
                    imagem=img,
                    audio_mp3=audio_mp3,
                    srt_seg=srt_seg,
                    titulo_topo=corte.titulo_topo,
                    titulo_base=corte.titulo_base,
                    destino_mp4=clipe_mp4,
                    duracao=dur_audio,
                    indice_paridade=ordem,
                )

                srt_total.extend(
                    quebrar_legendas_curtas(seg.texto, tempo_acum, dur_audio)
                )
                tempo_acum += dur_clipe
                clipes.append(clipe_mp4)

            base_nome = f"{args.episodio}-short-{corte.indice:02d}-{corte.slug}"
            video_out = saida_dir / f"{base_nome}-9x16.mp4"
            srt_out = saida_dir / f"{base_nome}.srt"

            concatenar_clipes(clipes, video_out, temp_dir)
            escrever_srt(srt_total, srt_out)
            print(f"[OK] {video_out.name} ({tempo_acum:.1f}s)")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Gerador de cortes verticais 9:16 (Shorts/Reels/TikTok)"
    )
    parser.add_argument("--roteiro", required=True, help="Caminho do roteiro *-roteiro-final.md")
    parser.add_argument("--imagens", required=True, help="Pasta com seg_01.jpg ... seg_NN.jpg")
    parser.add_argument("--saida", required=True, help="Pasta de saída dos cortes 9:16")
    parser.add_argument("--episodio", required=True, help="ID do episódio (ex.: 05-calor-brasil)")
    parser.add_argument(
        "--cortes",
        required=True,
        help="Definição dos cortes: '1,3|TITULO 1;12|TITULO 2'",
    )
    parser.add_argument("--voz", default="pt-BR-AntonioNeural", help="Voz Edge TTS")
    parser.add_argument("--velocidade", default="+8%", help="Velocidade Edge TTS para Shorts (padrão: +8%)")
    args = parser.parse_args()
    asyncio.run(executar(args))


if __name__ == "__main__":
    main()
