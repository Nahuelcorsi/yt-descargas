"""Lectura de metadatos, clasificación y organización de una biblioteca de audio."""

import json
import os
import re
import shutil
import tempfile
import time
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from threading import Lock
from urllib.parse import urlencode

import mutagen
import send2trash
from mutagen import id3
from mutagen.aiff import AIFF
from mutagen.wave import WAVE

from .metadatos import separar_artista_titulo
from .rutas import carpeta_datos

EXTENSIONES = {".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".aiff", ".aif", ".wma"}
EXTENSIONES_EASY = {".mp3", ".flac", ".m4a", ".ogg", ".opus"}
FORMATOS_ID3 = {".wav": WAVE, ".aiff": AIFF, ".aif": AIFF}
CAMPOS_TAGS = {
    "titulo": ("title", "TIT2", "Title"),
    "artista": ("artist", "TPE1", "Author", "WM/AlbumArtist"),
    "album": ("album", "TALB", "WM/AlbumTitle"),
    "genero": ("genre", "TCON", "WM/Genre"),
    "anio": ("date", "year", "TDRC", "TYER", "WM/Year"),
}
CRITERIOS = {"genero": "Género", "anio": "Año", "decada": "Década", "artista": "Artista",
             "genero_anio": "Género / Año", "recientes": "Últimas descargadas"}
MESES = (
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
)

ARTISTA_PRINCIPAL = re.compile(r",|\s+feat\b|\s+&\s+|\s+x\s+", re.IGNORECASE)
CARACTERES_INVALIDOS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
NOMBRES_RESERVADOS = re.compile(r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]", re.IGNORECASE)
GENEROS_GENERICOS = {"electro", "dance", "pop", "rock", "alternativo", "alternative"}
_BASE_DEEZER = "https://api.deezer.com"
_consulta_lock = Lock()
_organizacion_lock = Lock()
_ultima_peticion = None


@dataclass
class Cancion:
    ruta: Path
    titulo: str = ""
    artista: str = ""
    album: str = ""
    genero: str = ""
    anio: str = ""
    generos_alternativos: list[str] = field(default_factory=list)
    origen_datos: str = ""
    destino: str = ""
    eliminar: bool = False
    fecha: float = 0.0
    _tags_originales: tuple[str, str] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        self.ruta = Path(self.ruta)
        self._tags_originales = ("", "") if self.origen_datos == "online" else (self.genero, self.anio)


def _anio(valor):
    coincidencia = re.search(r"(?<![0-9])[0-9]{4}(?![0-9])", valor)
    return coincidencia.group() if coincidencia else ""


def _texto_tag(tags, claves, convertir=str):
    for clave in claves:
        valores = tags.get(clave)
        if valores is None:
            continue
        if hasattr(valores, "text"):
            valores = valores.text
        elif isinstance(valores, (str, bytes)):
            valores = [valores]
        for valor in valores:
            texto = convertir(str(valor).strip())
            if texto:
                return texto
    return ""


def _leer_cancion(ruta):
    extension = ruta.suffix.lower()
    datos = {}
    try:
        tipo_id3 = FORMATOS_ID3.get(extension)
        audio = tipo_id3(ruta) if tipo_id3 else mutagen.File(ruta, easy=True)
        tags = audio.tags if audio else None
        if not tags and extension in {".mp3", ".aac"}:
            tags = id3.ID3(ruta)
        if tags:
            for campo, claves in CAMPOS_TAGS.items():
                datos[campo] = _texto_tag(tags, claves, _anio if campo == "anio" else str)
    except Exception:
        # Algunos archivos truncados siguen teniendo un nombre aprovechable.
        pass

    artista, titulo = separar_artista_titulo(ruta.stem)
    origen = "archivo" if datos.get("artista") and datos.get("titulo") else "nombre"
    datos["artista"] = datos.get("artista") or artista or ""
    datos["titulo"] = datos.get("titulo") or titulo or ruta.stem
    return Cancion(ruta, **datos, origen_datos=origen, fecha=ruta.stat().st_mtime)


def _subcarpeta(base, nombre):
    ruta = base / nombre
    return nombre.casefold() != "_tmp" and not (ruta.is_symlink() or ruta.is_junction())


def escanear(carpeta, recursivo=True):
    """Incluye los archivos reconocidos por extensión aunque sus tags estén dañados."""
    base = Path(carpeta).expanduser().resolve(strict=True)
    if not base.is_dir():
        raise NotADirectoryError(str(base))

    canciones = []
    for directorio, subcarpetas, archivos in os.walk(base):
        padre = Path(directorio)
        subcarpetas[:] = sorted(
            nombre for nombre in subcarpetas if recursivo and _subcarpeta(padre, nombre)
        )
        for nombre in sorted(archivos, key=str.casefold):
            ruta = padre / nombre
            if ruta.suffix.lower() in EXTENSIONES and not ruta.is_symlink():
                try:
                    canciones.append(_leer_cancion(ruta))
                except FileNotFoundError:
                    continue
    return canciones


def _normalizar(texto):
    sin_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto.casefold())
                          if not unicodedata.combining(c))
    return " ".join(sin_acentos.split())


