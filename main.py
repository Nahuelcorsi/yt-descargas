"""yt-descargas: interfaz visual para descargar videos/audio de YouTube con yt-dlp,
revisando y corrigiendo los metadatos (artista/título/álbum) antes de guardar.
"""
import asyncio
import re
import traceback
import uuid
from pathlib import Path

import flet as ft

from yt_core import descarga, metadatos

CARPETA_MUSICA_DEFECTO = Path.home() / "musica" / "yt-descargas"
CARPETA_VIDEOS_DEFECTO = Path.home() / "Videos" / "yt-descargas"
MAX_DESCARGAS_SIMULTANEAS = 3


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
        self.txt_titulo = None
        self.txt_artista = None
        self.txt_album = None
        self.txt_estado = None
        self.barra = None
        self.imagen = None
        self.fila_botones = None


def main(page: ft.Page):
    page.title = "yt-descargas"
    page.theme = ft.Theme(color_scheme_seed=ft.Colors.DEEP_PURPLE)
    page.theme_mode = ft.ThemeMode.DARK
    page.window.width = 760
    page.window.height = 860
    page.window.min_width = 560
    page.window.min_height = 600
    page.padding = 0
    page.bgcolor = ft.Colors.SURFACE

    cfg = Config()
    semaforo = asyncio.Semaphore(MAX_DESCARGAS_SIMULTANEAS)

    selector_carpeta = ft.FilePicker()

    lista_cola = ft.ListView(expand=True, spacing=10, padding=16, auto_scroll=False)

    txt_carpeta = ft.Text(str(cfg.carpeta), size=12, color=ft.Colors.ON_SURFACE_VARIANT, selectable=True)

    def snack(mensaje, error=False):
        sb = ft.SnackBar(content=ft.Text(mensaje), bgcolor=ft.Colors.ERROR if error else None)
        page.overlay.append(sb)
        sb.open = True
        page.update()

    # ---------- Ajustes (tipo / formato / calidad / carpeta) ----------

    dd_formato = ft.Dropdown(
        label="Formato",
        width=130,
        value=cfg.formato,
        options=[ft.dropdown.Option(f) for f in descarga.FORMATOS_AUDIO],
    )

    dd_preset = ft.Dropdown(
        label="Calidad",
        width=150,
        value=cfg.preset,
        options=[
            ft.dropdown.Option("mejor", "Mejor"),
            ft.dropdown.Option("media", "Media"),
            ft.dropdown.Option("liviana", "Liviana"),
        ],
    )

    txt_bitrate = ft.TextField(label="Bitrate (kbps)", width=140, value=str(cfg.bitrate), visible=False)
    txt_altura = ft.TextField(label="Resolución (alto, px)", width=170, value=str(cfg.altura), visible=False)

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
        cfg.tipo = dd_tipo.value
        if cfg.tipo == "audio":
            dd_formato.options = [ft.dropdown.Option(f) for f in descarga.FORMATOS_AUDIO]
            dd_formato.value = cfg.formato = "mp3"
        else:
            dd_formato.options = [ft.dropdown.Option(f) for f in descarga.CONTENEDORES_VIDEO]
            dd_formato.value = cfg.contenedor = "mp4"
        if not cfg.carpeta_manual:
            cfg.carpeta = CARPETA_MUSICA_DEFECTO if cfg.tipo == "audio" else CARPETA_VIDEOS_DEFECTO
            txt_carpeta.value = str(cfg.carpeta)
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

    dd_tipo = ft.Dropdown(
        label="Contenido",
        width=140,
        value=cfg.tipo,
        options=[ft.dropdown.Option("audio", "Audio"), ft.dropdown.Option("video", "Video")],
        on_select=on_tipo,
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
            txt_carpeta.value = str(cfg.carpeta)
            page.update()

    panel_ajustes = ft.Container(
        padding=ft.Padding(16, 12, 16, 12),
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        content=ft.Column(
            spacing=10,
            controls=[
                ft.Row([dd_tipo, dd_formato, dd_preset, txt_bitrate, txt_altura, sw_avanzado],
                       wrap=True, spacing=12),
                ft.Row([
                    ft.Icon(ft.Icons.FOLDER_OPEN, size=18, color=ft.Colors.ON_SURFACE_VARIANT),
                    txt_carpeta,
                    ft.TextButton("Elegir carpeta...", on_click=elegir_carpeta),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ],
        ),
    )

    # ---------- Agregar links ----------

    txt_url = ft.TextField(
        label="Pegá un link de YouTube (video o lista)",
        expand=True,
        on_submit=lambda e: page.run_task(agregar_link),
        prefix_icon=ft.Icons.LINK,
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
        for entrada in entradas:
            item = ItemCola(entrada["url"], cfg.tipo, cfg.calidad(), cfg.extension())
            item.meta["titulo"] = entrada.get("title") or ""
            agregar_item_a_cola(item)
            page.run_task(procesar_info, item)

    boton_agregar = ft.FilledButton("Agregar", icon=ft.Icons.ADD, on_click=lambda e: page.run_task(agregar_link))

    # ---------- Construcción visual de cada item ----------

    def construir_card(item):
        item.imagen = ft.Container(
            width=84, height=84, border_radius=8, bgcolor=ft.Colors.SURFACE_CONTAINER,
            content=ft.Icon(ft.Icons.MUSIC_NOTE if item.tipo == "audio" else ft.Icons.VIDEOCAM,
                             color=ft.Colors.ON_SURFACE_VARIANT),
            alignment=ft.Alignment.CENTER,
        )
        item.txt_titulo = ft.TextField(label="Título", value=item.meta["titulo"], dense=True)
        item.txt_artista = ft.TextField(label="Artista", value=item.meta["artista"], dense=True)
        item.txt_album = ft.TextField(label="Álbum", value=item.meta["album"], dense=True)
        item.txt_estado = ft.Text("Buscando información...", size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        item.barra = ft.ProgressBar(value=None, width=None)
        item.fila_botones = ft.Row([], spacing=8)

        item.card = ft.Card(
            content=ft.Container(
                padding=12,
                content=ft.Column([
                    ft.Row([
                        item.imagen,
                        ft.Column([item.txt_titulo, item.txt_artista, item.txt_album], spacing=4, expand=True),
                    ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
                    item.barra,
                    ft.Row([item.txt_estado], alignment=ft.MainAxisAlignment.START),
                    item.fila_botones,
                ], spacing=8),
            ),
        )
        return item.card

    todos_los_items = []

    def agregar_item_a_cola(item):
        todos_los_items.append(item)
        card = construir_card(item)
        lista_cola.controls.insert(0, card)
        page.update()

    def quitar_item(item):
        if item.card in lista_cola.controls:
            lista_cola.controls.remove(item.card)
            page.update()

    def set_estado(item, texto, color=None):
        item.txt_estado.value = texto
        item.txt_estado.color = color or ft.Colors.ON_SURFACE_VARIANT
        page.update()

    def mostrar_botones_listo(item):
        item.fila_botones.controls = [
            ft.FilledButton("Descargar y guardar", icon=ft.Icons.DOWNLOAD,
                             on_click=lambda e: page.run_task(confirmar_item, item)),
            ft.TextButton("Quitar", icon=ft.Icons.CLOSE, on_click=lambda e: quitar_item(item)),
        ]
        page.update()

    async def procesar_info(item):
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
                                                border_radius=8, width=84, height=84)

            item.estado = "listo"
            item.barra.value = 0
            set_estado(item, "Listo - revisá los datos antes de guardar", ft.Colors.PRIMARY)
            mostrar_botones_listo(item)
        except Exception as exc:
            item.estado = "error"
            set_estado(item, f"Error al obtener información: {exc}", ft.Colors.ERROR)
            item.fila_botones.controls = [
                ft.FilledButton("Reintentar", icon=ft.Icons.REFRESH,
                                 on_click=lambda e: page.run_task(procesar_info, item)),
                ft.TextButton("Quitar", icon=ft.Icons.CLOSE, on_click=lambda e: quitar_item(item)),
            ]
            page.update()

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
        set_estado(item, "En cola para descargar...", ft.Colors.ON_SURFACE_VARIANT)
        page.update()

        async with semaforo:
            try:
                await descargar_y_guardar(item)
            except Exception as exc:
                item.estado = "error"
                set_estado(item, f"Error: {exc}", ft.Colors.ERROR)
                item.fila_botones.controls = [
                    ft.FilledButton("Reintentar", icon=ft.Icons.REFRESH,
                                     on_click=lambda e: page.run_task(ejecutar_descarga, item)),
                    ft.TextButton("Quitar", icon=ft.Icons.CLOSE, on_click=lambda e: quitar_item(item)),
                ]
                page.update()
                traceback.print_exc()

    async def descargar_y_guardar(item):
        item.estado = "descargando"
        item.barra.value = 0
        set_estado(item, "Descargando...", ft.Colors.PRIMARY)

        def on_progreso(d):
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                if total:
                    item.barra.value = d.get("downloaded_bytes", 0) / total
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
        set_estado(item, "Guardando metadatos...", ft.Colors.PRIMARY)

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
        set_estado(item, f"Completado -> {destino.name}", ft.Colors.GREEN)
        item.fila_botones.controls = [
            ft.TextButton("Quitar de la lista", icon=ft.Icons.CHECK_CIRCLE, on_click=lambda e: quitar_item(item)),
        ]
        page.update()

    async def guardar_todos_los_pendientes(e):
        pendientes = [it for it in todos_los_items if it.estado == "listo"]
        if not pendientes:
            snack("No hay items listos para guardar.")
            return
        for item in pendientes:
            page.run_task(confirmar_item, item)

    boton_guardar_todos = ft.OutlinedButton(
        "Guardar todos los pendientes", icon=ft.Icons.SAVE,
        on_click=lambda e: page.run_task(guardar_todos_los_pendientes),
    )

    page.add(
        ft.Column(
            expand=True,
            spacing=0,
            controls=[
                ft.Container(
                    padding=ft.Padding(16, 16, 16, 8),
                    content=ft.Text("yt-descargas", size=22, weight=ft.FontWeight.BOLD),
                ),
                panel_ajustes,
                ft.Container(
                    padding=ft.Padding(16, 12, 16, 4),
                    content=ft.Row([txt_url, boton_agregar], spacing=8,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ),
                ft.Container(padding=ft.Padding(16, 0, 16, 0), content=boton_guardar_todos),
                lista_cola,
            ],
        )
    )
    refrescar_campos_avanzados()


if __name__ == "__main__":
    ft.run(main)
