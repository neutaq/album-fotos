"""Paso 3 · Indexar: recorrer una carpeta, calcular los vectores de cada foto y guardarlos. Después, buscar sus caras."""

import hashlib
import math
import os
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import closing, nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

from PIL import Image, ImageFile, ImageOps
from pillow_heif import register_heif_opener

from . import db as store
from .embedder import VISION_TOKENS, Embedder

if TYPE_CHECKING:
    from .faces import FaceFinder  # solo para la anotación: OpenCV se carga al buscar caras

register_heif_opener()  # para abrir .heic (iPhone y algunas descargas de Google Fotos)
ImageFile.LOAD_TRUNCATED_IMAGES = True  # fotos cortadas (una copia a medias): mejor con una franja gris que fuera del álbum

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff", ".bmp"}
BATCH_SIZE = 16
THUMB_SIZE = 512
CROP_SIZE = 220  # píxeles del recorte de una cara
CROP_MARGIN = 0.35  # con el pelo y la barbilla se reconoce mejor a la gente
EXIF_IFD = 0x8769
DATE_TAKEN = 36867  # DateTimeOriginal
FINGERPRINT_BYTES = 64 * 1024  # del principio y del final: leer las fotos enteras tardaría mucho en un disco lento


class Stopped(Exception):
    """Se ha pedido parar: corta los bucles anidados de una vez."""


def find_photos(folder: Path) -> list[Path]:
    return sorted(path for path in folder.rglob("*") if path.suffix.lower() in EXTENSIONS)  # rglob: también subcarpetas


def relative_path(path: Path) -> str:
    """Ruta relativa a la carpeta de trabajo, con «/»: vale igual en Linux, macOS y Windows."""
    return Path(os.path.relpath(path)).as_posix()  # fotos/viajes/playa.jpg


def load_photo(source: Path | BinaryIO, tokens: int = VISION_TOKENS) -> tuple[Image.Image, str | None]:
    image = Image.open(source)
    side = max(1024, round(16 * math.sqrt(9 * tokens)))  # cada token junta 3×3 parches de 16 px: con 1120, unos 1600 px
    image.draft("RGB", (side, side))  # en JPEG decodifica ya reducida, pero sin quitarle al modelo la resolución que usa
    taken_at = image.getexif().get_ifd(EXIF_IFD).get(DATE_TAKEN)  # "2026:07:15 18:32:10"
    if taken_at:
        taken_at = taken_at.replace(":", "-", 2).replace(" ", "T")
    image = ImageOps.exif_transpose(image).convert("RGB")  # endereza las fotos del móvil
    return image, taken_at


def fingerprint(path: Path) -> str | None:
    """Una huella del contenido: no cambia al mover la foto o cambiarle el nombre."""
    try:
        with path.open("rb") as file:
            size = file.seek(0, os.SEEK_END)
            digest = hashlib.blake2b(str(size).encode(), digest_size=16)
            for start in (0, max(0, size - FINGERPRINT_BYTES)):
                file.seek(start)
                digest.update(file.read(FINGERPRINT_BYTES))
    except OSError:  # no se puede leer: se queda sin huella
        return None
    return digest.hexdigest()


def fill_fingerprints(db: sqlite3.Connection) -> None:
    """Calcula la huella de las fotos indexadas antes de que existiera."""
    for row in store.missing_fingerprints(db):
        if value := fingerprint(Path(row["path"])):
            store.set_fingerprint(db, row["id"], value)
    db.commit()


def follow_moved(db: sqlite3.Connection, folder: Path) -> int:
    """Las fotos que han cambiado de carpeta o de nombre conservan su id, y con él sus vectores, sus caras y sus nombres."""
    indexed = store.indexed_paths(db)
    inside = relative_path(folder)
    lost = {  # huella → id de las fotos que ya no están donde estaban
        store.get_photo(db, photo_id)["fingerprint"]: photo_id
        for path, photo_id in indexed.items()
        if Path(path).is_relative_to(inside) and not Path(path).is_file()
    }
    lost.pop(None, None)
    moved = 0
    for path in find_photos(folder) if lost else []:
        if relative_path(path) not in indexed and (photo_id := lost.pop(fingerprint(path), None)):
            store.set_path(db, photo_id, relative_path(path))
            moved += 1
    db.commit()
    return moved