def _artista_principal(artista):
    return ARTISTA_PRINCIPAL.split(artista, maxsplit=1)[0].strip()


def _coincide_artista(buscado, resultado):
    candidato = _normalizar(resultado)
    principal = _artista_principal(buscado)
    return bool(buscado and candidato and (
        buscado in candidato or candidato in buscado or principal == _artista_principal(candidato)
    ))


def _leer_json(ruta, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def _guardar_json(ruta, datos):
    temporal = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ruta.parent,
                                         suffix=".tmp", delete=False) as archivo:
            temporal = Path(archivo.name)
            json.dump(datos, archivo, ensure_ascii=False, indent=2)
        temporal.replace(ruta)
    finally:
        if temporal:
            temporal.unlink(missing_ok=True)


def _pedir_deezer(recurso):
    global _ultima_peticion
    if _ultima_peticion is not None:
        espera = 0.12 - (time.monotonic() - _ultima_peticion)
        if espera > 0:
            time.sleep(espera)
    solicitud = urllib.request.Request(f"{_BASE_DEEZER}/{recurso}",
                                       headers={"User-Agent": "yt-descargas"})
    _ultima_peticion = time.monotonic()
    with urllib.request.urlopen(solicitud, timeout=8) as respuesta:
        datos = json.load(respuesta)
    if "error" in datos:
        raise ValueError("Deezer devolvió un error")
    return datos


def _consultas_deezer(artista, titulo):
    """Búsquedas de más precisa a más amplia: todos los artistas, el primero solo,
    y el título sin lo que va entre paréntesis/corchetes ("(Extended)", "[Remix]")."""
    primero = re.split(r",|&| feat\.? | ft\.? | x ", artista, maxsplit=1, flags=re.I)[0].strip()
    limpio = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", titulo).strip() or titulo
    consultas = [f"{artista} {titulo}", f"{primero} {titulo}", f"{primero} {limpio}"]
    return list(dict.fromkeys(c.strip() for c in consultas if c.strip()))


def _buscar_datos_deezer(artista, titulo):
    resultados = []
    for consulta in _consultas_deezer(artista, titulo):
        parametros = urlencode({"q": consulta, "limit": 5})
        resultados = _pedir_deezer(f"search?{parametros}").get("data") or []
        if resultados:
            break
    if not resultados:
        return "", "", []
    normalizado = _normalizar(artista)
    resultado = next((item for item in resultados
                      if _coincide_artista(normalizado, item["artist"]["name"])), resultados[0])
    album = _pedir_deezer(f'album/{int(resultado["album"]["id"])}')
    anio = _anio(album.get("release_date") or "")
    generos = list(dict.fromkeys(item["name"] for item in album.get("genres", {}).get("data", [])
                                 if item.get("name")))
    if not generos:
        return "", anio, []
    principal = next((g for g in generos if "/" in g), None)
    if not principal:
        principal = next((g for g in generos if _normalizar(g) not in GENEROS_GENERICOS), generos[0])
    return principal, anio, [g for g in generos if g != principal]


