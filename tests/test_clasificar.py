import io
import json
import os
import subprocess
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from mutagen import id3
from mutagen.easyid3 import EasyID3
from mutagen.wave import WAVE


@pytest.fixture
def clasificar(tmp_path, monkeypatch):
    from yt_core import clasificar
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    return clasificar


def generar_audio(ruta):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc", "-t", "0.15", str(ruta)],
        check=True, capture_output=True,
    )
    return ruta


def test_escanear_lee_tags_mp3_y_wav(clasificar, tmp_path):
    mp3 = generar_audio(tmp_path / "primero.MP3")
    tags = EasyID3(mp3)
    tags.update(title="Noche", artist="Luz", album="Satelital", genre="Techno", date="2024-07-03")
    tags.save()
    wav = WAVE(generar_audio(tmp_path / "sub" / "segundo.wav"))
    wav.add_tags()
    wav.tags.add(id3.TIT2(encoding=3, text=["Niebla"]))
    wav.tags.add(id3.TPE1(encoding=3, text=["Bruma"]))
    wav.tags.add(id3.TCON(encoding=3, text=["Ambient"]))
    wav.tags.add(id3.TDRC(encoding=3, text=["1999"]))
    wav.save()

    canciones = {c.titulo: c for c in clasificar.escanear(tmp_path)}
    assert (canciones["Noche"].artista, canciones["Noche"].album) == ("Luz", "Satelital")
    assert (canciones["Noche"].genero, canciones["Noche"].anio) == ("Techno", "2024")
    assert (canciones["Niebla"].genero, canciones["Niebla"].anio) == ("Ambient", "1999")
    assert {c.origen_datos for c in canciones.values()} == {"archivo"}
    assert [c.titulo for c in clasificar.escanear(tmp_path, recursivo=False)] == ["Noche"]


def test_escanear_lee_la_fecha_de_modificacion(clasificar, tmp_path):
    ruta = tmp_path / "Artista - Título.mp3"
    ruta.touch()
    fecha = datetime(2026, 10, 14, 12).timestamp()
    os.utime(ruta, (fecha, fecha))

    cancion, = clasificar.escanear(tmp_path)
    assert cancion.fecha == ruta.stat().st_mtime


def test_escanear_incluye_audio_roto_por_nombre_e_ignora_tmp(clasificar, tmp_path):
    (tmp_path / "Artista - Título.opus").write_bytes(b"audio roto")
    (tmp_path / "Notas.txt").touch()
    temporal = tmp_path / "sub" / "_tmp"
    temporal.mkdir(parents=True)
    (temporal / "Ignorar.mp3").touch()
    cancion, = clasificar.escanear(tmp_path)
    assert (cancion.artista, cancion.titulo, cancion.origen_datos) == ("Artista", "Título", "nombre")


@pytest.mark.parametrize(("criterio", "esperado"), [
    ("genero", "Techno-House"),
    ("anio", "2024"),
    ("decada", "2020s"),
    ("artista", "DJ- Luz"),
    ("genero_anio", "Techno-House/2024"),
])
def test_grupo_para_sanitiza_cada_parte(clasificar, tmp_path, criterio, esperado):
    c = clasificar.Cancion(tmp_path / "pista.mp3", artista="DJ: Luz... feat Otra, DJ C",
                           genero="Techno/House. ", anio="2024", eliminar=True)
    assert clasificar.grupo_para(c, criterio) == esperado
    clasificar.asignar([c], criterio)
    assert c.destino == esperado
    assert c.eliminar


@pytest.mark.parametrize(("criterio", "grupo"), [
    ("genero", "Sin género"), ("anio", "Sin año"), ("decada", "Sin año"),
    ("artista", "Sin artista"), ("genero_anio", "Sin género/Sin año"),
])
def test_grupo_sin_datos(clasificar, tmp_path, criterio, grupo):
    assert clasificar.grupo_para(clasificar.Cancion(tmp_path / "pista.mp3"), criterio) == grupo