def remove_missing(db: sqlite3.Connection, folder: Path, thumbs: Path) -> int:
    """Quita del índice las fotos de la carpeta que ya no están en disco."""
    inside = relative_path(folder)
    missing = [
        photo_id
        for path, photo_id in store.indexed_paths(db).items()
        if Path(path).is_relative_to(inside) and not Path(path).is_file()  # solo dentro de la carpeta indexada
    ]
    for photo_id in missing:
        drop_crops(db, thumbs.parent, photo_id)
        store.delete_photo(db, photo_id)
        (thumbs / f"{photo_id}.jpg").unlink(missing_ok=True)
    db.commit()
    return len(missing)


def fill_ratios(db: sqlite3.Connection, thumbs: Path) -> int:
    """Guarda la proporción de las fotos indexadas antes de que existiera, sacándola de su miniatura."""
    missing = store.missing_ratios(db)
    for photo_id in missing:
        try:
            width, height = Image.open(thumbs / f"{photo_id}.jpg").size  # solo lee la cabecera, no la imagen
        except OSError:  # sin miniatura: la web usará 4:3
            continue
        store.set_ratio(db, photo_id, round(width / height, 4))
    db.commit()
    return len(missing)


def index_folder(
    folder: Path,
    data_dir: Path,
    embedder: Embedder | None = None,
    lock: threading.Lock | None = None,
    progress: Callable[[int, int], None] | None = None,
    tokens: int | None = None,
    stop: threading.Event | None = None,
    all_indexes: bool = True,
) -> dict:
    """Quita las fotos borradas, da de alta las nuevas y calcula los vectores que falten en cada índice.

    Si `stop` se activa, para tras la foto (o el lote, en la GPU) en curso. Lo del lote a medias no se guarda,
    y un índice que se estaba calculando por primera vez se borra entero: pararlo es arrepentirse.
    Con `all_indexes=False` (el modo normal de la web) solo pone al día el de partida; los demás, la próxima vez.
    """
    if not folder.is_dir():
        raise FileNotFoundError(f"No encuentro la carpeta {folder}")
    if not Path(os.path.abspath(folder)).is_relative_to(Path.cwd()):  # si no, la ruta relativa empezaría por ..
        raise ValueError(f"La carpeta {folder} tiene que estar dentro de {Path.cwd()}")
    if tokens is not None:
        store.vectors_table(tokens)  # ValueError si el modelo no admite esos tokens, antes de tocar nada
    thumbs = data_dir / "thumbs"
    thumbs.mkdir(parents=True, exist_ok=True)
    with closing(store.connect(data_dir / "photos.db")) as db:  # la cierra al salir, pase lo que pase: lo no guardado se descarta
        fill_fingerprints(db)
        moved = follow_moved(db, folder)  # antes de quitar nada: una foto movida no es una foto borrada
        removed = remove_missing(db, folder, thumbs)
        fill_ratios(db, thumbs)
        targets = (store.computed_tokens(db) if all_indexes else []) or [VISION_TOKENS]  # los índices que ya existen (o el de partida)
        first_time = tokens is not None and tokens not in targets
        if first_time:
            targets = sorted([*targets, tokens])  # y el que se pide calcular por primera vez
        for target in targets:
            store.ensure_vectors(db, target)

        # Qué falta: las fotos nuevas necesitan todos los índices; las ya indexadas, los que no tengan
        already_indexed = store.indexed_paths(db)
        work = {
            relative_path(path): (path, None, list(targets))  # (ruta, id si ya está indexada, índices que le faltan)
            for path in find_photos(folder)
            if relative_path(path) not in already_indexed
        }
        new = len(work)
        for target in targets:
            for row in store.missing_vectors(db, target):
                work.setdefault(row["path"], (Path(row["path"]), row["id"], []))[2].append(target)
        pending = list(work.values())
        total = sum(len(wanted) for _, _, wanted in pending)
        print(f"{removed} fotos quitadas, {moved} movidas, {new} nuevas y {total} vectores por calcular ({', '.join(map(str, targets))} tokens)")
        summary = {"added": 0, "removed": removed, "moved": moved, "skipped": 0, "total": len(already_indexed),
                   "vectors": dict.fromkeys(targets, 0), "stopped": False}
        if not pending:
            return summary
        if progress:
            progress(0, total)

        embedder = embedder or Embedder()  # el servidor pasa el suyo, ya cargado
        seconds = dict.fromkeys(targets, 0.0)
        timed = dict.fromkeys(targets, 0)  # vectores cronometrados: el primer trozo de cada índice no cuenta
        warm = set()  # índices que ya han pasado su primer trozo
        done = 0
        try:
            for i in range(0, len(pending), BATCH_SIZE):
                photos, vectors, vectors_done = [], {}, dict.fromkeys(targets, 0)
                for path, photo_id, wanted in pending[i : i + BATCH_SIZE]:
                    try:
                        image, taken_at = load_photo(path, max(wanted))  # una sola vez, con la resolución del índice mayor
                    except Exception as error:  # archivo dañado o formato que Pillow no entiende
                        print(f"\n  Me salto {relative_path(path)}: {error}")
                        summary["skipped"] += 1
                        done += len(wanted)
                        continue
                    photos.append((path, photo_id, taken_at, image, wanted))

                # Primero se calcula todo el lote, sin tocar la base de datos: así no se queda bloqueada mientras tanto
                for target in targets:
                    group = [(path, image) for path, _, _, image, wanted in photos if target in wanted]
                    size = embedder.batch_size(target)
                    for j in range(0, len(group), size):  # a trozos: entre uno y otro se puede parar o buscar
                        if stop and stop.is_set():
                            raise Stopped
                        chunk = group[j : j + size]
                        start = time.perf_counter()
                        with lock or nullcontext():  # sin lock (CLI), un contexto que no hace nada
                            rows = embedder.embed_images([image for _, image in chunk], target)
                        if target in warm:  # el primero incluye preparar la GPU para ese tamaño: falsearía la velocidad
                            seconds[target] += time.perf_counter() - start
                            timed[target] += len(chunk)
                        warm.add(target)
                        for (path, _), vector in zip(chunk, rows):
                            vectors[path, target] = vector
                        vectors_done[target] += len(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done, total)  # la web lo enseña como barra de progreso
                        print(f"\r  {done}/{total} vectores", end="", flush=True)
                marks = {path: fingerprint(path) for path, photo_id, *_ in photos if photo_id is None}

                # Y después se guarda de una vez, en una transacción corta
                added = 0
                for path, photo_id, taken_at, image, wanted in photos:
                    if photo_id is None:  # foto nueva: se da de alta una sola vez, aunque vaya a varios índices
                        ratio = round(image.width / image.height, 4)  # ancho / alto, ya enderezada: la web monta las filas con esto
                        photo_id = store.add_photo(db, relative_path(path), taken_at, ratio, marks[path])
                        added += 1
                    for target in wanted:
                        store.add_vector(db, target, photo_id, vectors[path, target])
                    if not (thumbs / f"{photo_id}.jpg").exists():
                        image.thumbnail((THUMB_SIZE, THUMB_SIZE))
                        image.save(thumbs / f"{photo_id}.jpg", quality=85)
                db.commit()  # lote a lote: si se para, lo anterior queda guardado
                summary["added"] += added  # solo se cuenta lo que ya está guardado
                for target, count in vectors_done.items():
                    summary["vectors"][target] += count
        except Stopped:
            summary["stopped"] = True  # del lote a medias no se ha guardado nada
            if first_time:
                store.drop_vectors(db, tokens)
                del summary["vectors"][tokens]
            print("\n  Detenido", end="")
        print()

        for target, count in timed.items():
            if count >= BATCH_SIZE:  # con muy pocas fotos la velocidad no dice nada
                store.set_speed(db, target, embedder.device, round(count / seconds[target], 1))
                print(f"  {target} tokens: {count / seconds[target]:.1f} fotos/s")
        db.commit()
        summary["total"] = store.count_photos(db)
        return summary


