"""Pantalla de búsqueda, selección y escucha de resultados de YouTube."""
import asyncio
import sys
import wave
from functools import partial

import flet as ft

from yt_core import buscar as core, descarga

from . import estilos

POR_PAGINA = 20
MINIMO_VISIBLES = 12  # si los filtros esconden casi todo, se traen más páginas solas
MAX_PAGINAS_SEGUIDAS = 4
LIMITE_SET = 20 * 60
SUGERENCIAS = ("Sara Landry Heaven", "Amelie Lens Feel It", "KOBOSIL")
ESTIRAR = ft.CrossAxisAlignment.STRETCH


def _vistas(cantidad):
    if cantidad is None:
        return ""
    for divisor, unidad in ((1_000_000_000, "mil M"), (1_000_000, "M"), (1000, "mil")):
        if cantidad >= divisor:
            abreviado = f"{cantidad / divisor:.1f}".removesuffix(".0").replace(".", ",")
            return f"{abreviado} {unidad} vistas"
    return "1 vista" if cantidad == 1 else f"{cantidad} vistas"


def _pastilla(texto, fondo=estilos.CAMPO, color=estilos.TEXTO_SUAVE, **opciones):
    return ft.Container(
        content=ft.Text(texto, size=11, color=color, weight=ft.FontWeight.W_600),
        bgcolor=fondo, border_radius=20, padding=ft.Padding(7, 3, 7, 3), **opciones,
    )


def _preparar_audio(url):
    ruta = core.preparar_muestra(url)
    with wave.open(str(ruta), "rb") as wav:
        return ruta, wav.getnframes() / wav.getframerate()


class TarjetaResultado:
    def __init__(self, pantalla, resultado):
        self.resultado = resultado
        self.largo = (resultado["duracion"] or 0) > LIMITE_SET
        self.etiquetas = core.etiquetas(resultado["titulo"])
        if self.largo and "Set" not in self.etiquetas:
            self.etiquetas.append("Set")

        id_video = resultado["id"]
        titulo = resultado["titulo"]
        duracion = core.formatear_duracion(resultado["duracion"])
        self.casilla = ft.Checkbox(
            value=False, active_color=estilos.ACENTO, tooltip=f"Seleccionar {titulo}",
            on_change=partial(pantalla.seleccionar, id_video),
        )
        miniatura = ft.Container(
            aspect_ratio=16 / 9, border_radius=11, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            bgcolor=estilos.CAMPO,
            content=ft.Stack([
                ft.Image(
                    src=resultado["miniatura"], fit=ft.BoxFit.COVER,
                    error_content=ft.Container(alignment=ft.Alignment.CENTER,
                                               content=ft.Icon(ft.Icons.MUSIC_NOTE, size=32)),
                ),
                ft.Container(content=self.casilla, left=5, top=5, width=37, height=37,
                             bgcolor="#DB171421", border_radius=9, alignment=ft.Alignment.CENTER),
                _pastilla(duracion, "#E6171421", ft.Colors.WHITE, right=7, bottom=7,
                          visible=bool(duracion)),
            ], fit=ft.StackFit.EXPAND),
        )

        self.en_cola = _pastilla("En la cola", "#203D32", "#A3E6BC", visible=False)
        etiquetas = ft.Row([
            *(_pastilla(nombre) for nombre in self.etiquetas), self.en_cola,
        ], wrap=True, spacing=5, run_spacing=5)
        meta = " · ".join(filter(None, (resultado["canal"], _vistas(resultado["vistas"]))))

        self.escuchar = ft.FilledTonalButton(
            "Escuchar", icon=ft.Icons.PLAY_ARROW, expand=True,
            style=ft.ButtonStyle(padding=ft.Padding(9, 0, 9, 0)),
            on_click=partial(pantalla.escuchar, id_video),
        )
        self.cargando = ft.Container(
            visible=False, expand=True, height=40, alignment=ft.Alignment.CENTER,
            content=ft.ProgressRing(width=21, height=21, stroke_width=2,
                                    semantics_label="Preparando muestra"),
        )
        self.control = estilos.tarjeta(
            ft.Column([
                miniatura,
                ft.Container(
                    height=42,
                    content=ft.Text(titulo, size=15, weight=ft.FontWeight.W_600, max_lines=2,
                                    overflow=ft.TextOverflow.ELLIPSIS, tooltip=titulo),
                ),
                ft.Text(meta, size=12, color=estilos.TEXTO_SUAVE, max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS, tooltip=meta or None),
                etiquetas,
                ft.Row([
                    self.escuchar, self.cargando,
                    ft.IconButton(ft.Icons.OPEN_IN_NEW, icon_size=19, tooltip="Abrir en YouTube",
                                  on_click=partial(pantalla.abrir_video, resultado["url"])),
                    ft.IconButton(ft.Icons.ADD, icon_size=22, tooltip="Agregar a la cola",
                                  on_click=partial(pantalla.agregar_uno, id_video)),
                ], spacing=4),
            ], spacing=7, horizontal_alignment=ESTIRAR),
            hover=True, padding=9, col={"xs": 12, "sm": 6, "md": 4, "xl": 3},
            on_click=partial(pantalla.alternar_seleccion, id_video),
        )
        self.hover = False
        self.control.on_hover = self._al_pasar

    async def _al_pasar(self, e):
        self.hover = e.data == "true"
        self.marcar(self.casilla.value)

    def marcar(self, marcada):
        self.casilla.value = marcada
        color = estilos.VIOLETA if marcada else estilos.BORDE_ACTIVO if self.hover else estilos.BORDE
        self.control.border = ft.Border.all(1, color)

    def mostrar_audio(self, *, preparando=False, sonando=False):
        self.cargando.visible = preparando
        self.escuchar.visible = not preparando
        self.escuchar.icon = ft.Icons.STOP if sonando else ft.Icons.PLAY_ARROW
        self.escuchar.content = "Detener" if sonando else "Escuchar"


