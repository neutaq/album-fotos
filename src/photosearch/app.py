"""Paso 4 · La API y la web: buscar, ver las fotos por carpetas o por personas, poner nombres y elegir los tokens."""

import io
import os
import threading
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db as store
from . import people
from .embedder import TOKEN_OPTIONS, VISION_TOKENS, Embedder
from .indexer import crop_path, fill_ratios, index_folder, load_photo, relative_path, save_crop, scan_faces

DATA_DIR = Path(os.environ.get("PHOTOSEARCH_DATA", "data"))
PHOTOS_DIR = Path("fotos")
STATIC_DIR = Path(__file__).parent / "static"
LOCAL_HOSTS = ["127.0.0.1", "localhost"]  # los nombres con los que se abre la web en este ordenador
MAX_UPLOAD = 50 * 1024 * 1024  # 50 MB: de sobra para una foto, y nadie llena la memoria con una subida
(DATA_DIR / "thumbs").mkdir(parents=True, exist_ok=True)

state: dict = {}
model_lock = threading.Lock()  # un único modelo compartido por todas las peticiones
db_lock = threading.Lock()  # y una única conexión a SQLite: las peticiones llegan a la vez, en hilos distintos
index_lock = threading.Lock()  # una sola actualización de fotos a la vez
stop_refresh = threading.Event()  # «Detener»: el hilo lo mira entre foto y foto
refresh_state: dict = {"running": False, "phase": "photos", "stopping": False, "computing": None, "done": 0, "total": None, "result": None, "error": None}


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


def check_tokens(tokens: int) -> int:
    if tokens not in TOKEN_OPTIONS:
        raise HTTPException(400, f"El modelo solo admite {', '.join(map(str, TOKEN_OPTIONS))} tokens por imagen")
    return tokens


def respond(results: list[dict], start: float) -> dict:
    for result in results:
        result["thumb"] = f"/thumbs/{result['id']}.jpg"
    return {"results": results, "ms": round((time.perf_counter() - start) * 1000)}


Together = Annotated[list[int], Query()]  # ?person=3&person=5: solo las fotos en las que salen todas


def among(together: list[int]) -> list[int] | None:
    """Las fotos entre las que se busca: None, todas. Hay que llamarla con db_lock cogido."""
    return people.photos_with(state["db"], together) if together else None


@app.get("/api/search")
def search(q: str, k: int = 30, tokens: int = VISION_TOKENS, person: Together = []) -> dict:
    start = time.perf_counter()
    with model_lock:
        vector = state["embedder"].embed_query(q)  # el texto no usa tokens de imagen: vale para cualquier índice
    with db_lock:
        results = store.search(state["db"], vector, k, tokens=check_tokens(tokens), among=among(person))
    return respond(results, start)


@app.get("/api/similar/{photo_id}")
def similar(photo_id: int, k: int = 30, tokens: int = VISION_TOKENS, person: Together = []) -> dict:
    start = time.perf_counter()
    with db_lock:
        vector = store.get_vector(state["db"], photo_id, check_tokens(tokens))  # ya está guardado: no hace falta el modelo
        if vector is None:
            raise HTTPException(404, "Foto no encontrada en este índice")
        results = store.search(state["db"], vector, k, exclude=photo_id, tokens=tokens, among=among(person))
    return respond(results, start)


@app.post("/api/search-by-image")
def search_by_image(file: UploadFile, k: int = 30, tokens: int = VISION_TOKENS, person: Together = []) -> dict:
    start = time.perf_counter()
    check_tokens(tokens)
    data = file.file.read(MAX_UPLOAD + 1)  # un byte de más basta para saber si se pasa
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "La foto ocupa más de 50 MB")
    try:
        image, _ = load_photo(io.BytesIO(data), tokens)
    except Exception:  # como en el indexador: un fichero dañado o que no es una foto
        raise HTTPException(400, "No es una foto que se pueda abrir")
    with model_lock:
        vector = state["embedder"].embed_images([image], tokens)[0]  # con los mismos tokens que el índice
    with db_lock:
        results = store.search(state["db"], vector, k, tokens=tokens, among=among(person))
    return respond(results, start)


@app.get("/api/photos")
def latest(limit: int = 60, offset: int = 0, folder: str | None = None, person: Together = []) -> dict:
    with db_lock:
        if person:  # todas las de una persona, o en las que salen varias juntas
            return respond(people.person_photos(state["db"], person), time.perf_counter())
        if folder is not None:  # las de una carpeta del árbol, en vez de las más recientes
            return respond(store.folder_photos(state["db"], folder), time.perf_counter())
        page = respond(store.latest(state["db"], limit, offset), time.perf_counter())
        page["total"] = store.count_photos(state["db"])  # para saber si quedan más páginas
    return page