@pytest.mark.parametrize(("fecha", "grupo"), [
    (datetime(2026, 12, 6, 0, 5), "Hoy"),
    (datetime(2026, 12, 5, 23, 55), "Esta semana"),
    (datetime(2026, 11, 29, 12), "Esta semana"),
    (datetime(2026, 11, 28, 12), "Este mes"),
    (datetime(2026, 11, 6, 12), "Este mes"),
    (datetime(2026, 10, 14, 12), "2026-10 Octubre"),
])
def test_grupo_para_recientes(clasificar, tmp_path, fecha, grupo):
    ahora = datetime(2026, 12, 6, 12)
    cancion = clasificar.Cancion(tmp_path / "pista.mp3", fecha=fecha.timestamp())

    assert clasificar.grupo_para(cancion, "recientes", ahora=ahora) == grupo
    assert clasificar.grupo_para(cancion, "recientes", ahora=ahora.timestamp()) == grupo


def test_aplicar_colision_tags_papelera_y_deshacer(clasificar, tmp_path, monkeypatch):
    base = tmp_path / "biblioteca"
    generadas = [generar_audio(base / carpeta / nombre) for carpeta, nombre in [
        ("origen", "pista.mp3"), ("otra", "sin tags.wav"),
        ("origen", "papelera.mp3"), ("Techno", "pista.mp3"),
    ]]
    mp3, wav, borrar, existente = generadas
    (base / "vacia" / "interna").mkdir(parents=True)
    (base / "_tmp").mkdir()
    canciones = {c.ruta: c for c in clasificar.escanear(base)}
    canciones[mp3].genero = "Techno"
    canciones[mp3].anio = "2024"
    canciones[wav].genero = "Ambient"
    canciones[borrar].eliminar = True
    canciones[existente].genero = "Techno"
    clasificar.asignar(canciones.values(), "genero")

    papelera = tmp_path / "papelera"
    papelera.mkdir()
    def enviar_a_papelera(ruta):
        ruta.rename(papelera / ruta.name)

    monkeypatch.setattr(clasificar.send2trash, "send2trash", enviar_a_papelera)

    progresos = []
    resumen = clasificar.aplicar(base, canciones.values(), on_progreso=lambda n, t: progresos.append((n, t)))
    assert resumen == {"movidas": 2, "papelera": 1, "sin_cambios": 1, "errores": []}
    assert progresos == [(1, 4), (2, 4), (3, 4), (4, 4)]
    copia = base / "Techno" / "pista (1).mp3"
    assert existente.is_file()
    assert EasyID3(copia)["genre"] == ["Techno"]
    assert EasyID3(copia)["date"] == ["2024"]
    assert WAVE(base / "Ambient" / wav.name).tags["TCON"].text == ["Ambient"]
    assert (papelera / borrar.name).is_file()
    assert not (base / "vacia").exists()
    assert not wav.parent.exists()
    assert (base / "_tmp").is_dir()

    assert clasificar.deshacer_ultimo() == 2
    assert mp3.is_file() and wav.is_file() and existente.is_file()
    assert not (base / "Ambient").exists()
    assert not copia.exists()
    assert not borrar.exists()
    assert clasificar.deshacer_ultimo() == 0


def test_aplicar_mueve_aunque_tags_fallen_y_rechaza_salir_de_la_base(clasificar, tmp_path):
    base = tmp_path / "musica"
    base.mkdir()
    mala = base / "audio roto.mp3"
    mala.touch()
    c = clasificar.Cancion(mala, genero="Techno", destino="../fuera")
    resumen = clasificar.aplicar(base, [c])
    assert resumen["movidas"] == 0
    assert resumen["errores"][0][0] == mala.name
    assert not (tmp_path / "fuera").exists()

    c.destino = "Techno"
    c.anio = "2024"
    resumen = clasificar.aplicar(base, [c])
    assert resumen["movidas"] == 1
    assert resumen["errores"][0][0] == mala.name
    assert (base / "Techno" / mala.name).exists()


