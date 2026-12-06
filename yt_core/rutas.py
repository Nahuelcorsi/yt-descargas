"""Ubicaciones de recursos, datos locales y herramientas empaquetadas."""

import os
import sys
from pathlib import Path


def carpeta_datos():
    appdata = os.environ.get("APPDATA")
    carpeta = Path(appdata) / "yt-descargas" if appdata else Path.home() / ".yt-descargas"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def recurso(rel):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return str(base / rel)


def preparar_ffmpeg():
    bases = []
    if getattr(sys, "frozen", False):
        bases.append(Path(sys.executable).parent)
    if hasattr(sys, "_MEIPASS"):
        bases.append(Path(sys._MEIPASS))

    for base in bases:
        carpeta = base / "ffmpeg"
        if (carpeta / "ffmpeg.exe").is_file():
            actual = os.environ.get("PATH", "")
            rutas = [ruta for ruta in actual.split(os.pathsep)
                     if ruta and os.path.normcase(ruta) != os.path.normcase(str(carpeta))]
            os.environ["PATH"] = os.pathsep.join([str(carpeta), *rutas])
            break
