"""yt-descargas: interfaz visual para descargar videos/audio de YouTube con yt-dlp,
revisando y corrigiendo los metadatos (artista/título/álbum) antes de guardar.
"""
import asyncio
import re
import subprocess
import sys
import traceback
import uuid
from functools import partial
from pathlib import Path

# La app corre con pythonw (sin consola). En Windows, cada ffmpeg que lanzan yt-dlp
# o metadatos.py abriría su propia ventana negra; esto hace que se abran ocultos.
if sys.platform == "win32":
    _popen_init_original = subprocess.Popen.__init__

    def _popen_sin_consola(self, *args, **kwargs):
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        _popen_init_original(self, *args, **kwargs)

    subprocess.Popen.__init__ = _popen_sin_consola

from yt_core.rutas import preparar_ffmpeg, recurso

preparar_ffmpeg()

import flet as ft

from ui import estilos
from ui.buscar import Buscador
from ui.clasificar import Clasificador
from yt_core import descarga, metadatos

CARPETA_MUSICA_DEFECTO = Path.home() / "musica" / "yt-descargas"
CARPETA_VIDEOS_DEFECTO = Path.home() / "Videos" / "yt-descargas"
MAX_DESCARGAS_SIMULTANEAS = 3

# Cómo se ve la etiqueta de estado de cada item: (texto, ícono, color).
ESTADOS = {
    "buscando": ("Buscando datos", ft.Icons.SEARCH, ft.Colors.ON_SURFACE_VARIANT),
    "listo": ("Listo", ft.Icons.TASK_ALT, ft.Colors.PRIMARY),
    "esperando": ("En cola", ft.Icons.SCHEDULE, ft.Colors.TERTIARY),
    "descargando": ("Descargando", ft.Icons.DOWNLOAD, ft.Colors.PRIMARY),
    "guardando": ("Guardando", ft.Icons.SAVE, ft.Colors.PRIMARY),
    "completado": ("Completado", ft.Icons.CHECK_CIRCLE, ft.Colors.GREEN),
    "error": ("Error", ft.Icons.ERROR_OUTLINE, ft.Colors.ERROR),
}

RADIO = estilos.RADIO


def sanitizar(nombre):
    nombre = re.sub(r'[\\/:*?"<>|]', "_", nombre).strip()
    return nombre or "sin_titulo"


class Config:
    """Ajustes vigentes: se toma una foto de esto cada vez que se agrega un link a la cola."""

    def __init__(self):
        self.tipo = "audio"
        self.formato = "mp3"
        self.preset = "media"
        self.avanzado = False
        self.bitrate = 192
        self.altura = 720
        self.contenedor = "mp4"
        self.carpeta = CARPETA_MUSICA_DEFECTO
        self.carpeta_manual = False

    def calidad(self):
        if self.tipo == "audio":
            d = {"formato": self.formato, "preset": self.preset}
            if self.avanzado:
                d["bitrate"] = self.bitrate
            return d
        d = {"contenedor": self.contenedor, "preset": self.preset}
        if self.avanzado:
            d["altura"] = self.altura
        return d

    def extension(self):
        return self.formato if self.tipo == "audio" else self.contenedor


class ItemCola:
    def __init__(self, url, tipo, calidad, extension):
        self.id = uuid.uuid4().hex[:8]
        self.url = url
        self.tipo = tipo
        self.calidad = calidad
        self.extension = extension
        self.info = None
        self.meta = {"titulo": "", "artista": "", "album": ""}
        self.portada = (None, None)
        self.estado = "buscando"
        self.mensaje = ""
        self.card = None
        self.chk = None
        self.chip = None
        self.txt_titulo = None
        self.txt_artista = None
        self.txt_album = None
        self.txt_estado = None
        self.barra = None
        self.imagen = None
        self.fila_botones = None