def test_buscar_online_prefiere_artista_y_genero_especifico_y_reusa_cache(clasificar, monkeypatch):
    llamadas = []

    def abrir(request, *, timeout):
        url = urlsplit(request.full_url)
        llamadas.append(url.path)
        assert request.get_header("User-agent") == "yt-descargas"
        assert timeout == 8
        if url.path == "/search":
            assert parse_qs(url.query) == {"q": ["Björk, La invitada Un tema"], "limit": ["5"]}
            datos = {"data": [{"artist": {"name": "Otra"}, "album": {"id": 1}},
                              {"artist": {"name": "Bjork"}, "album": {"id": 2}}]}
        elif url.path == "/album/2":
            datos = {"release_date": "2024-03-02", "genres": {"data": [
                {"name": "Electro"}, {"name": "Techno/House"}, {"name": "Dance"},
            ]}}
        else:
            pytest.fail(f"Álbum incorrecto: {url.path}")
        return io.BytesIO(json.dumps(datos).encode())

    monkeypatch.setattr(clasificar.urllib.request, "urlopen", abrir)
    assert clasificar.buscar_online("Björk, La invitada", "Un tema") == (
        "Techno/House", "2024", ["Electro", "Dance"])
    assert clasificar.buscar_online("bjork, la invitada", "UN TEMA") == (
        "Techno/House", "2024", ["Electro", "Dance"])
    assert llamadas == ["/search", "/album/2"]


def test_buscar_online_cachea_sin_resultados(clasificar, monkeypatch):
    def abrir(*args, **kwargs):
        return io.BytesIO(b'{"data": []}')

    monkeypatch.setattr(clasificar.urllib.request, "urlopen", abrir)
    assert clasificar.buscar_online("X", "Y") == ("", "", [])
    monkeypatch.setattr(clasificar.urllib.request, "urlopen",
                        lambda *args, **kw: pytest.fail("Repitió una búsqueda sin resultados"))
    assert clasificar.buscar_online("X", "Y") == ("", "", [])


def test_completar_conserva_datos_existentes_y_notifica_progreso(clasificar, tmp_path, monkeypatch):
    c = clasificar.Cancion(tmp_path / "Uno.mp3", titulo="Uno", genero="Ambient")
    completa = clasificar.Cancion(tmp_path / "Dos.mp3", titulo="Dos", genero="Pop", anio="2001")

    def buscar(artista, titulo):
        assert titulo == "Uno"
        return "Techno", "2024", ["Dance"]

    monkeypatch.setattr(clasificar, "buscar_online", buscar)
    progreso = []
    clasificar.completar_faltantes([c, completa], lambda n, t: progreso.append((n, t)))
    assert (c.genero, c.anio, c.origen_datos) == ("Ambient", "2024", "online")
    assert c.generos_alternativos == ["Techno", "Dance"]
    assert progreso == [(1, 1)]


def test_ffmpeg_empaquetado_y_carpeta_de_datos(tmp_path, monkeypatch):
    import sys
    from yt_core import rutas

    paquete = tmp_path / "paquete"
    ffmpeg = paquete / "ffmpeg"
    ffmpeg.mkdir(parents=True)
    (ffmpeg / "ffmpeg.exe").touch()
    monkeypatch.setattr(sys, "_MEIPASS", str(paquete), raising=False)
    monkeypatch.setenv("PATH", "ruta previa")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))

    rutas.preparar_ffmpeg()
    rutas.preparar_ffmpeg()
    assert os.environ["PATH"].split(os.pathsep) == [str(ffmpeg), "ruta previa"]
    assert rutas.recurso("assets/icono.png") == str(paquete / "assets" / "icono.png")
    assert rutas.carpeta_datos() == tmp_path / "roaming" / "yt-descargas"
    assert rutas.carpeta_datos().is_dir()


def test_interfaz_reasigna_desde_tags_y_respeta_destino_manual(clasificar, tmp_path):
    import asyncio
    from types import SimpleNamespace
    from ui.clasificar import Clasificador

    base = tmp_path / "biblioteca"
    base.mkdir()
    (base / "Artista - Título.mp3").touch()
    (base / "Otra canción.mp3").touch()
    pagina = SimpleNamespace(web=True, update=lambda *controles: None)
    pantalla = Clasificador(pagina)
    pantalla.carpeta.value = str(base)
    pantalla.online.value = False

    async def recorrer():
        await pantalla.analizar.on_click(None)
        fila = next(fila for fila in pantalla.filas.values() if fila.cancion.titulo == "Título")
        fila.genero.value = "Ambient"
        await fila.genero.on_blur(None)
        assert fila.cancion.destino == "Ambient"
        fila.carpeta.value = "Sin género"
        await fila.carpeta.on_select(None)
        fila.genero.value = "Techno"
        await fila.genero.on_blur(None)
        assert fila.cancion.destino == "Sin género"
        await fila.papelera.on_click(None)
        assert fila.cancion.eliminar
        assert fila in pantalla.filas.values()
        assert fila.papelera.tooltip == "Restaurar"
        assert "1 a la papelera" in pantalla.resumen.value

    asyncio.run(recorrer())


