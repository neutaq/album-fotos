"""Paso 3 · Indexar: recorrer una carpeta, calcular el vector de cada foto y guardarlo."""

import os
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from . import db as store
from .embedder import Embedder

register_heif_opener()  # para abrir .heic (iPhone y algunas descargas de Google Fotos)

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
BATCH_SIZE = 16
THUMB_SIZE = 512
EXIF_IFD = 0x8769
DATE_TAKEN = 36867  # DateTimeOriginal


def find_photos(folder: Path) -> list[Path]:
    return sorted(path for path in folder.rglob("*") if path.suffix.lower() in EXTENSIONS)  # rglob: también subcarpetas


def relative_path(path: Path) -> str:
    """Ruta relativa a la carpeta de trabajo, con «/»: vale igual en Linux, macOS y Windows."""
    return Path(os.path.relpath(path)).as_posix()  # fotos/viajes/playa.jpg


def load_photo(source: Path | BinaryIO) -> tuple[Image.Image, str | None]:
    image = Image.open(source)
    image.draft("RGB", (1024, 1024))  # en JPEG decodifica ya reducida: mucho más rápido
    taken_at = image.getexif().get_ifd(EXIF_IFD).get(DATE_TAKEN)  # "2026:07:15 18:32:10"
    if taken_at:
        taken_at = taken_at.replace(":", "-", 2).replace(" ", "T")
    image = ImageOps.exif_transpose(image).convert("RGB")  # endereza las fotos del móvil
    return image, taken_at


def remove_missing(db: sqlite3.Connection, folder: Path, thumbs: Path) -> int:
    """Quita del índice las fotos de la carpeta que ya no están en disco (borradas o movidas)."""
    inside = relative_path(folder)
    missing = [
        photo_id
        for path, photo_id in store.indexed_paths(db).items()
        if Path(path).is_relative_to(inside) and not Path(path).is_file()  # solo dentro de la carpeta indexada
    ]
    for photo_id in missing:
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
) -> dict:
    if not folder.is_dir():
        raise FileNotFoundError(f"No encuentro la carpeta {folder}")
    if not Path(os.path.abspath(folder)).is_relative_to(Path.cwd()):  # si no, la ruta relativa empezaría por ..
        raise ValueError(f"La carpeta {folder} tiene que estar dentro de {Path.cwd()}")
    thumbs = data_dir / "thumbs"
    thumbs.mkdir(parents=True, exist_ok=True)
    db = store.connect(data_dir / "photos.db")

    removed = remove_missing(db, folder, thumbs)
    fill_ratios(db, thumbs)
    already_indexed = store.indexed_paths(db)
    pending = [path for path in find_photos(folder) if relative_path(path) not in already_indexed]
    print(f"{removed} fotos quitadas y {len(pending)} fotos nuevas en {folder}")
    summary = {"added": 0, "removed": removed, "skipped": 0, "total": len(already_indexed)}
    if not pending:
        return summary
    if progress:
        progress(0, len(pending))

    embedder = embedder or Embedder()  # el servidor pasa el suyo, ya cargado
    start = time.perf_counter()
    for i in range(0, len(pending), BATCH_SIZE):
        photos = []
        for path in pending[i : i + BATCH_SIZE]:
            try:
                photos.append((path, *load_photo(path)))
            except Exception as error:  # archivo dañado o formato que Pillow no entiende
                print(f"\n  Me salto {relative_path(path)}: {error}")
                summary["skipped"] += 1
        if not photos:
            continue

        with lock or nullcontext():  # sin lock (CLI), un contexto que no hace nada
            vectors = embedder.embed_images([image for _, image, _ in photos])

        for (path, image, taken_at), vector in zip(photos, vectors):
            ratio = round(image.width / image.height, 4)  # ancho / alto, ya enderezada: la web monta las filas con esto
            photo_id = store.add_photo(db, relative_path(path), taken_at, vector, ratio)
            image.thumbnail((THUMB_SIZE, THUMB_SIZE))
            image.save(thumbs / f"{photo_id}.jpg", quality=85)
        db.commit()
        summary["added"] += len(photos)

        done = min(i + BATCH_SIZE, len(pending))
        if progress:
            progress(done, len(pending))  # la web lo enseña como barra de progreso
        print(f"\r  {done}/{len(pending)} · {done / (time.perf_counter() - start):.1f} fotos/s", end="", flush=True)
    print()
    summary["total"] += summary["added"]
    return summary
