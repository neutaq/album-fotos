# CLAUDE.md

**Álbum de fotos**: buscador de fotos en local con lenguaje natural. En `pyproject.toml` el proyecto se llama `album-fotos`, pero el paquete y el comando siguen siendo `photosearch`. Convierte fotos y textos en vectores con EmbeddingGemma 2 y busca los más cercanos en SQLite con sqlite-vec. En `explicacion/` hay un manual HTML del código para aprender ingeniería de IA.

Es la continuación de **Probando EmbeddingGemma 2** (`~/Documents/local-photo-search`, v0.2.0), que está terminado y **no se toca**: aquí se añade encontrar las caras, ponerles nombre y localizar a cada persona en todas las fotos. El plan, por fases, está en `MEMORY.md`. Este álbum usa el puerto **8001** y el otro el 8000, así que pueden estar abiertos a la vez.

## Memoria

@MEMORY.md

`MEMORY.md` recoge todo lo que ha pedido el usuario y lo que se le ha entregado. Léelo antes de empezar y añade una entrada cada vez que pida algo nuevo.

`MEMORY.md` es **solo local**: está en `.gitignore` y no se sube a GitHub, porque cuenta detalles de la colección privada del usuario. No lo añadas a ningún commit.

**Las caras y los nombres son datos biométricos**: solo en `data/`, nunca en git, en el manual, en las capturas ni en claude.ai. No abras con Read las fotos, los recortes de caras ni capturas con fotos del usuario (saldrían de su ordenador), y no escribas nombres de personas en `MEMORY.md`. Para probar, las fotos de ejemplo (`fotos/unsplash-*.jpg`).

## Stack

**Aplicación** (`src/photosearch/`):

