"""Pantalla de análisis y organización de música."""

import asyncio
import re
import time
from collections import Counter
from datetime import date, datetime
from functools import partial
from pathlib import Path

import flet as ft

from yt_core import clasificar as core

from . import estilos

TODAS = ""
PAPELERA = "\0papelera"
NUEVA = "\0nueva"
ORIGENES = {"archivo": "Archivo", "online": "Internet", "nombre": "Nombre"}


def _texto_corto(valor, **opciones):
    return ft.Text(valor, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, **opciones)


def _fecha_descarga(fecha, hoy):
    descargada = datetime.fromtimestamp(fecha).date()
    dias = (hoy - descargada).days
    if dias == 0:
        return "Hoy"
    if dias == 1:
        return "Ayer"
    if 2 <= dias <= 30:
        return f"hace {dias} días"
    return descargada.strftime("%d/%m/%Y")


def _opciones_carpetas(nombres, alternativas=()):
    grupos = {nombre.casefold(): nombre for nombre in nombres}
    for alternativa in alternativas:
        if alternativa:
            grupos.setdefault(alternativa.casefold(), alternativa)
    return [
        *(ft.DropdownOption(key=nombre, text=nombre) for nombre in grupos.values()),
        ft.DropdownOption(key=NUEVA, text="Nueva carpeta…"),
    ]


class FilaCancion:
    def __init__(self, pantalla, indice, cancion):
        self.cancion = cancion
        self.titulo = _texto_corto(cancion.titulo, weight=ft.FontWeight.W_600, size=15,
                                   tooltip=cancion.titulo)
        self.artista = _texto_corto(cancion.artista or "Sin artista", color=estilos.TEXTO_SUAVE,
                                    size=12, tooltip=cancion.artista)
        self.fecha = ft.Text(size=11, color=estilos.TEXTO_SUAVE, visible=False)
        origen = ft.Text(ORIGENES.get(cancion.origen_datos, ""), color=estilos.VIOLETA, size=11)
        self.genero = estilos.campo("Género", cancion.genero, expand=True)
        self.anio = estilos.campo("Año", cancion.anio, width=74)
        self.genero.on_blur = self.genero.on_submit = partial(pantalla.editar_tags, indice)
        self.anio.on_blur = self.anio.on_submit = partial(pantalla.editar_tags, indice)
        self.carpeta = ft.Dropdown(
            label="Carpeta", value=cancion.destino, expand=2, dense=True, filled=True,
            border=ft.OutlineInputBorder(border_radius=10), text_size=13, menu_width=250, menu_height=280,
            content_padding=ft.Padding(10, 8, 8, 8), on_select=partial(pantalla.elegir_destino, indice),
        )
        self.seleccion = ft.Checkbox(tooltip=f"Seleccionar {cancion.titulo}",
                                    on_change=partial(pantalla.seleccionar, indice))
        self.papelera = ft.IconButton(on_click=partial(pantalla.marcar_papelera, indice))
        self.control = ft.Container(
            key=f"cancion-{indice}", border_radius=12, padding=ft.Padding(7, 3, 9, 8),
            border=ft.Border.all(1, estilos.BORDE),
            content=ft.Column([
                ft.Row([
                    self.seleccion,
                    ft.Column([self.titulo, self.artista], spacing=1, expand=True),
                    self.fecha, origen, self.papelera,
                ], spacing=4),
                ft.Row([self.genero, self.anio, self.carpeta], spacing=7),
            ], spacing=2),
        )
        self.actualizar_estado(indice in pantalla.seleccionadas)

    def actualizar_estado(self, seleccionada):
        marcada = self.cancion.eliminar
        estilo = ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH) if marcada else None
        self.titulo.style = self.artista.style = estilo
        self.titulo.color = "#FFB4BC" if marcada else None
        self.control.bgcolor = "#35202B" if marcada else estilos.TARJETA
        self.seleccion.value = seleccionada
        self.seleccion.disabled = self.genero.disabled = self.anio.disabled = self.carpeta.disabled = marcada
        self.carpeta.value = self.cancion.destino
        self.papelera.icon = ft.Icons.RESTORE_FROM_TRASH if marcada else ft.Icons.DELETE_OUTLINE
        self.papelera.icon_color = "#FFB4BC" if marcada else estilos.TEXTO_SUAVE
        self.papelera.tooltip = "Restaurar" if marcada else "Marcar para la papelera"

    def cargar_opciones(self, grupos):
        alternativas = [core.nombre_carpeta(g) for g in self.cancion.generos_alternativos]
        self.carpeta.options = _opciones_carpetas(grupos, alternativas)


