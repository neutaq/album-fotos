"""Paso 4 · La API y la web: buscar por texto, por foto y «más como esta», y ver las fotos por carpetas."""

import io
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import db as store
from .embedder import Embedder
from .indexer import fill_ratios, index_folder, load_photo, relative_path

DATA_DIR = Path(os.environ.get("PHOTOSEARCH_DATA", "data"))
PHOTOS_DIR = Path("fotos")
STATIC_DIR = Path(__file__).parent / "static"
LOCAL_HOSTS = ["127.0.0.1", "localhost"]  # los nombres con los que se abre la web en este ordenador
MAX_UPLOAD = 50 * 1024 * 1024  # 50 MB: de sobra para una foto, y nadie llena la memoria con una subida
(DATA_DIR / "thumbs").mkdir(parents=True, exist_ok=True)

state: dict = {}
model_lock = threading.Lock()  # un único modelo compartido por todas las peticiones
index_lock = threading.Lock()  # una sola actualización de fotos a la vez
refresh_state: dict = {"running": False, "done": 0, "total": None, "result": None, "error": None}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["db"] = store.connect(DATA_DIR / "photos.db")
    fill_ratios(state["db"], DATA_DIR / "thumbs")  # las fotos indexadas antes de guardar su proporción
    state["embedder"] = Embedder()  # se carga una vez, al arrancar
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)  # contra el DNS rebinding


@app.middleware("http")
async def same_origin(request: Request, call_next):
    origin = request.headers.get("origin")  # el navegador dice desde qué web se envía la petición
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return Response("Solo se aceptan peticiones de esta misma web", status_code=403)
    return await call_next(request)


@app.middleware("http")
async def no_cache(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"  # el navegador pregunta siempre si hay una versión nueva
    return response


def respond(results: list[dict], start: float) -> dict:
    for result in results:
        result["thumb"] = f"/thumbs/{result['id']}.jpg"
    return {"results": results, "ms": round((time.perf_counter() - start) * 1000)}


@app.get("/api/search")
def search(q: str, k: int = 30) -> dict:
    start = time.perf_counter()
    with model_lock:
        vector = state["embedder"].embed_query(q)
    return respond(store.search(state["db"], vector, k), start)


@app.get("/api/similar/{photo_id}")
def similar(photo_id: int, k: int = 30) -> dict:
    start = time.perf_counter()
    vector = store.get_vector(state["db"], photo_id)  # ya está guardado: no hace falta el modelo
    if vector is None:
        raise HTTPException(404, "Foto no encontrada")
    return respond(store.search(state["db"], vector, k, exclude=photo_id), start)


@app.post("/api/search-by-image")
def search_by_image(file: UploadFile, k: int = 30) -> dict:
    start = time.perf_counter()
    data = file.file.read(MAX_UPLOAD + 1)  # un byte de más basta para saber si se pasa
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "La foto ocupa más de 50 MB")
    try:
        image, _ = load_photo(io.BytesIO(data))
    except Exception:  # como en el indexador: un fichero dañado o que no es una foto
        raise HTTPException(400, "No es una foto que se pueda abrir")
    with model_lock:
        vector = state["embedder"].embed_images([image])[0]
    return respond(store.search(state["db"], vector, k), start)


@app.get("/api/photos")
def latest(limit: int = 60, offset: int = 0, folder: str | None = None) -> dict:
    if folder is not None:  # las de una carpeta del árbol, en vez de las más recientes
        return respond(store.folder_photos(state["db"], folder), time.perf_counter())
    page = respond(store.latest(state["db"], limit, offset), time.perf_counter())
    page["total"] = store.count_photos(state["db"])  # para saber si quedan más páginas
    return page


@app.get("/api/folders")
def folders() -> dict:
    return store.folder_tree(state["db"], relative_path(PHOTOS_DIR))


@app.get("/api/photos/{photo_id}/original")
def original(photo_id: int) -> Response:
    photo = store.get_photo(state["db"], photo_id)
    if photo is None:
        raise HTTPException(404, "Foto no encontrada")
    path = Path(photo["path"])
    if path.suffix.lower() != ".heic":
        return FileResponse(path)
    image, _ = load_photo(path)  # los navegadores no muestran HEIC: la servimos como JPEG
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=90)
    return Response(buffer.getvalue(), media_type="image/jpeg")


def report_progress(done: int, total: int) -> None:
    refresh_state.update(done=done, total=total)


def run_refresh() -> None:
    """Se ejecuta en un hilo aparte: indexa fotos/ y deja el resultado en refresh_state."""
    start = time.perf_counter()
    try:
        summary = index_folder(PHOTOS_DIR, DATA_DIR, state["embedder"], model_lock, report_progress)
        refresh_state["result"] = {**summary, "ms": round((time.perf_counter() - start) * 1000)}
    except Exception as error:  # en un hilo nadie más lo vería: se guarda para la web
        refresh_state["error"] = str(error)
    finally:
        refresh_state["running"] = False
        index_lock.release()


@app.post("/api/refresh", status_code=202)
def refresh() -> dict:
    """Empieza a indexar las fotos nuevas de fotos/ y a quitar las borradas o movidas."""
    if not index_lock.acquire(blocking=False):  # no espera: si ya hay una en marcha, avisa
        raise HTTPException(409, "Ya se están actualizando las fotos")
    refresh_state.update(running=True, done=0, total=None, result=None, error=None)
    threading.Thread(target=run_refresh, daemon=True).start()
    return dict(refresh_state)


@app.get("/api/refresh")
def refresh_status() -> dict:
    return dict(refresh_state)  # una copia: el hilo puede cambiarlo mientras se envía


app.mount("/thumbs", StaticFiles(directory=DATA_DIR / "thumbs"), name="thumbs")
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="web")