def crop_path(data_dir: Path, face_id: int) -> Path:
    return data_dir / "faces" / f"{face_id}.jpg"


def save_crop(image: Image.Image, face: dict, target: Path) -> None:
    """Recorta una cara, con margen, para enseñarla en la web."""
    width, height = image.size
    side = max(face["w"] * width, face["h"] * height) * (1 + 2 * CROP_MARGIN)
    x, y = (face["x"] + face["w"] / 2) * width, (face["y"] + face["h"] / 2) * height
    crop = image.crop((round(x - side / 2), round(y - side / 2), round(x + side / 2), round(y + side / 2)))  # si se sale, rellena de negro
    crop.thumbnail((CROP_SIZE, CROP_SIZE))
    target.parent.mkdir(exist_ok=True)
    unfinished = target.with_suffix(f".{threading.get_ident()}.tmp")  # dos peticiones a la vez no se pisan
    crop.save(unfinished, "JPEG", quality=85)
    unfinished.replace(target)


def drop_crops(db: sqlite3.Connection, data_dir: Path, photo_id: int) -> None:
    """Borra los recortes de una foto. SQLite reutiliza los id: si se quedaran, acabarían siendo la cara de otra persona."""
    for face_id in store.face_ids(db, photo_id):
        crop_path(data_dir, face_id).unlink(missing_ok=True)


