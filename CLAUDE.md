# CLAUDE.md

Buscador de fotos en local con lenguaje natural. Convierte fotos y textos en vectores con EmbeddingGemma 2 y busca los más cercanos en SQLite con sqlite-vec. En `explicacion/` hay un manual HTML del código para aprender ingeniería de IA.

## Memoria

@MEMORY.md

`MEMORY.md` recoge todo lo que ha pedido el usuario y lo que se le ha entregado. Léelo antes de empezar y añade una entrada cada vez que pida algo nuevo.

`MEMORY.md` es **solo local**: está en `.gitignore` y no se sube a GitHub, porque cuenta detalles de la colección privada del usuario. No lo añadas a ningún commit.

## Stack

**Aplicación** (`src/photosearch/`):

- Python 3.13 (`.python-version`; el mínimo es 3.11) y gestión con [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`, backend `uv_build`).
- IA: `sentence-transformers` + `transformers` + `torch` + `torchvision`, con el modelo `google/embeddinggemma-2` (768 dimensiones, 70 tokens por imagen, bfloat16 en GPU y float32 en CPU).
- Datos: SQLite (`sqlite3` de la biblioteca estándar) con la extensión `sqlite-vec` (tabla virtual `vec0`, distancia coseno).
- Imágenes: Pillow + `pillow-heif`.
- Servidor: FastAPI + uvicorn + `python-multipart`.
- Web: HTML, CSS y JavaScript sin frameworks ni paso de compilación (`src/photosearch/static/`). Iconos SVG de Lucide en línea (`<symbol>` + `<use>`) y fuente Inter local, sin CDN.

**Manual** (`explicacion/`): HTML estático sin dependencias externas. Se abre con doble clic, sin servidor ni conexión.

## Estructura

```
src/photosearch/
  embedder.py   Paso 1: carga el modelo; embed_images() y embed_query()
  db.py         Paso 2: esquema (photos con path, taken_at y ratio = ancho/alto), add_photo(), search(), lecturas y árbol de carpetas (folder_tree, folder_photos)
  indexer.py    Paso 3: recorre la carpeta, quita las fotos que ya no existen, rellena las proporciones que falten, procesa por lotes de 16 y crea miniaturas
  app.py        Paso 4: API FastAPI y ficheros estáticos, con defensas de Host, Origin y tamaño de subida; «Actualizar fotos» = POST /api/refresh (hilo en segundo plano) + GET /api/refresh (progreso); árbol = GET /api/folders + GET /api/photos?folder=…
  cli.py        comandos photosearch try | index | serve
  static/       index.html, app.js, style.css y fonts/ (Inter, con su licencia OFL)
scripts/download_sample_photos.py   400 fotos de prueba en fotos/
scripts/manual_pdf.py              genera explicacion/manual.pdf con Chromium (Playwright); el PDF no está en git
scripts/readme_capturas.py         rehace docs/capturas/ con las fotos de ejemplo, en una carpeta temporal con su propio índice y servidor (puerto 8765)
fotos/          fotos que se indexan, con subcarpetas; no está en git
data/           photos.db y thumbs/<id>.jpg; se genera al indexar y no está en git
docs/capturas/  capturas del README (claro y oscuro, visor y móvil), hechas solo con las fotos de ejemplo

explicacion/
  estilo.css    estilos compartidos (claro/oscuro, bloques de código, cajas, tablas)
  manual.js     menú lateral, números de línea, enlaces general↔detallada y anterior/siguiente
  index.html    visión general y arquitectura
  conceptos.html                conceptos de IA y glosario
  <fichero>.html                una página general por fichero (embedder.html, static-app.html…)
  <fichero>_exp_detallada.html  Python línea a línea para nivel intermedio (solo ficheros .py)
```

## Comandos

```bash
uv sync
uv run scripts/download_sample_photos.py      # fotos de prueba
uv run photosearch try "un perro" foto1.jpg foto2.jpg
uv run photosearch index                      # por defecto, fotos/ y sus subcarpetas
uv run photosearch serve                      # http://127.0.0.1:8000
uv run python -m photosearch.db               # prueba de db.py sin modelo
uv run scripts/manual_pdf.py                  # explicacion/manual.pdf: el manual entero, con enlaces internos e índice
uv export --no-hashes --no-emit-project > /tmp/req.txt && uvx pip-audit --no-deps --disable-pip -r /tmp/req.txt   # vulnerabilidades conocidas
uv run --with playwright scripts/readme_capturas.py   # docs/capturas/: las capturas del README, nunca con tus fotos
```

## Convenciones

### Idioma y texto

- Todo el texto para personas está en **español de España**: comentarios, docstrings, mensajes de la terminal, interfaz web, README, manual y mensajes de commit.
- Los identificadores del código están en inglés (`embed_query`, `photo_id`, `pending`).
- Comillas angulares para citar: «un perro en la playa», «más como esta».
- Coma decimal en la prosa («1,6 GB», «0,60 a 0,75»). En el código, punto.
- La historia de git empieza en el commit «Código origen de Antonio Leiva», marcado con el tag `original`. `main` es la versión que se publica en GitHub: el trabajo nuevo va en ramas aparte (`feature/…`, `fix/…`, `docs/…`) y se lleva a `main` cuando está terminado.

### Código de la aplicación

- Ficheros cortos y didácticos, con un docstring de módulo que empieza por «Paso N ·».
- Comentarios escasos, al final de la línea y explicando el porqué.
- Anotaciones de tipo modernas (`Path | str`, `list[dict]`, `X | None`).
- Las importaciones pesadas (torch, Pillow, uvicorn) van dentro de las funciones de `cli.py`.
- SQL siempre con parámetros `?`. Las f-strings solo se usan en SQL para constantes del propio código (`DIMS`).
- Las rutas de `photos.path` son relativas a la carpeta de trabajo y usan `/` (`fotos/viajes/playa.jpg`); las calcula `relative_path()` en `indexer.py`. Nunca se guardan rutas absolutas, para que la base de datos valga en Linux y en Windows y en un futuro ejecutable.
- `index_folder()` lanza excepciones normales (`FileNotFoundError`, `ValueError`), nunca `SystemExit`: la usan la CLI (que las convierte en `SystemExit`) y el servidor (que las convierte en HTTP 400).
- El servidor añade `Cache-Control: no-cache` a todas las respuestas (middleware `no_cache`), para que el navegador no use versiones viejas de `static/`.
- Seguridad del servidor: `TrustedHostMiddleware` solo acepta los `Host` de `LOCAL_HOSTS` (`127.0.0.1` y `localhost`), contra el DNS rebinding, y el middleware `same_origin` rechaza con 403 los `POST` con un `Origin` ajeno (CSRF). Si algún día se escucha en otra dirección (`--host`), hay que añadirla a `LOCAL_HOSTS`.
- Lo que llega del navegador no es de fiar: las subidas se leen con límite (`MAX_UPLOAD`) y un fichero que Pillow no abre da 400, no 500. La web enseña el `detail` de los errores en la barra de estado.
- Antes de publicar, revisa las dependencias con `pip-audit` (ver «Comandos»). Al actualizar, mejor la versión más antigua que ya trae el arreglo que una publicada hace pocos días.
- `DIMS` solo se define en `embedder.py`. Si cambia, hay que borrar `data/` y volver a indexar.
- Si se añade una columna a `photos`, `connect()` la crea con `ALTER TABLE` cuando falte (como `ratio`), para no obligar a reindexar. `fill_ratios()` rellena `ratio` desde las miniaturas al arrancar el servidor y al indexar.
- La web usa tokens de diseño en `:root` de `style.css`; el tema se elige con `data-theme` en `<html>` (`light`, `dark` o vacío = como el sistema) y se guarda en `localStorage`.

### Manual (`explicacion/`)

- Cada página enlaza `estilo.css` y `manual.js`, tiene `<nav class="side"></nav>` vacío (lo rellena `manual.js`) y usa esta cabecera: `.crumb` (ruta del fichero) → `h1` → `.lede` → `.tags`.
- Las páginas nuevas se registran en el array `PAGES` de `manual.js`. Para enlazar una página general con su detallada, se usan los campos `detail` y `base`.
- Los fragmentos de código van en `<figure class="code"><figcaption>líneas A–B</figcaption><pre data-start="A" data-hl="…"><code>…</code></pre></figure>`. Escapa `<`, `>` y `&`.
- **Los fragmentos deben coincidir exactamente con el código fuente**, línea a línea. Si cambia el código, actualiza el manual. Antes de terminar, compruébalo con un script que extraiga cada `<pre data-start>`, lo desescape con `html.unescape` y lo compare con las líneas del fichero. Comprueba también que no haya enlaces `.html` rotos y que cada `figcaption` «líneas A–B» coincida con `data-start` y la longitud del fragmento.
- Cajas disponibles: `.box.ai` (concepto de IA), `.box.py` (Python en detalle), `.box.tip`, `.box.warn` y `.box.info`.
- Explicación línea a línea: `<dl class="lines"><dt>12</dt><dd>…</dd></dl>`.
- Las páginas generales siguen este orden: dónde encaja → recorrido por el código → Pruébalo → Para pensar. Las detalladas siguen este: bloques con explicación línea a línea → Qué pasaría si… → tabla resumen de conceptos de Python.
- El público es alguien que aprende ingeniería de IA. Las páginas detalladas están pensadas para un nivel intermedio de Python.
- Los nombres de las páginas detalladas siguen el patrón `<nombre del .py>_exp_detallada.html`.