def buscar_online(artista, titulo):
    """Devuelve género, año y alternativas. Cachea resultados, incluso búsquedas vacías."""
    if not titulo.strip():
        return "", "", []
    clave = f"{_normalizar(artista)}|{_normalizar(titulo)}"
    with _consulta_lock:
        ruta = None
        cache = {}
        try:
            ruta = carpeta_datos() / "cache_deezer.json"
            datos = _leer_json(ruta, {})
            if isinstance(datos, dict):
                cache = datos
        except OSError:
            pass
        guardado = cache.get(clave)
        if isinstance(guardado, list) and len(guardado) == 3:
            genero, anio, alternativos = guardado
            if isinstance(genero, str) and isinstance(anio, str) and isinstance(alternativos, list):
                return genero, anio, alternativos

        try:
            resultado = _buscar_datos_deezer(artista, titulo)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return "", "", []

        if ruta:
            cache[clave] = resultado
            try:
                _guardar_json(ruta, cache)
            except OSError:
                pass
        return resultado


def completar_faltantes(canciones, on_progreso=None):
    faltantes = [c for c in canciones if not c.genero or not c.anio]
    for hechas, cancion in enumerate(faltantes, 1):
        genero, anio, alternativos = buscar_online(cancion.artista, cancion.titulo)
        genero_nuevo, anio_nuevo = cancion.genero or genero, cancion.anio or anio
        if (genero_nuevo, anio_nuevo) != (cancion.genero, cancion.anio):
            cancion.origen_datos = "online"
        cancion.genero, cancion.anio = genero_nuevo, anio_nuevo
        cancion.generos_alternativos = list(dict.fromkeys(
            g for g in (genero, *alternativos) if g and g != cancion.genero
        ))
        if on_progreso:
            on_progreso(hechas, len(faltantes))


def nombre_carpeta(nombre):
    """Convierte un nombre en un componente válido en Windows."""
    limpio = CARACTERES_INVALIDOS.sub("-", nombre.strip()).rstrip(" .")
    if NOMBRES_RESERVADOS.fullmatch(limpio.split(".", 1)[0].rstrip(" ")) or limpio.casefold() == "_tmp":
        limpio = f"-{limpio}"
    return limpio


def _grupo_reciente(fecha, ahora):
    if ahora is None:
        ahora = datetime.now()
    elif not isinstance(ahora, datetime):
        ahora = datetime.fromtimestamp(ahora)
    descargada = datetime.fromtimestamp(fecha, tz=ahora.tzinfo)
    dias = (ahora.date() - descargada.date()).days
    if dias == 0:
        return "Hoy"
    if 0 < dias <= 7:
        return "Esta semana"
    if 7 < dias <= 30:
        return "Este mes"
    return f"{descargada:%Y-%m} {MESES[descargada.month - 1]}"


def grupo_para(cancion, criterio, ahora=None):
    if criterio == "recientes":
        return nombre_carpeta(_grupo_reciente(cancion.fecha, ahora))
    genero = nombre_carpeta(cancion.genero) or "Sin género"
    anio = _anio(cancion.anio)
    if criterio == "genero":
        return genero
    if criterio == "anio":
        return anio or "Sin año"
    if criterio == "decada":
        return f"{anio[:3]}0s" if anio else "Sin año"
    if criterio == "artista":
        return nombre_carpeta(_artista_principal(cancion.artista)) or "Sin artista"
    if criterio == "genero_anio":
        return f"{genero}/{anio or 'Sin año'}"
    raise ValueError(f"Criterio desconocido: {criterio}")


