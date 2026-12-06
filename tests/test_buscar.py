"""Pruebas de la búsqueda y las muestras sin consultar YouTube."""
import os
import time
from pathlib import Path
from unittest.mock import patch

import pytest


def test_buscar_convierte_entradas_y_pagina_antes_de_ignorar_invalidas():
    from yt_core.buscar import buscar

    with patch("yt_dlp.YoutubeDL") as ydl:
        extraer = ydl.return_value.__enter__.return_value.extract_info
        extraer.return_value = {"entries": [
            {"id": "anterior"},
            {"id": "aaaaaaaaaaa", "title": "Tema", "channel": "Canal", "duration": 238,
             "view_count": 1_200_000, "thumbnails": [
                 {"width": 160, "url": "chica"}, {"width": 360, "url": "mejor"},
                 {"width": 640, "url": "grande"}, {"url": "sin ancho"},
             ]},
            None,
            {"title": "Sin id"},
            {"id": "ddddddddddd", "title": "Otro tema"},
        ]}
        assert buscar("un tema", cantidad=4, desde=1) == [
            {"id": "aaaaaaaaaaa", "url": "https://www.youtube.com/watch?v=aaaaaaaaaaa", "titulo": "Tema",
             "canal": "Canal", "duracion": 238, "miniatura": "mejor", "vistas": 1_200_000},
            {"id": "ddddddddddd", "url": "https://www.youtube.com/watch?v=ddddddddddd", "titulo": "Otro tema",
             "canal": "", "duracion": None,
             "miniatura": "https://i.ytimg.com/vi/ddddddddddd/mqdefault.jpg", "vistas": None},
        ]
        ydl.assert_called_once_with({
            "quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True,
        })
        extraer.assert_called_once_with("ytsearch5:un tema", download=False)


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=abcdefghijk",
    "https://youtu.be/abcdefghijk",
    "https://music.youtube.com/playlist?list=PLabcd",
    " www.youtube.com/shorts/abcdefghijk ",
])
def test_buscar_delega_links_de_youtube(url):
    from yt_core.buscar import buscar

    with patch("yt_dlp.YoutubeDL") as ydl:
        assert buscar(url) is None
        ydl.assert_not_called()


@pytest.mark.parametrize(("titulo", "esperadas"), [
    ("Tema (OFFICIAL Music Video) [Visualizer]", ["Oficial", "Visualizer"]),
    ("Tema [Official Audio] (lyrics / letra)", ["Oficial", "Letra"]),
    ("Tema (Live) – Extended Remix", ["En vivo", "Remix", "Extended"]),
    ("En vivo b2b en Boiler Room", ["En vivo", "Set"]),
    ("DJ Set / club Mix", ["Set"]),
    ("Delivery del remixero al atardecer", []),
])
def test_etiquetas_reconoce_palabras_completas(titulo, esperadas):
    from yt_core.buscar import etiquetas

    assert etiquetas(titulo) == esperadas


@pytest.mark.parametrize(("segundos", "esperada"), [
    (238, "3:58"), (3800, "1:03:20"), (0, "0:00"), (None, ""),
])
def test_formatear_duracion(segundos, esperada):
    from yt_core.buscar import formatear_duracion

    assert formatear_duracion(segundos) == esperada


@pytest.mark.parametrize(("duracion", "inicio"), [(100, 30), (240, 45), (None, 0)])
def test_preparar_muestra_recorta_audio_y_reutiliza_wav(tmp_path, duracion, inicio):
    from yt_core.buscar import preparar_muestra

    url = "https://www.youtube.com/watch?v=abcdefghijk"
    esperada = tmp_path / "yt-descargas-muestras" / "abcdefghijk.wav"

    def ffmpeg(comando, **opciones):
        assert opciones["check"]
        assert comando[:-1] == [
            "ffmpeg", "-ss", str(inicio), "-t", "30", "-i", "https://audio.example/stream",
            "-vn", "-ac", "2", "-ar", "44100",
        ]
        Path(comando[-1]).write_bytes(b"RIFF")

    with (patch("tempfile.gettempdir", return_value=str(tmp_path)),
          patch("yt_dlp.YoutubeDL") as ydl,
          patch("subprocess.run", side_effect=ffmpeg) as ejecutar):
        extraer = ydl.return_value.__enter__.return_value.extract_info
        extraer.return_value = {"id": "abcdefghijk", "url": "https://audio.example/stream",
                               "duration": duracion}
        assert preparar_muestra(url) == esperada
        assert esperada.read_bytes() == b"RIFF"
        assert preparar_muestra(url) == esperada
        assert ydl.call_args.args[0]["format"] == "bestaudio/best"
        extraer.assert_called_once_with(url, download=False)
        ejecutar.assert_called_once()


def test_limpiar_muestras_conserva_las_recientes(tmp_path):
    from yt_core.buscar import limpiar_muestras

    carpeta = tmp_path / "yt-descargas-muestras"
    carpeta.mkdir()
    vieja, reciente = carpeta / "vieja.wav", carpeta / "reciente.wav"
    vieja.touch()
    reciente.touch()
    hace_dos_dias = time.time() - 2 * 24 * 60 * 60
    os.utime(vieja, (hace_dos_dias, hace_dos_dias))

    with patch("tempfile.gettempdir", return_value=str(tmp_path)):
        limpiar_muestras()

    assert not vieja.exists()
    assert reciente.exists()


def test_buscar_consulta_titulos_entre_corchetes():
    from yt_core.buscar import buscar

    with patch("yt_dlp.YoutubeDL") as ydl:
        extraer = ydl.return_value.__enter__.return_value.extract_info
        extraer.return_value = {"entries": []}
        assert buscar("[techno]") == []
        extraer.assert_called_once_with("ytsearch20:[techno]", download=False)


def test_buscar_descarta_canales_y_listas(monkeypatch):
    from yt_core import buscar as core

    class Falso:
        def __init__(self, opciones):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, consulta, download=False):
            return {"entries": [
                {"id": "UC3l1zkKI2-_aAqlUNTDO9Lw", "title": "Canal"},
                {"id": "PL1234567890123456789012345678901", "title": "Lista"},
                {"id": "auNPYDpvSI4", "title": "Tema", "duration": 238},
            ]}

    monkeypatch.setattr(core.yt_dlp, "YoutubeDL", Falso)
    assert [r["id"] for r in core.buscar("x")] == ["auNPYDpvSI4"]


def test_limpiar_titulo_saca_agregados_de_youtube():
    from yt_core.metadatos import limpiar_titulo
    assert limpiar_titulo("Heaven (Official Visualiser)") == "Heaven"
    assert limpiar_titulo("Energy [Official Audio]") == "Energy"
    assert limpiar_titulo("Pressure (Official Music Video) (Extended Mix)") == "Pressure (Extended Mix)"
    assert limpiar_titulo("Que le guste el (Extended)") == "Que le guste el (Extended)"
    assert limpiar_titulo("Aerea-Monsters (Power Schranz Remix)") == "Aerea-Monsters (Power Schranz Remix)"
    assert limpiar_titulo("(Official Video)") == "(Official Video)"