def construir_descargas(page, al_cambiar_cola=lambda cantidad: None):
    cfg = Config()
    semaforo = asyncio.Semaphore(MAX_DESCARGAS_SIMULTANEAS)
    todos_los_items = []

    selector_carpeta = ft.FilePicker()

    lista_cola = ft.ListView(
        expand=True, spacing=10, padding=ft.Padding(0, 2, 0, 12), auto_scroll=False, visible=False,
    )

    txt_carpeta = ft.Text(str(cfg.carpeta), size=13, color=ft.Colors.ON_SURFACE_VARIANT,
                          max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, expand=True,
                          tooltip=str(cfg.carpeta))

    def snack(mensaje, error=False):
        sb = ft.SnackBar(content=ft.Text(mensaje), bgcolor=ft.Colors.ERROR if error else None)
        page.show_dialog(sb)

    # ---------- Ajustes (tipo / formato / calidad / carpeta) ----------

    dd_formato = ft.Dropdown(
        label="Formato", width=120, value=cfg.formato, dense=True, filled=True,
        border=ft.OutlineInputBorder(border_radius=10),
        options=[ft.dropdown.Option(f) for f in descarga.FORMATOS_AUDIO],
    )

    dd_preset = ft.Dropdown(
        label="Calidad", width=140, value=cfg.preset, dense=True, filled=True,
        border=ft.OutlineInputBorder(border_radius=10),
        options=[
            ft.dropdown.Option("mejor", "Mejor"),
            ft.dropdown.Option("media", "Media"),
            ft.dropdown.Option("liviana", "Liviana"),
        ],
    )

    txt_bitrate = estilos.campo("Bitrate (kbps)", str(cfg.bitrate), width=140, visible=False)
    txt_altura = estilos.campo("Resolución (alto, px)", str(cfg.altura), width=170, visible=False)

    sw_avanzado = ft.Switch(label="Avanzado", value=cfg.avanzado)

    def refrescar_campos_avanzados():
        if cfg.tipo == "audio":
            txt_bitrate.visible = cfg.avanzado
            txt_altura.visible = False
        else:
            txt_altura.visible = cfg.avanzado
            txt_bitrate.visible = False
        dd_preset.visible = not cfg.avanzado
        page.update()

    def on_avanzado(e):
        cfg.avanzado = sw_avanzado.value
        refrescar_campos_avanzados()

    def on_tipo(e):
        cfg.tipo = seg_tipo.selected[0]
        if cfg.tipo == "audio":
            dd_formato.options = [ft.dropdown.Option(f) for f in descarga.FORMATOS_AUDIO]
            dd_formato.value = cfg.formato = "mp3"
        else:
            dd_formato.options = [ft.dropdown.Option(f) for f in descarga.CONTENEDORES_VIDEO]
            dd_formato.value = cfg.contenedor = "mp4"
        if not cfg.carpeta_manual:
            cfg.carpeta = CARPETA_MUSICA_DEFECTO if cfg.tipo == "audio" else CARPETA_VIDEOS_DEFECTO
            txt_carpeta.value = txt_carpeta.tooltip = str(cfg.carpeta)
        refrescar_campos_avanzados()

    def on_formato(e):
        if cfg.tipo == "audio":
            cfg.formato = dd_formato.value
        else:
            cfg.contenedor = dd_formato.value

    def on_preset(e):
        cfg.preset = dd_preset.value

    def on_bitrate(e):
        try:
            cfg.bitrate = int(txt_bitrate.value)
        except ValueError:
            pass

    def on_altura(e):
        try:
            cfg.altura = int(txt_altura.value)
        except ValueError:
            pass

    seg_tipo = ft.SegmentedButton(
        selected=[cfg.tipo],
        segments=[
            ft.Segment(value="audio", label="Audio", icon=ft.Icons.MUSIC_NOTE),
            ft.Segment(value="video", label="Video", icon=ft.Icons.VIDEOCAM),
        ],
        on_change=on_tipo,
    )
    dd_formato.on_select = on_formato
    dd_preset.on_select = on_preset
    sw_avanzado.on_change = on_avanzado
    txt_bitrate.on_change = on_bitrate
    txt_altura.on_change = on_altura

    async def elegir_carpeta(e):
        if page.web:
            snack("Elegir carpeta no está disponible en este modo de vista previa.", error=True)
            return
        try:
            ruta = await selector_carpeta.get_directory_path(dialog_title="Elegí la carpeta de destino")
        except Exception:
            snack("Elegir carpeta no está disponible en este modo de vista previa.", error=True)
            return
        if ruta:
            cfg.carpeta = Path(ruta)
            cfg.carpeta_manual = True
            txt_carpeta.value = txt_carpeta.tooltip = str(cfg.carpeta)
            page.update()

    panel_ajustes = ft.Column([
        ft.Row([seg_tipo, dd_formato, dd_preset, txt_bitrate, txt_altura, sw_avanzado],
               wrap=True, spacing=10, run_spacing=8),
        ft.Container(
            padding=ft.Padding(11, 1, 4, 1),
            border_radius=10,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            content=ft.Row([
                ft.Icon(ft.Icons.FOLDER_OUTLINED, size=18, color=estilos.VIOLETA),
                txt_carpeta,
                ft.TextButton("Cambiar", icon=ft.Icons.EDIT_OUTLINED, on_click=elegir_carpeta),
            ], spacing=9),
        ),
    ], horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=8)

    # ---------- Agregar links ----------

    txt_url = ft.TextField(
        hint_text="Pegá un link de YouTube (video o lista)",
        expand=True, filled=True, fill_color=estilos.CAMPO,
        border=ft.OutlineInputBorder(border_radius=12, side=ft.BorderSide(color=ft.Colors.TRANSPARENT)),
        prefix_icon=ft.Icons.LINK,
        on_submit=lambda e: page.run_task(agregar_link),
    )

    async def agregar_link(e=None):
        url = txt_url.value.strip()
        if not url:
            return
        txt_url.value = ""
        page.update()
        try:
            entradas = await asyncio.to_thread(descarga.listar_entradas, url)
        except Exception as exc:
            snack(f"No se pudo leer ese link: {exc}", error=True)
            return
        if not entradas:
            snack("No se encontraron videos en ese link.", error=True)
            return
        agregar_a_cola(entradas)

    def agregar_a_cola(entradas):
        for entrada in entradas:
            item = ItemCola(entrada["url"], cfg.tipo, cfg.calidad(), cfg.extension())
            item.meta["titulo"] = entrada.get("titulo") or entrada.get("title") or ""
            agregar_item_a_cola(item)
            page.run_task(partial(procesar_info, item))

    def descripcion_ajustes():
        return f"como {cfg.tipo} {cfg.extension()}"

    boton_agregar = ft.FilledButton(
        "Agregar", icon=ft.Icons.ADD, height=48,
        on_click=lambda e: page.run_task(agregar_link))

    # ---------- Selección (casillas + "Descargar seleccionados") ----------

    def seleccionables():
        return [it for it in todos_los_items if it.estado == "listo"]

    def seleccionados():
        return [it for it in seleccionables() if it.chk.value]

    def on_seleccionar_todos(e):
        # Si ya están todos marcados, los desmarca; si no, marca todos.
        disponibles = seleccionables()
        marcar = not (disponibles and all(it.chk.value for it in disponibles))
        for it in disponibles:
            it.chk.value = marcar
        actualizar_seleccion()

    chk_todos = ft.Checkbox(label="Seleccionar todos", tristate=True, value=False,
                            on_change=on_seleccionar_todos)
    txt_contador = ft.Text("", size=13, color=ft.Colors.ON_SURFACE_VARIANT)

    async def descargar_seleccionados():
        elegidos = seleccionados()
        if not elegidos:
            snack("No marcaste ningún item.")
            return
        for item in elegidos:
            page.run_task(confirmar_item, item)

    boton_descargar_sel = ft.FilledButton(
        "Descargar seleccionados", icon=ft.Icons.DOWNLOAD_ROUNDED, disabled=True,
        on_click=lambda e: page.run_task(descargar_seleccionados),
    )

    # ---------- Limpiar la lista (completados / errores) ----------

    def items_en(estado):
        return [it for it in todos_los_items if it.estado == estado]

    def quitar_varios(items):
        for it in items:
            if it in todos_los_items:
                todos_los_items.remove(it)
            if it.card in lista_cola.controls:
                lista_cola.controls.remove(it.card)
        actualizar_seleccion()

    boton_quitar_completados = ft.OutlinedButton(
        "Quitar completados", icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
        on_click=lambda e: quitar_varios(items_en("completado")),
    )
    boton_quitar_errores = ft.OutlinedButton(
        "Quitar errores", icon=ft.Icons.ERROR_OUTLINE,
        style=ft.ButtonStyle(color=ft.Colors.ERROR),
        on_click=lambda e: quitar_varios(items_en("error")),
    )

    fila_limpiar = ft.Container(
        visible=False,
        content=ft.Row([
            ft.Icon(ft.Icons.CLEANING_SERVICES_OUTLINED, size=16, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text("Limpiar lista:", size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            boton_quitar_completados,
            boton_quitar_errores,
        ], spacing=8, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
    )

    barra_seleccion = ft.Container(
        visible=False,
        padding=ft.Padding(8, 6, 8, 6),
        border_radius=RADIO,
        bgcolor=ft.Colors.SECONDARY_CONTAINER,
        content=ft.Row([
            chk_todos,
            txt_contador,
            ft.Container(expand=True),
            boton_descargar_sel,
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
    )

    estado_vacio = estilos.estado_vacio(
        ft.Icons.QUEUE_MUSIC, "La cola está vacía",
        "Pegá un link arriba y tocá Agregar. Si es una lista, se cargan todos sus videos.",
    )

    def actualizar_seleccion():
        disponibles = seleccionables()
        marcados = [it for it in disponibles if it.chk.value]
        if not marcados:
            chk_todos.value = False
        elif len(marcados) == len(disponibles):
            chk_todos.value = True
        else:
            chk_todos.value = None
        chk_todos.disabled = not disponibles
        if disponibles:
            txt_contador.value = f"{len(marcados)} de {len(disponibles)} marcados"
        else:
            txt_contador.value = "Nada listo para descargar todavía"
        boton_descargar_sel.content = (
            f"Descargar seleccionados ({len(marcados)})" if marcados else "Descargar seleccionados")
        boton_descargar_sel.disabled = not marcados
        n_completados = len(items_en("completado"))
        n_errores = len(items_en("error"))
        boton_quitar_completados.content = f"Quitar completados ({n_completados})"
        boton_quitar_completados.visible = n_completados > 0
        boton_quitar_errores.content = f"Quitar errores ({n_errores})"
        boton_quitar_errores.visible = n_errores > 0
        fila_limpiar.visible = bool(n_completados or n_errores)
        hay_items = bool(todos_los_items)
        barra_seleccion.visible = hay_items
        lista_cola.visible = hay_items
        estado_vacio.visible = not hay_items
        al_cambiar_cola(len(todos_los_items) - n_completados)
        page.update()

    # ---------- Construcción visual de cada item ----------

    def construir_chip(estado):
        texto, icono, color = ESTADOS.get(estado, ESTADOS["buscando"])
        return ft.Container(
            padding=ft.Padding(8, 3, 10, 3),
            border_radius=20,
            bgcolor=ft.Colors.with_opacity(0.15, color),
            content=ft.Row([
                ft.Icon(icono, size=14, color=color),
                ft.Text(texto, size=12, color=color, weight=ft.FontWeight.W_600),
            ], spacing=4, tight=True),
        )

    def construir_card(item):
        item.chk = ft.Checkbox(value=False, disabled=True, on_change=lambda e: actualizar_seleccion())
        item.imagen = ft.Container(
            width=96, height=96, border_radius=10, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            content=ft.Icon(ft.Icons.MUSIC_NOTE if item.tipo == "audio" else ft.Icons.VIDEOCAM,
                             size=32, color=ft.Colors.ON_SURFACE_VARIANT),
            alignment=ft.Alignment.CENTER,
        )
        item.chip = ft.Container(content=construir_chip(item.estado))
        item.txt_titulo = estilos.campo("Título", item.meta["titulo"])
        item.txt_artista = estilos.campo("Artista", item.meta["artista"], expand=True)
        item.txt_album = estilos.campo("Álbum", item.meta["album"], expand=True)
        item.txt_estado = ft.Text("Buscando información...", size=12, color=ft.Colors.ON_SURFACE_VARIANT,
                                  expand=True, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)
        item.barra = ft.ProgressBar(value=None, bar_height=6, border_radius=3)
        item.fila_botones = ft.Row([], spacing=4, tight=True)

        encabezado = ft.Row([
            item.chip,
            ft.Text(item.extension.upper(), size=11, color=ft.Colors.ON_SURFACE_VARIANT,
                    weight=ft.FontWeight.W_600),
            ft.Container(expand=True),
            ft.IconButton(ft.Icons.CLOSE, icon_size=18, tooltip="Quitar de la lista",
                          on_click=lambda e: quitar_item(item)),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        item.card = estilos.tarjeta(
            padding=ft.Padding(6, 10, 14, 14),
            hover=True,
            contenido=ft.Row([
                item.chk,
                ft.Column([
                    encabezado,
                    ft.Row([
                        item.imagen,
                        ft.Column([
                            item.txt_titulo,
                            ft.Row([item.txt_artista, item.txt_album], spacing=8),
                        ], spacing=8, expand=True,
                           horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                    ], spacing=14, vertical_alignment=ft.CrossAxisAlignment.START),
                    item.barra,
                    ft.Row([item.txt_estado, item.fila_botones], spacing=8,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ], spacing=10, expand=True),
            ], spacing=2, vertical_alignment=ft.CrossAxisAlignment.START),
        )
        return item.card

    def agregar_item_a_cola(item):
        todos_los_items.append(item)
        card = construir_card(item)
        lista_cola.controls.insert(0, card)
        actualizar_seleccion()

    def quitar_item(item):
        if item in todos_los_items:
            todos_los_items.remove(item)
        if item.card in lista_cola.controls:
            lista_cola.controls.remove(item.card)
        actualizar_seleccion()

    def set_estado(item, texto, color=None):
        item.txt_estado.value = texto
        item.txt_estado.color = color or ft.Colors.ON_SURFACE_VARIANT
        item.chip.content = construir_chip(item.estado)
        # Solo se pueden marcar los items listos para descargar.
        item.chk.disabled = item.estado != "listo"
        if item.estado != "listo":
            item.chk.value = False
        actualizar_seleccion()

    def mostrar_botones_listo(item):
        item.fila_botones.controls = [
            ft.FilledTonalButton("Descargar", icon=ft.Icons.DOWNLOAD,
                                 on_click=lambda e: page.run_task(confirmar_item, item)),
        ]
        page.update()

    def mostrar_reintentar(item, accion):
        item.fila_botones.controls = [
            ft.FilledTonalButton("Reintentar", icon=ft.Icons.REFRESH,
                                 on_click=lambda e: page.run_task(accion, item)),
        ]
        page.update()

    async def procesar_info(item):
        item.estado = "buscando"
        item.barra.value = None
        item.fila_botones.controls = []
        set_estado(item, "Buscando información...")
        try:
            info = await asyncio.to_thread(descarga.info_completa, item.url)
            item.info = info
            propuesta = metadatos.proponer_metadatos(info)
            item.meta = {"titulo": propuesta["titulo"], "artista": propuesta["artista"], "album": propuesta["album"]}
            item.txt_titulo.value = item.meta["titulo"]
            item.txt_artista.value = item.meta["artista"]
            item.txt_album.value = item.meta["album"]

            portada_bytes, portada_mime = await asyncio.to_thread(metadatos.descargar_portada, propuesta["portada_url"])
            item.portada = (portada_bytes, portada_mime)
            if propuesta["portada_url"]:
                item.imagen.content = ft.Image(src=propuesta["portada_url"], fit=ft.BoxFit.COVER,
                                                border_radius=10, width=96, height=96)

            item.estado = "listo"
            item.barra.value = 0
            item.chk.value = True  # recién listo: queda marcado para "Descargar seleccionados"
            set_estado(item, "Revisá los datos antes de guardar")
            mostrar_botones_listo(item)
        except Exception as exc:
            item.estado = "error"
            item.barra.value = 0
            set_estado(item, f"No se pudo obtener la información: {exc}", ft.Colors.ERROR)
            mostrar_reintentar(item, procesar_info)

    async def confirmar_item(item):
        item.meta = {
            "titulo": item.txt_titulo.value.strip(),
            "artista": item.txt_artista.value.strip(),
            "album": item.txt_album.value.strip(),
        }
        item.txt_titulo.disabled = True
        item.txt_artista.disabled = True
        item.txt_album.disabled = True
        await ejecutar_descarga(item)

    async def ejecutar_descarga(item):
        item.fila_botones.controls = []
        item.estado = "esperando"
        set_estado(item, "Esperando turno para descargar...")

        async with semaforo:
            try:
                await descargar_y_guardar(item)
            except Exception as exc:
                item.estado = "error"
                set_estado(item, f"Error: {exc}", ft.Colors.ERROR)
                mostrar_reintentar(item, ejecutar_descarga)
                traceback.print_exc()

    async def descargar_y_guardar(item):
        item.estado = "descargando"
        item.barra.value = 0
        set_estado(item, "Descargando...")

        def on_progreso(d):
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                if total:
                    item.barra.value = d.get("downloaded_bytes", 0) / total
                    item.txt_estado.value = f"Descargando... {item.barra.value:.0%}"
                else:
                    item.barra.value = None
                    item.txt_estado.value = "Descargando..."
            elif d.get("status") == "finished":
                item.barra.value = 1
                item.txt_estado.value = "Convirtiendo..."
            item.card.update()

        carpeta_tmp = cfg.carpeta / "_tmp"
        ruta_cruda, info = await asyncio.to_thread(
            descarga.descargar, item.url, carpeta_tmp, item.tipo, item.calidad, on_progreso)

        item.estado = "guardando"
        set_estado(item, "Guardando metadatos...")

        cfg.carpeta.mkdir(parents=True, exist_ok=True)
        base = sanitizar(f"{item.meta['artista']} - {item.meta['titulo']}" if item.meta["artista"] else item.meta["titulo"])
        destino = cfg.carpeta / f"{base}.{item.extension}"
        contador = 1
        while destino.exists():
            destino = cfg.carpeta / f"{base} ({contador}).{item.extension}"
            contador += 1

        await asyncio.to_thread(
            metadatos.embeber_metadatos, ruta_cruda, destino, item.meta, item.portada, item.extension)
        ruta_cruda.unlink(missing_ok=True)

        item.estado = "completado"
        item.barra.value = 1
        item.barra.color = ft.Colors.GREEN
        set_estado(item, f"Guardado como {destino.name}", ft.Colors.GREEN)
        item.fila_botones.controls = []
        page.update()

    panel_descarga = estilos.tarjeta(ft.Column([
        estilos.encabezado(
            "Descargar", "Guardá música y videos de YouTube con los datos que elijas.",
            ft.Icons.DOWNLOAD_ROUNDED,
        ),
        panel_ajustes,
        ft.Row([txt_url, boton_agregar], spacing=10),
    ], horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=11),
        hero=True, hover=True)

    vista = ft.Column([
        panel_descarga,
        barra_seleccion,
        fila_limpiar,
        lista_cola,
        estado_vacio,
    ], expand=True, spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    return vista, agregar_a_cola, descripcion_ajustes


async def main(page: ft.Page):
    page.title = "yt-descargas"
    page.theme = ft.Theme(color_scheme_seed=estilos.ACENTO)
    page.theme_mode = ft.ThemeMode.DARK
    locale = ft.Locale("es", "AR")
    page.locale_configuration = ft.LocaleConfiguration(current_locale=locale, supported_locales=[locale])
    page.window.width = 1100
    page.window.height = 820
    page.window.min_width = 900
    page.window.min_height = 640
    page.padding = 0
    page.bgcolor = estilos.FONDO

    icono = Path(recurso("assets/icono.ico"))
    if icono.is_file() and not page.web:
        page.window.icon = str(icono)
    logo = Path(recurso("assets/icono.png"))
    icono_alternativo = estilos.icono_gradiente(ft.Icons.HEADPHONES, 40, 23)
    imagen = ft.Image(src="/icono.png" if page.web else str(logo),
                      width=40, height=40, border_radius=10, error_content=icono_alternativo)
    marca = ft.Container(
        padding=ft.Padding(0, 20, 0, 22),
        content=ft.Column([
            imagen if logo.is_file() else icono_alternativo,
            ft.Text("yt-descargas", size=15, weight=ft.FontWeight.BOLD),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10, tight=True),
    )

    iconos_descargar = (ft.Icon(ft.Icons.DOWNLOAD_OUTLINED), ft.Icon(ft.Icons.DOWNLOAD_ROUNDED))
    pendientes = 0

    def actualizar_badge(cantidad):
        nonlocal pendientes
        if cantidad != pendientes:
            pendientes = cantidad
            for icono in iconos_descargar:
                icono.badge = ft.Badge(label=str(cantidad)) if cantidad else None

    descargar, agregar_a_cola, descripcion_ajustes = construir_descargas(page, actualizar_badge)
    clasificar = Clasificador(page).vista
    descargar.visible = clasificar.visible = False

    def mostrar_seccion(indice):
        if indice == 0:
            buscador.actualizar_seleccion()
        else:
            buscador.detener_muestra()
        rail.selected_index = indice
        for i, vista in enumerate(vistas):
            vista.visible = i == indice

    async def navegar(e):
        mostrar_seccion(e.control.selected_index)

    async def ir_a_descargar(_):
        mostrar_seccion(1)

    buscador = Buscador(page, agregar_a_cola, ir_a_descargar, descripcion_ajustes=descripcion_ajustes)
    vistas = [buscador.vista, descargar, clasificar]

    rail = ft.NavigationRail(
        destinations=[
            ft.NavigationRailDestination(icon=ft.Icons.SEARCH,
                                         selected_icon=ft.Icons.MANAGE_SEARCH, label="Buscar"),
            ft.NavigationRailDestination(icon=iconos_descargar[0],
                                         selected_icon=iconos_descargar[1], label="Descargar"),
            ft.NavigationRailDestination(icon=ft.Icons.LIBRARY_MUSIC_OUTLINED,
                                         selected_icon=ft.Icons.LIBRARY_MUSIC, label="Clasificar"),
        ],
        selected_index=0, extended=True, min_extended_width=150, group_alignment=-1,
        indicator_color="#3D2F59", bgcolor=estilos.RAIL, leading=marca, on_change=navegar,
    )
    page.add(ft.Row([
        rail,
        ft.VerticalDivider(width=1, color=estilos.BORDE),
        ft.Container(
            content=ft.Column(vistas, spacing=0,
                              horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            expand=True, padding=ft.Padding(19, 16, 19, 13),
        ),
    ], expand=True, spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH))


if __name__ == "__main__":
    if "--web" in sys.argv[1:]:
        ft.run(main, view=ft.AppView.WEB_BROWSER, host="127.0.0.1", port=8551, assets_dir=recurso("assets"))
    else:
        ft.run(main, assets_dir=recurso("assets"))