def asignar(canciones, criterio):
    ahora = datetime.now() if criterio == "recientes" else None
    for cancion in canciones:
        cancion.destino = grupo_para(cancion, criterio, ahora)


def destino_para(carpeta_base, cancion):
    """Ruta prevista sin resolver colisiones de nombres."""
    partes = cancion.destino.split("/") if cancion.destino else []
    if any(not parte or parte != nombre_carpeta(parte) for parte in partes):
        raise ValueError("El nombre de la carpeta de destino no es válido.")
    return Path(carpeta_base).joinpath(*partes, cancion.ruta.name)


def _escribir_tags(ruta, cambios):
    # Se conserva la fecha del archivo: el filtro "Últimas descargadas" depende de ella.
    fechas = ruta.stat()
    try:
        _escribir_tags_sin_fecha(ruta, cambios)
    finally:
        os.utime(ruta, ns=(fechas.st_atime_ns, fechas.st_mtime_ns))


def _escribir_tags_sin_fecha(ruta, cambios):
    extension = ruta.suffix.lower()
    if extension in FORMATOS_ID3:
        audio = FORMATOS_ID3[extension](ruta)
        if audio.tags is None:
            audio.add_tags()
        for clave, clase in (("genre", id3.TCON), ("date", id3.TDRC)):
            if clave in cambios:
                audio.tags.delall(clase.__name__)
                if cambios[clave]:
                    audio.tags.add(clase(encoding=3, text=[cambios[clave]]))
    elif extension in EXTENSIONES_EASY:
        audio = mutagen.File(ruta, easy=True)
        if audio is None:
            raise ValueError("No se reconoció el formato de audio.")
        if audio.tags is None:
            audio.add_tags()
        for clave, valor in cambios.items():
            if valor:
                audio.tags[clave] = [valor]
            elif clave in audio.tags:
                del audio.tags[clave]
            if clave == "date" and extension in {".flac", ".ogg", ".opus"} and "year" in audio.tags:
                del audio.tags["year"]
    else:
        raise ValueError("Este formato no admite guardar género y año desde la app.")
    audio.save()


def _borrar_vacias(base):
    subcarpetas = []
    for directorio, nombres, _ in os.walk(base):
        padre = Path(directorio)
        nombres[:] = [nombre for nombre in nombres if _subcarpeta(padre, nombre)]
        subcarpetas.extend(padre / nombre for nombre in nombres)
    for ruta in reversed(subcarpetas):
        try:
            ruta.rmdir()
        except OSError:
            pass


def _destino_libre(destino):
    candidato = destino
    numero = 1
    while os.path.lexists(candidato):
        candidato = destino.with_stem(f"{destino.stem} ({numero})")
        numero += 1
    return candidato


