# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Versionado Semántico](https://semver.org/lang/es/).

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
