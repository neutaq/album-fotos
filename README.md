<div align="center">

# Álbum de fotos

**Busca en tus fotos con lenguaje natural, sin subir nada a la nube.**

Escribe «un perro en la playa» o «algo para cenar» y aparecen las fotos que encajan, aunque no tengan nombre ni etiquetas. Además encuentra las caras, aprende quién es quién y te deja buscar «Ana en la playa». Todo se ejecuta en tu ordenador.

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Pydantic](https://img.shields.io/badge/Pydantic-E92063?logo=pydantic&logoColor=white)](https://docs.pydantic.dev)
[![Uvicorn](https://img.shields.io/badge/Uvicorn-servidor-2C3E50)](https://uvicorn.dev)
[![EmbeddingGemma 2](https://img.shields.io/badge/EmbeddingGemma_2-4285F4?logo=google&logoColor=white)](https://huggingface.co/google/embeddinggemma-2)
[![Hugging Face · Transformers](https://img.shields.io/badge/Hugging_Face-Transformers-FFD21E?logo=huggingface&logoColor=black)](https://huggingface.co/docs/transformers)
[![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?logo=pytorch&logoColor=white)](https://pytorch.org)
[![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?logo=opencv&logoColor=white)](https://opencv.org)
[![YuNet](https://img.shields.io/badge/YuNet-caras-5C3EE8?logo=opencv&logoColor=white)](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)
[![AuraFace](https://img.shields.io/badge/AuraFace-fal-FFD21E?logo=huggingface&logoColor=black)](https://huggingface.co/fal/AuraFace-v1)
[![SQLite + sqlite-vec](https://img.shields.io/badge/SQLite_%2B_sqlite--vec-003B57?logo=sqlite&logoColor=white)](https://github.com/asg017/sqlite-vec)
[![JavaScript sin frameworks](https://img.shields.io/badge/JavaScript-sin_frameworks-F7DF1E?logo=javascript&logoColor=black)](#tecnologías)
[![Licencia MIT](https://img.shields.io/badge/Licencia-MIT-green)](LICENSE)

**[⬇ Descargar para Windows](https://github.com/neutaq/album-fotos/releases/latest)** · sin instalar nada ([cómo se usa](#ejecutable-para-windows))

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/capturas/busqueda-oscuro.jpg">
  <img src="docs/capturas/busqueda-claro.jpg" alt="Búsqueda «atardecer en la playa» en el modo avanzado: rejilla de fotos ordenadas por parecido, con su puntuación y el selector de tokens" width="900">
</picture>

</div>

## Cómo funciona

Usa [EmbeddingGemma 2](https://huggingface.co/google/embeddinggemma-2), el modelo de embeddings multimodal y abierto de Google, que convierte cada foto y cada búsqueda en un vector de 768 números. Los vectores se guardan en SQLite con [sqlite-vec](https://github.com/asg017/sqlite-vec), y buscar es encontrar los vectores más cercanos.

```
Indexar:  carpeta de fotos ─▶ EmbeddingGemma 2 ─▶ vector (768 números) ─▶ SQLite + sqlite-vec
Buscar:   «un perro»       ─▶ EmbeddingGemma 2 ─▶ vector ─▶ vecinos más cercanos ─▶ fotos
```

Texto e imágenes caen en el mismo espacio vectorial, así que una frase y una foto que hablan de lo mismo quedan cerca.

Para las personas hay otros dos modelos, también abiertos: [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) encuentra las caras y [AuraFace](https://huggingface.co/fal/AuraFace-v1) convierte cada una en un vector de 512 números, en el que las caras de la misma persona quedan cerca.

```
Caras:    foto ─▶ YuNet (dónde hay caras) ─▶ enderezar ─▶ AuraFace ─▶ vector (512 números) ─▶ comparar con las caras con nombre
Juntos:   «Ana» + «en la playa» ─▶ las fotos de Ana ─▶ entre ellas, las más cercanas a «en la playa»
```

La búsqueda por texto con EmbeddingGemma 2 (convertir fotos y textos en vectores y buscar los más cercanos en SQLite) está basada en el proyecto [local-photo-search](https://github.com/devexpert-io/local-photo-search) de Antonio Leiva / DevExpert, que explica cómo construirlo paso a paso en [este vídeo](https://www.youtube.com/watch?v=ZLP-49T5gW4). Lo demás es propio y no sale de ese proyecto. Sobre esa base se han añadido subcarpetas, actualización de fotos desde la web, árbol de carpetas, visor a pantalla completa con zoom, búsquedas completas con parecido mínimo, varios índices según los tokens por imagen, un estilo nuevo con tema claro y oscuro, y un manual del código. Y en este álbum, además, las personas: encontrar las caras, ponerles nombre, reconocerlas en las demás fotos y buscar por persona, junto con el ejecutable de Windows.

## Qué puedes hacer

- **Dos modos: normal y avanzado.** La web arranca siempre en el **modo normal**, pensado para cualquiera: buscar, mirar las fotos, «Actualizar fotos» y el tema, sin nada que configurar (siempre con 70 tokens por imagen). El botón **Avanzado** enseña, tras un aviso de que algunos ajustes pueden hacerla mucho más lenta, lo que sirve para hacer pruebas con el modelo: los tokens por imagen, «Puntuaciones» y el deslizador «Parecido mínimo».
- **Buscar mientras escribes.** Las búsquedas traen todas las fotos, de más a menos parecida, y se van pintando al bajar. En el modo avanzado, con el deslizador «Parecido mínimo» escondes las que se parecen poco, y «Puntuaciones» muestra la de cada foto.
- **Buscar por imagen:** arrastra una foto desde el escritorio, o abre una foto y pulsa «Más como esta».
- **Navegar por carpetas:** a la izquierda está el árbol de `fotos/` (en el móvil, se abre con ☰). Al pulsar una carpeta ves sus fotos, ordenadas por fecha. «Todas las fotos» vuelve a las recientes, que se cargan de 60 en 60 al bajar.
- **Poner nombre a las personas:** el álbum agrupa las caras que se parecen y pregunta «¿Quién es?». Con cada nombre, busca a esa persona en las demás fotos; si no está seguro, pregunta «¿Es Ana?», y en «Repasar dudas» avisa de los nombres que parecen equivocados. Nunca cambia lo que has puesto tú. A quien no conozcas lo puedes descartar. Las caras y los nombres no salen de tu ordenador.
- **Buscar por persona:** a la izquierda, pulsas a una persona y ves todas sus fotos. Con «Añadir a…» eliges a otra más y ves las fotos en las que salen juntas (solo ofrece a quien sale con ella en alguna foto). Y si escribes algo, como «en la playa», busca solo entre esas fotos. Da igual el orden: primero la persona y después el texto, o al revés.
- **Ver en grande:** al pulsar una foto se abre a pantalla completa. Pasa de foto con las flechas, las teclas ← →, la rueda del ratón o deslizando el dedo. Amplía con Ctrl + rueda, pellizcando o con doble clic, y arrastra para moverte por la foto ampliada. Esc o «Cerrar» vuelve a las miniaturas.
- **A tu gusto:** las fotos se colocan en una rejilla justificada, sin recortarlas, agrupadas por meses. Arriba a la derecha eliges el tema: claro, oscuro o automático (como el sistema).
- **Elegir cuánto detalle mira el modelo** (modo avanzado): en «Tokens por imagen» eliges 70, 140, 280, 560 o 1120. Con más tokens el modelo ve detalles más pequeños, como un texto en la foto, pero tarda mucho más. Cada opción tiene su propio índice: uno ya calculado se usa al momento, y uno sin calcular se calcula al elegirlo, después de avisar cuánto tardará en tu ordenador.
- **Mantenerlo al día:** el botón «Actualizar fotos» indexa las fotos nuevas, quita las borradas y reconoce las que has movido o cambiado de nombre. Después busca las caras en segundo plano, mientras sigues usando el álbum. En el modo normal solo pone al día el índice de 70; en el avanzado, todos los calculados. Mientras trabaja, un aviso abajo a la derecha enseña la barra de progreso, el tiempo restante y un botón «Detener».

<table>
  <tr>
    <td width="66%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/capturas/carpetas-oscuro.jpg">
        <img src="docs/capturas/carpetas-claro.jpg" alt="Árbol de carpetas a la izquierda y las fotos de la carpeta Playa, agrupadas por meses">
      </picture>
      <p align="center"><sub>Árbol de carpetas y fotos agrupadas por meses</sub></p>
      <img src="docs/capturas/visor.jpg" alt="Visor a pantalla completa con una puesta de sol en la playa">
      <p align="center"><sub>Visor a pantalla completa, con zoom y «Más como esta»</sub></p>
    </td>
    <td width="34%">
      <img src="docs/capturas/movil-inicio.jpg" alt="La web en el móvil: fotos recientes agrupadas por meses">
      <p align="center"><sub>En el móvil…</sub></p>
      <img src="docs/capturas/movil-carpetas.jpg" alt="El panel de carpetas abierto en el móvil">
      <p align="center"><sub>…con el panel de carpetas</sub></p>
    </td>
  </tr>
</table>

<sub>Las de carpetas y del móvil están en el modo normal; la de la búsqueda, en el avanzado. Las capturas usan solo las fotos de ejemplo de Unsplash, repartidas en carpetas por temas y con fechas de ejemplo; nunca fotos personales. Entre ellas no se repite ninguna persona, así que todavía no hay capturas de «Poner nombres» ni de la búsqueda por persona. Se rehacen con <code>uv run --with playwright scripts/readme_capturas.py</code>.</sub>

## Tecnologías

| Capa | Qué se usa |
|---|---|
| IA | [EmbeddingGemma 2](https://huggingface.co/google/embeddinggemma-2) con [sentence-transformers](https://sbert.net), [Transformers](https://huggingface.co/docs/transformers) y [PyTorch](https://pytorch.org) (+ torchvision); [huggingface_hub](https://huggingface.co/docs/huggingface_hub) descarga los modelos, siempre en la misma versión. bfloat16 en GPU (CUDA o Apple Silicon) y float32 en CPU |
| Datos | [SQLite](https://sqlite.org) (el `sqlite3` de Python) con la extensión [sqlite-vec](https://github.com/asg017/sqlite-vec): una tabla virtual `vec0` con distancia coseno. Sin servidor de base de datos |
| Imágenes | [Pillow](https://python-pillow.org) y [pillow-heif](https://github.com/bigcat88/pillow_heif) (para las fotos HEIC del iPhone): JPEG, PNG, WebP, HEIC, TIFF y BMP |
| Caras | [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (las encuentra) y [AuraFace](https://huggingface.co/fal/AuraFace-v1) (da un vector por cara), con [OpenCV](https://opencv.org); DBSCAN, de [scikit-learn](https://scikit-learn.org), las agrupa. Siempre en el procesador, aunque haya tarjeta gráfica, para que vaya igual en un ordenador familiar sin ella |
| Backend | [FastAPI](https://fastapi.tiangolo.com) servido con [Uvicorn](https://uvicorn.dev); la actualización de fotos corre en un hilo aparte y la web consulta su progreso |
| Frontend | HTML, CSS y **JavaScript puro, sin frameworks ni paso de compilación**: rejilla justificada solo con CSS, tema claro y oscuro con variables CSS, iconos SVG de [Lucide](https://lucide.dev) en línea y la fuente [Inter](https://rsms.me/inter/) servida en local (sin CDN) |
| Proyecto | Python 3.11 o superior gestionado con [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`) |
| Ejecutable | [PyInstaller](https://pyinstaller.org) en modo carpeta, con los modelos dentro, para Windows |

## Requisitos

- [uv](https://docs.astral.sh/uv/)
- Unos 2,3 GB libres para los modelos, que se descargan solos de Hugging Face la primera vez (no hace falta cuenta ni aceptar ninguna licencia): unos 2 GB de EmbeddingGemma 2 y 261 MB de AuraFace. YuNet (0,2 MB) va dentro del paquete
- Mac con Apple Silicon, GPU NVIDIA o, más despacio, solo CPU

## Empezar

```bash
uv sync
uv run scripts/download_sample_photos.py   # 400 fotos de Unsplash en fotos/
uv run photosearch index                    # indexa fotos/ y todas sus subcarpetas, y busca las caras
uv run photosearch serve                    # http://127.0.0.1:8001
```

Pon tus fotos dentro de `fotos/`, organizadas en las subcarpetas que quieras. Se indexan las JPEG, PNG, WebP, HEIC, TIFF y BMP; los vídeos y los demás ficheros se ignoran. En la base de datos se guardan rutas relativas con `/` (`fotos/viajes/playa.jpg`), que valen igual en Linux, macOS y Windows. Por eso hay que lanzar `index` y `serve` desde la carpeta que contiene `fotos/` y `data/`.

`fotos/` y `data/` (el índice y las miniaturas) están en `.gitignore`: tus fotos nunca se suben al repositorio.

Si añades, borras o mueves fotos, pulsa **Actualizar fotos** en la web (verás una barra de progreso) o relanza `uv run photosearch index`. Solo se procesan las fotos nuevas, y se quitan del índice las que ya no están, con sus miniaturas. Hasta entonces, una carpeta nueva no sale en el árbol de carpetas de la web: el árbol se saca de la base de datos, no del disco.

Opciones útiles:

```bash
uv run photosearch serve --port 8080         # otro puerto
uv run photosearch --data otra-base index    # índice y miniaturas en otra carpeta (va antes del comando)
uv run photosearch index --tokens 280        # calcula también el índice de 280 tokens (va después del comando)
uv run photosearch try "un cartel" foto.jpg --tokens 1120   # prueba el modelo con otros tokens, sin base de datos
```

En la terminal, Ctrl+C corta el indexado: lo que ya estaba guardado se queda, y la siguiente vez sigue por donde iba.

El servidor escucha solo en `127.0.0.1`, así que la web solo se abre desde el mismo ordenador. Además rechaza las peticiones que lleguen con otro nombre de servidor o desde otra web, para que una página abierta en tu navegador no pueda leer tus fotos.

## Ejecutable para Windows

Para usar el álbum en un PC con Windows sin instalar Python ni nada más, hay un ejecutable que lleva dentro Python, las bibliotecas, la web y los modelos (EmbeddingGemma 2, YuNet y AuraFace), y funciona sin conexión. **[Descárgalo de la última Release](https://github.com/neutaq/album-fotos/releases/latest)**: es el fichero `Album_fotos.zip` (1,4 GB), no «Source code».

Si prefieres generarlo tú, se hace **en Windows**, desde la carpeta del proyecto y con [uv](https://docs.astral.sh/uv/) instalado:

```powershell
uv run --group exe scripts/build_exe.py
```

¿No has usado nunca Python ni la terminal? Sigue la [guía paso a paso para generar el ejecutable](docs/ejecutable-windows.md): cómo instalar uv, bajar el proyecto (en ZIP o con git), dónde escribir la orden y qué hacer si algo falla.

Tarda unos minutos (la primera vez descarga los modelos) y deja en `dist/` la carpeta `Album_fotos` (unos 2,5 GB) y su zip. Lleva también una carpeta `licencias` con los avisos de todas las bibliotecas que van dentro, de Python, de los modelos, de los iconos y de la fuente. Antes de comprimir, el script ejecuta el programa con `--comprobar` para asegurarse de que carga los modelos y sqlite-vec, busca bien y agrupa caras.

Para usarlo, se descomprime el zip en una carpeta con permiso de escritura (por ejemplo, Documentos), se copian las fotos en `fotos` y se hace doble clic en `Album_fotos.exe`: se abre una ventana negra y, al poco, el navegador. La primera vez hay que pulsar «Actualizar fotos», que mira las fotos y después busca las caras; luego, «Poner nombres». Para apagarlo, se cierra la ventana negra. El `LEEME.txt` de la carpeta lo explica para quien no conoce el proyecto, incluido el aviso «Windows protegió su PC» que sale por no estar firmado.

En Windows, el PyTorch de PyPI es solo para el procesador: el ejecutable no usa la tarjeta gráfica, así que indexa a la velocidad de la columna «Solo con el procesador» de [Rendimiento medido](#rendimiento-medido). Buscar sigue siendo rápido, porque solo pasa por el modelo la frase que se escribe. Las caras van siempre con el procesador, también en este ordenador, así que tardan lo mismo aquí que en el ejecutable. El modelo va fijado a una versión (`MODEL_REVISION` en `embedder.py`), así que una carpeta `data/` calculada en otro PC con el proyecto sirve tal cual. `build/` y `dist/` no van a git.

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
| 2 | [`db.py`](src/photosearch/db.py) | Tabla `photos`, una tabla vectorial por cada número de tokens (`vectors_70`, `vectors_280`…) y la búsqueda de vecinos en SQL. Pruébalo con `uv run python -m photosearch.db` |
| 3 | [`indexer.py`](src/photosearch/indexer.py) | Recorre `fotos/` y sus subcarpetas, calcula los vectores por lotes en cada índice, mide la velocidad y guarda miniaturas |
| 4 | [`app.py`](src/photosearch/app.py) y [`static/`](src/photosearch/static) | La API con FastAPI y la web |
| 5 | [`launcher.py`](src/photosearch/launcher.py) | El ejecutable de Windows: arranca la web con el modelo que lleva dentro y abre el navegador. Pruébalo con `uv run python -m photosearch.launcher --comprobar` |
| 6 | [`faces.py`](src/photosearch/faces.py) | Encuentra las caras de cada foto y las convierte en vectores. Pruébalo con `uv run python -m photosearch.faces foto.jpg` |
| 7 | [`people.py`](src/photosearch/people.py) | Agrupa las caras, les pone nombre, reconoce a cada persona y avisa de las dudas. Pruébalo con `uv run python -m photosearch.people` |

## Ajustes que importan

En [`embedder.py`](src/photosearch/embedder.py):

- **`VISION_TOKENS`**: 70, el índice de partida; el modelo usa 280 por defecto. Con menos tokens por imagen indexa más rápido, y para fotos normales 70 da resultados muy parecidos. Las demás opciones (`TOKEN_OPTIONS`) se calculan desde la web o con `--tokens`.
- **`BATCH_SIZES`**: cuántas fotos van juntas al modelo en la GPU según los tokens (16 con 70 y 140, 8 con 280, 4 con 560 y 1120). En el procesador van de una en una, que allí es igual de rápido.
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

Velocidad de indexado según los tokens por imagen, con las fotos de ejemplo, en un PC con una NVIDIA RTX 5070 Ti y, sin usarla, solo con su procesador (AMD Ryzen 7 5700X):

| Tokens por imagen | Con la tarjeta gráfica | Solo con el procesador | 1.000 fotos, solo con el procesador |
|---:|---:|---:|---:|
| 70 | 97 fotos/s | 1,5 fotos/s | unos 11 minutos |
| 140 | 50 fotos/s | 0,64 fotos/s | unos 26 minutos |
| 280 | 24 fotos/s | 0,28 fotos/s | 1 hora |
| 560 | 10 fotos/s | 0,11 fotos/s | 2 horas y media |
| 1120 | 3,7 fotos/s | 0,04 fotos/s | entre 6 y 7 horas |

Sin tarjeta gráfica todo va unas 65 veces más lento, y cada vez que se dobla el número de tokens, unas 2,4 veces más lento. Por eso la web avisa y estima el tiempo antes de calcular un índice nuevo.

## Limitaciones

- No sabe contar: «tres personas» puede devolver tres tenedores.
- Entiende mal las negaciones: con «playa sin gente» se cuela alguna playa con gente.
- Siempre devuelve resultados, aunque no haya nada parecido. La puntuación se mueve en una franja estrecha (de 0,50 a 0,75), así que importa más el orden y la distancia entre el primer resultado y el resto que el número en sí.

## Créditos

- **Proyecto original:** [local-photo-search](https://github.com/devexpert-io/local-photo-search), de Antonio Leiva / [DevExpert](https://devexpert.io), con su [vídeo explicativo](https://www.youtube.com/watch?v=ZLP-49T5gW4). En él se basa la búsqueda por texto con EmbeddingGemma 2; las caras, las personas y lo demás que se ha añadido no.
- **Modelo:** [EmbeddingGemma 2](https://huggingface.co/google/embeddinggemma-2), de Google (licencia Apache 2.0). No viene en el repositorio: se descarga al usarlo por primera vez, siempre en la misma versión. El ejecutable de Windows sí lo lleva dentro.
- **Bibliotecas de IA:** [Transformers](https://github.com/huggingface/transformers), [sentence-transformers](https://github.com/huggingface/sentence-transformers) y [huggingface_hub](https://github.com/huggingface/huggingface_hub), de [Hugging Face](https://huggingface.co) (licencia Apache 2.0). Los modelos se descargan de Hugging Face Hub.
- **Caras:** [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), de Shiqi Yu (licencia MIT; el texto está en `src/photosearch/models/LICENSE-yunet.txt`), y [AuraFace](https://huggingface.co/fal/AuraFace-v1), de fal (licencia Apache 2.0), que se descarga la primera vez. El ejecutable de Windows lleva los dos dentro.
- **Búsqueda vectorial:** [sqlite-vec](https://github.com/asg017/sqlite-vec), de Alex Garcia (licencias MIT y Apache 2.0).
- **Fotos de ejemplo:** [Unsplash](https://unsplash.com/license), descargadas desde [Lorem Picsum](https://picsum.photos).
- **Web:** iconos de [Lucide](https://lucide.dev) (licencia ISC; el texto está en `src/photosearch/static/LICENSE-lucide.txt`) y fuente [Inter](https://rsms.me/inter/) (SIL Open Font License; el texto está en `src/photosearch/static/fonts/OFL.txt`).

## Licencia

La búsqueda por texto con EmbeddingGemma 2 parte de [local-photo-search](https://github.com/devexpert-io/local-photo-search), de Antonio Leiva / DevExpert, y por eso el proyecto mantiene su licencia [MIT](LICENSE) y su aviso de copyright, junto al de los cambios propios. El texto de la licencia está en inglés, su idioma original. Las fotos de ejemplo no forman parte del repositorio y mantienen la licencia de Unsplash.