class Buscador:
    def __init__(self, page, agregar_a_cola, ir_a_descargar, *, descripcion_ajustes=lambda: ""):
        self.page = page
        self.agregar_a_cola = agregar_a_cola
        self.ir_a_descargar = ir_a_descargar
        self.descripcion_ajustes = descripcion_ajustes
        self.lanzador = ft.UrlLauncher()
        self.tarjetas = {}
        self.seleccionadas = set()
        self.en_cola = set()
        self.consulta = ""
        self.desde = 0
        self.hay_mas = False
        self.error_busqueda = None
        self.muestra = None
        self.fin_muestra = None
        self.limpieza = asyncio.Lock()
        self.muestras_limpias = False
        self._armar_vista()

    def _armar_vista(self):
        self.campo = ft.TextField(
            hint_text="Buscá un tema, artista o pegá un link",
            prefix_icon=ft.Icons.SEARCH, expand=True, text_size=16,
            filled=True, fill_color=estilos.CAMPO,
            border=ft.OutlineInputBorder(border_radius=12),
            on_submit=self.buscar,
        )
        self.boton_buscar = ft.FilledButton(
            "Buscar", icon=ft.Icons.SEARCH, height=50, on_click=self.buscar,
        )
        self.ocultar_sets = ft.Chip(
            label=ft.Text("Ocultar sets largos (+20 min)"), selected=True,
            selected_color="#3D2F59", on_select=self.filtrar,
        )
        self.solo_oficiales = ft.Chip(
            label=ft.Text("Solo oficiales"), selected=False,
            selected_color="#3D2F59", on_select=self.filtrar,
        )
        hero = estilos.tarjeta(ft.Column([
            estilos.encabezado("Buscar en YouTube", "Elegí los temas y mandalos a la cola", ft.Icons.SEARCH),
            ft.Row([self.campo, self.boton_buscar], spacing=9),
            ft.Row([self.ocultar_sets, self.solo_oficiales], wrap=True, spacing=8, run_spacing=4),
        ], spacing=10, horizontal_alignment=ESTIRAR), hero=True, hover=True)

        self.vacio = ft.Container(
            expand=True, alignment=ft.Alignment.CENTER, padding=12,
            content=ft.Column([
                estilos.icono_gradiente(ft.Icons.MANAGE_SEARCH, 76, 38),
                ft.Text("Buscá un tema, artista o lista", size=21, weight=ft.FontWeight.W_600,
                        text_align=ft.TextAlign.CENTER),
                ft.Row([
                    ft.OutlinedButton(texto, on_click=partial(self.sugerir, texto))
                    for texto in SUGERENCIAS
                ], wrap=True, alignment=ft.MainAxisAlignment.CENTER, spacing=8, run_spacing=6),
            ], tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12),
        )
        self.progreso = ft.Row([
            ft.ProgressRing(width=19, height=19, stroke_width=2),
            ft.Text("Buscando…", color=estilos.VIOLETA),
        ], visible=False, spacing=9)
        self.mensaje_error = ft.Text(color="#FFB4BC", expand=True)
        self.error = estilos.tarjeta(ft.Row([
            ft.Icon(ft.Icons.ERROR_OUTLINE, color="#FFB4BC"),
            self.mensaje_error,
            ft.OutlinedButton("Reintentar", icon=ft.Icons.REFRESH, on_click=self.reintentar),
        ], spacing=8), visible=False, padding=10)
        self.grilla = ft.ResponsiveRow(spacing=12, run_spacing=12)
        self.texto_sin_resultados = ft.Text(color=estilos.TEXTO_SUAVE, text_align=ft.TextAlign.CENTER)
        self.sin_resultados = ft.Container(content=self.texto_sin_resultados, padding=20)
        self.cargar_mas = ft.OutlinedButton(
            "Cargar más resultados", icon=ft.Icons.EXPAND_MORE, on_click=self.mas_resultados,
        )
        self.boton_ocultos = ft.TextButton("", icon=ft.Icons.VISIBILITY_OUTLINED,
                                           on_click=self.mostrar_ocultos, visible=False)
        self.lista = ft.Column([
            self.sin_resultados,
            self.grilla,
            ft.Row([self.cargar_mas, self.boton_ocultos], alignment=ft.MainAxisAlignment.CENTER, wrap=True),
        ], expand=True, visible=False, scroll=ft.ScrollMode.AUTO, horizontal_alignment=ESTIRAR)

        self.contador = ft.Text(weight=ft.FontWeight.W_600)
        self.ajustes = ft.Text(color=estilos.TEXTO_SUAVE, size=12, visible=False)
        self.agregar = ft.FilledButton(icon=ft.Icons.ADD, on_click=self.agregar_seleccion)
        self.pie = estilos.tarjeta(ft.Row([
            ft.Column([self.contador, self.ajustes], spacing=2, tight=True),
            ft.Row([
                ft.TextButton("Limpiar selección", on_click=self.limpiar_seleccion),
                self.agregar,
            ], wrap=True, spacing=8, run_spacing=5),
        ], wrap=True, spacing=8, run_spacing=5, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            visible=False, padding=10)
        self.vista = ft.Column([
            hero, self.progreso, self.error, self.vacio, self.lista, self.pie,
        ], expand=True, spacing=10, horizontal_alignment=ESTIRAR)

    async def sugerir(self, texto, _):
        if not self.progreso.visible:
            self.campo.value = texto
            await self._buscar(texto)

    async def buscar(self, _):
        texto = (self.campo.value or "").strip()
        if texto:
            await self._buscar(texto)

    async def mas_resultados(self, _):
        await self._buscar(self.consulta, mas=True)

    async def reintentar(self, _):
        if self.error_busqueda:
            texto, mas = self.error_busqueda
            await self._buscar(texto, mas=mas)

    async def _buscar(self, texto, *, mas=False):
        if self.progreso.visible:
            return
        self.progreso.visible = self.boton_buscar.disabled = self.cargar_mas.disabled = True
        self.error.visible = self.vacio.visible = False
        self.page.update()
        desde = self.desde if mas else 0
        mensaje_error = "No se pudo buscar en YouTube. Revisá tu conexión o probá de nuevo."
        try:
            resultados = await asyncio.to_thread(core.buscar, texto, cantidad=POR_PAGINA, desde=desde)
            paginas = 1
            if resultados is not None and not mas:
                self.consulta = texto
                self.tarjetas.clear()
                self.seleccionadas.clear()
            while (resultados and paginas < MAX_PAGINAS_SEGUIDAS
                   and self._visibles_con(resultados) < MINIMO_VISIBLES):
                siguientes = await asyncio.to_thread(
                    core.buscar, texto, cantidad=POR_PAGINA, desde=desde + paginas * POR_PAGINA)
                paginas += 1
                if not siguientes:
                    break
                resultados = resultados + siguientes
            if resultados is None:
                mensaje_error = "No se pudo leer ese link de YouTube. Revisalo y probá de nuevo."
                entradas = await asyncio.to_thread(descarga.listar_entradas, texto)
                if not entradas:
                    mensaje_error = "No se encontraron videos en ese link."
                    raise ValueError(mensaje_error)
                self._encolar(entradas)
                if (self.campo.value or "").strip() == texto:
                    self.campo.value = ""
            else:
                if not mas:
                    self.detener_muestra()
                self.desde = desde + paginas * POR_PAGINA
                self.hay_mas = bool(resultados)
                for resultado in resultados:
                    id_video = resultado["id"]
                    if id_video not in self.tarjetas:
                        tarjeta = TarjetaResultado(self, resultado)
                        tarjeta.en_cola.visible = id_video in self.en_cola
                        self.tarjetas[id_video] = tarjeta
                self.grilla.controls = [tarjeta.control for tarjeta in self.tarjetas.values()]
            self.error_busqueda = None
        except Exception:
            self.error_busqueda = (texto, mas)
            self.mensaje_error.value = mensaje_error
            self.error.visible = True
        finally:
            self.progreso.visible = self.boton_buscar.disabled = self.cargar_mas.disabled = False
            self._actualizar_resultados()
            self.actualizar_seleccion()
            self.page.update()
        if not mas and self.error_busqueda is None and self.lista.visible:
            await self.lista.scroll_to(offset=0)

    async def filtrar(self, _):
        self._actualizar_resultados()

    def _pasa_filtros(self, duracion, titulo):
        largo = (duracion or 0) > LIMITE_SET
        return (not (self.ocultar_sets.selected and largo)
                and (not self.solo_oficiales.selected or "Oficial" in core.etiquetas(titulo)))

    def _visibles_con(self, resultados):
        """Cuántas tarjetas se verían con los filtros, contando las ya cargadas y las nuevas."""
        ids = {t for t, tarjeta in self.tarjetas.items() if tarjeta.control.visible}
        ids |= {r["id"] for r in resultados if self._pasa_filtros(r["duracion"], r["titulo"])}
        return len(ids)

    async def mostrar_ocultos(self, _):
        self.ocultar_sets.selected = False
        self.solo_oficiales.selected = False
        self._actualizar_resultados()
        self.page.update()

    def _actualizar_resultados(self):
        hay_visibles = False
        for tarjeta in self.tarjetas.values():
            tarjeta.control.visible = (
                not (self.ocultar_sets.selected and tarjeta.largo)
                and (not self.solo_oficiales.selected or "Oficial" in tarjeta.etiquetas)
            )
            hay_visibles |= tarjeta.control.visible
        self.grilla.visible = hay_visibles
        self.lista.visible = bool(self.consulta)
        self.vacio.visible = not (self.consulta or self.progreso.visible or self.error.visible)
        self.sin_resultados.visible = not hay_visibles
        self.texto_sin_resultados.value = (
            "No hay resultados con estos filtros." if self.tarjetas else "No encontramos resultados."
        )
        self.cargar_mas.visible = self.hay_mas and not self.error.visible
        ocultos = sum(not tarjeta.control.visible for tarjeta in self.tarjetas.values())
        self.boton_ocultos.content = (f"Mostrar {ocultos} ocultos por los filtros" if ocultos != 1
                                      else "Mostrar 1 oculto por los filtros")
        self.boton_ocultos.visible = ocultos > 0

    def actualizar_seleccion(self):
        cantidad = len(self.seleccionadas)
        self.pie.visible = bool(cantidad)
        self.contador.value = "1 seleccionado" if cantidad == 1 else f"{cantidad} seleccionados"
        self.agregar.content = f"Agregar {cantidad} a la cola"
        self.ajustes.value = self.descripcion_ajustes()
        self.ajustes.visible = bool(self.ajustes.value)

    async def seleccionar(self, id_video, _):
        self._marcar(id_video, self.tarjetas[id_video].casilla.value)

    async def alternar_seleccion(self, id_video, _):
        self._marcar(id_video, id_video not in self.seleccionadas)

    def _marcar(self, id_video, marcada):
        if marcada:
            self.seleccionadas.add(id_video)
        else:
            self.seleccionadas.discard(id_video)
        self.tarjetas[id_video].marcar(marcada)
        self.actualizar_seleccion()

    async def limpiar_seleccion(self, _):
        self._limpiar_seleccion()

    def _limpiar_seleccion(self):
        for id_video in self.seleccionadas:
            self.tarjetas[id_video].marcar(False)
        self.seleccionadas.clear()
        self.actualizar_seleccion()

    async def agregar_uno(self, id_video, _):
        self._encolar([self.tarjetas[id_video].resultado])
        self._marcar(id_video, False)

    async def agregar_seleccion(self, _):
        if self.seleccionadas:
            entradas = [
                tarjeta.resultado for id_video, tarjeta in self.tarjetas.items()
                if id_video in self.seleccionadas
            ]
            self._encolar(entradas)
            self._limpiar_seleccion()

    def _encolar(self, entradas):
        self.agregar_a_cola(entradas)
        for entrada in entradas:
            if id_video := entrada.get("id"):
                self.en_cola.add(id_video)
                if tarjeta := self.tarjetas.get(id_video):
                    tarjeta.en_cola.visible = True
        cantidad = len(entradas)
        mensaje = ("Se agregó 1 tema a Descargar" if cantidad == 1
                   else f"Se agregaron {cantidad} temas a Descargar")
        self.page.show_dialog(ft.SnackBar(
            content=ft.Text(mensaje), action="Ver", on_action=self.ir_a_descargar, persist=False,
        ))

    async def abrir_video(self, url, _):
        try:
            if not await self.lanzador.launch_url(url):
                self._aviso("No se pudo abrir YouTube.")
        except Exception:
            self._aviso("No se pudo abrir YouTube.")

    def _aviso(self, mensaje):
        self.page.show_dialog(ft.SnackBar(content=ft.Text(mensaje)))

    def detener_muestra(self):
        if self.muestra is None:
            return
        id_video, _ = self.muestra
        self.muestra = None
        if self.fin_muestra is not None:
            self.fin_muestra.cancel()
            self.fin_muestra = None
            try:
                core.detener()
            except RuntimeError as exc:
                self._aviso(f"No se pudo detener la muestra. {exc}")
        self.tarjetas[id_video].mostrar_audio()

    async def escuchar(self, id_video, _):
        era_actual = self.muestra is not None and self.muestra[0] == id_video
        self.detener_muestra()
        if era_actual:
            return
        if sys.platform != "win32":
            self._aviso("Las muestras de audio se pueden escuchar en Windows.")
            return

        tarjeta = self.tarjetas[id_video]
        turno = (id_video, object())
        self.muestra = turno
        tarjeta.mostrar_audio(preparando=True)
        self.page.update()
        try:
            async with self.limpieza:
                if not self.muestras_limpias:
                    await asyncio.to_thread(core.limpiar_muestras)
                    self.muestras_limpias = True
            if self.muestra != turno:
                return
            ruta, duracion = await asyncio.to_thread(_preparar_audio, tarjeta.resultado["url"])
            if self.muestra != turno:
                return
            core.reproducir(ruta)
        except Exception as exc:
            if self.muestra == turno:
                self.detener_muestra()
                self._aviso(f"No se pudo escuchar la muestra. {exc}")
            return

        tarjeta.mostrar_audio(sonando=True)
        self.page.update()
        self.fin_muestra = asyncio.get_running_loop().call_later(duracion, self._terminar_muestra, turno)

    def _terminar_muestra(self, turno):
        if self.muestra == turno:
            self.fin_muestra = None
            self.detener_muestra()
            self.page.update()
