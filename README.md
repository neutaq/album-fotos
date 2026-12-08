# Local Photo Search

Busca en tus fotos con lenguaje natural («un perro en la playa», «algo para cenar») sin subir nada a la nube. Usa [EmbeddingGemma 2](https://huggingface.co/google/embeddinggemma-2), el modelo de embeddings multimodal y abierto de Google, que se ejecuta en tu máquina, y guarda los vectores en SQLite con [sqlite-vec](https://github.com/asg017/sqlite-vec).

```
Indexar:  carpeta de fotos ─▶ EmbeddingGemma 2 ─▶ vector (768 números) ─▶ SQLite + sqlite-vec
Buscar:   «un perro»       ─▶ EmbeddingGemma 2 ─▶ vector ─▶ vecinos más cercanos ─▶ fotos
```

Texto e imágenes caen en el mismo espacio vectorial, así que una frase y una foto que hablan de lo mismo quedan cerca.

El paso a paso está explicado en [este vídeo](https://www.youtube.com/watch?v=ZLP-49T5gW4).

## Requisitos

- [uv](https://docs.astral.sh/uv/)
- Unos 2 GB libres para el modelo, que se descarga la primera vez
- Mac con Apple Silicon, GPU NVIDIA o, más despacio, solo CPU

## Empezar

```bash
uv sync
uv run scripts/download_sample_photos.py   # 400 fotos de Unsplash en fotos/
uv run photosearch index                    # indexa fotos/ y todas sus subcarpetas
uv run photosearch serve                    # http://127.0.0.1:8000
```

Pon tus fotos dentro de `fotos/`, organizadas en las subcarpetas que quieras. En la base de datos se guardan rutas relativas con `/` (`fotos/viajes/playa.jpg`), que valen igual en Linux, macOS y Windows. Por eso hay que lanzar `index` y `serve` desde la carpeta que contiene `fotos/` y `data/`.

Si añades, borras o mueves fotos, pulsa **Actualizar fotos** en la web (verás una barra de progreso) o relanza `uv run photosearch index`: se indexan las nuevas y se quitan del índice las que ya no están, con sus miniaturas.

En la web puedes buscar mientras escribes, abrir una foto a pantalla completa (pasa a la anterior o la siguiente con las flechas, las teclas ← →, la rueda del ratón o deslizando el dedo; amplía con Ctrl + rueda, pellizcando o con doble clic, y arrastra para moverte por la foto ampliada; Esc o «Cerrar» vuelve a las miniaturas) y pedir «más como esta», o arrastrar una imagen desde el escritorio para encontrar las parecidas. A la izquierda tienes el árbol de carpetas de `fotos/` (en el móvil, se abre con ☰): pulsa una para ver sus fotos, ordenadas por fecha. Las fotos se colocan en una rejilla justificada, sin recortarlas, y las recientes y las carpetas se agrupan por meses. Arriba a la derecha eliges el tema: claro, oscuro o automático (como el sistema). Las búsquedas traen todas las fotos ordenadas de más a menos parecida, y se van pintando al bajar; con el deslizador «Parecido mínimo» escondes las que se parecen poco. Las recientes también se van cargando al bajar, de 60 en 60. El indexado solo procesa las fotos nuevas, así que puedes relanzarlo (o pulsar «Actualizar fotos») cuando añadas más.

## El manual del código

En [`explicacion/`](explicacion) hay un manual en HTML que explica cada fichero y las ideas de IA que hay detrás. Se abre con doble clic en `explicacion/index.html`, sin servidor.

Para tenerlo en un solo PDF, con los enlaces entre páginas, un índice y marcadores:

```bash
uv run scripts/manual_pdf.py                # genera explicacion/manual.pdf
```

La primera vez quizá haga falta descargar el navegador que usa para imprimir: `uv run --with playwright playwright install chromium`.

## El código, paso a paso

| Paso | Archivo | Qué hace |
|---|---|---|
| 1 | [`embedder.py`](src/photosearch/embedder.py) | Carga el modelo y convierte fotos y textos en vectores. Pruébalo con `uv run photosearch try "un perro" fotos/unsplash-237.jpg fotos/unsplash-10.jpg` |
| 2 | [`db.py`](src/photosearch/db.py) | Tabla `photos`, tabla vectorial `photo_vectors` y la búsqueda de vecinos en SQL. Pruébalo con `uv run python -m photosearch.db` |
| 3 | [`indexer.py`](src/photosearch/indexer.py) | Recorre `fotos/` y sus subcarpetas, calcula los vectores por lotes y guarda miniaturas |
| 4 | [`app.py`](src/photosearch/app.py) y [`static/`](src/photosearch/static) | La API con FastAPI y la web |

## Ajustes que importan

En [`embedder.py`](src/photosearch/embedder.py):

- **`VISION_TOKENS`**: 70 en este proyecto; el modelo usa 280 por defecto. Con menos tokens por imagen indexa más rápido, y para fotos 70 da resultados casi iguales.
- **`DIMS`**: 768. Gracias a Matryoshka puedes recortar a 512, 256 o 128 dimensiones y ocupar menos. Si lo cambias, vuelve a indexar: consultas y fotos deben tener el mismo tamaño.
- **Precisión:** bfloat16 en GPU y float32 en CPU. Google desaconseja float16 con este modelo.

Detalles que es fácil pasar por alto:

- La consulta de texto lleva el prefijo `task: search result | query: `, que pone `prompt_name="SearchQuery"`. Las imágenes van sin prefijo.
- Para procesar imágenes hace falta `torchvision` además de `sentence-transformers`.
- No se pueden mezclar vectores de modelos distintos. Si cambias de modelo, toca reindexar.

## Rendimiento medido

En un MacBook Pro M5 Pro, con bfloat16 y 70 tokens por imagen:

| | |
|---|---|
| Indexar | unas 26 fotos/s con las fotos de ejemplo (1200×800), contando lectura y miniaturas |
| Buscar por texto | unos 25 ms |
| «Más como esta» | 1 ms: reutiliza el vector guardado y no toca el modelo |
| Memoria de GPU | unos 1,6 GB |

Con la configuración por defecto del modelo (float32 y 280 tokens) indexaba a 3,6 fotos/s.

## Limitaciones

- No sabe contar: «tres personas» puede devolver tres tenedores.
- Entiende mal las negaciones: con «playa sin gente» se cuela alguna playa con gente.
- Siempre devuelve resultados, aunque no haya nada parecido. La puntuación se mueve en una franja estrecha (de 0,60 a 0,75), así que importa más el orden y la distancia entre el primer resultado y el resto que el número en sí.

## Créditos

Las fotos de ejemplo son de [Unsplash](https://unsplash.com/license) y se descargan desde [Lorem Picsum](https://picsum.photos).

La web usa los iconos de [Lucide](https://lucide.dev) (licencia ISC) y la fuente [Inter](https://rsms.me/inter/) (SIL Open Font License; el texto está en `src/photosearch/static/fonts/OFL.txt`).

## Licencia

Este proyecto parte de [local-photo-search](https://github.com/devexpert-io/local-photo-search), de Antonio Leiva / DevExpert, y mantiene su licencia [MIT](LICENSE) y su aviso de copyright, junto al de los cambios propios. El texto de la licencia está en inglés, su idioma original. Las fotos de ejemplo no forman parte del repositorio y mantienen la licencia de Unsplash.