def scan_faces(
    data_dir: Path,
    finder: "FaceFinder | None" = None,
    progress: Callable[[int, int], None] | None = None,
    stop: threading.Event | None = None,
) -> dict:
    """Busca las caras de las fotos indexadas que aún no se han mirado.

    Guarda foto a foto: si se para o se corta, la próxima vez sigue donde estaba. Al final, reconoce a las personas.
    """
    from . import people
    from .faces import FACES_MODEL, FaceFinder

    with closing(store.connect(data_dir / "photos.db")) as db:
        pending = store.missing_faces(db, FACES_MODEL)
        summary = {"photos": 0, "faces": 0, "skipped": 0, "total": store.count_faces(db), "stopped": False}
        if not pending:
            return summary
        print(f"Buscando caras en {len(pending)} fotos")
        finder = finder or FaceFinder()  # la primera vez descarga AuraFace
        for done, row in enumerate(pending):
            if progress:
                progress(done, len(pending))
            if stop and stop.is_set():
                summary["stopped"] = True
                break
            try:
                image = load_photo(Path(row["path"]), 1120)[0]
                faces = finder.find(image)
            except Exception as error:  # dañada o borrada hace un momento: se intentará la próxima vez
                print(f"\n  Me salto {row['path']}: {error}")
                summary["skipped"] += 1
                continue
            drop_crops(db, data_dir, row["id"])
            for face_id, face in zip(store.save_faces(db, row["id"], faces, FACES_MODEL), faces):
                save_crop(image, face, crop_path(data_dir, face_id))
            db.commit()
            summary["photos"] += 1
            summary["faces"] += len(faces)
            print(f"\r  {done + 1}/{len(pending)} fotos, {summary['faces']} caras", end="", flush=True)
        if progress and not summary["stopped"]:
            progress(len(pending), len(pending))  # se avisa antes de cada foto: sin esto, se quedaba en «92 de 93»
        print()
        if summary["faces"]:
            people.recognize(db)  # ¿sale alguien conocido en las fotos nuevas?
            db.commit()
        summary["total"] = store.count_faces(db)
        return summary
