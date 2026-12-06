"""Metadatos de canciones/videos: proponer artista/título/álbum y embeberlos en el archivo final.

La separación "Artista - Título" reutiliza la misma lógica que ya probó opus-a-wav.
"""
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

CODIGO_CATALOGO = re.compile(r"^[A-Za-z]{2,}\d+\s+-\s+(.+)$")
ENTRE_COMILLAS = re.compile(r'^(.+?)\s+"(.+?)"\s*(.*)$')
ARTISTA_TITULO = re.compile(r"^(.+?)\s*-\s+(.+)$")
# Agregados de YouTube que no son parte del nombre del tema: "(Official Video)", "[Lyrics]", "(HD)"...
# Lo que sí es parte del tema ("(Extended)", "(Remix)", "(Live)") se conserva.
RELLENO_YOUTUBE = re.compile(
    r"\s*[(\[](?:[^)\]]*\b(?:official|oficial|visuali[sz]er|music\s+video|video\s*clip|videoclip|"
    r"lyrics?|letra|audio|hd|hq|4k)\b[^)\]]*)[)\]]",
    re.IGNORECASE)


def limpiar_titulo(titulo):
    """Saca los agregados típicos de YouTube del título propuesto."""
    limpio = RELLENO_YOUTUBE.sub("", titulo or "").strip(" -|")
    return limpio or (titulo or "").strip()


def separar_artista_titulo(titulo):
    """'Artista - Título' -> (artista, título). Devuelve (None, titulo) si no aplica."""
    titulo = re.sub(r"\s+", " ", titulo.replace("＂", '"')).strip()
    codigo = CODIGO_CATALOGO.match(titulo)
    if codigo:
        m = ENTRE_COMILLAS.match(codigo.group(1))
        if m:
            return m.group(1).strip(), f"{m.group(2)} {m.group(3)}".strip()
        titulo = codigo.group(1)
    m = ARTISTA_TITULO.match(titulo)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return None, titulo


def proponer_metadatos(info):
    """A partir del info dict de yt-dlp, propone título/artista/álbum para que el usuario los revise."""
    titulo_original = (info.get("track") or info.get("title") or "").strip()
    artista_separado, titulo = separar_artista_titulo(titulo_original)
    artista = info.get("artist") or artista_separado or info.get("uploader") or info.get("channel") or ""
    return {
        "titulo": limpiar_titulo(titulo or titulo_original),
        "artista": artista.strip(),
        "album": (info.get("album") or "").strip(),
        "portada_url": info.get("thumbnail") or "",
    }


def descargar_portada(url):
    """Devuelve (bytes, mime) de la portada/miniatura, o (None, None) si falla."""
    if not url:
        return None, None
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            datos = r.read()
    except Exception:
        return None, None
    mime = "image/png" if datos[:4] == b"\x89PNG" else "image/jpeg"
    return datos, mime


def _embeber_con_ffmpeg(origen, destino, meta, portada):
    """Para mp3/flac/m4a/mp4/mkv: ffmpeg soporta metadatos y portada embebida directamente."""
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(origen)]
    portada_tmp = None
    if portada and portada[0]:
        portada_tmp = Path(tempfile.gettempdir()) / f"_portada_tmp{'.png' if portada[1] == 'image/png' else '.jpg'}"
        portada_tmp.write_bytes(portada[0])
        cmd += ["-i", str(portada_tmp), "-map", "0", "-map", "1",
                "-c", "copy", "-disposition:1", "attached_pic"]
    else:
        cmd += ["-map", "0", "-c", "copy"]
    cmd += ["-map_metadata", "-1"]
    for campo, valor in (("title", meta.get("titulo")), ("artist", meta.get("artista")), ("album", meta.get("album"))):
        if valor:
            cmd += ["-metadata", f"{campo}={valor}"]
    cmd.append(str(destino))
    try:
        resultado = subprocess.run(cmd, capture_output=True, text=True)
        if resultado.returncode != 0:
            raise RuntimeError(resultado.stderr.strip())
    finally:
        if portada_tmp:
            portada_tmp.unlink(missing_ok=True)


def _embeber_wav(origen, destino, meta, portada):
    """WAV: Rekordbox y muchos reproductores leen mal sus tags nativos (mismo motivo que opus-a-wav),
    así que se copia el audio tal cual y los tags van en un bloque ID3 con mutagen."""
    from mutagen import id3
    from mutagen.wave import WAVE

    if str(origen) != str(destino):
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                         "-i", str(origen), "-map", "0:a:0", "-c", "copy", str(destino)],
                        capture_output=True, text=True, check=True)
    audio = WAVE(str(destino))
    audio.add_tags()
    t = audio.tags
    if meta.get("titulo"):
        t.add(id3.TIT2(encoding=3, text=meta["titulo"]))
    if meta.get("artista"):
        t.add(id3.TPE1(encoding=3, text=meta["artista"]))
    if meta.get("album"):
        t.add(id3.TALB(encoding=3, text=meta["album"]))
    if portada and portada[0]:
        t.add(id3.APIC(encoding=3, mime=portada[1], type=3, desc="Cover", data=portada[0]))
    audio.save(v2_version=3)


def embeber_metadatos(origen, destino, meta, portada, formato):
    """Escribe el archivo final en `destino` con los metadatos ya revisados por el usuario."""
    if formato == "wav":
        _embeber_wav(origen, destino, meta, portada)
    else:
        _embeber_con_ffmpeg(origen, destino, meta, portada)