def test_interfaz_ordena_por_artista_o_fecha_y_muestra_fecha_en_recientes(clasificar, tmp_path, monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from ui import clasificar as interfaz

    monkeypatch.setattr(interfaz, "date", SimpleNamespace(today=lambda: datetime(2026, 12, 6).date()))
    fechas = {
        "Aire - Vieja.mp3": datetime(2026, 10, 14, 12),
        "Luz - Nueva.mp3": datetime(2026, 12, 4, 12),
    }
    for nombre, fecha in fechas.items():
        ruta = tmp_path / nombre
        ruta.touch()
        os.utime(ruta, (fecha.timestamp(), fecha.timestamp()))
    pagina = SimpleNamespace(web=True, update=lambda *controles: None)
    pantalla = interfaz.Clasificador(pagina)
    pantalla.carpeta.value = str(tmp_path)
    pantalla.online.value = False

    def filas():
        return list(pantalla.filas.values())

    def titulos():
        return [fila.cancion.titulo for fila in filas()]

    async def recorrer():
        await pantalla.analizar.on_click(None)
        assert titulos() == ["Vieja", "Nueva"]
        pantalla.orden.value = "recientes"
        await pantalla.orden.on_select(None)
        assert titulos() == ["Nueva", "Vieja"]
        pantalla.orden.value = "artista"
        await pantalla.orden.on_select(None)

        pantalla.selector.selected = ["recientes"]
        await pantalla.selector.on_change(None)
        assert titulos() == ["Nueva", "Vieja"]
        assert not pantalla.orden.visible
        assert [fila.fecha.value for fila in filas()] == ["hace 2 días", "14/10/2026"]
        assert all(fila.fecha.visible for fila in filas())

        pantalla.selector.selected = ["genero"]
        await pantalla.selector.on_change(None)
        assert titulos() == ["Vieja", "Nueva"]
        assert pantalla.orden.visible
        assert all(not fila.fecha.visible for fila in filas())

    asyncio.run(recorrer())


def test_respetar_ubicacion_y_criterio_recordado(tmp_path, monkeypatch):
    from yt_core import clasificar as core
    monkeypatch.setattr(core, "carpeta_datos", lambda: tmp_path / "datos")
    (tmp_path / "datos").mkdir()
    base = tmp_path / "musica"
    (base / "Mi Techno").mkdir(parents=True)
    suelta = core.Cancion(ruta=base / "a.mp3", titulo="a", artista="x", album="", genero="Electro", anio="2024")
    movida = core.Cancion(ruta=base / "Mi Techno" / "b.mp3", titulo="b", artista="y", album="", genero="Electro", anio="2024")
    assert core.criterio_recordado(base) is None
    core.recordar_criterio(base, "genero")
    assert core.criterio_recordado(base) == "genero"
    core.asignar([suelta, movida], "genero")
    core.respetar_ubicacion([suelta, movida], base)
    assert suelta.destino == "Electro"
    assert movida.destino == "Mi Techno"


def test_escribir_tags_conserva_la_fecha(tmp_path):
    import os
    import subprocess
    from yt_core import clasificar as core
    ruta = tmp_path / "a.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc", "-t", "1", str(ruta)], check=True)
    os.utime(ruta, (1_700_000_000, 1_700_000_000))
    core._escribir_tags(ruta, {"genre": "Techno", "date": "2024"})
    assert int(ruta.stat().st_mtime) == 1_700_000_000
    assert core.escanear(tmp_path)[0].genero == "Techno"
