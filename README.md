# yt-descargas

App de escritorio (Python + [Flet](https://flet.dev)) para descargar videos o audio de YouTube con `yt-dlp`, revisando y corrigiendo a mano el título, artista y álbum **antes** de guardar el archivo — para que no se pierdan esos datos como pasa con otros descargadores.

## Requisitos
- Python 3
- FFmpeg en el PATH (`winget install Gyan.FFmpeg`)
- `pip install -r requirements.txt` (instala `flet`, `yt-dlp` y `mutagen`)

## Uso

```bash
python main.py
```

O hacé doble clic en `iniciar.cmd` para abrirla sin ventana de consola (usa `pythonw`).

1. Elegí Audio o Video, el formato, la calidad (o activá "Avanzado" para fijar bitrate/resolución a mano) y la carpeta de destino.
2. Pegá un link de YouTube (video o lista de reproducción completa) y tocá "Agregar". Si es una lista, se agrega un item por cada video.
3. Por cada item, la app busca el título/artista/álbum propuestos y la miniatura. Revisalos o corregilos en los campos editables.
4. Tocá "Descargar y guardar" (o "Guardar todos los pendientes" para confirmar varios de una). Hasta 3 descargas corren en simultáneo; el resto espera en cola.
5. El archivo final queda en la carpeta de destino con los metadatos corregidos embebidos (y la portada, si el formato la admite).

## Carpeta de destino por defecto
- Audio: `~/musica/yt-descargas`
- Video: `~/Videos/yt-descargas`

Se puede cambiar con "Elegir carpeta..."; mientras no la toques a mano, cambia sola según si elegiste Audio o Video.

## Formatos
| Tipo | Formatos | Metadatos |
|---|---|---|
| Audio | mp3, flac, wav, m4a | título, artista, álbum y portada embebidos. WAV usa un bloque ID3 (mutagen) en vez de tags nativos, porque Rekordbox y muchos reproductores los leen mal — mismo motivo que [opus-a-wav](../opus-a-wav). |
| Video | mp4, mkv | título, artista y álbum como metadatos del contenedor. |

## Álbum
YouTube casi nunca trae ese dato, así que queda vacío salvo que lo completes a mano en la pantalla de revisión.

## Estructura
- `main.py`: interfaz (Flet) y orquestación de la cola de descargas.
- `yt_core/descarga.py`: todo lo que usa `yt-dlp` (listar videos de un link, descargar).
- `yt_core/metadatos.py`: proponer título/artista (separando "Artista - Título", igual que opus-a-wav) y embeber los metadatos finales con ffmpeg/mutagen.
