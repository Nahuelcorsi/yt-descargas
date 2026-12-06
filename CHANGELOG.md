# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Versionado Semántico](https://semver.org/lang/es/).

## [0.5.0] - 2026-12-06
### Agregado
- Sección **Buscar** para encontrar videos en YouTube, filtrar oficiales y sets largos, y cargar más resultados.
- Muestras de unos 30 segundos de audio en Windows y acceso al video en YouTube desde los resultados.
- Selección de temas para agregar a **Descargar** de a uno o en lote. Los links de videos y listas se pueden agregar directo desde el buscador.

- Si los filtros esconden casi todo, el buscador trae más páginas solo y ofrece "Mostrar N ocultos por los filtros".

### Cambiado
- La app abre en **Buscar**. El menú lateral muestra cuántos items quedan sin completar en **Descargar**.
- El título propuesto ya no arrastra agregados de YouTube como "(Official Visualiser)", "[Official Audio]" o "(Lyrics)"; se conservan "(Extended)", "(Remix)", etc.

### Arreglado
- Los canales y listas que aparecían mezclados entre los resultados de búsqueda ya no se muestran como si fueran temas.

## [0.4.0] - 2026-12-06
### Agregado
- Sección **Clasificar** para analizar una biblioteca, agrupar canciones, editar género y año y corregir los destinos antes de mover los archivos.
- Criterio **Últimas descargadas** para agrupar por fecha de modificación y ver los temas del más nuevo al más viejo con su fecha.
- Selector de orden **Por artista** o **Más recientes primero** para los demás criterios.
- Consulta opcional a Deezer para completar género y año, con caché local.
- Vista previa de carpetas, envío a la Papelera de Windows y opción para deshacer los movimientos.
- Vista web local de prueba y detección de FFmpeg empaquetado.
- Instalador para Windows (`yt-descargas-instalador-0.4.0.exe`) con ícono propio, acceso directo y FFmpeg incluido.
- Al volver a analizar una carpeta ya organizada con el mismo filtro, cada canción se queda en la carpeta donde está (no se pierden los cambios hechos a mano).

### Arreglado
- Si Deezer no encuentra un tema con todos sus artistas, se busca con el primero y sin "(Extended)"/"(Remix)".
- Guardar el género y el año en el archivo ya no cambia su fecha (de eso depende "Últimas descargadas").

### Cambiado
- Ventana más amplia, navegación lateral e interfaz oscura renovada para la cola de descargas y el clasificador.

## [0.3.0] - 2026-11-14
### Agregado
- Botones "Quitar completados (N)" y "Quitar errores (N)" para limpiar la lista de una vez. Cada uno aparece solo si hay items en ese estado.

### Arreglado
- Ya no se abre una ventana de consola por cada tema descargado: los ffmpeg que lanzan yt-dlp y el guardado de metadatos se abren ocultos en Windows.

## [0.2.0] - 2026-11-14
### Agregado
- Casillas en cada item, "Seleccionar todos" y botón "Descargar seleccionados (N)" para bajar solo los que elijas. Los items quedan marcados apenas están listos.
- Etiqueta de estado con color en cada item (Buscando, Listo, En cola, Descargando, Guardando, Completado, Error) y porcentaje de descarga.
- Pantalla de cola vacía con indicaciones.

### Cambiado
- Interfaz renovada: encabezado, selector Audio/Video, ajustes y carpeta en un panel, tarjetas más prolijas con portada más grande.
- "Guardar todos los pendientes" se reemplaza por la selección con casillas.

### Arreglado
- El botón para guardar todos fallaba con "missing 1 required positional argument: 'e'".
- Quitar un item de la lista no lo sacaba de la cola interna, y "guardar todos" lo podía descargar igual.

## [0.1.2] - 2026-10-15
### Agregado
- Botón "Reintentar" cuando falla la obtención de datos o la descarga de un item (antes solo quedaba "Quitar"). Pensado para errores transitorios de YouTube (por ejemplo, HTTP 403 por bloqueo temporal).

## [0.1.1] - 2026-10-15
### Arreglado
- Pantalla "Unknown control: FilePicker" al abrir la app (también en la app de escritorio real, no solo en la vista previa web): el selector de carpeta es un "service" en Flet 1.0 y se registra solo al crearlo; agregarlo también a `page.overlay` hacía que intentara dibujarlo como control visual.

## [0.1.0] - 2026-10-15
### Agregado
- Interfaz de escritorio (Flet) para descargar video o audio de YouTube con yt-dlp.
- Pantalla de revisión de título, artista, álbum y portada antes de guardar el archivo final.
- Modo Audio (mp3, flac, wav, m4a) y modo Video (mp4, mkv), con presets de calidad y modo avanzado (bitrate/resolución a mano).
- Cola de descargas con hasta 3 descargas simultáneas; soporta listas de reproducción completas.
- Carpeta de destino configurable, con valor por defecto según el tipo de contenido (`musica/yt-descargas` o `Videos/yt-descargas`).