- Python 3.13 (`.python-version`; el mínimo es 3.11) y gestión con [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`, backend `uv_build`).
- IA: `sentence-transformers` + `transformers` + `torch` + `torchvision`, con el modelo `google/embeddinggemma-2` fijado a una versión (`MODEL_REVISION`; 768 dimensiones, bfloat16 en GPU y float32 en CPU). Tokens por imagen: 70 de partida (`VISION_TOKENS`); también 140, 280, 560 y 1120 (`TOKEN_OPTIONS`), cada uno con su propio índice.
- Datos: SQLite (`sqlite3` de la biblioteca estándar) con la extensión `sqlite-vec` (tabla virtual `vec0`, distancia coseno).
- Imágenes: Pillow + `pillow-heif`.
- Caras: `opencv-python-headless`, siempre en el procesador aunque haya GPU: es lo que tendrá el ejecutable en los ordenadores de la familia, sin tarjeta NVIDIA, y así lo que se prueba aquí es lo mismo. YuNet (MIT, dentro del paquete, `src/photosearch/models/`) las encuentra y AuraFace (`fal/AuraFace-v1`, Apache 2.0, 261 MB, fijado con `AURAFACE_REVISION`) da un vector de 512 números por cara.
- Servidor: FastAPI + uvicorn + `python-multipart`.
- Ejecutable de Windows: PyInstaller (grupo de dependencias `exe` en `pyproject.toml`), en modo carpeta, con el modelo dentro y torch solo para procesador (el de PyPI en Windows).
- Web: HTML, CSS y JavaScript sin frameworks ni paso de compilación (`src/photosearch/static/`). Iconos SVG de Lucide en línea (`<symbol>` + `<use>`) y fuente Inter local, sin CDN.

**Manual** (`explicacion/`): HTML estático sin dependencias externas. Se abre con doble clic, sin servidor ni conexión.

## Estructura

```
src/photosearch/
  embedder.py   Paso 1: carga el modelo (versión MODEL_REVISION, o la carpeta de PHOTOSEARCH_MODEL); embed_images() y embed_query()
  db.py         Paso 2: esquema (photos con path, taken_at y ratio = ancho/alto; una tabla vec0 vectors_<tokens> por índice; index_stats con la velocidad por tokens y dispositivo; people, faces, face_rejections, face_scans y face_vectors, que es una tabla normal porque se leen todos a la vez), save_faces(), missing_faces(), add_photo() + add_vector(), search() (con among=, la lista de fotos entre las que se busca), lecturas y árbol de carpetas (folder_tree, folder_photos)
  indexer.py    Paso 3: recorre la carpeta, quita las fotos que ya no existen, rellena las proporciones que falten, pone al día todos los índices calculados (y uno nuevo con tokens=) por lotes de embedder.batch_size(), mide la velocidad y crea miniaturas; se puede parar con stop. follow_moved() reconoce las fotos movidas por su huella y scan_faces() busca las caras que falten, foto a foto. EXTENSIONS: jpg, jpeg, png, webp, heic, tif, tiff y bmp
  app.py        Paso 4: API FastAPI y ficheros estáticos, con defensas de Host, Origin y tamaño de subida; «Actualizar fotos» = POST /api/refresh (hilo en segundo plano: fotos y después caras) + GET /api/refresh (progreso; `phase` es `photos` o `faces`); árbol = GET /api/folders + GET /api/photos?folder=…; tokens = GET /api/tokens, ?tokens= en las búsquedas, POST /api/refresh?tokens=N (calcula un índice nuevo), ?all_indexes=false (solo el de partida, lo usa el modo normal) y POST /api/refresh/stop; personas = ?person=3&person=5 en las búsquedas y en GET /api/photos (fotos en las que salen todas) y GET /api/people/together (con quién se puede combinar); el original de HEIC y TIFF se sirve como JPEG
  cli.py        comandos photosearch try | index | serve (--tokens en try e index; index busca también las caras, salvo con --no-faces)
  launcher.py   Paso 5: lo que ejecuta Album_fotos.exe; prepare() (carpeta del .exe, modelo de _internal/modelo, sin internet; si no se puede escribir en la carpeta, avisa con NO_WRITE), abre el navegador al arrancar; --comprobar = prueba de humo (Gemma, sqlite-vec, YuNet, AuraFace y los grupos con scikit-learn)
  faces.py      Paso 6: FaceFinder.find() (caras de una foto: recuadro en proporción, confianza, tamaño y vector) y embed(); alignment() endereza la cara
  people.py     Paso 7: agrupar caras sin nombre (DBSCAN), poner nombres, recognize() en las demás fotos, questions() («¿Es Ana?») y doubts() («Repasar dudas»); photos_with() (fotos en las que salen todas unas personas) y companions(); `hidden` = 1, apartada para «Más adelante» (se reconoce, pero no se pregunta por ella), o 2, descartada (ni una cosa ni la otra); `python -m photosearch.people` es su prueba sin modelos
  models/       YuNet (.onnx) y su licencia MIT
  static/       index.html, app.js, people.js (personas: usa funciones de app.js y se carga después), style.css, LICENSE-lucide.txt (iconos, ISC) y fonts/ (Inter, con su licencia OFL)
scripts/download_sample_photos.py   400 fotos de prueba en fotos/
scripts/manual_pdf.py              genera explicacion/manual.pdf con Chromium (Playwright); el PDF no está en git
scripts/build_exe.py               genera en Windows dist/Album_fotos/ y su zip con PyInstaller (modelo dentro, LEEME.txt, licencias/ con los avisos de todas las bibliotecas sacados de importlib.metadata, --comprobar); build/ y dist/ no están en git
scripts/readme_capturas.py         rehace docs/capturas/ con las fotos de ejemplo, en una carpeta temporal con su propio índice y servidor (puerto 8765)
fotos/          fotos que se indexan, con subcarpetas; no está en git
data/           photos.db, thumbs/<id>.jpg y faces/<id>.jpg (recortes de caras); se genera al indexar y no está en git
docs/capturas/  capturas del README (claro y oscuro, visor y móvil), hechas solo con las fotos de ejemplo
docs/ejecutable-windows.md   guía paso a paso para generar el ejecutable en Windows, para quien no sabe Python (enlazada desde el README)

explicacion/
  estilo.css    estilos compartidos (claro/oscuro, bloques de código, cajas, tablas)
  manual.js     menú lateral, números de línea, enlaces general↔detallada y anterior/siguiente
  index.html    visión general y arquitectura
  conceptos.html                conceptos de IA y glosario
  comprobaciones.html           cómo se ha comprobado cada cambio (Playwright, TestClient, medidas, manual, seguridad) y lo que falta (pytest)
  <fichero>.html                una página general por fichero (embedder.html, static-app.html…)
  <fichero>_exp_detallada.html  Python línea a línea para nivel intermedio (solo ficheros .py)
```

## Comandos

```bash
uv sync
uv run scripts/download_sample_photos.py      # fotos de prueba
uv run photosearch try "un perro" foto1.jpg foto2.jpg
uv run photosearch index                      # por defecto, fotos/ y sus subcarpetas; pone al día todos los índices calculados
uv run photosearch index --tokens 280         # además, calcula el índice de 280 tokens (--tokens va después del comando)
uv run photosearch serve                      # http://127.0.0.1:8001
uv run python -m photosearch.db               # prueba de db.py sin modelo
uv run scripts/manual_pdf.py                  # explicacion/manual.pdf: el manual entero, con enlaces internos e índice
uv run --group exe scripts/build_exe.py      # en Windows: el ejecutable y su zip en dist/
uv run python -m photosearch.launcher --comprobar   # prueba de humo del lanzador (sin web)
uv export --no-hashes --no-emit-project > /tmp/req.txt && uvx pip-audit --no-deps --disable-pip -r /tmp/req.txt   # vulnerabilidades conocidas
uv run --with playwright scripts/readme_capturas.py   # docs/capturas/: las capturas del README, nunca con tus fotos
```

## Convenciones

### Idioma y texto

- Todo el texto para personas está en **español de España**: comentarios, docstrings, mensajes de la terminal, interfaz web, README, manual y mensajes de commit.
- Los identificadores del código están en inglés (`embed_query`, `photo_id`, `pending`).
- Comillas angulares para citar: «un perro en la playa», «más como esta».
- Coma decimal en la prosa («1,6 GB», «0,60 a 0,75»). En el código, punto.
- La historia de git empieza en el commit «Código origen de Antonio Leiva», marcado con el tag `original`. El tag `v0.2.0` marca dónde acaba el álbum anterior; su carpeta es el remoto `album-original`, solo para traer arreglos (`git fetch album-original`), nunca para subir. `main` es la versión terminada (aún sin repositorio en GitHub): el trabajo nuevo va en ramas aparte (`feature/…`, `fix/…`, `docs/…`) y se lleva a `main` cuando está terminado.

### Código de la aplicación

- Ficheros cortos y didácticos, con un docstring de módulo que empieza por «Paso N ·».
- Comentarios escasos, al final de la línea y explicando el porqué.
- Anotaciones de tipo modernas (`Path | str`, `list[dict]`, `X | None`).
- Las importaciones pesadas (torch, Pillow, uvicorn) van dentro de las funciones de `cli.py`.
- SQL siempre con parámetros `?`. Las f-strings solo se usan en SQL para constantes del propio código (`DIMS`) y para nombres de tabla, que no pueden ir como `?`: siempre a través de `vectors_table(tokens)`, que lanza `ValueError` si `tokens` no está en `TOKEN_OPTIONS` (lista blanca). Nunca se mete en SQL un nombre que venga del navegador sin pasar por ahí. Una lista de cualquier longitud va en un solo `?` como JSON, con `json_each(?)` (nunca `IN (?, ?, …)` construido a mano).
- Las rutas de `photos.path` son relativas a la carpeta de trabajo y usan `/` (`fotos/viajes/playa.jpg`); las calcula `relative_path()` en `indexer.py`. Nunca se guardan rutas absolutas, para que la base de datos valga en Linux y en Windows y en un futuro ejecutable.
- `index_folder()` lanza excepciones normales (`FileNotFoundError`, `ValueError`), nunca `SystemExit`: la usan la CLI (que las convierte en `SystemExit`) y el servidor (que las convierte en HTTP 400).
- `index_folder()` abre la base de datos con `with closing(...)`: si falla a mitad, la conexión se cierra igualmente. En Python 3.13 una conexión de `sqlite3` tiene un ciclo de referencias y, sin cerrarla, la base de datos podía quedarse bloqueada («database is locked») hasta que pasara el recolector de basura.
- El servidor tiene una sola conexión a SQLite (`state["db"]`, con `check_same_thread=False`) y FastAPI atiende las peticiones en varios hilos a la vez: toda consulta con ella va dentro de `with db_lock:` (y el modelo, dentro de `with model_lock:`). Sin el cerrojo, el visor (que pide una foto y precarga sus vecinas) recibía a veces otra foto o un 500 (`sqlite3.InterfaceError`). Solo la consulta va dentro; enviar ficheros o calcular, fuera.
- «Detener» (`stop`, un `threading.Event`) no guarda el lote a medias y borra el índice nuevo que se estaba calculando; un error o Ctrl+C lo deja a medias y la siguiente actualización lo completa.
- Primero calcular y después escribir: nunca se llama a un modelo con una transacción abierta, porque dejaría la base de datos bloqueada y poner un nombre a la vez daría «database is locked».
- Las fotos se siguen por su huella (`photos.fingerprint`): una foto movida conserva su id y, con él, sus vectores, sus caras y sus nombres. `follow_moved()` va siempre antes de `remove_missing()`.
- Caras: si cambian los modelos, los umbrales o la forma de enderezar (`faces.py`), hay que cambiar `FACES_MODEL`, y se vuelven a mirar todas las fotos. Ojo: `save_faces()` borra las caras anteriores de la foto, **con los nombres puestos a mano**.
- Personas: solo se compara con las caras confirmadas (`source = 'user'`), nunca con las que puso el programa (`'auto'`), que `recognize()` rehace desde cero tras cada cambio. Lo puesto a mano no se cambia jamás: `doubts()` solo avisa. El parecido es la media entre la cara más parecida y la «cara media», con 0,40 (seguro) y 0,35 (preguntar); con el máximo solo, las confusiones pasaban del 1 % al 8 % al tener muchas caras confirmadas. Al borrar caras hay que borrar sus recortes (`drop_crops()`), porque SQLite reutiliza los id.
- Buscar por persona: el filtro va **dentro** de la búsqueda de vecinos (`AND photo_id IN (…)` junto a `MATCH`), nunca después: entre las k más cercanas de todo el álbum podría no haber ninguna de esas personas. `among=None` es «todas» y `[]`, «ninguna». En la web, `people.js` rellena `within` (`{params, label, show}`) y `app.js` solo pega `within.params` en la URL de cada búsqueda, sin saber de personas. Las búsquedas llaman a `selectFolder(null, true)` para que el evento `photos-view` no quite a las personas elegidas.
- Mientras se buscan caras, las nuevas no se reconocen hasta el final de `scan_faces()`: «¿Quién es?» puede enseñar grupos de gente con nombre. Se avisa (`#scanning`, eventos `scanning` y `updated`); se descartó reconocer a ratos.
- `ImageFile.LOAD_TRUNCATED_IMAGES = True` en `indexer.py`: una foto cortada (copiada a medias) se indexa con una franja gris en vez de saltarse en cada actualización.
- El servidor añade `Cache-Control: no-cache` a todas las respuestas (middleware `no_cache`), para que el navegador no use versiones viejas de `static/`.
- Seguridad del servidor: `TrustedHostMiddleware` solo acepta los `Host` de `LOCAL_HOSTS` (`127.0.0.1` y `localhost`), contra el DNS rebinding, y el middleware `same_origin` rechaza con 403 los `POST` con un `Origin` ajeno (CSRF). Si algún día se escucha en otra dirección (`--host`), hay que añadirla a `LOCAL_HOSTS`.
- Lo que llega del navegador no es de fiar: las subidas se leen con límite (`MAX_UPLOAD`) y un fichero que Pillow no abre da 400, no 500. La web enseña el `detail` de los errores en la barra de estado.
- Antes de publicar, revisa las dependencias con `pip-audit` (ver «Comandos»). Al actualizar, mejor la versión más antigua que ya trae el arreglo que una publicada hace pocos días.
- El modelo va fijado con `MODEL_REVISION`: otra versión daría vectores que no casan con los guardados. Si se cambia, hay que reindexar todo.
- Ejecutable: `launcher.py` pone las variables de entorno (`PHOTOSEARCH_MODEL`, `PHOTOSEARCH_FACES`, `HF_HUB_OFFLINE`) en `prepare()` **antes** de importar la aplicación, porque `embedder.py` las lee al importarse; por eso importa `app`, `db` y `embedder` dentro de las funciones. Ante cualquier error enseña el motivo y espera a Intro (en Windows la ventana se cerraría); el `SystemExit` de uvicorn se convierte en `RuntimeError`. Se genera en Windows (PyInstaller no hace ejecutables para otro sistema); en Linux sale uno de Linux para probar. Si cambia el código, hay que volver a generarlo.
- `DIMS` solo se define en `embedder.py`. Si cambia, hay que borrar `data/` y volver a indexar.
- Un índice por número de tokens: los vectores de distintos tokens no se mezclan (cada índice tiene su escala de puntuaciones). El vector de un texto vale para cualquier índice. `index_stats` guarda la velocidad por `(tokens, device)`, porque la de la GPU no sirve para otro ordenador sin ella; la web la usa para estimar cuánto tardará un índice nuevo (exponente 1,25 entre opciones).
- Lotes: `BATCH_SIZES` en la GPU (16, 16, 8, 4, 4 según los tokens) y de uno en uno en el procesador (`embedder.batch_size()`).
- Si se añade una columna a `photos`, `connect()` la crea con `ALTER TABLE` cuando falte (como `ratio`), para no obligar a reindexar. La tabla antigua `photo_vectors` se migra a `vectors_70` en `connect()` (con `VACUUM` después del `commit`). `fill_ratios()` rellena `ratio` desde las miniaturas al arrancar el servidor y al indexar.
- La web tiene dos modos. El **normal**, con el que arranca siempre (no se recuerda), es para cualquiera: buscar, carpetas, visor, «Actualizar fotos» (solo el índice de 70) y el tema; busca siempre en el índice de partida. El **avanzado** (botón «Avanzado», con un aviso cada vez que se entra) añade los tokens, «Puntuaciones» y el parecido mínimo. `app.js` solo pone la clase `advanced` en `<body>`; qué se esconde lo decide una regla de `style.css` (`body:not(.advanced) :is(…)`). Algo nuevo que sea para hacer pruebas va en el modo avanzado. Es solo lo que se ve: la API no lo impide.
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
