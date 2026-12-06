# yt-descargas

App de escritorio (Python + [Flet](https://flet.dev)) para organizar música y descargar videos o audio de YouTube con `yt-dlp`, revisando y corrigiendo a mano el título, artista y álbum **antes** de guardar el archivo — para que no se pierdan esos datos como pasa con otros descargadores.

## Instalar (la forma fácil)
Bajá `yt-descargas-instalador-X.Y.Z.exe` de la [última versión](../../releases/latest) y ejecutalo. No pide permisos de administrador, crea el acceso directo y ya trae FFmpeg adentro: no hace falta instalar Python ni nada más.

> Windows puede mostrar "Windows protegió su PC" porque el instalador no está firmado: tocá **Más información → Ejecutar de todas formas**.

## Armar el instalador
Con Python, Inno Setup 6 (`winget install JRSoftware.InnoSetup`) y FFmpeg instalados:

```powershell
powershell -ExecutionPolicy Bypass -File empaquetar\construir.ps1
```

Deja `dist\yt-descargas-instalador-<versión>.exe`. El ícono se genera con `empaquetar\hacer_icono.py`.

## Requisitos (para correrlo desde el código)
- Python 3
- FFmpeg en el PATH (`winget install Gyan.FFmpeg`)
- `pip install -r requirements.txt` (instala Flet, yt-dlp, Mutagen y Send2Trash)

## Uso

```bash
python main.py
```

O hacé doble clic en `iniciar.cmd` para abrirla sin ventana de consola (usa `pythonw`).

1. Abrí **Descargar** y elegí Audio o Video, el formato, la calidad (o activá "Avanzado" para fijar bitrate/resolución a mano) y la carpeta de destino.
2. Pegá un link de YouTube (video o lista de reproducción completa) y tocá "Agregar". Si es una lista, se agrega un item por cada video.
3. Por cada item, la app busca el título/artista/álbum propuestos y la miniatura. Revisalos o corregilos en los campos editables.
4. Tocá "Descargar" en un ítem o marcá varios y tocá "Descargar seleccionados". Hasta 3 descargas corren en simultáneo. El resto espera en cola.
5. El archivo final queda en la carpeta de destino con los metadatos corregidos embebidos (y la portada, si el formato la admite).

## Buscar en YouTube

1. Abrí **Buscar**, escribí un tema, artista o lista y tocá **Buscar** o presioná Enter.
2. Usá **Ocultar sets largos (+20 min)** o **Solo oficiales** para filtrar lo que ya encontraste. Al final podés **Cargar más resultados**.
3. Tocá **Escuchar** para oír una muestra de unos 30 segundos en Windows. También podés abrir el video en YouTube.
4. Marcá los temas y tocá **Agregar N a la cola**, o usá **+** para agregar uno. En **Descargar** revisá los metadatos antes de guardar los archivos.

La app no usa tu cuenta de YouTube. Para agregar una lista tuya, pegá el link de la lista en el buscador y tocá **Buscar**. También podés pegar el link de un video para mandarlo directo a la cola.

## Carpeta de destino por defecto
- Audio: `~/musica/yt-descargas`
- Video: `~/Videos/yt-descargas`

Podés elegir otra carpeta con **Cambiar**. La carpeta predeterminada depende del tipo de contenido.

## Formatos
| Tipo | Formatos | Metadatos |
|---|---|---|
| Audio | mp3, flac, wav, m4a | título, artista, álbum y portada embebidos. WAV usa un bloque ID3 (mutagen) en vez de tags nativos, porque Rekordbox y muchos reproductores los leen mal — mismo motivo que [opus-a-wav](../opus-a-wav). |
| Video | mp4, mkv | título, artista y álbum como metadatos del contenedor. |

## Álbum
YouTube casi nunca trae ese dato, así que queda vacío salvo que lo completes a mano en la pantalla de revisión.

## Clasificar música

1. Abrí **Clasificar** y elegí la carpeta de música o pegá su ruta. Decidí si querés incluir las subcarpetas y tocá **Analizar**.
2. La app lee el género y el año de los archivos. Con la búsqueda en internet activada, consulta la API pública de Deezer para completar lo que falte, sin cuenta ni clave. Los resultados se guardan en una caché local.
3. Elegí cómo agrupar los temas por género, año, década, artista, género y año, o **Últimas descargadas**. Este último criterio toma la fecha de modificación de cada archivo, agrupa los temas en **Hoy**, **Esta semana**, **Este mes** o por mes y año, y los muestra del más nuevo al más viejo con su fecha. Con los demás criterios, podés elegir **Por artista** (predeterminado) o **Más recientes primero**. También podés buscar canciones, corregir sus datos, asignar carpetas a mano y mover o marcar varias para la papelera.
4. Revisá el árbol en **Vista previa** y confirmá con **Guardar y organizar**. La app mueve los archivos y escribe los cambios de género y año en los formatos compatibles.
5. **Deshacer**, en el resumen final, devuelve los archivos movidos a sus carpetas de origen. Las ediciones de género y año se conservan. Para recuperar un archivo eliminado, usá la Papelera de Windows.

Para abrir la vista web local de prueba, ejecutá `python main.py --web`. Pegá la ruta en **Carpeta de música** para analizarla.

## Estructura
- `main.py`: ventana, navegación y orquestación de la cola de descargas.
- `ui/buscar.py`: búsqueda, filtros, selección y reproducción de muestras.
- `ui/clasificar.py` y `ui/estilos.py`: pantalla de clasificación y estilos de Flet.
- `yt_core/clasificar.py`: análisis de audio, caché de Deezer, movimientos y deshacer.
- `yt_core/rutas.py`: rutas para recursos, datos locales y FFmpeg empaquetado.
- `tests/test_buscar.py` y `tests/test_clasificar.py`: pruebas con pytest, sin red.
- `yt_core/buscar.py`: búsqueda con yt-dlp, etiquetas y muestras de audio con FFmpeg.
- `yt_core/descarga.py`: todo lo que usa `yt-dlp` (listar videos de un link, descargar).
- `yt_core/metadatos.py`: proponer título/artista (separando "Artista - Título", igual que opus-a-wav) y embeber los metadatos finales con ffmpeg/mutagen.

## Licencias de terceros
El instalador incluye los ejecutables de [FFmpeg](https://ffmpeg.org) (compilación de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), licencia GPL v3); su código fuente está disponible en esos sitios. También usa [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense), [Flet](https://flet.dev) (Apache 2.0), [Mutagen](https://github.com/quodlibet/mutagen) (GPL v2+) y [Send2Trash](https://github.com/arsenetar/send2trash) (BSD). Los géneros y años se consultan en la API pública de [Deezer](https://developers.deezer.com).