class Clasificador:
    def __init__(self, page):
        self.page = page
        self.base = None
        self.canciones = []
        self.indices_por_orden = {"artista": [], "recientes": []}
        self.filas = {}
        self.manuales = set()
        self.creadas = set()
        self.seleccionadas = set()
        self.grupos = {}
        self.opciones = ()
        self.criterio = "genero"
        self.filtro = TODAS
        self.pagina = 0
        self.ocupada = False
        self.selector_carpeta = ft.FilePicker()
        self._armar_vista()

    def _armar_vista(self):
        self.carpeta = estilos.campo(
            "Carpeta de música", expand=True, hint_text="Pegá la ruta de la carpeta",
            prefix_icon=ft.Icons.FOLDER_OUTLINED, on_submit=self.iniciar_analisis,
        )
        self.recursivo = ft.Checkbox(label="Incluir subcarpetas", value=True)
        self.online = ft.Switch(label="Buscar en internet lo que falta (género y año)", value=True)
        self.analizar = ft.FilledButton("Analizar", icon=ft.Icons.MANAGE_SEARCH, height=44,
                                        on_click=self.iniciar_analisis)
        elegir = ft.OutlinedButton(
            "Elegir carpeta", icon=ft.Icons.FOLDER_OPEN, on_click=self.elegir_carpeta,
            disabled=self.page.web, tooltip="En la vista web, pegá la ruta en el campo" if self.page.web else None,
        )
        self.ajustes = estilos.tarjeta(ft.Column([
            estilos.encabezado("Clasificar música", "Revisá tus temas y organizalos en carpetas.",
                              ft.Icons.LIBRARY_MUSIC),
            ft.Row([self.carpeta, elegir, self.analizar], spacing=9),
            ft.Row([ft.Container(content=self.recursivo, width=165),
                    ft.Container(content=self.online, width=365)], wrap=True, spacing=10, run_spacing=0),
        ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), hero=True, hover=True,
            padding=ft.Padding(16, 12, 16, 7))

        self.texto_progreso = ft.Text("", size=13, color=estilos.VIOLETA)
        self.barra_progreso = ft.ProgressBar(bar_height=4, border_radius=2)
        self.progreso = ft.Column([self.texto_progreso, self.barra_progreso], spacing=5, visible=False,
                                  horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        self.selector = ft.SegmentedButton(
            selected=[self.criterio],
            segments=[ft.Segment(value=k, label=v) for k, v in core.CRITERIOS.items()],
            show_selected_icon=False, on_change=self.cambiar_criterio,
        )
        self.lista_grupos = ft.ListView(expand=True, spacing=1, cache_extent=260)
        self.todas = self._control_grupo(TODAS, "Todas", ft.Icons.LIBRARY_MUSIC)
        self.papelera = self._control_grupo(PAPELERA, "Papelera", ft.Icons.DELETE_OUTLINE)
        grupos = estilos.tarjeta(ft.Column([
            ft.Row([
                ft.Text("Carpetas", weight=ft.FontWeight.W_600, expand=True),
                ft.IconButton(ft.Icons.ADD, tooltip="Crear carpeta",
                              on_click=partial(self.pedir_nombre, None, ())),
            ], spacing=0),
            self.todas[0], ft.Divider(height=5, color=estilos.BORDE),
            self.lista_grupos, self.papelera[0],
        ], spacing=3, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            width=176, padding=8)

        self.busqueda = estilos.campo("Buscar por título o artista", prefix_icon=ft.Icons.SEARCH,
                                     expand=True, on_change=self._reiniciar_lista)
        self.orden = ft.Dropdown(
            label="Orden", value="artista", width=208, dense=True, filled=True,
            border=ft.OutlineInputBorder(border_radius=10), text_size=13,
            options=[
                ft.DropdownOption(key="artista", text="Por artista"),
                ft.DropdownOption(key="recientes", text="Más recientes primero"),
            ],
            on_select=self._reiniciar_lista,
        )
        self.lista = ft.ListView(expand=True, spacing=6, cache_extent=250, build_controls_on_demand=True)
        self.mover_lote = ft.Dropdown(
            label="Mover selección a…", expand=True, dense=True, menu_height=280,
            on_select=self.mover_seleccionadas,
        )
        self.borrar_lote = ft.OutlinedButton("Eliminar", icon=ft.Icons.DELETE_OUTLINE,
                                           on_click=self.eliminar_seleccionadas)
        self.barra_seleccion = ft.Row([self.mover_lote, self.borrar_lote], visible=False, spacing=6)
        self.rango = ft.Text("", size=12, color=estilos.TEXTO_SUAVE, expand=True)
        self.anterior = ft.IconButton(ft.Icons.CHEVRON_LEFT, tooltip="Página anterior",
                                      on_click=partial(self.ir_a_pagina, -1))
        self.siguiente = ft.IconButton(ft.Icons.CHEVRON_RIGHT, tooltip="Página siguiente",
                                       on_click=partial(self.ir_a_pagina, 1))
        canciones = ft.Column([
            ft.Row([self.busqueda, self.orden], spacing=8), self.barra_seleccion, self.lista,
            ft.Row([self.rango, self.anterior, self.siguiente], spacing=2),
        ], expand=True, spacing=5, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

        self.resultados = ft.Column([
            ft.Row([self.selector], scroll=ft.ScrollMode.AUTO),
            ft.Row([grupos, canciones], expand=True, spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.STRETCH),
        ], expand=True, spacing=8, visible=False, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.vacio = estilos.estado_vacio(
            ft.Icons.QUEUE_MUSIC, "Tu biblioteca, por carpetas",
            "Elegí una carpeta y analizá los temas para revisar cómo se van a organizar.",
        )
        self.resumen = ft.Text("", size=13, color=estilos.TEXTO_SUAVE, expand=True)
        self.previa = ft.OutlinedButton("Vista previa", icon=ft.Icons.ACCOUNT_TREE_OUTLINED,
                                       on_click=self.ver_previa)
        self.guardar = ft.FilledButton("Guardar y organizar", icon=ft.Icons.DRIVE_FILE_MOVE,
                                       on_click=self.confirmar_guardado)
        self.pie = estilos.tarjeta(ft.Row([self.resumen, self.previa, self.guardar], spacing=8),
                                  padding=10, visible=False)
        self.vista = ft.Column([
            self.ajustes, self.progreso, self.vacio, self.resultados, self.pie,
        ], expand=True, spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    async def elegir_carpeta(self, _):
        if self.page.web:
            return
        try:
            ruta = await self.selector_carpeta.get_directory_path(dialog_title="Elegí tu carpeta de música")
        except Exception as exc:
            self._mensaje("No se pudo abrir el selector", str(exc))
            return
        if ruta:
            self.carpeta.value = ruta

    def _dialogo(self, titulo, contenido, acciones):
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text(titulo), content=contenido, actions=acciones, modal=True,
            actions_alignment=ft.MainAxisAlignment.END,
        ))

    async def _cerrar_dialogo(self, _):
        self.page.pop_dialog()

    def _mensaje(self, titulo, mensaje):
        self._dialogo(titulo, ft.Text(mensaje), [ft.TextButton("Cerrar", on_click=self._cerrar_dialogo)])

    def _ocupar(self, texto, valor=None):
        self.ocupada = self.ajustes.disabled = self.resultados.disabled = self.pie.disabled = True
        self.progreso.visible = True
        self._mostrar_progreso(texto, valor)
        self.page.update()

    def _liberar(self):
        self.ocupada = self.ajustes.disabled = self.resultados.disabled = self.pie.disabled = False
        self.progreso.visible = False
        self.page.update()

    def _mostrar_progreso(self, texto, valor):
        self.texto_progreso.value = texto
        self.barra_progreso.value = valor

    def _progreso_en_hilo(self, accion):
        bucle = asyncio.get_running_loop()
        ultimo_progreso = 0.0

        def mostrar(hechas, total):
            if self.ocupada:
                self._mostrar_progreso(f"{accion} {hechas} de {total}…", hechas / total)
                self.page.update(self.progreso)

        def avanzar(hechas, total):
            nonlocal ultimo_progreso
            ahora = time.monotonic()
            if hechas == total or ahora - ultimo_progreso >= 0.06:
                ultimo_progreso = ahora
                bucle.call_soon_threadsafe(mostrar, hechas, total)

        return avanzar

    async def iniciar_analisis(self, _):
        if self.ocupada:
            return
        ruta = (self.carpeta.value or "").strip().strip('"')
        if not ruta:
            self._mensaje("Elegí una carpeta", "Elegí una carpeta de música o pegá su ruta.")
            return
        recursivo, online = self.recursivo.value, self.online.value
        self._ocupar("Escaneando archivos…")
        try:
            base = await asyncio.to_thread(Path(ruta).expanduser().resolve, strict=True)
            canciones = await asyncio.to_thread(core.escanear, base, recursivo)
            if online and (faltantes := sum(not c.genero or not c.anio for c in canciones)):
                self._mostrar_progreso(f"Buscando datos 0 de {faltantes}…", 0)
                self.page.update(self.progreso)
                await asyncio.to_thread(core.completar_faltantes, canciones,
                                        self._progreso_en_hilo("Buscando datos"))
            self.base = base
            self.carpeta.value = str(base)
            self.ultimo_recursivo = recursivo
            self._cargar(canciones)
        except (OSError, ValueError) as exc:
            self._mensaje("No se pudo analizar la carpeta", str(exc))
        finally:
            self._liberar()

    def _cargar(self, canciones):
        self.canciones = canciones
        # Ordená los índices una vez para conservar la identidad de las filas y selecciones.
        por_artista = sorted(
            range(len(canciones)), key=lambda i: (canciones[i].artista.casefold(), canciones[i].titulo.casefold()),
        )
        self.indices_por_orden = {
            "artista": por_artista,
            "recientes": sorted(por_artista, key=lambda i: canciones[i].fecha, reverse=True),
        }
        self.filas.clear()
        self.manuales.clear()
        self.creadas.clear()
        self.seleccionadas.clear()
        self.busqueda.value = ""
        self.filtro = TODAS
        self.pagina = 0
        recordado = core.criterio_recordado(self.base) if self.base else None
        if recordado:
            self.criterio = recordado
            self.selector.selected = [recordado]
        core.asignar(self.canciones, self.criterio)
        if recordado:
            core.respetar_ubicacion(self.canciones, self.base)
        self.vacio.visible = not canciones
        if not canciones:
            self.vacio.content.controls[1].value = "No encontramos archivos de audio"
            self.vacio.content.controls[2].value = "Elegí otra carpeta o incluí las subcarpetas."
        self.resultados.visible = self.pie.visible = bool(canciones)
        self._actualizar_resultados()

    async def cambiar_criterio(self, _):
        nuevo = self.selector.selected[0]
        if nuevo == self.criterio or self.ocupada:
            self.selector.selected = [self.criterio]
            return
        if self.manuales or self.creadas:
            self.selector.selected = [self.criterio]
            self.page.update(self.selector)

            async def confirmar(_):
                self.page.pop_dialog()
                await self._reasignar(nuevo)

            self._dialogo("¿Cambiar el criterio?",
                          ft.Text("Se vuelven a asignar las carpetas y se pierden los destinos elegidos a mano."),
                          [ft.TextButton("Cancelar", on_click=self._cerrar_dialogo),
                           ft.FilledButton("Reasignar", on_click=confirmar)])
        else:
            await self._reasignar(nuevo)

    async def _reasignar(self, criterio):
        self.criterio = criterio
        self.selector.selected = [criterio]
        self.manuales.clear()
        self.creadas.clear()
        core.asignar(self.canciones, criterio)
        if self.base and core.criterio_recordado(self.base) == criterio:
            core.respetar_ubicacion(self.canciones, self.base)
        self.filtro = TODAS
        self.pagina = 0
        self._actualizar_resultados()
        await self._ir_al_inicio()

    def _control_grupo(self, nombre, etiqueta, icono=None):
        contador = ft.Text("0", size=12, color=estilos.TEXTO_SUAVE)
        boton = ft.TextButton(
            content=ft.Row([
                _texto_corto(etiqueta, expand=True, tooltip=etiqueta), contador,
            ], spacing=4),
            icon=icono, expand=True, on_click=partial(self.filtrar, nombre),
            style=ft.ButtonStyle(padding=ft.Padding(5, 0, 5, 0)),
        )
        controles = [boton]
        if nombre not in (TODAS, PAPELERA):
            controles.append(ft.IconButton(
                ft.Icons.DRIVE_FILE_RENAME_OUTLINE, icon_size=16,
                tooltip=f"Renombrar {nombre}", width=28,
                on_click=partial(self.pedir_nombre, nombre, ()),
            ))
        return ft.Row(controles, spacing=0), contador, boton

    def _recontar_grupos(self):
        carpetas = {nombre.casefold(): nombre for nombre in sorted(self.creadas, key=str.casefold)}
        for cancion in self.canciones:
            cancion.destino = carpetas.setdefault(cancion.destino.casefold(), cancion.destino)
        orden = tuple(sorted(carpetas.values(), key=str.casefold))
        nuevas_opciones = orden != self.opciones
        if nuevas_opciones:
            self.opciones = orden
            self.grupos = {nombre: self.grupos.get(nombre) or self._control_grupo(nombre, nombre)
                           for nombre in orden}
            self.lista_grupos.controls = [grupo[0] for grupo in self.grupos.values()]
            self.mover_lote.options = _opciones_carpetas(orden)
        conteos = Counter(c.destino for c in self.canciones if not c.eliminar)
        total_activas = conteos.total()
        self.total_papelera = len(self.canciones) - total_activas
        if self.filtro == PAPELERA and not self.total_papelera:
            self.filtro = TODAS
        if self.filtro not in (TODAS, PAPELERA) and self.filtro not in self.grupos:
            self.filtro = TODAS
        self.papelera[0].visible = bool(self.total_papelera)
        conteos[TODAS] = len(self.canciones)
        conteos[PAPELERA] = self.total_papelera
        for nombre, (_, contador, boton) in [(TODAS, self.todas), *self.grupos.items(), (PAPELERA, self.papelera)]:
            texto = f"· {conteos[nombre]}"
            if contador.value != texto:
                contador.value = texto
            fondo = "#3D2F59" if nombre == self.filtro else None
            if boton.style.bgcolor != fondo:
                boton.style = ft.ButtonStyle(bgcolor=fondo, padding=ft.Padding(5, 0, 5, 0))
        return nuevas_opciones

    def _actualizar_lista(self, opciones_cambiaron=False):
        ver_fechas = self.criterio == "recientes"
        self.orden.visible = not ver_fechas
        orden = "recientes" if ver_fechas else self.orden.value
        buscado = (self.busqueda.value or "").strip().casefold()
        coincidencias = []
        for indice in self.indices_por_orden[orden]:
            cancion = self.canciones[indice]
            if self.filtro != TODAS and self.filtro != (PAPELERA if cancion.eliminar else cancion.destino):
                continue
            if buscado and buscado not in cancion.titulo.casefold() and buscado not in cancion.artista.casefold():
                continue
            coincidencias.append(indice)
        # Cada Dropdown tiene sus propios controles. Acotá el trabajo cuando hay muchas carpetas.
        tamano = max(6, min(30, 1400 // (len(self.opciones) + 1)))
        total = len(coincidencias)
        ultima = max(0, (total - 1) // tamano)
        self.pagina = min(ultima, max(0, self.pagina))
        inicio = self.pagina * tamano
        visibles = coincidencias[inicio:inicio + tamano]
        nuevas = {}
        hoy = date.today() if ver_fechas else None
        for indice in visibles:
            fila = self.filas.get(indice)
            if fila is None:
                fila = FilaCancion(self, indice, self.canciones[indice])
                fila.cargar_opciones(self.opciones)
            elif opciones_cambiaron:
                fila.cargar_opciones(self.opciones)
            if fila.carpeta.value != fila.cancion.destino:
                fila.carpeta.value = fila.cancion.destino
            fila.fecha.visible = ver_fechas
            if hoy is not None:
                fila.fecha.value = _fecha_descarga(fila.cancion.fecha, hoy)
            nuevas[indice] = fila
        if list(self.filas) != visibles or not self.lista.controls:
            self.lista.controls = [fila.control for fila in nuevas.values()] or [
                ft.Container(padding=16, content=ft.Text("No hay canciones en esta vista.",
                                                         color=estilos.TEXTO_SUAVE)),
            ]
        self.filas = nuevas
        if total > 1:
            self.rango.value = f"{inicio + 1}–{inicio + len(visibles)} de {total} canciones"
        else:
            self.rango.value = "1 canción" if total else "0 canciones"
        self.anterior.disabled = self.pagina == 0
        self.siguiente.disabled = self.pagina == ultima
        self.anterior.visible = self.siguiente.visible = ultima > 0

    def _actualizar_seleccion(self):
        cantidad = len(self.seleccionadas)
        self.barra_seleccion.visible = bool(cantidad)
        self.mover_lote.label = f"Mover {cantidad} seleccionadas a…"
        self.borrar_lote.content = f"Eliminar {cantidad}"

    def _actualizar_resultados(self):
        nuevas_opciones = self._recontar_grupos()
        self._actualizar_lista(nuevas_opciones)
        self._actualizar_seleccion()
        activas = [c for c in self.canciones if not c.eliminar]
        movidas = sum(c.ruta != core.destino_para(self.base, c) for c in activas)
        self.resumen.value = (f"{movidas} se mueven · {self.total_papelera} a la papelera"
                              f" · {len(activas) - movidas} quedan igual")

    async def _ir_al_inicio(self):
        self.page.update()
        if self.lista.parent:
            await self.lista.scroll_to(offset=0)

    async def filtrar(self, nombre, _):
        self.filtro = nombre
        self.pagina = 0
        self._actualizar_resultados()
        await self._ir_al_inicio()

    async def _reiniciar_lista(self, _):
        self.pagina = 0
        self._actualizar_lista()
        await self._ir_al_inicio()

    async def ir_a_pagina(self, salto, _):
        self.pagina += salto
        self._actualizar_lista()
        await self._ir_al_inicio()

    def _guardar_tags_fila(self, indice):
        fila = self.filas[indice]
        genero = (fila.genero.value or "").strip()
        anio = (fila.anio.value or "").strip()
        if anio and not re.fullmatch(r"[0-9]{4}", anio):
            fila.anio.error = "Usá 4 dígitos"
            return False
        fila.anio.error = None
        cancion = fila.cancion
        if (cancion.genero, cancion.anio) != (genero, anio):
            cancion.genero, cancion.anio = genero, anio
            if indice not in self.manuales:
                cancion.destino = core.grupo_para(cancion, self.criterio)
            fila.carpeta.value = cancion.destino
        return True

    async def editar_tags(self, indice, _):
        if self.ocupada or indice not in self.filas:
            return
        cancion = self.filas[indice].cancion
        anterior = cancion.destino
        if self._guardar_tags_fila(indice) and cancion.destino != anterior:
            self._actualizar_resultados()

    async def seleccionar(self, indice, _):
        fila = self.filas.get(indice)
        if self.ocupada or fila is None or fila.cancion.eliminar:
            return
        if fila.seleccion.value:
            self.seleccionadas.add(indice)
        else:
            self.seleccionadas.discard(indice)
        self._actualizar_seleccion()

    def _asignar_destino(self, indices, nombre):
        for indice in indices:
            self.canciones[indice].destino = nombre
            self.manuales.add(indice)
        self._actualizar_resultados()

    async def elegir_destino(self, indice, _):
        fila = self.filas.get(indice)
        if fila is None or self.ocupada:
            return
        nombre = fila.carpeta.value
        if nombre == NUEVA:
            fila.carpeta.value = fila.cancion.destino
            self.page.update(fila.carpeta)
            await self.pedir_nombre(None, (indice,), None)
        elif nombre:
            self._asignar_destino((indice,), nombre)

    async def mover_seleccionadas(self, _):
        if self.ocupada:
            return
        nombre = self.mover_lote.value
        self.mover_lote.value = None
        indices = tuple(self.seleccionadas)
        if nombre == NUEVA:
            self.page.update(self.mover_lote)
            await self.pedir_nombre(None, indices, None)
        elif nombre:
            self._asignar_destino(indices, nombre)
            self._limpiar_seleccion()

    def _limpiar_seleccion(self):
        self.seleccionadas.clear()
        for fila in self.filas.values():
            fila.seleccion.value = False
        self._actualizar_seleccion()

    def _marcar(self, indice, eliminar):
        self.canciones[indice].eliminar = eliminar
        self.seleccionadas.discard(indice)
        if fila := self.filas.get(indice):
            fila.actualizar_estado(False)

    async def marcar_papelera(self, indice, _):
        if not self.ocupada:
            self._marcar(indice, not self.canciones[indice].eliminar)
            self._actualizar_resultados()

    async def eliminar_seleccionadas(self, _):
        if not self.ocupada:
            for indice in tuple(self.seleccionadas):
                self._marcar(indice, True)
            self._actualizar_resultados()

    async def pedir_nombre(self, anterior, indices, _):
        if self.ocupada:
            return
        campo = estilos.campo("Nombre de carpeta", anterior or "", autofocus=True)

        async def aceptar(_):
            entrada = (campo.value or "").strip()
            if entrada == anterior:
                self.page.pop_dialog()
                return
            partes = entrada.split("/") if anterior and "/" in anterior else [entrada]
            partes = [core.nombre_carpeta(parte) for parte in partes]
            nombre = "/".join(partes) if all(partes) else ""
            if not nombre:
                campo.error = "Escribí un nombre de carpeta"
                return
            nombre = next((g for g in self.opciones if g != anterior and g.casefold() == nombre.casefold()),
                          nombre)
            self.page.pop_dialog()
            if anterior is not None:
                self.creadas.discard(anterior)
                indices_destino = [i for i, c in enumerate(self.canciones) if c.destino == anterior]
                if self.filtro == anterior:
                    self.filtro = nombre
            else:
                indices_destino = indices
            self.creadas.add(nombre)
            self._asignar_destino(indices_destino, nombre)
            if indices and set(indices) == self.seleccionadas:
                self._limpiar_seleccion()
            self.page.update()

        campo.on_submit = aceptar
        self._dialogo("Renombrar carpeta" if anterior else "Nueva carpeta", campo, [
            ft.TextButton("Cancelar", on_click=self._cerrar_dialogo),
            ft.FilledButton("Guardar" if anterior else "Crear", on_click=aceptar),
        ])

    async def ver_previa(self, _):
        conteos = Counter()
        for c in self.canciones:
            if not c.eliminar:
                partes = c.destino.split("/")
                for nivel in range(1, len(partes) + 1):
                    conteos[tuple(partes[:nivel])] += 1
        arbol = [
            ft.Container(
                padding=ft.Padding(18 * (len(ruta) - 1), 3, 0, 3),
                content=ft.Row([
                    ft.Icon(ft.Icons.FOLDER_OUTLINED, size=17, color=estilos.VIOLETA),
                    _texto_corto(f"{ruta[-1]} · {cantidad}", expand=True, tooltip="/".join(ruta)),
                ], spacing=8),
            ) for ruta, cantidad in sorted(conteos.items(), key=lambda item: tuple(
                parte.casefold() for parte in item[0]))
        ]
        if self.total_papelera:
            arbol.append(ft.Text(f"Papelera · {self.total_papelera}", color="#FFB4BC"))
        self._dialogo("Vista previa de carpetas", ft.Column([
            _texto_corto(str(self.base), color=estilos.TEXTO_SUAVE, tooltip=str(self.base)),
            ft.ListView(arbol, expand=True, spacing=3),
            ft.Text(self.resumen.value, size=12, color=estilos.TEXTO_SUAVE),
        ], spacing=10, width=460, height=310), [
            ft.TextButton("Cerrar", on_click=self._cerrar_dialogo),
        ])

    async def confirmar_guardado(self, _):
        if self.ocupada:
            return
        validas = [self._guardar_tags_fila(i) for i, fila in self.filas.items() if not fila.cancion.eliminar]
        if not all(validas):
            return
        self._actualizar_resultados()

        async def confirmar(_):
            self.page.pop_dialog()
            await self.organizar()

        self._dialogo("¿Guardar y organizar?", ft.Column([
            ft.Text(self.resumen.value),
            ft.Text(f"Carpeta: {self.base}", size=13, color=estilos.TEXTO_SUAVE),
            ft.Text("Se guardan los cambios de género y año en los formatos compatibles. "
                    "Podés recuperar los archivos eliminados desde la Papelera de Windows."),
        ], tight=True, width=440, spacing=9), [
            ft.TextButton("Cancelar", on_click=self._cerrar_dialogo),
            ft.FilledButton("Guardar y organizar", icon=ft.Icons.DRIVE_FILE_MOVE, on_click=confirmar),
        ])

    async def _recargar(self):
        self.carpeta.value = str(self.base)
        canciones = await asyncio.to_thread(core.escanear, self.base, self.ultimo_recursivo)
        self._cargar(canciones)

    async def organizar(self):
        if self.ocupada:
            return
        self._ocupar("Organizando archivos…", 0)
        try:
            resultado = await asyncio.to_thread(core.aplicar, self.base, self.canciones,
                                                 on_progreso=self._progreso_en_hilo("Organizando archivos"))
            core.recordar_criterio(self.base, self.criterio)
            try:
                await self._recargar()
            except (OSError, ValueError) as exc:
                resultado["errores"].append(("Recargar carpeta", str(exc)))
        except (OSError, ValueError) as exc:
            self._mensaje("No se pudo organizar la carpeta", str(exc))
            return
        finally:
            self._liberar()

        movidas, papelera, iguales = (resultado[k] for k in ("movidas", "papelera", "sin_cambios"))
        errores = resultado["errores"]
        detalles = [
            ft.Text(f"{movidas} movidas · {papelera} a la papelera · {iguales} quedaron igual"),
            ft.Text("Lo enviado a la papelera se recupera desde la Papelera de Windows. "
                    "Deshacer vuelve a mover los archivos a sus carpetas de origen."),
        ]
        if errores:
            detalles.append(ft.Text(f"{len(errores)} problemas", color="#FFB4BC"))
            detalles.append(ft.ListView([
                ft.Text(f"{nombre}: {mensaje}", size=12, selectable=True)
                for nombre, mensaje in errores
            ], height=130, spacing=5))
        acciones = [ft.TextButton("Cerrar", on_click=self._cerrar_dialogo)]
        if movidas and not any(nombre == "Registro de deshacer" for nombre, _ in errores):
            acciones.append(ft.FilledTonalButton("Deshacer", icon=ft.Icons.UNDO,
                                                on_click=partial(self.deshacer, movidas)))
        self._dialogo("Organización terminada", ft.Column(detalles, tight=True, width=460), acciones)

    async def deshacer(self, esperadas, _):
        self.page.pop_dialog()
        self._ocupar("Deshaciendo movimientos…")
        try:
            vueltas = await asyncio.to_thread(core.deshacer_ultimo)
            await self._recargar()
            mensaje = f"{vueltas} de {esperadas} canciones volvieron a su carpeta de origen."
            if vueltas != esperadas:
                mensaje += " Revisá si algún archivo cambió de lugar o si su nombre ya está ocupado."
            self._mensaje("Movimientos deshechos", mensaje)
        except (OSError, ValueError) as exc:
            self._mensaje("No se pudo deshacer la organización", str(exc))
        finally:
            self._liberar()