def aplicar(carpeta_base, canciones, escribir_tags=True, on_progreso=None):
    """Mueve archivos, registra los movimientos y devuelve los errores por archivo."""
    base = Path(carpeta_base).expanduser().resolve(strict=True)
    if not base.is_dir():
        raise NotADirectoryError(str(base))
    canciones = list(canciones)
    resumen = {"movidas": 0, "papelera": 0, "sin_cambios": 0, "errores": []}
    movimientos = []

    with _organizacion_lock:
        registro = carpeta_datos() / "ultimo_orden.json"
        try:
            for hechas, cancion in enumerate(canciones, 1):
                origen = cancion.ruta
                try:
                    ruta = origen.resolve(strict=True)
                    if (not ruta.is_relative_to(base) or ruta != origen.absolute()
                            or not ruta.is_file()):
                        raise ValueError("El archivo no está dentro de la carpeta analizada.")
                    if cancion.eliminar:
                        send2trash.send2trash(ruta)
                        resumen["papelera"] += 1
                        continue

                    destino = destino_para(base, cancion)
                    if destino.parent.resolve() != destino.parent:
                        raise ValueError("La carpeta de destino contiene un enlace.")
                    if destino != ruta:
                        destino.parent.mkdir(parents=True, exist_ok=True)
                        destino = _destino_libre(destino)
                        shutil.move(ruta, destino)
                        movimientos.append({"desde": str(ruta), "hacia": str(destino)})
                        cancion.ruta = destino
                        resumen["movidas"] += 1
                    else:
                        resumen["sin_cambios"] += 1

                    actuales = (cancion.genero, cancion.anio)
                    cambios = {clave: valor for clave, valor, original in
                               zip(("genre", "date"), actuales, cancion._tags_originales)
                               if valor != original}
                    if escribir_tags and cambios:
                        try:
                            _escribir_tags(destino, cambios)
                        except Exception as exc:
                            resumen["errores"].append((origen.name, f"Tags: {exc}"))
                        else:
                            cancion._tags_originales = actuales
                except (OSError, ValueError, mutagen.MutagenError, shutil.Error) as exc:
                    resumen["errores"].append((origen.name, str(exc)))
                finally:
                    if on_progreso:
                        on_progreso(hechas, len(canciones))
        finally:
            if movimientos:
                try:
                    _guardar_json(registro, movimientos)
                except OSError as exc:
                    resumen["errores"].append(("Registro de deshacer", str(exc)))
            _borrar_vacias(base)
    return resumen


def _ruta_criterios():
    return carpeta_datos() / "criterios.json"


def _clave_base(carpeta_base):
    return os.path.normcase(str(Path(carpeta_base).expanduser().resolve()))


def recordar_criterio(carpeta_base, criterio):
    """Anota con qué filtro se organizó esta carpeta por última vez."""
    try:
        ruta = _ruta_criterios()
        datos = _leer_json(ruta, {})
        datos = datos if isinstance(datos, dict) else {}
        datos[_clave_base(carpeta_base)] = criterio
        _guardar_json(ruta, datos)
    except OSError:
        pass


def criterio_recordado(carpeta_base):
    try:
        datos = _leer_json(_ruta_criterios(), {})
    except OSError:
        return None
    criterio = datos.get(_clave_base(carpeta_base)) if isinstance(datos, dict) else None
    return criterio if criterio in CRITERIOS else None


def respetar_ubicacion(canciones, carpeta_base):
    """Las canciones que ya están en una subcarpeta se quedan ahí: así no se deshacen
    los cambios hechos a mano la vez anterior (carpetas renombradas o canciones movidas)."""
    base = Path(carpeta_base).expanduser().resolve()
    for cancion in canciones:
        try:
            relativa = cancion.ruta.resolve().parent.relative_to(base)
        except ValueError:
            continue
        if relativa.parts:
            cancion.destino = relativa.as_posix()


def deshacer_ultimo():
    """Vuelve los archivos movidos sin reemplazar archivos que aparecieron después."""
    with _organizacion_lock:
        registro = carpeta_datos() / "ultimo_orden.json"
        movimientos = _leer_json(registro, [])
        pendientes = []
        devueltas = 0
        for movimiento in reversed(movimientos):
            desde, hacia = Path(movimiento["desde"]), Path(movimiento["hacia"])
            if not hacia.is_file():
                continue
            try:
                if os.path.lexists(desde) or hacia.resolve() != hacia or desde.parent.resolve() != desde.parent:
                    pendientes.append(movimiento)
                    continue
                desde.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(hacia, desde)
            except OSError:
                pendientes.append(movimiento)
                continue
            devueltas += 1
            padre = hacia.parent
            while not desde.is_relative_to(padre):
                try:
                    padre.rmdir()
                except OSError:
                    break
                padre = padre.parent
        if pendientes:
            _guardar_json(registro, list(reversed(pendientes)))
        else:
            registro.unlink(missing_ok=True)
        return devueltas