@app.get("/api/tokens")
def tokens_info() -> dict:
    """Cada número de tokens: si su índice está calculado, cuántas fotos tiene y a qué velocidad se calculó."""
    embedder = state["embedder"]
    with db_lock:
        options, total = store.token_stats(state["db"], embedder.device), store.count_photos(state["db"])
    return {
        "options": options,
        "total": total,
        "default": VISION_TOKENS,
        "device": embedder.device,  # "cuda", "mps" o "cpu": sin GPU, la web avisa de que irá mucho más lento
        "device_name": embedder.device_name,
    }


@app.get("/api/folders")
def folders() -> dict:
    with db_lock:
        return store.folder_tree(state["db"], relative_path(PHOTOS_DIR))


@app.get("/api/photos/{photo_id}/original")
def original(photo_id: int) -> Response:
    with db_lock:
        photo = store.get_photo(state["db"], photo_id)  # sin el candado, a veces llegaba otra foto o ninguna
    if photo is None:
        raise HTTPException(404, "Foto no encontrada")
    path = Path(photo["path"])
    if path.suffix.lower() not in {".heic", ".tif", ".tiff"}:
        return FileResponse(path)
    image, _ = load_photo(path)  # los navegadores no muestran HEIC ni TIFF: la servimos como JPEG
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=90)
    return Response(buffer.getvalue(), media_type="image/jpeg")


class FaceList(BaseModel):
    """Lo que envía la web al poner nombres: las caras y, según la acción, un nombre o una persona."""

    faces: list[int]
    name: str = ""
    not_faces: list[int] = []  # caras del grupo que el usuario ha quitado antes de ponerle nombre
    person: int | None = None


class PersonName(BaseModel):
    name: str
    merge: bool = False


def change(action: Callable, *args) -> dict:
    """Hace un cambio en las personas, entero o nada, y devuelve la lista al día."""
    with db_lock:
        db = state["db"]
        try:
            action(db, *args)
            db.commit()
        except FileExistsError as error:  # ya hay otra persona con ese nombre: la web pregunta si son la misma
            db.rollback()
            raise HTTPException(409, str(error))
        except ValueError as error:
            db.rollback()
            raise HTTPException(400, str(error))
        except Exception:
            db.rollback()  # sin esto, lo que quedara a medias se guardaría con el siguiente cambio
            raise
        return {"people": people.list_people(db)}


@app.get("/api/people")
def people_list() -> dict:
    with db_lock:
        return {"people": people.list_people(state["db"]), "faces": store.count_faces(state["db"])}


@app.get("/api/people/together")
def people_together(person: Together) -> dict:
    with db_lock:
        return {"people": people.companions(state["db"], person)}


@app.get("/api/people/groups")
def people_groups(limit: int = 20) -> dict:
    with db_lock:
        found = people.groups(state["db"])
    return {"total": len(found), "groups": found[:limit]}


@app.get("/api/people/hidden")
def people_hidden(limit: int = 20) -> dict:
    with db_lock:
        found = people.groups(state["db"], people.LATER)
        discarded = people.count_discarded(state["db"])
    return {"total": len(found), "groups": found[:limit], "discarded": discarded}


@app.get("/api/people/discarded")
def people_discarded(limit: int = 20) -> dict:
    with db_lock:
        found = people.groups(state["db"], people.DISCARDED)
    return {"total": len(found), "groups": found[:limit]}


@app.get("/api/people/questions")
def people_questions(limit: int = 200) -> dict:
    with db_lock:
        found = people.questions(state["db"])
    return {"total": len(found), "questions": found[:limit]}


@app.get("/api/people/doubts")
def people_doubts() -> dict:
    with db_lock:
        return {"doubts": people.doubts(state["db"])}


@app.post("/api/people/{person_id}/rename")
def people_rename(person_id: int, body: PersonName) -> dict:
    return change(people.rename, person_id, body.name, body.merge)


@app.post("/api/people/{person_id}/forget")
def people_forget(person_id: int) -> dict:
    return change(people.forget, person_id)


@app.post("/api/faces/name")
def faces_name(body: FaceList) -> dict:
    return change(people.name_faces, body.faces, body.name, body.not_faces)


@app.post("/api/faces/reject")
def faces_reject(body: FaceList) -> dict:
    if body.person is None:
        raise HTTPException(400, "Falta decir quién no es")
    return change(people.reject, body.faces, body.person)


