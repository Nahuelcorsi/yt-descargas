"""Estilos compartidos por las dos secciones."""

import flet as ft

FONDO = "#171421"
RAIL = "#110F19"
TARJETA = "#211D2F"
CAMPO = "#2E283E"
BORDE = "#3B344D"
BORDE_ACTIVO = "#7860BE"
TEXTO_SUAVE = "#C2B8D2"
VIOLETA = "#BDA9FF"
ACENTO = "#7C4DFF"
ROSA = "#FF4FA3"
RADIO = 16


def campo(label, value="", **opciones):
    return ft.TextField(
        label=label, value=value, dense=True, filled=True, fill_color=CAMPO, text_size=14,
        border=ft.OutlineInputBorder(border_radius=10, side=ft.BorderSide(color=ft.Colors.TRANSPARENT)),
        **opciones,
    )


def icono_gradiente(icono, diametro=54, tamano=27):
    return ft.Container(
        width=diametro, height=diametro, border_radius=diametro / 2,
        alignment=ft.Alignment.CENTER,
        gradient=ft.LinearGradient(begin=ft.Alignment.TOP_LEFT, end=ft.Alignment.BOTTOM_RIGHT,
                                   colors=[ACENTO, ROSA]),
        content=ft.Icon(icono, size=tamano, color=ft.Colors.WHITE),
    )


def tarjeta(contenido, *, hero=False, hover=False, padding=16, **opciones):
    superficie = ft.Container(
        content=contenido, padding=padding, border_radius=RADIO,
        bgcolor=TARJETA, border=ft.Border.all(1, BORDE),
        shadow=ft.BoxShadow(blur_radius=20, color="#35000000", offset=ft.Offset(0, 5)),
        **opciones,
    )
    if hero:
        superficie.gradient = ft.LinearGradient(
            begin=ft.Alignment.TOP_LEFT, end=ft.Alignment.BOTTOM_RIGHT,
            colors=["#33254E", "#262038", TARJETA],
        )
    if hover:
        superficie.animate = ft.Animation(200, ft.AnimationCurve.EASE_OUT)

        def al_pasar(e):
            superficie.border = ft.Border.all(1, BORDE_ACTIVO if e.data == "true" else BORDE)
            superficie.update()

        superficie.on_hover = al_pasar
    return superficie


def encabezado(titulo, subtitulo, icono):
    return ft.Row([
        icono_gradiente(icono),
        ft.Column([
            ft.Text(titulo, size=30, weight=ft.FontWeight.BOLD),
            ft.Text(subtitulo, size=14, color=TEXTO_SUAVE),
        ], spacing=2, expand=True),
    ], spacing=14)


def estado_vacio(icono, titulo, subtitulo):
    return ft.Container(
        alignment=ft.Alignment.CENTER, expand=True, padding=14,
        content=ft.Column([
            icono_gradiente(icono, 70, 34),
            ft.Text(titulo, size=19, weight=ft.FontWeight.W_600),
            ft.Text(subtitulo, size=13, color=TEXTO_SUAVE, text_align=ft.TextAlign.CENTER),
        ], spacing=9, horizontal_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
    )
