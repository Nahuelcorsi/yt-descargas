"""Envoltorio sobre yt-dlp: listar los videos de un link y descargarlos."""
from pathlib import Path

import yt_dlp

CONTENEDORES_VIDEO = ("mp4", "mkv")
FORMATOS_AUDIO = ("mp3", "flac", "wav", "m4a")

PRESETS_VIDEO = {
    "mejor": None,
    "media": 720,
    "liviana": 480,
}
PRESETS_AUDIO_BITRATE = {
    "mejor": 320,
    "media": 192,
    "liviana": 128,
}


def listar_entradas(url):
    """Devuelve una lista de entradas (id, title, url) sin descargar nada.
    Si el link es un solo video, devuelve una lista de un elemento."""
    opciones = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True}
    with yt_dlp.YoutubeDL(opciones) as ydl:
        info = ydl.extract_info(url, download=False)
    entradas = info.get("entries")
    if entradas is None:
        return [{"id": info.get("id"), "title": info.get("title"), "url": info.get("webpage_url") or url}]
    resultado = []
    for e in entradas:
        if not e:
            continue
        resultado.append({
            "id": e.get("id"),
            "title": e.get("title") or e.get("id"),
            "url": e.get("url") or e.get("webpage_url"),
        })
    return resultado


def info_completa(url):
    """Metadatos completos de un solo video (sin descargar), para proponer título/artista/álbum."""
    opciones = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opciones) as ydl:
        return ydl.extract_info(url, download=False)


def _opciones_audio(carpeta_tmp, calidad, hooks):
    formato = calidad["formato"]
    bitrate = calidad.get("bitrate") or PRESETS_AUDIO_BITRATE.get(calidad.get("preset", "media"), 192)
    postproc = {"key": "FFmpegExtractAudio", "preferredcodec": formato}
    if formato in ("mp3", "m4a"):
        postproc["preferredquality"] = str(bitrate)
    return {
        "format": "bestaudio/best",
        "outtmpl": str(carpeta_tmp / "%(id)s.%(ext)s"),
        "postprocessors": [postproc],
        "progress_hooks": hooks,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "noprogress": True,
    }


def _opciones_video(carpeta_tmp, calidad, hooks):
    contenedor = calidad.get("contenedor", "mp4")
    altura = calidad.get("altura", PRESETS_VIDEO.get(calidad.get("preset", "mejor")))
    if altura:
        formato = f"bestvideo[height<={altura}]+bestaudio/best[height<={altura}]"
    else:
        formato = "bestvideo+bestaudio/best"
    return {
        "format": formato,
        "merge_output_format": contenedor,
        "outtmpl": str(carpeta_tmp / "%(id)s.%(ext)s"),
        "progress_hooks": hooks,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "noprogress": True,
    }


def descargar(url, carpeta_tmp, tipo, calidad, on_progreso=None):
    """Descarga el archivo crudo (sin metadatos corregidos) en `carpeta_tmp`.
    Devuelve (ruta_final, info_dict)."""
    carpeta_tmp.mkdir(parents=True, exist_ok=True)
    hooks = [on_progreso] if on_progreso else []
    if tipo == "audio":
        opciones = _opciones_audio(carpeta_tmp, calidad, hooks)
    else:
        opciones = _opciones_video(carpeta_tmp, calidad, hooks)

    with yt_dlp.YoutubeDL(opciones) as ydl:
        info = ydl.extract_info(url, download=True)

    descargas = info.get("requested_downloads") or []
    if descargas and descargas[0].get("filepath"):
        ruta = Path(descargas[0]["filepath"])
    else:
        ruta = Path(ydl.prepare_filename(info))
    return ruta, info