@app.post("/api/faces/hide")
def faces_hide(body: FaceList) -> dict:
    return change(people.hide, body.faces)


@app.post("/api/faces/discard")
def faces_discard(body: FaceList) -> dict:
    return change(people.discard, body.faces)


@app.post("/api/faces/restore")
def faces_restore(body: FaceList) -> dict:
    return change(people.restore, body.faces)


@app.post("/api/faces/accept")
def faces_accept(body: FaceList) -> dict:
    return change(people.accept, body.faces)


@app.get("/api/photos/{photo_id}/faces")
def faces_of_photo(photo_id: int) -> dict:
    with db_lock:
        return {"faces": people.photo_faces(state["db"], photo_id)}


@app.get("/faces/{face_id}.jpg")
def face_crop(face_id: int) -> FileResponse:
    """El recorte de una cara. Si falta, se hacen los de todas las caras de su foto: abrirla es lo que más tarda."""
    target = crop_path(DATA_DIR, face_id)
    if not target.is_file():
        with db_lock:
            faces = people.faces_beside(state["db"], face_id)
        if not faces:
            raise HTTPException(404, "Cara no encontrada")
        try:
            image, _ = load_photo(Path(faces[0]["path"]), 1120)
        except OSError:  # la foto se ha movido o borrado y aún no se ha actualizado
            raise HTTPException(404, "No se encuentra la foto de esta cara")
        for face in faces:
            save_crop(image, face, crop_path(DATA_DIR, face["id"]))
    return FileResponse(target)


def report_progress(done: int, total: int) -> None:
    refresh_state.update(done=done, total=total)


def run_refresh(tokens: int | None, all_indexes: bool, faces: bool) -> None:
    """Se ejecuta en un hilo aparte: indexa fotos/, busca las caras y deja el resultado en refresh_state."""
    start = time.perf_counter()
    try:
        summary = index_folder(PHOTOS_DIR, DATA_DIR, state["embedder"], model_lock, report_progress, tokens, stop_refresh, all_indexes)
        result = {**summary, "ms": round((time.perf_counter() - start) * 1000)}
        refresh_state["result"] = result  # la web enseña ya las fotos nuevas, sin esperar a las caras
        if faces and not summary["stopped"]:
            refresh_state.update(phase="faces", done=0, total=None)
            try:
                refresh_state["result"] = {**result, "faces": scan_faces(DATA_DIR, progress=report_progress, stop=stop_refresh)}
            except Exception as error:  # por ejemplo, sin internet para descargar el modelo: las fotos ya están al día
                refresh_state["result"] = {**result, "faces_error": str(error)}
    except Exception as error:  # en un hilo nadie más lo vería: se guarda para la web
        refresh_state["error"] = str(error)
    finally:
        refresh_state["running"] = False
        index_lock.release()


@app.post("/api/refresh", status_code=202)
def refresh(tokens: int | None = None, all_indexes: bool = True) -> dict:
    """Pone al día los índices calculados (fotos nuevas, borradas o movidas) y busca las caras. Si se pide, calcula un índice nuevo.

    El modo normal de la web pide `all_indexes=false`: solo el de partida, que es el único en el que busca.
    """
    if tokens is not None:
        check_tokens(tokens)
    if not index_lock.acquire(blocking=False):  # no espera: si ya hay una en marcha, avisa
        raise HTTPException(409, "Ya se están actualizando las fotos")
    with db_lock:
        computed = store.computed_tokens(state["db"])
    computing = tokens if tokens not in computed else None  # un índice nuevo, no solo ponerlo al día
    stop_refresh.clear()
    refresh_state.update(running=True, phase="photos", stopping=False, computing=computing, done=0, total=None, result=None, error=None)
    threading.Thread(target=run_refresh, args=(tokens, all_indexes, computing is None), daemon=True).start()
    return dict(refresh_state)


@app.post("/api/refresh/stop")
def refresh_stop() -> dict:
    """Pide al hilo que pare. Responde enseguida; el hilo termina la foto (o el lote) en curso y lo deja todo en orden."""
    if not refresh_state["running"]:
        raise HTTPException(409, "No hay ninguna actualización en marcha")
    stop_refresh.set()
    refresh_state["stopping"] = True
    return dict(refresh_state)


@app.get("/api/refresh")
def refresh_status() -> dict:
    return dict(refresh_state)  # una copia: el hilo puede cambiarlo mientras se envía


app.mount("/thumbs", StaticFiles(directory=DATA_DIR / "thumbs"), name="thumbs")
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="web")
