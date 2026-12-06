"""Búsqueda de YouTube y muestras de audio, sin depender de Flet."""
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import yt_dlp

PATRONES_ETIQUETAS = {
    "Oficial": r"\bofficial\s+(?:music\s+video|video|audio)\b",
    "Visualizer": r"\bvisuali[sz]er\b",
    "Letra": r"\b(?:lyrics|letra)\b",
    "En vivo": r"\b(?:live|en\s+vivo)\b",
    "Remix": r"\bremix\b",
    "Extended": r"\bextended\b",
    "Set": r"\b(?:set|mix|b2b|boiler\s+room)\b",
}


def _url_youtube(texto):
    if any(letra.isspace() for letra in texto):
        return None
    try:
        url = urlsplit(texto if "://" in texto else f"https://{texto}")
    except ValueError:
        return None
    host = url.hostname or ""
    if url.scheme in ("https", "http") and (
        host in ("youtube.com", "youtu.be") or host.endswith(".youtube.com")
    ):
        return url
    return None


def _miniatura(entrada):
    candidatas = [
        miniatura for miniatura in entrada.get("thumbnails") or []
        if miniatura.get("url") and isinstance(miniatura.get("width"), (int, float))
    ]
    if candidatas:
        return min(candidatas, key=lambda miniatura: abs(miniatura["width"] - 320))["url"]
    return f"https://i.ytimg.com/vi/{entrada['id']}/mqdefault.jpg"


def buscar(texto, cantidad=20, desde=0):
    """Devuelve una página de resultados o None si el texto es un link de YouTube."""
    texto = texto.strip()
    if not texto:
        return []
    if _url_youtube(texto):
        return None
    opciones = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opciones) as ydl:
        info = ydl.extract_info(f"ytsearch{desde + cantidad}:{texto}", download=False)
        entradas = list(info.get("entries") or [])
    return [
        {"id": e["id"], "url": f"https://www.youtube.com/watch?v={e['id']}",
         "titulo": e.get("title") or e["id"], "canal": e.get("channel") or e.get("uploader") or "",
         "duracion": e.get("duration"), "miniatura": _miniatura(e), "vistas": e.get("view_count")}
        for e in entradas[desde:desde + cantidad] if e and len(e.get("id") or "") == 11  # solo videos: los canales y listas tienen ids más largos
    ]


def etiquetas(titulo):
    return [nombre for nombre, patron in PATRONES_ETIQUETAS.items()
            if re.search(patron, titulo, re.IGNORECASE)]


def formatear_duracion(seg):
    if seg is None:
        return ""
    horas, resto = divmod(int(seg), 3600)
    minutos, segundos = divmod(resto, 60)
    return f"{horas}:{minutos:02}:{segundos:02}" if horas else f"{minutos}:{segundos:02}"


def _carpeta_muestras():
    return Path(tempfile.gettempdir()) / "yt-descargas-muestras"


def _id_en_url(url):
    partes = _url_youtube(url)
    if not partes:
        return ""
    if partes.path == "/watch":
        return parse_qs(partes.query).get("v", [""])[0]
    if partes.hostname == "youtu.be" or partes.path.startswith(("/shorts/", "/live/", "/embed/")):
        return partes.path.rstrip("/").rsplit("/", 1)[-1]
    return ""


def preparar_muestra(url, segundos=30):
    """Devuelve la ruta del WAV y publica el archivo en caché al terminar FFmpeg."""
    carpeta = _carpeta_muestras()
    id_video = _id_en_url(url)
    if re.fullmatch(r"[A-Za-z0-9_-]+", id_video):
        cache = carpeta / f"{id_video}.wav"
        if cache.is_file():
            return cache

    opciones = {"quiet": True, "no_warnings": True, "skip_download": True,
                "noplaylist": True, "format": "bestaudio/best"}
    with yt_dlp.YoutubeDL(opciones) as ydl:
        info = ydl.extract_info(url, download=False)

    id_video = info.get("id") or ""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", id_video) or not info.get("url"):
        raise RuntimeError("YouTube no devolvió un audio para este video.")
    cache = carpeta / f"{id_video}.wav"
    if cache.is_file():
        return cache

    inicio = min(45, (info.get("duration") or 0) * 0.3)
    carpeta.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=carpeta) as temporal:
        wav = Path(temporal) / cache.name
        try:
            subprocess.run([
                "ffmpeg", "-ss", f"{inicio:g}", "-t", str(segundos), "-i", info["url"],
                "-vn", "-ac", "2", "-ar", "44100", str(wav),
            ], check=True, capture_output=True, timeout=90)
        except FileNotFoundError as exc:
            raise RuntimeError("No se encontró FFmpeg.") from exc
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError("FFmpeg no pudo recortar el audio.") from exc
        if not cache.is_file():
            wav.replace(cache)
    return cache


def _winsound():
    if sys.platform != "win32":
        raise RuntimeError("Las muestras de audio se pueden escuchar en Windows.")
    import winsound

    return winsound


def reproducir(ruta):
    sonido = _winsound()
    sonido.PlaySound(str(ruta), sonido.SND_FILENAME | sonido.SND_ASYNC)


def detener():
    _winsound().PlaySound(None, 0)


def limpiar_muestras():
    limite = time.time() - 24 * 60 * 60
    for ruta in _carpeta_muestras().glob("*.wav"):
        try:
            if ruta.stat().st_mtime < limite:
                ruta.unlink()
        except (FileNotFoundError, PermissionError):
            # Otro proceso pudo borrarla o estar reproduciéndola.
            continue
